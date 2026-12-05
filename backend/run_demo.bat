@echo off
cd /d "%~dp0"
set DATABASE_URL=postgresql+psycopg://sensor_user:sensor_pass@localhost:5432/sensor_db
set RABBITMQ_URL=amqp://guest:guest@localhost:5672/
set RABBITMQ_ENABLED=true
set RABBITMQ_ROUTING_KEY=islenmis.#
.\.venv\Scripts\python.exe -m app.migrate
if errorlevel 1 (
    echo Veritabani migrasyonu basarisiz oldu. PostgreSQL'in calistigindan emin olun.
    pause
    exit /b 1
)
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
