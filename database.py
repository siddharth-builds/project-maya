import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Dict, Any

DB_PATH = Path("maya.db")


class ScreeningDB:
    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with closing(self._connect()) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS candidates (
                    user_id INTEGER PRIMARY KEY,
                    username TEXT,
                    full_name TEXT,
                    state TEXT NOT NULL DEFAULT 'NEW',
                    questions_msg_id INTEGER,
                    raw_answers TEXT,
                    passed INTEGER,
                    score INTEGER,
                    llm_summary TEXT,
                    llm_reason TEXT,
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def get_candidate(self, user_id: int) -> Optional[Dict[str, Any]]:
        with closing(self._connect()) as conn:
            row = conn.execute(
                "SELECT * FROM candidates WHERE user_id = ?", (user_id,)
            ).fetchone()
            return dict(row) if row else None

    def get_pending_reviews(self) -> list[Dict[str, Any]]:
        with closing(self._connect()) as conn:
            rows = conn.execute(
                """
                SELECT * FROM candidates
                WHERE state = 'PENDING_REVIEW' AND raw_answers IS NOT NULL
                ORDER BY updated_at ASC
                """
            ).fetchall()
            return [dict(row) for row in rows]

    def upsert_candidate(
        self,
        user_id: int,
        username: Optional[str] = None,
        full_name: Optional[str] = None,
        state: Optional[str] = None,
        questions_msg_id: Optional[int] = None,
        raw_answers: Optional[str] = None,
        passed: Optional[bool] = None,
        score: Optional[int] = None,
        llm_summary: Optional[str] = None,
        llm_reason: Optional[str] = None,
    ) -> None:
        existing = self.get_candidate(user_id)
        now = datetime.now(timezone.utc).isoformat()

        if not existing:
            with closing(self._connect()) as conn:
                conn.execute(
                    """
                    INSERT INTO candidates (
                        user_id, username, full_name, state, questions_msg_id,
                        raw_answers, passed, score, llm_summary, llm_reason, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        user_id,
                        username,
                        full_name,
                        state or "AWAITING_READY",
                        questions_msg_id,
                        raw_answers,
                        int(passed) if passed is not None else None,
                        score,
                        llm_summary,
                        llm_reason,
                        now,
                    ),
                )
                conn.commit()
            return

        fields = {
            "username": username if username is not None else existing["username"],
            "full_name": full_name if full_name is not None else existing["full_name"],
            "state": state if state is not None else existing["state"],
            "questions_msg_id": (
                questions_msg_id
                if questions_msg_id is not None
                else existing["questions_msg_id"]
            ),
            "raw_answers": (
                raw_answers if raw_answers is not None else existing["raw_answers"]
            ),
            "passed": (
                int(passed) if passed is not None else existing["passed"]
            ),
            "score": score if score is not None else existing["score"],
            "llm_summary": (
                llm_summary if llm_summary is not None else existing["llm_summary"]
            ),
            "llm_reason": (
                llm_reason if llm_reason is not None else existing["llm_reason"]
            ),
            "updated_at": now,
        }

        with closing(self._connect()) as conn:
            conn.execute(
                """
                UPDATE candidates SET
                    username = :username,
                    full_name = :full_name,
                    state = :state,
                    questions_msg_id = :questions_msg_id,
                    raw_answers = :raw_answers,
                    passed = :passed,
                    score = :score,
                    llm_summary = :llm_summary,
                    llm_reason = :llm_reason,
                    updated_at = :updated_at
                WHERE user_id = :user_id
                """,
                {**fields, "user_id": user_id},
            )
            conn.commit()