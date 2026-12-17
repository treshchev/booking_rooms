#!/bin/sh
# Если миграции не применились, сервис не запускается
set -e

alembic upgrade head

# exec: uvicorn сам получает сигнал остановки от Docker и завершается корректно
exec uvicorn src.main:app --host 0.0.0.0 --port 8000
