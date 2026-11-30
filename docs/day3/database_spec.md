# Спецификация базы данных (SQLite)

## Таблица `users` (Пользователи)
- `id` — INTEGER PRIMARY KEY AUTOINCREMENT (уникальный номер)
- `login` — TEXT UNIQUE NOT NULL (логин, не может повторяться)
- `password` — TEXT NOT NULL (пароль)

## Таблица `tasks` (Задачи)
- `id` — INTEGER PRIMARY KEY AUTOINCREMENT
- `title` — TEXT NOT NULL (название)
- `description` — TEXT (описание)
- `deadline` — DATE NOT NULL (дедлайн, формат YYYY-MM-DD)
- `status` — TEXT DEFAULT 'К выполнению' (статусы: 'К выполнению', 'Выполнено', 'Не выполнено')
- `user_id` — INTEGER NOT NULL (внешний ключ на users.id, чтобы у каждого были свои задачи)
