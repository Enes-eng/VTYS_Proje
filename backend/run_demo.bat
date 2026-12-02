@echo off
cd /d "%~dp0"
set DATABASE_URL=sqlite:///./local_demo.db
set RABBITMQ_ENABLED=false
.\.venv\Scripts\python.exe -m app.seed_db
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
