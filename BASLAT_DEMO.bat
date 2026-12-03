@echo off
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

echo Yerel demo veritabanı hazırlanıyor...
pushd "%BACKEND%"
set "DATABASE_URL=sqlite:///./local_demo.db"
set "RABBITMQ_ENABLED=false"
".venv\Scripts\python.exe" -m app.seed_db
if errorlevel 1 (
    popd
    echo Veritabanı hazırlanamadı.
    pause
    exit /b 1
)
popd

call :check_api
if not errorlevel 1 (
    echo Backend ve ölçüm API'si zaten çalışıyor.
) else (
    call :get_api_pid
    if defined API_PID (
        echo 8000 portu PID %API_PID% tarafından kullanılıyor, ancak demo API sağlıklı yanıt vermiyor.
        echo İşlemi doğrulamadan kapatmayın. PID bilgisini şu komutla inceleyin:
        echo   tasklist /FI "PID eq %API_PID%"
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
        echo İşlemi doğrulamadan kapatmayın. PID bilgisini şu komutla inceleyin:
        echo   tasklist /FI "PID eq %FRONTEND_PID%"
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

echo Panel hazır: http://127.0.0.1:5173
start "" "http://127.0.0.1:5173"
exit /b 0

:check_api
powershell -NoProfile -Command "try { $h = Invoke-RestMethod 'http://127.0.0.1:8000/api/health' -TimeoutSec 2; $null = Invoke-RestMethod 'http://127.0.0.1:8000/api/measurements?limit=1' -TimeoutSec 2; if ($h.database_connected) { exit 0 } else { exit 1 } } catch { exit 1 }" >nul 2>&1
exit /b %errorlevel%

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
