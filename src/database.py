from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime
import hashlib
import hmac
import json
import os
from pathlib import Path
import sqlite3
import sys
from typing import Any, Iterator, Optional

from models import Task

if getattr(sys, "frozen", False):
    DEFAULT_DB_PATH = Path(sys.executable).parent / "tasks.db"
else:
    DEFAULT_DB_PATH = Path(__file__).resolve().parent / "tasks.db"

_current_db_path: Path = DEFAULT_DB_PATH


def set_db_path(db_path: str | Path) -> None:
    """Позволяет переключить путь к SQLite-файлу (например, в тестах)."""
    global _current_db_path
    _current_db_path = Path(db_path)
    if str(_current_db_path) != ":memory:":
        _current_db_path.parent.mkdir(parents=True, exist_ok=True)


def get_db_path() -> Path:
    return _current_db_path


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    db_target = str(_current_db_path)
    if db_target != ":memory:":
        Path(db_target).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_target)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
    finally:
        conn.close()


def init_db() -> None:
    with get_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password TEXT NOT NULL
            );
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                deadline TEXT,
                status TEXT NOT NULL DEFAULT 'В работе',
                subtasks_json TEXT NOT NULL DEFAULT '[]',
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            """
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_tasks_user_id ON tasks(user_id);"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);"
        )
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_tasks_deadline ON tasks(deadline);"
        )
        conn.commit()


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100_000)
    return f"{salt.hex()}:{dk.hex()}"


def verify_password(plain_password: str, stored_hash: str) -> bool:
    if not stored_hash or ":" not in stored_hash:
        return False
    salt_hex, expected_hex = stored_hash.split(":", 1)
    try:
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(expected_hex)
    except ValueError:
        return False
    actual = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt, 100_000)
    return hmac.compare_digest(actual, expected)


def create_user(username: str, password: str) -> Optional[int]:
    clean_name = username.strip()
    if not clean_name or not password:
        return None
    pw_hash = hash_password(password)
    try:
        with get_connection() as conn:
            cur = conn.execute(
                "INSERT INTO users (username, password) VALUES (?, ?);",
                (clean_name, pw_hash),
            )
            conn.commit()
            return int(cur.lastrowid) if cur.lastrowid is not None else None
    except sqlite3.IntegrityError:
        return None


def get_user_by_username(username: str) -> Optional[dict[str, Any]]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, username, password FROM users WHERE username = ?;",
            (username.strip(),),
        ).fetchone()
    if row is None:
        return None
    return {
        "id": row["id"],
        "username": row["username"],
        "password": row["password"],
    }


def _parse_date(raw: Optional[str]) -> Optional[date]:
    if not raw:
        return None
    return date.fromisoformat(raw[:10])


def _format_date(value: Optional[date | datetime | str]) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, str):
        return value.strip() or None
    return None


def _parse_subtasks(raw_json: Optional[str]) -> list[dict[str, Any]]:
    if not raw_json:
        return []
    try:
        parsed = json.loads(raw_json)
    except json.JSONDecodeError:
        return []
    if not isinstance(parsed, list):
        return []
    result: list[dict[str, Any]] = []
    for item in parsed:
        if isinstance(item, dict):
            result.append(
                {
                    "title": str(item.get("title", "")),
                    "completed": bool(item.get("completed", False)),
                }
            )
        elif isinstance(item, str):
            result.append({"title": item, "completed": False})
    return result


def _row_to_task(row: sqlite3.Row) -> Task:
    return Task(
        id=row["id"],
        user_id=row["user_id"],
        title=row["title"],
        description=row["description"] or "",
        deadline=_parse_date(row["deadline"]),
        status=row["status"] or "В работе",
        subtasks=_parse_subtasks(row["subtasks_json"]),
    )


def get_tasks(user_id: int) -> list[Task]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id, user_id, title, description, deadline, status, subtasks_json "
            "FROM tasks WHERE user_id = ? ORDER BY id DESC;",
            (user_id,),
        ).fetchall()
    return [_row_to_task(r) for r in rows]


def get_tasks_by_id(task_id: int) -> Optional[Task]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT id, user_id, title, description, deadline, status, subtasks_json "
            "FROM tasks WHERE id = ?;",
            (task_id,),
        ).fetchone()
    return _row_to_task(row) if row else None


def add_task(
    user_id: int,
    title: str,
    description: str = "",
    deadline: Optional[date | datetime | str] = None,
    status: str = "В работе",
    subtasks: Optional[list[dict[str, Any]]] = None,
) -> int:
    clean_title = title.strip()
    clean_desc = (description or "").strip()
    deadline_str = _format_date(deadline)
    subtasks_json = json.dumps(subtasks or [], ensure_ascii=False)
    with get_connection() as conn:
        cur = conn.execute(
            """
            INSERT INTO tasks (user_id, title, description, deadline, status, subtasks_json)
            VALUES (?, ?, ?, ?, ?, ?);
            """,
            (user_id, clean_title, clean_desc, deadline_str, status, subtasks_json),
        )
        conn.commit()
        if cur.lastrowid is None:
            raise sqlite3.DatabaseError("Не удалось получить ID новой задачи.")
        return int(cur.lastrowid)


def update_task(
    task_id: int,
    title: Optional[str] = None,
    description: Optional[str] = None,
    deadline: Any = ...,
    status: Optional[str] = None,
    subtasks: Optional[list[dict[str, Any]]] = None,
) -> bool:
    existing = get_tasks_by_id(task_id)
    if existing is None:
        return False

    new_title = title.strip() if title is not None else existing.title
    new_desc = description.strip() if description is not None else existing.description
    new_deadline = existing.deadline if deadline is ... else _parse_date(_format_date(deadline))
    new_status = status if status is not None else existing.status
    new_subtasks = subtasks if subtasks is not None else existing.subtasks

    with get_connection() as conn:
        cur = conn.execute(
            """
            UPDATE tasks
            SET title = ?, description = ?, deadline = ?, status = ?, subtasks_json = ?
            WHERE id = ?;
            """,
            (
                new_title,
                new_desc,
                _format_date(new_deadline),
                new_status,
                json.dumps(new_subtasks, ensure_ascii=False),
                task_id,
            ),
        )
        conn.commit()
        return cur.rowcount > 0


def delete_task(task_id: int) -> bool:
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM tasks WHERE id = ?;", (task_id,))
        conn.commit()
        return cur.rowcount > 0
