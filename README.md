# Контур — контроль дубликатов CRM

## Запуск приложения

Необходимы Git и Docker с Docker Compose. Клонируйте репозиторий с GitHub, подставив URL проекта:

```sh
git clone "https://github.com/<owner>/fullstack-crm-task.git"
cd fullstack-crm-task
```

Создайте `backend/.env` (можно скопировать `backend/.env.example`). Пример содержимого:

```dotenv
APP_APP_NAME=app
APP_ENVIRONMENT=dev
APP_DEBUG=false
APP_LOG_LEVEL=INFO
APP_LOG_JSON=false
APP_HOST=0.0.0.0
APP_PORT=8000
POSTGRES_DB=crm_demo
POSTGRES_USER=crm_demo
POSTGRES_PASSWORD=local-demo-only
APP_DATABASE_URL=postgresql+asyncpg://crm_demo:local-demo-only@db:5432/crm_demo
```

Запуск из корня:

```sh
docker compose up --build
```

- Фронтенд — http://localhost:5173
- API и Swagger — http://localhost:8000/docs

Миграции и запуск PostgreSQL выполняются автоматически.

Для запуска с минимальным логированием:

```sh
docker compose -f docker-compose.yml -f docker-compose.prod.yml up --build
```

Остановка — `docker compose down`.
