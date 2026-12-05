@echo off
chcp 65001 >nul
setlocal EnableExtensions
set "ROOT=%~dp0"
set "BACKEND=%ROOT%backend"
set "FRONTEND=%ROOT%frontend"

if not exist "%BACKEND%\.venv\Scripts\python.exe" (
    echo Backend Python ortamı bulunamadı: %BACKEND%\.venv
    echo README.md içindeki backend kurulum adımlarını bir kez uygulayın.
    pause
    exit /b 1
)
if not exist "%FRONTEND%\node_modules\vite\bin\vite.js" (
    echo Frontend paketleri bulunamadı.
    echo Bir terminalde şu komutları bir kez çalıştırın:
    echo   cd /d "%FRONTEND%"
    echo   npm install
    pause
    exit /b 1
)

echo Docker Desktop kontrol ediliyor...
where docker >nul 2>&1
if errorlevel 1 (
    echo Docker bulunamadı. Tam sistem (PostgreSQL + RabbitMQ + Workers) için Docker Desktop kurulu olmalıdır.
    pause
    exit /b 1
)

docker info >nul 2>&1
if errorlevel 1 (
    if exist "C:\Program Files\Docker\Docker\Docker Desktop.exe" (
        echo Docker Desktop kapalı, otomatik başlatılıyor...
        start "" "C:\Program Files\Docker\Docker\Docker Desktop.exe"
        call :wait_docker
        if errorlevel 1 (
            echo Docker Desktop 90 saniye içinde hazır olmadı. Lütfen Docker Desktop penceresini kontrol edin.
            pause
            exit /b 1
        )
    ) else (
        echo Docker daemon çalışmıyor. Lütfen Docker Desktop'ı başlatıp bu dosyayı yeniden çalıştırın.
        pause
        exit /b 1
    )
)

echo PostgreSQL, RabbitMQ ve Tüketici (Workers) servisleri başlatılıyor...
pushd "%ROOT%"
docker compose --profile workers up -d --build
if errorlevel 1 (
    popd
    echo Docker servisleri başlatılamadı. Docker Desktop'ın çalıştığını kontrol edin.
    pause
    exit /b 1
)
popd

echo PostgreSQL bekleniyor...
call :wait_postgres
if errorlevel 1 (
    echo PostgreSQL 60 saniye içinde hazır olmadı.
    pause
    exit /b 1
)

echo RabbitMQ bekleniyor...
call :wait_rabbitmq
if errorlevel 1 (
    echo RabbitMQ 60 saniye içinde 5672 portunu açmadı.
    pause
    exit /b 1
)

echo PostgreSQL şema migrasyonu kontrol ediliyor...
pushd "%BACKEND%"
set "DATABASE_URL=postgresql+psycopg://sensor_user:sensor_pass@localhost:5432/sensor_db"
".venv\Scripts\python.exe" -m app.migrate
if errorlevel 1 (
    popd
    echo Veritabanı migrasyonu başarısız oldu.
    pause
    exit /b 1
)
popd

call :check_api
if not errorlevel 1 (
    echo Backend API - PostgreSQL ve RabbitMQ zaten çalışıyor.
) else (
    call :get_api_pid
    if defined API_PID (
        echo 8000 portundaki eski API penceresini kapatıp bu dosyayı yeniden çalıştırın. PID: %API_PID%
        pause
        exit /b 1
    )
    echo Backend başlatılıyor...
    start "Sensör API" /D "%BACKEND%" cmd /k "run_demo.bat"
    call :wait_api
    if errorlevel 1 (
        echo Backend 30 saniye içinde hazır olmadı. Sensör API penceresindeki hata mesajına bakın.
        pause
        exit /b 1
    )
)

call :check_frontend
if not errorlevel 1 (
    echo Frontend zaten çalışıyor.
) else (
    call :get_frontend_pid
    if defined FRONTEND_PID (
        echo 5173 portu PID %FRONTEND_PID% tarafından kullanılıyor, ancak Vite yanıt vermiyor.
        pause
        exit /b 1
    )
    echo Frontend başlatılıyor...
    start "Sensör Arayüzü" /D "%FRONTEND%" cmd /k "npm run dev -- --host 127.0.0.1"
    call :wait_frontend
    if errorlevel 1 (
        echo Frontend 30 saniye içinde hazır olmadı. Sensör Arayüzü penceresindeki hata mesajına bakın.
        pause
        exit /b 1
    )
)

echo Tüm sistem hazır (PostgreSQL + RabbitMQ + Workers + FastAPI + React): http://127.0.0.1:5173
start "" "http://127.0.0.1:5173"
exit /b 0

:wait_docker
for /L %%N in (1,1,45) do (
    docker info >nul 2>&1
    if not errorlevel 1 exit /b 0
    timeout /t 2 /nobreak >nul
)
exit /b 1

:wait_postgres
for /L %%N in (1,1,30) do (
    docker exec sensor_postgres pg_isready -U sensor_user -d sensor_db >nul 2>&1
    if not errorlevel 1 exit /b 0
    timeout /t 2 /nobreak >nul
)
exit /b 1

:check_api
powershell -NoProfile -Command "try { $h = Invoke-RestMethod 'http://127.0.0.1:8000/api/health' -TimeoutSec 2; $null = Invoke-RestMethod 'http://127.0.0.1:8000/api/measurements?limit=1' -TimeoutSec 2; if ($h.database_connected -and $h.rabbitmq_connected) { exit 0 } else { exit 1 } } catch { exit 1 }" >nul 2>&1
exit /b %errorlevel%

:check_rabbitmq
powershell -NoProfile -Command "$c = New-Object Net.Sockets.TcpClient; try { $c.Connect('127.0.0.1', 5672); exit 0 } catch { exit 1 } finally { $c.Dispose() }" >nul 2>&1
exit /b %errorlevel%

:wait_rabbitmq
for /L %%N in (1,1,30) do (
    call :check_rabbitmq
    if not errorlevel 1 exit /b 0
    timeout /t 2 /nobreak >nul
)
exit /b 1

:get_api_pid
set "API_PID="
for /f %%P in ('powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue ^| Select-Object -First 1 -ExpandProperty OwningProcess"') do set "API_PID=%%P"
exit /b 0

:wait_api
for /L %%N in (1,1,30) do (
    call :check_api
    if not errorlevel 1 goto api_ready
    timeout /t 1 /nobreak >nul
)
exit /b 1
:api_ready
exit /b 0

:check_frontend
powershell -NoProfile -Command "try { $r = Invoke-WebRequest 'http://127.0.0.1:5173' -TimeoutSec 2; if ($r.Content -match '@vite/client') { exit 0 } else { exit 1 } } catch { exit 1 }" >nul 2>&1
exit /b %errorlevel%

:get_frontend_pid
set "FRONTEND_PID="
for /f %%P in ('powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort 5173 -State Listen -ErrorAction SilentlyContinue ^| Select-Object -First 1 -ExpandProperty OwningProcess"') do set "FRONTEND_PID=%%P"
exit /b 0

:wait_frontend
for /L %%N in (1,1,30) do (
    call :check_frontend
    if not errorlevel 1 goto frontend_ready
    timeout /t 1 /nobreak >nul
)
exit /b 1
:frontend_ready
exit /b 0
