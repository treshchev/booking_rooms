# Сервис бронирования переговорок

Сотрудники бронируют переговорки через HTTP API. Сервис не допускает пересечения броней, проверяет рабочие дни по производственному календарю и сам отменяет брони, которые не подтвердили за 15 минут.

Расширение ядра — **оборудование**: проекторы, доски и видеосвязь, которые ставят в переговорки, и поиск переговорок по оборудованию.

Стек: Python 3.12, FastAPI, PostgreSQL, SQLAlchemy 2 (async), Alembic, httpx.

## Запуск

Нужны Docker и Docker Compose.

1. Создайте `.env` из примера и замените в нём значения `change-me`. Пароль в `DATABASE_URL` должен совпадать с `POSTGRES_PASSWORD`.

   ```bash
   cp .env.example .env
   ```

2. Запустите сервис, базу и заглушку календаря:

   ```bash
   docker compose up --build
   ```

Миграции применяются сами до старта сервиса. Если они упали, сервис не запустится.

- API: http://localhost:8000/api/v1
- Swagger: http://localhost:8000/docs

Миграция создаёт пользователей `alice`, `bob` (сотрудники) и `admin` (администратор) с паролями из задания.

## Пример

```bash
# Токен администратора
TOKEN=$(curl -s -X POST http://localhost:8000/api/v1/auth/token \
  -H "Content-Type: application/json" \
  -d '{"username": "admin", "password": "admin-secret"}' \
  | python -c "import json, sys; print(json.load(sys.stdin)['access_token'])")

# Переговорка
curl -X POST http://localhost:8000/api/v1/resources \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -d '{"name": "Everest", "capacity": 6}'

# Бронь: дата должна быть будущим рабочим днём
curl -X POST http://localhost:8000/api/v1/bookings \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" \
  -H "Idempotency-Key: 7c9e6679-7425-40de-944b-e07fc1f90ae7" \
  -d '{"resource_id": 1, "starts_at": "2027-09-01T10:00:00+03:00", "ends_at": "2027-09-01T11:00:00+03:00"}'
```

## Устройство

```
HTTP-запрос
   │
routers/        принимает запрос, вызывает сервис, отдаёт ответ
   │
services/       бизнес-правила и границы транзакций, про HTTP не знает
   │       └──  calendar_client.py   производственный календарь
repositories/   запросы к базе
   │
PostgreSQL      ограничение bookings_no_overlap не даёт броням пересечься
```

| Файл | Что в нём |
|---|---|
| `src/main.py` | сборка приложения, старт и остановка |
| `src/dependencies.py` | создание сервисов, проверка токена, параметры страниц |
| `src/errors.py`, `src/error_handlers.py` | доменные ошибки и их перевод в HTTP-коды |
| `src/background.py` | фоновая отмена неподтверждённых броней |
| `openapi.yaml` | контракт: ядро и расширение. Его же показывает Swagger |
| `alembic/versions/` | миграции: ядро, пользователи, оборудование |

Почему сделано именно так — в [DECISIONS.md](DECISIONS.md).

## Тесты

```bash
python -m venv .venv
source .venv/bin/activate        # в Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
```

Модульные тесты, Docker не нужен:

```bash
pytest tests/unit
```

Все тесты вместе с приёмочными, сервис должен быть запущен:

```bash
pytest -v
```

Адреса по умолчанию — `http://localhost:8000/api/v1` и `http://localhost:9000`. Другие задаются переменными `BASE_URL` и `CALENDAR_STUB_URL`.

Приёмочные тесты и их `conftest.py` не изменены, но `conftest.py` лежит в `tests/acceptance/`: тесты импортируют его именно оттуда. Наш `tests/conftest.py` перед каждым тестом отменяет старые брони `alice` и `bob`, иначе тесты упираются в лимит 5 броней, и подставляет тестам календаря день, которого ещё нет в кэше сервиса.

Проверка стиля:

```bash
ruff check . && ruff format --check .
```
