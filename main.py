import asyncio
import json
import logging
import os
import random
from pathlib import Path
from typing import Any
from dotenv import load_dotenv
from telethon import TelegramClient, events, errors
from telethon.tl.types import User

from database import ScreeningDB
from llm_evaluator import OpenRouterEvaluator

load_dotenv(override=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(message)s",
)
logger = logging.getLogger("ProjectMaya")

CONFIG = json.loads(Path("config.json").read_text(encoding="utf-8"))

API_ID = int(os.getenv("TELEGRAM_API_ID", "0"))
API_HASH = os.getenv("TELEGRAM_API_HASH", "").strip()
SESSION_NAME = os.getenv("SESSION_NAME", "maya_session").strip()
MANAGER_USERNAME = os.getenv("MANAGER_USERNAME", "@Dmitry_Nilsen").strip()
MANAGER_CHAT_ID = os.getenv("MANAGER_CHAT_ID", "me").strip()
MIN_DELAY = float(os.getenv("MIN_TYPING_DELAY", "1.5"))
MAX_DELAY = float(os.getenv("MAX_TYPING_DELAY", "3.5"))
RETRY_INTERVAL_SECONDS = int(os.getenv("RETRY_INTERVAL_SECONDS", "900"))
if RETRY_INTERVAL_SECONDS <= 0:
    raise ValueError("RETRY_INTERVAL_SECONDS must be greater than zero.")

READY_KEYWORDS = {
    "да", "готов", "готова", "поехали", "конечно", "ок", "окей", "ok", "yes", "ready", "давай", "начинаем"
}


async def safe_send(client: TelegramClient, chat_id: int | str, text: str, reply_to: int | None = None):
    """Send message with human typing action and FloodWaitError protection."""
    try:
        async with client.action(chat_id, "typing"):  # type: ignore
            await asyncio.sleep(random.uniform(MIN_DELAY, MAX_DELAY))
        if reply_to is not None:
            return await client.send_message(chat_id, text, reply_to=reply_to)
        return await client.send_message(chat_id, text)
    except errors.FloodWaitError as e:
        wait_time = e.seconds + random.uniform(2.0, 4.0)
        logger.warning(f"FloodWaitError triggered. Sleeping {wait_time:.1f}s...")
        await asyncio.sleep(wait_time)
        if reply_to is not None:
            return await client.send_message(chat_id, text, reply_to=reply_to)
        return await client.send_message(chat_id, text)


def is_ready_confirmation(text: str) -> bool:
    cleaned = text.lower().strip().rstrip("!.,?)")
    if cleaned in READY_KEYWORDS:
        return True
    tokens = set(cleaned.replace(",", " ").replace("!", " ").split())
    return bool(tokens & READY_KEYWORDS) and len(cleaned) <= 80


async def main():
    if not API_ID or not API_HASH:
        raise RuntimeError("Set TELEGRAM_API_ID and TELEGRAM_API_HASH in .env before running.")

    db = ScreeningDB()
    evaluator = OpenRouterEvaluator(criteria=CONFIG["screening_criteria"])
    client = TelegramClient(SESSION_NAME, API_ID, API_HASH)
    target_manager = int(MANAGER_CHAT_ID) if MANAGER_CHAT_ID.lstrip("-").isdigit() else MANAGER_CHAT_ID
    evaluating_user_ids: set[int] = set()

    async def evaluate_answers(
        candidate: dict[str, Any],
        reply_to: int | None = None,
    ) -> bool:
        user_id = candidate["user_id"]
        if user_id in evaluating_user_ids:
            return False

        evaluating_user_ids.add(user_id)
        try:
            answers = candidate["raw_answers"]
            if not answers:
                logger.error("Pending candidate %s has no stored answers", user_id)
                return False

            try:
                verdict = await evaluator.evaluate(answers)
            except Exception as exc:
                logger.warning(
                    "AI evaluation failed for candidate %s; keeping answers pending: %s",
                    user_id,
                    exc,
                )
                return False

            try:
                if verdict.passed:
                    pass_reply = CONFIG["pass_message_template"].format(
                        manager_username=MANAGER_USERNAME
                    )
                    await safe_send(client, user_id, pass_reply, reply_to=reply_to)

                    dossier = (
                        f"✅ **Project Maya — Новый кандидат прошёл скрининг**\n\n"
                        f"👤 **Имя:** {candidate['full_name']} ({candidate['username']})\n"
                        f"📊 **Оценка AI:** {verdict.score}/10\n"
                        f"💰 **Ставка:** {verdict.extracted_rate}\n"
                        f"🛠 **Стек:** {', '.join(verdict.tech_stack) or 'не указан'}\n"
                        f"📝 **Резюме:** {verdict.summary}\n"
                        f"💡 **Вердикт:** {verdict.reason}\n\n"
                        f"📄 **Исходные ответы:**\n{answers[:2500]}"
                    )
                    await safe_send(client, target_manager, dossier)
                else:
                    await safe_send(
                        client,
                        user_id,
                        CONFIG["fail_message"],
                        reply_to=reply_to,
                    )
            except Exception:
                logger.exception("Could not deliver AI verdict for candidate %s", user_id)
                return False

            db.upsert_candidate(
                user_id=user_id,
                state="COMPLETED",
                raw_answers=answers,
                passed=verdict.passed,
                score=verdict.score,
                llm_summary=verdict.summary,
                llm_reason=verdict.reason,
            )
            logger.info(
                "Candidate %s completed screening with result %s",
                user_id,
                "PASSED" if verdict.passed else "FAILED",
            )
            return True
        finally:
            evaluating_user_ids.discard(user_id)

    async def retry_pending_reviews() -> None:
        while True:
            try:
                for candidate in db.get_pending_reviews():
                    await evaluate_answers(candidate)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Pending review retry sweep failed")
            await asyncio.sleep(RETRY_INTERVAL_SECONDS)

    @client.on(events.NewMessage(incoming=True))
    async def handle_dm(event: events.NewMessage.Event):
        # Strictly private incoming DMs only (ignore groups, channels, bots, and self)
        if not event.is_private or event.out:
            return

        sender = await event.get_sender()
        if not isinstance(sender, User) or sender.bot or sender.is_self:
            return

        user_id = sender.id
        username = f"@{sender.username}" if sender.username else "без username"
        full_name = " ".join(filter(None, [sender.first_name, sender.last_name])) or "Кандидат"
        text = (event.raw_text or "").strip()

        if not text:
            return

        # Optional manual reset command for testing
        if text.lower() == "/reset":
            db.upsert_candidate(user_id=user_id, username=username, full_name=full_name, state="AWAITING_READY")
            await safe_send(client, user_id, CONFIG["welcome_prompt"])
            return

        record = db.get_candidate(user_id)

        # Step 1: New candidate initiates contact -> send Kriss's readiness check
        if record is None:
            logger.info(f"New candidate {full_name} ({username} | {user_id}) -> sending welcome prompt")
            db.upsert_candidate(
                user_id=user_id,
                username=username,
                full_name=full_name,
                state="AWAITING_READY",
            )
            await safe_send(client, user_id, CONFIG["welcome_prompt"])
            return

        state = record["state"]

        # Step 2: Candidate confirms readiness -> send all 7 questions
        if state == "AWAITING_READY":
            if is_ready_confirmation(text):
                sent_msg = await safe_send(client, user_id, CONFIG["questionnaire_message"])
                db.upsert_candidate(
                    user_id=user_id,
                    username=username,
                    full_name=full_name,
                    state="AWAITING_ANSWERS",
                    questions_msg_id=sent_msg.id if sent_msg else None,
                )
                logger.info(f"Sent 7-question block (msg_id={sent_msg.id if sent_msg else None}) to {username}")
            else:
                await safe_send(
                    client,
                    user_id,
                    "Напишите «Да, готов(а)», когда будете готовы получить 7 коротких вопросов 👍",
                )
            return

        # Step 3: Enforce Reply-To format and persist answers for evaluation
        if state == "AWAITING_ANSWERS":
            expected_msg_id = record.get("questions_msg_id")
            if expected_msg_id and event.reply_to_msg_id != expected_msg_id:
                await safe_send(
                    client,
                    user_id,
                    CONFIG["reply_reminder_message"],
                    reply_to=expected_msg_id,
                )
                return

            db.upsert_candidate(
                user_id=user_id,
                username=username,
                full_name=full_name,
                state="PENDING_REVIEW",
                raw_answers=text,
            )
            candidate = db.get_candidate(user_id)
            if candidate is None:
                logger.error("Could not load stored answers for candidate %s", user_id)
                return
            logger.info("Starting AI evaluation for %s (%s)", full_name, username)
            await evaluate_answers(candidate, reply_to=event.id)
            return

        if state == "PENDING_REVIEW":
            return

        # Step 4: Already completed screening
        if state in {"PASSED", "FAILED", "COMPLETED"}:
            logger.info(f"Ignored follow-up from already screened user {username} (state={state})")

    await client.start()  # type: ignore
    retry_task = asyncio.create_task(retry_pending_reviews())
    logger.info("Project Maya userbot is running and listening for incoming DMs...")
    try:
        await client.run_until_disconnected()  # type: ignore
    finally:
        retry_task.cancel()
        try:
            await retry_task
        except asyncio.CancelledError:
            pass

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nProject Maya stopped cleanly.")