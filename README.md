# Project Maya — Automated Telegram Screening Userbot

---

Lightweight, asynchronous Telegram userbot built with **Telethon**, **SQLite**, and **OpenRouter** to automate initial candidate intake, structured Q&A collection, and LLM-based evaluation in private DMs.

## Key Capabilities

- **Stateful DM Funnel:** Greets incoming applicants, confirms readiness, delivers a 7-question screening block, and enforces Telegram's native **Reply-To** format so answers stay bound to the questionnaire.
- **Persistent SQLite State Machine (`maya.db`):** Tracks candidate progression (`NEW` → `AWAITING_READY` → `AWAITING_ANSWERS` → `PENDING_REVIEW` → `COMPLETED`) with deduplication across restarts.
- **Resilient LLM Evaluation:** Evaluates responses against customizable criteria in `config.json` using structured JSON output (`AsyncOpenAI` + `Pydantic`) with `<candidate_answers>` prompt-injection boundaries and multi-model fallback across OpenRouter's free-tier router.
- **Non-Blocking Retry Queue:** Holds replies silently in `PENDING_REVIEW` if upstream LLM providers hit rate limits (`HTTP 429`), automatically retrying every 15 minutes (`RETRY_INTERVAL_SECONDS=900`) until a valid AI verdict is produced.
- **Manager Routing & Anti-Ban Pacing:** Simulates human typing delays (`1.5–3.5s`), handles `FloodWaitError` backoffs, and forwards qualified candidate summaries (`passed: true`) directly to the configured manager chat.

---

## Architecture Flow

```text
Incoming DM ─► Deduplicate & Check State (SQLite)
                    │
                    ├─► NEW ──────────────► Send Welcome Prompt
                    ├─► AWAITING_READY ───► Verify Readiness ─► Send 7-Question Block
                    └─► AWAITING_ANSWERS ─► Enforce Reply-To ─► Save as PENDING_REVIEW
                                                                      │
                                      ┌───────────────────────────────┘
                                      ▼
                        OpenRouter Evaluator (Primary + Fallbacks)
                          ├── HTTP 429 / Empty ─► Retry every 15 min (Background Worker)
                          ├── passed: true  ────► Send Pass Message + Forward Dossier to Manager
                          └── passed: false ────► Send Polite Rejection & Log Verdict
```

## Project Structure

```text
project-maya/
├── main.py              # Telethon event loop, state machine, typing pacing & background retry worker
├── database.py          # SQLite persistence layer (candidate states, raw answers & verdicts)
├── llm_evaluator.py     # OpenRouter client with Pydantic validation, fence stripping & model fallbacks
├── config.json          # Editable prompts, 7-question template & screening rubric
├── requirements.txt     # Lightweight dependencies (telethon, openai, pydantic, python-dotenv)
├── .env.example         # Environment variable template
├── setup_and_run.bat    # One-command Windows virtual environment setup & launcher
└── .gitignore           # Excludes .env, .session, .db, and local virtual environments
```

---

## Quick Start (Windows)

1. **Clone the repository:**

```powershell
git clone [https://github.com/siddharth-builds/project-maya.git](https://github.com/siddharth-builds/project-maya.git)
cd project-maya
```

Configure environment variables:

Copy .env.example to .env and fill in your credentials:

```powershell
copy .env.example .env
```

- **TELEGRAM_API_ID** & **TELEGRAM_API_HASH** — Obtain from my.telegram.org.
- **OPENROUTER_API_KEY** — Obtain from openrouter.ai/keys.
- **MANAGER_USERNAME** & **MANAGER_CHAT_ID** — Target manager handle for candidate handoff and chat ID (me for Saved Messages) for evaluation alerts.

Launch the userbot:

```powershell
.\setup_and_run.bat
```

The script creates a local venv, installs dependencies from requirements.txt, and prompts for your Telegram phone number and login code on first run.

---

## Configuration (config.json)

All conversational copy and screening logic live outside the Python source in config.json:

- **welcome_prompt** & **questionnaire_message** — Initial greeting and numbered 7-question block.
- **reply_reminder_message** — Prompt sent if an applicant replies without quoting the questionnaire.
- **pass_message_template** & **fail_message** — Automated candidate responses (supports {manager_username}).
- **screening_criteria** — Rubric passed to the LLM evaluator defining pass/fail thresholds.

---

### How to Update It on GitHub

1. Replace the contents of `README.md` in VS Code with the markdown above and save (`Ctrl + S`).
2. Also check `.env.example` so `MANAGER_USERNAME=@manager_username` is generic there while `@Dmitry_Nilsen` remains only in your local `.env`[cite: 28].
3. Commit and push the update:
   ```powershell
   git add README.md .env.example
   git commit -m "docs: refine README with architecture flow and sanitize example config"
   git push
   ```