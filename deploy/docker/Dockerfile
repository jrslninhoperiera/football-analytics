FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8765

# Собираем страницы (если моделей нет — обучит), затем запускаем сервер
CMD ["sh", "-c", "python -m app.cli build-site || true; python -m app.cli serve --host 0.0.0.0 --port 8765"]
