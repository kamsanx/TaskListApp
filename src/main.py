from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
import sys
from typing import Any, Optional

import webview  # pyright: ignore[reportMissingImports]

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

import database
from database import init_db
from logic import TaskManager


class Api:
    def __init__(self) -> None:
        self.manager = TaskManager()
        self.current_user_id: Optional[int] = None
        self.window: Optional[webview.Window] = None
        init_db()

    def login(self, username: str, password: str) -> dict[str, Any]:
        success, result = self.manager.login_user(username, password)
        if success:
            if not isinstance(result, int):
                return {"status": "error", "message": "Не удалось определить пользователя"}
            self.current_user_id = result
            return {"status": "ok", "message": "Успешный вход", "user_id": result}
        return {"status": "error", "message": str(result)}

    def register(self, username: str, password: str) -> dict[str, Any]:
        success, result = self.manager.register_user(username, password)
        if success:
            return {"status": "ok", "message": "Регистрация успешна", "user_id": result}
        return {"status": "error", "message": str(result)}

    def get_tasks(self, status_filter: str = "Все", date_filter: str = "Все") -> list[dict[str, Any]]:
        if not self.current_user_id:
            return []

        tasks = database.get_tasks(self.current_user_id)
        filtered_tasks = self.manager.filter_tasks(tasks, status_filter, date_filter)

        result: list[dict[str, Any]] = []
        for task in filtered_tasks:
            deadline = task.deadline
            deadline_str = (
                deadline.strftime("%d.%m.%Y")
                if deadline is not None and hasattr(deadline, "strftime")
                else None
            )
            result.append(
                {
                    "id": task.id,
                    "title": task.title,
                    "description": task.description,
                    "deadline": deadline_str,
                    "status": task.status,
                    "subtasks": list(task.subtasks or []),
                }
            )
        return result

    def get_stats(self) -> dict[str, int]:
        if not self.current_user_id:
            return {"total": 0, "active": 0, "done": 0}
        tasks = database.get_tasks(self.current_user_id)
        total = len(tasks)
        done = sum(1 for t in tasks if t.status == "Выполнено")
        return {"total": total, "active": total - done, "done": done}

    def add_task(
        self,
        title: str,
        description: str = "",
        deadline_str: str = "",
        subtasks: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        if not self.current_user_id:
            return {"status": "error", "message": "Пользователь не авторизован"}
        try:
            deadline = (
                datetime.strptime(deadline_str.strip(), "%Y-%m-%d").date()
                if deadline_str and deadline_str.strip()
                else None
            )
        except ValueError:
            return {"status": "error", "message": "Неверный формат даты"}

        success, msg = self.manager.create_new_task(
            self.current_user_id, title, description, deadline, subtasks
        )
        return {"status": "ok" if success else "error", "message": msg}

    def update_task(
        self,
        task_id: int,
        title: str,
        description: str = "",
        deadline_str: str = "",
        status: str = "В работе",
        subtasks: Optional[list[str]] = None,
    ) -> dict[str, Any]:
        try:
            deadline = (
                datetime.strptime(deadline_str.strip(), "%Y-%m-%d").date()
                if deadline_str and deadline_str.strip()
                else None
            )
        except ValueError:
            return {"status": "error", "message": "Неверный формат даты"}

        success, msg = self.manager.edit_task(
            task_id, title, description, deadline, status, subtasks
        )
        return {"status": "ok" if success else "error", "message": msg}

    def change_status(self, task_id: int, new_status: str) -> dict[str, Any]:
        success, msg = self.manager.change_status(task_id, new_status)
        return {"status": "ok" if success else "error", "message": msg}

    def delete_task(self, task_id: int) -> dict[str, Any]:
        success, msg = self.manager.remove_task(task_id)
        return {"status": "ok" if success else "error", "message": msg}

    def toggle_subtask(self, task_id: int, subtask_index: int) -> dict[str, Any]:
        try:
            task = database.get_tasks_by_id(task_id)
            if not task:
                return {"status": "error", "message": "Задача не найдена"}

            subtasks = list(task.subtasks or [])
            if 0 <= subtask_index < len(subtasks):
                current_st = subtasks[subtask_index]
                if isinstance(current_st, str):
                    subtasks[subtask_index] = {"title": current_st, "completed": True}
                elif isinstance(current_st, dict):
                    subtasks[subtask_index] = {
                        "title": current_st.get("title", ""),
                        "completed": not bool(current_st.get("completed", False)),
                    }

                database.update_task(task_id=task_id, subtasks=subtasks)
                return {"status": "ok"}
            return {"status": "error", "message": "Подзадача не найдена"}
        except Exception as exc:
            return {"status": "error", "message": str(exc)}

    def change_password(self, username: str, old_password: str, new_password: str) -> dict[str, Any]:
        user_data = database.get_user_by_username(username)
        if not user_data:
            return {"status": "error", "message": "Пользователь не найден"}
        if not database.verify_password(old_password, user_data["password"]):
            return {"status": "error", "message": "Старый пароль неверный"}
        if len(new_password) < 4:
            return {"status": "error", "message": "Пароль должен быть не менее 4 символов"}

        new_hash = database.hash_password(new_password)
        try:
            with database.get_connection() as conn:
                conn.execute(
                    "UPDATE users SET password = ? WHERE username = ?;",
                    (new_hash, username),
                )
                conn.commit()
            return {"status": "ok", "message": "Пароль изменён"}
        except Exception as exc:
            return {"status": "error", "message": f"Ошибка: {exc}"}

    def change_username(self, old_username: str, new_username: str) -> dict[str, Any]:
        clean_new = (new_username or "").strip()
        if not clean_new or len(clean_new) < 3:
            return {"status": "error", "message": "Логин должен быть не менее 3 символов"}

        try:
            with database.get_connection() as conn:
                existing = conn.execute(
                    "SELECT id FROM users WHERE username = ?;", (clean_new,)
                ).fetchone()
                if existing:
                    return {"status": "error", "message": "Этот логин уже занят"}

                conn.execute(
                    "UPDATE users SET username = ? WHERE username = ?;",
                    (clean_new, old_username),
                )
                conn.commit()
            return {"status": "ok", "message": "Логин изменен"}
        except Exception as exc:
            return {"status": "error", "message": f"Ошибка: {exc}"}

    def get_users(self) -> dict[str, Any]:
        try:
            with database.get_connection() as conn:
                rows = conn.execute(
                    "SELECT username FROM users ORDER BY username;"
                ).fetchall()
            return {"status": "ok", "users": [row["username"] for row in rows]}
        except Exception as exc:
            return {"status": "error", "message": f"Ошибка: {exc}", "users": []}

    def delete_user(self, username: str) -> dict[str, Any]:
        try:
            with database.get_connection() as conn:
                cur = conn.execute("DELETE FROM users WHERE username = ?;", (username,))
                conn.commit()
            if cur.rowcount > 0:
                return {"status": "ok", "message": "Аккаунт удалён"}
            return {"status": "error", "message": "Пользователь не найден"}
        except Exception as exc:
            return {"status": "error", "message": f"Ошибка: {exc}"}


def _resolve_index_html() -> str:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        exe_web_path = Path(getattr(sys, "_MEIPASS")) / "web" / "index.html"
        if exe_web_path.exists():
            return str(exe_web_path)

    local_candidate = BASE_DIR / "web" / "index.html"
    if local_candidate.exists():
        return str(local_candidate)

    parent_candidate = BASE_DIR.parent / "web" / "index.html"
    if parent_candidate.exists():
        return str(parent_candidate)

    return os.path.join(str(BASE_DIR), "web", "index.html")


if __name__ == "__main__":
    api = Api()
    html_path = _resolve_index_html()

    if not os.path.exists(html_path):
        print(f"ОШИБКА: Файл index.html не найден по пути {html_path}")

    window = webview.create_window(
        title="Список задач",
        url=html_path,
        js_api=api,
        width=1200,
        height=800,
        min_size=(900, 600),
    )
    api.window = window
    webview.start(debug=False)