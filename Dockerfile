# Этап 1: ставим зависимости в отдельное окружение
FROM python:3.12.8-slim-bookworm AS builder
RUN python -m venv /venv
COPY requirements.txt .
RUN /venv/bin/pip install --no-cache-dir -r requirements.txt

# Этап 2: в итоговый образ попадают только окружение и код
FROM python:3.12.8-slim-bookworm
ENV PATH="/venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY --from=builder /venv /venv
COPY . .
RUN useradd --system app
USER app
EXPOSE 8000
CMD ["sh", "entrypoint.sh"]
