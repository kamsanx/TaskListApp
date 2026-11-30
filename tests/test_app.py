from __future__ import annotations

import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import database  # noqa: E402
from logic import TaskManager  # noqa: E402


class AppUnitTests(unittest.TestCase):
    """Независимые модульные тесты для 5 ключевых функций TaskListApp."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test_tasks.db"
        database.set_db_path(self.db_path)
        database.init_db()
        self.manager = TaskManager()

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_01_user_registration_and_duplicate_login(self) -> None:
        ok, uid = self.manager.register_user("vika_test", "pass123")
        self.assertTrue(ok)
        self.assertIsInstance(uid, int)

        dup_ok, dup_msg = self.manager.register_user("vika_test", "otherpass")
        self.assertFalse(dup_ok)
        self.assertIsInstance(dup_msg, str)
        if isinstance(dup_msg, str):
            self.assertIn("занят", dup_msg.lower())

    def test_02_user_login_valid_and_invalid_password(self) -> None:
        ok, uid = self.manager.register_user("auth_user", "secret_pw")
        self.assertTrue(ok)
        self.assertIsInstance(uid, int)

        valid_ok, logged_uid = self.manager.login_user("auth_user", "secret_pw")
        self.assertTrue(valid_ok)
        self.assertEqual(logged_uid, uid)

        wrong_pw_ok, wrong_msg = self.manager.login_user("auth_user", "wrong_pw")
        self.assertFalse(wrong_pw_ok)
        self.assertIsInstance(wrong_msg, str)
        if isinstance(wrong_msg, str):
            self.assertGreater(len(wrong_msg), 0)

    def test_03_task_validation_boundaries(self) -> None:
        ok, uid = self.manager.register_user("bounds_user", "pw123")
        self.assertTrue(ok)
        self.assertIsInstance(uid, int)
        if not isinstance(uid, int):
            return

        empty_ok, empty_err = self.manager.create_new_task(user_id=uid, title="   ")
        self.assertFalse(empty_ok)
        self.assertIsInstance(empty_err, str)
        if isinstance(empty_err, str):
            self.assertIn("пуст", empty_err.lower())

        past_ok, past_err = self.manager.create_new_task(
            user_id=uid,
            title="Задача с прошлой датой",
            deadline=date.today() - timedelta(days=1),
        )
        self.assertFalse(past_ok)
        self.assertIsInstance(past_err, str)
        if isinstance(past_err, str):
            self.assertIn("прошл", past_err.lower())

        long_ok, _ = self.manager.create_new_task(user_id=uid, title="А" * 250)
        self.assertTrue(long_ok)
        saved = database.get_tasks(uid)
        self.assertEqual(len(saved), 1)
        self.assertEqual(len(saved[0].title), 200)

    def test_04_task_crud_and_subtasks(self) -> None:
        ok, uid = self.manager.register_user("crud_user", "pw123")
        self.assertTrue(ok)
        self.assertIsInstance(uid, int)
        if not isinstance(uid, int):
            return

        created_ok, _ = self.manager.create_new_task(
            user_id=uid,
            title="Подготовить отчёт",
            description="Проверка CRUD и подзадач",
            deadline=date.today() + timedelta(days=2),
            subtasks=["Пункт 1", "Пункт 2"],
        )
        self.assertTrue(created_ok)

        tasks = database.get_tasks(uid)
        self.assertEqual(len(tasks), 1)
        task = tasks[0]
        self.assertIsNotNone(task.id)
        if task.id is None:
            return
        self.assertEqual(len(task.subtasks), 2)

        edited_ok, _ = self.manager.edit_task(
            task_id=task.id,
            new_title="Подготовить отчёт (обновлено)",
            new_description="Готово к проверке",
            new_deadline=date.today() + timedelta(days=3),
            new_status="Выполнено",
            subtasks=["Пункт 1", "Пункт 2", "Пункт 3"],
        )
        self.assertTrue(edited_ok)

        after_edit = database.get_tasks_by_id(task.id)
        self.assertIsNotNone(after_edit)
        if after_edit is None:
            return
        self.assertEqual(after_edit.title, "Подготовить отчёт (обновлено)")
        self.assertEqual(after_edit.status, "Выполнено")
        self.assertEqual(len(after_edit.subtasks), 3)

        del_ok, _ = self.manager.remove_task(task.id)
        self.assertTrue(del_ok)
        self.assertEqual(database.get_tasks(uid), [])

    def test_05_task_filters_and_user_isolation(self) -> None:
        ok1, uid1 = self.manager.register_user("user_alpha", "pw111")
        self.assertTrue(ok1)
        self.assertIsInstance(uid1, int)
