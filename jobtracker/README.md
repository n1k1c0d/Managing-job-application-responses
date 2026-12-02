# JobTracker

JobTracker помогает вести отклики на вакансии. В Django Admin можно записать компанию и должность, сохранить ссылку, изменить статус после собеседования и найти предыдущий отклик.

## Технологический стек

Приложение работает на Python 3.12 и Django 5.2. Django ORM обращается к PostgreSQL 16 через Psycopg 3. Настройки из `.env` читает python-dotenv. Зависимости устанавливает uv, тесты выполняют pytest и pytest-django, стиль кода проверяет Ruff.

## Первый запуск в PowerShell

Понадобятся Git, uv и Docker с работающим Docker Compose. Выполняйте команды из каталога `jobtracker`, где лежит `manage.py`. uv использует Python 3.12 и при необходимости загружает интерпретатор.

```powershell
uv sync --locked
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

До первого запуска базы задайте в `.env` отдельные случайные значения для `DJANGO_SECRET_KEY` и `POSTGRES_PASSWORD`. Для получения каждого значения выполните `uv run python -c "import secrets; print(secrets.token_hex(48))"` в своём терминале. При переносе проекта с существующим томом PostgreSQL сохраните прежний пароль базы.

Для запуска нужны `DJANGO_SECRET_KEY` и все пять параметров `POSTGRES_*` из примера. Если порт 5432 занят, задайте свободный порт от 1 до 65535 в `POSTGRES_PORT`. Docker публикует его на `127.0.0.1`, а Django подключается к нему с хоста. `DJANGO_DEBUG` по умолчанию выключен и принимает пары `true/false`, `yes/no`, `on/off`, `1/0`. Имена в `DJANGO_ALLOWED_HOSTS` разделяются запятыми. Значения из окружения процесса имеют приоритет над `.env`. Включайте `DJANGO_DEBUG` только для локальной разработки.

```powershell
docker compose up -d --wait db
uv run python manage.py migrate
uv run python manage.py createsuperuser
uv run python manage.py runserver
```

Откройте [Django Admin](http://127.0.0.1:8000/admin/) и войдите под созданной учётной записью. В разделе «Отклики» нажмите «Добавить отклик», выберите пользователя и введите компанию и название вакансии. Новая запись получает статус «Сохранена». При отправке отклика укажите дату и поменяйте статус на «Отклик отправлен».

## Повторный запуск

```powershell
docker compose up -d --wait db
uv run python manage.py runserver
```

После обновления проекта выполните `uv sync --locked` и `uv run python manage.py migrate`. Для остановки сервера нажмите Ctrl+C в его терминале. Команда `docker compose stop db` останавливает PostgreSQL и сохраняет записи в именованном томе.

## Проверки

При работающем PostgreSQL выполните команды из каталога проекта.

```powershell
uv sync --locked
uv run python manage.py check
uv run python manage.py makemigrations --check --dry-run
uv run python manage.py migrate
uv run pytest -q -ra
uv run ruff check .
uv run ruff format --check .
```

Для автоматического форматирования используйте `uv run ruff format .`. Для тестов pytest-django создаёт базу `test_<POSTGRES_DB>` (по умолчанию `test_jobtracker`), применяет к ней миграции и удаляет её после обычного прогона. У роли PostgreSQL из Compose есть право на создание базы. Тестовые пользователи и отклики создаются фикстурами с синтетическими данными.

Описание модели и устройства проекта приведено в [архитектуре](docs/ARCHITECTURE.md). Результаты приёмки собраны в [отчёте Stage 1](docs/STAGE_1_TEST_REPORT.md).
