from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Optional

import database
from models import Task


class TaskManager:
    def register_user(self, username: str, password: str) -> tuple[bool, int | str]:
        if not username or not username.strip() or not password:
            return False, "Введите логин и пароль"
        user_id = database.create_user(username.strip(), password)
        if user_id is None:
            return False, "Этот логин уже занят"
        return True, user_id

    def login_user(self, username: str, password: str) -> tuple[bool, int | str]:
        if not username or not username.strip() or not password:
            return False, "Введите логин и пароль"
        user_data = database.get_user_by_username(username.strip())
        if not user_data:
            return False, "Пользователь не найден"
        if database.verify_password(password, user_data["password"]):
            return True, user_data["id"]
        return False, "Неверный пароль"

    def validate_task(self, task: Task) -> tuple[bool, str]:
        clean_title = (task.title or "").strip()
        if not clean_title:
            return False, "Название задачи не может быть пустым"
        task.title = clean_title[:200]

        if task.deadline and task.deadline < date.today():
            return False, "Дедлайн не может быть в прошлом. Выберите сегодняшнюю или будущую дату."
        return True, "OK"

    def filter_tasks(
        self,
        tasks: list[Task],
        status_filter: str = "Все",
        date_filter: str = "Все",
    ) -> list[Task]:
        result = list(tasks)
        if status_filter and status_filter != "Все":
            result = [task for task in result if task.status == status_filter]

        today = date.today()
        tomorrow = today + timedelta(days=1)
        if date_filter == "На сегодня":
            result = [task for task in result if task.deadline == today]
        elif date_filter == "Завтра":
            result = [task for task in result if task.deadline == tomorrow]
        elif date_filter == "Просроченные":
            result = [
                task
                for task in result
                if task.deadline
                and task.deadline < today
                and task.status != "Выполнено"
            ]
        elif date_filter == "На неделе":
            week_later = today + timedelta(days=7)
            result = [
                task
                for task in result
                if task.deadline and today <= task.deadline <= week_later
            ]
        return result

    def create_new_task(
        self,
        user_id: int,
        title: str,
        description: str = "",
        deadline: Optional[date] = None,
        subtasks: Optional[list[str]] = None,
    ) -> tuple[bool, str]:
        new_task = Task(
            id=None,
            title=title,
            description=description,
            deadline=deadline,
            user_id=user_id,
        )
        is_valid, error_msg = self.validate_task(new_task)
        if not is_valid:
            return False, error_msg

        try:
            formatted_subtasks = []
            for subtask in subtasks or []:
                subtask_title = str(subtask).strip()
                if subtask_title:
                    formatted_subtasks.append(
                        {"title": subtask_title, "completed": False}
                    )

            database.add_task(
                user_id=user_id,
                title=new_task.title,
                description=new_task.description,
                deadline=new_task.deadline,
                status=new_task.status,
                subtasks=formatted_subtasks,
            )
            return True, "Задача успешно создана"
        except Exception as exc:
            return False, f"Ошибка базы данных: {exc}"

    def edit_task(
        self,
        task_id: int,
        new_title: str,
        new_description: str = "",
        new_deadline: Optional[date] = None,
        new_status: str = "В работе",
        subtasks: Optional[list[str]] = None,
    ) -> tuple[bool, str]:
        temp_task = Task(
            id=task_id,
            title=new_title,
            description=new_description,
            deadline=new_deadline,
            status=new_status,
        )
        is_valid, error_msg = self.validate_task(temp_task)
        if not is_valid:
            return False, error_msg

        try:
            old_task_data = database.get_tasks_by_id(task_id)
            if old_task_data is None:
                return False, "Задача не найдена"

            old_subtasks = old_task_data.subtasks or []
            formatted_subtasks: list[dict[str, Any]] = []

            for subtask in subtasks or []:
                subtask_title = str(subtask).strip()
                if not subtask_title:
                    continue

                old_subtask = next(
                    (
                        item
                        for item in old_subtasks
                        if isinstance(item, dict)
                        and item.get("title") == subtask_title
                    ),
                    None,
                )
                formatted_subtasks.append(
                    {
                        "title": subtask_title,
                        "completed": bool(old_subtask.get("completed", False))
                        if old_subtask
                        else False,
                    }
                )

            updated = database.update_task(
                task_id=task_id,
                title=temp_task.title,
                description=new_description,
                deadline=new_deadline,
                status=new_status,
                subtasks=formatted_subtasks,
            )
            if not updated:
                return False, "Не удалось обновить задачу"
            return True, "Задача обновлена"
        except Exception as exc:
            return False, f"Ошибка: {exc}"

    def remove_task(self, task_id: int) -> tuple[bool, str]:
        try:
            deleted = database.delete_task(task_id)
            if not deleted:
                return False, "Задача не найдена"
            return True, "Задача удалена"
        except Exception as exc:
            return False, f"Ошибка при удалении: {exc}"

    def change_status(self, task_id: int, new_status: str) -> tuple[bool, str]:
        try:
            updated = database.update_task(task_id=task_id, status=new_status)
            if not updated:
                return False, "Задача не найдена"
            return True, "Статус изменен"
        except Exception as exc:
            return False, f"Ошибка: {exc}"
