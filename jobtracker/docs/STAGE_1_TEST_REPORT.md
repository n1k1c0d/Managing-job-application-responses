# Отчёт о проверке Stage 1

Проверено 2 декабря 2026 года в Windows. Окружение — CPython 3.12.13, Django 5.2.20, Psycopg 3.3.9 и PostgreSQL 16.14 в Docker Compose.

| Проверка | Результат |
| --- | --- |
| `uv sync --locked` | Зависимости установлены в локальную `.venv`. Повторный запуск подтвердил установленные версии. |
| `uv run --isolated --locked python manage.py check` | В новом временном окружении установлены 16 пакетов. Проверка Django прошла. |
| `docker compose up -d --wait db` | Контейнер PostgreSQL перешёл в состояние healthy. |
| `uv run python manage.py migrate --noinput` | Применены 19 миграций, включая `applications.0001_initial`. Состояние подтверждено командой `showmigrations --plan`. |
| `uv run python manage.py makemigrations --check --dry-run` | Изменений модели, требующих миграции, нет. |
| `uv run python manage.py check` | 0 замечаний. |
| `uv run ruff check .` | Линтинг прошёл. |
| `uv run ruff format --check .` | 28 файлов прошли проверку форматирования. |
| `uv run pytest -q` | 7 тестов прошли, предупреждений нет. |

Тесты проверили сохранение отклика, начальную дату и статус, обязательные поля, валидацию ссылки и статуса. В отдельной тестовой базе администратор создал запись, нашёл её через список с поиском и фильтром, изменил статус и удалил отклик.

## HTTP-проверка работающего сервера

Сервер запущен командой `uv run python manage.py runserver 127.0.0.1:8000 --noreload`. Запросы выполнены без авторизации.

| Запрос | Фактический ответ |
| --- | --- |
| `GET /` | 302, переход на `/admin/` |
| `GET /admin/` | 302, переход на `/admin/login/?next=/admin/` |
| `GET /admin/login/` | 200 |
| `GET /static/admin/css/base.css` | 200 |
