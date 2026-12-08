# Project Maya — Telegram Screening Userbot

Lightweight Python Telegram userbot built on **Telethon**, **SQLite**, and **OpenRouter** that replicates an automated recruiter screening funnel:
1. Greets incoming applicants and confirms readiness.
2. Sends a 7-question screening block and enforces Telegram's **Reply-To** format so responses stay linked to the questionnaire.
3. Evaluates candidate answers via **OpenRouter** (`AsyncOpenAI` + **Pydantic** structured output) against customizable hiring criteria with prompt-injection boundaries (`<candidate_answers>`).
4. Routes qualified candidates (`passed: true`) to the hiring manager (`@Dmitry_Nilsen`) with a structured AI dossier, or sends a polite rejection (`passed: false`) and logs every verdict in `maya.db`.

Designed specifically for **low-spec Windows machines (€300 PC constraint)**—zero Docker, zero external databases, and one-click `.bat` startup.

---

## Project Structure

```text
project-maya/
├── main.py              # Telethon event loop, FloodWaitError guard & typing simulation
├── database.py          # SQLite state machine (maya.db: state, answers, AI verdicts)
├── llm_evaluator.py     # OpenRouter evaluator with Pydantic validation & model fallback
├── config.json          # Editable screening questions, messages & evaluation rubric
├── requirements.txt     # Minimal dependencies (telethon, openai, pydantic, python-dotenv)
├── .env.example         # Environment variable template
├── setup_and_run.bat    # One-click Windows setup & launcher
└── .gitignore           # Excludes venv, .env, .session, and SQLite files