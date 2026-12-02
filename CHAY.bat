@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul
title Mai AI Chatbot - Tu Van va Giao Hang (RAG 2.0)
cd /d "%~dp0"

REM ============================================================================
REM  MAI AI CHATBOT - FILE CHAY DUY NHAT (SINGLE-CLICK LAUNCHER)
REM  Cach dung:
REM    CHAY.bat                  -> Kiem tra moi truong, khoi dong & mo trinh duyet
REM    CHAY.bat --rebuild        -> Ep dong goi lai giao dien Frontend roi chay
REM    CHAY.bat --test           -> Chay toan bo bo kiem thu tu dong (pytest)
REM    CHAY.bat --check-only     -> Chi kiem tra moi truong & DB, khong mo server
REM    CHAY.bat --port 8080      -> Chay tren cong tuy chinh (mac dinh: 8000)
REM ============================================================================

set "PORT=8000"
set "FORCE_REBUILD=0"
set "CHECK_ONLY=0"
set "RUN_TESTS=0"

:ParseArgs
if "%~1"=="" goto ArgsDone
if /i "%~1"=="--rebuild" set "FORCE_REBUILD=1"
if /i "%~1"=="--check-only" set "CHECK_ONLY=1"
if /i "%~1"=="--test" set "RUN_TESTS=1"
if /i "%~1"=="--port" (
    if not "%~2"=="" (
        set "PORT=%~2"
        shift
    )
)
shift
goto ParseArgs

:ArgsDone
if exist "%~dp0.node\node-v22.14.0-win-x64\node.exe" (
    set "PATH=%~dp0.node\node-v22.14.0-win-x64;%PATH%"
)

echo.
echo ============================================================
echo   MAI AI CHATBOT - TU VAN VA GIAO HANG THONG MINH (RAG 2.0)
echo   Bao gia 63 tinh ^& Dat don VietQR ^& Nho lich su hoi thoai
echo ============================================================
echo.

REM [0/5] Thu muc du lieu & cau hinh .env
if not exist "data" mkdir "data"
if not exist ".env" (
    echo [0/5] Tao file cau hinh .env mac dinh...
    if exist ".env.example" (
        copy /y ".env.example" ".env" >nul 2>nul
    ) else (
        echo DATABASE_URL=sqlite+aiosqlite:///./data/chatbot.db> ".env"
    )
)

REM [1/5] Kiem tra & khoi tao Python Virtual Environment (.venv)
if exist ".venv\Scripts\python.exe" goto PythonOK
echo [1/5] Dang khoi tao moi truong ao Python (.venv)...
python --version >nul 2>nul
if errorlevel 1 goto NoPython
python -m venv ".venv"
if errorlevel 1 goto SetupFailed

:PythonOK
set "PY_EXE=%~dp0.venv\Scripts\python.exe"
echo [1/5] Moi truong Python (.venv):          OK

REM [2/5] Kiem tra & cai dat thu vien Backend
"%PY_EXE%" -c "import fastapi, uvicorn, sqlalchemy, aiosqlite, rapidfuzz, pydantic_settings, dotenv, httpx, websockets, multipart" >nul 2>nul
if not errorlevel 1 goto DepsOK
echo [2/5] Dang cai dat thu vien Python (requirements.txt)...
"%PY_EXE%" -m pip install -r requirements.txt --quiet --disable-pip-version-check
if errorlevel 1 goto SetupFailed

:DepsOK
echo [2/5] Thu vien Backend ^& RAG:             OK

REM [3/5] Kiem tra Frontend dist (tu dong build lai neu thieu hoac src moi hon dist)
set "NEED_BUILD=%FORCE_REBUILD%"
if not exist "frontend\dist\index.html" set "NEED_BUILD=1"

if "%NEED_BUILD%"=="0" (
    "%PY_EXE%" -c "import pathlib, sys; dist = pathlib.Path('frontend/dist/index.html'); src_files = list(pathlib.Path('frontend/src').rglob('*')); latest = max((p.stat().st_mtime for p in src_files if p.is_file()), default=0); sys.exit(1 if latest > dist.stat().st_mtime else 0)" >nul 2>nul
    if errorlevel 1 set "NEED_BUILD=1"
)

if "%NEED_BUILD%"=="0" goto FrontendOK
echo [3/5] Dang dong goi giao dien Frontend...
where npm >nul 2>nul
if errorlevel 1 goto NoNode
pushd "frontend"
if not exist "node_modules" (
    call npm install --no-audit --no-fund
    if errorlevel 1 goto FrontendFail
)
call npm run build
if errorlevel 1 goto FrontendFail
popd
goto FrontendOK

:FrontendFail
popd
goto SetupFailed

:FrontendOK
echo [3/5] Giao dien Chat UI (frontend\dist):  OK

REM [4/5] Kiem tra & khoi tao co so du lieu SQLite
"%PY_EXE%" -c "import asyncio; from backend.database import init_db; asyncio.run(init_db())" >nul 2>nul
if errorlevel 1 goto SetupFailed
echo [4/5] Co so du lieu SQLite ^& Lich su:     OK

if "%RUN_TESTS%"=="1" goto RunTests
if "%CHECK_ONLY%"=="1" goto CheckDone

REM [5/5] Giai phong cong neu co tien trinh cu bi treo & khoi dong Server
echo [5/5] Dang chuan bi cong %PORT% va khoi dong may chu...
set "KILLED=0"
for /f "tokens=5" %%a in ('netstat -aon ^| findstr /R ":%PORT% " ^| findstr "LISTENING"') do (
    if not "%%a"=="0" (
        taskkill /F /PID %%a >nul 2>nul
        set "KILLED=1"
    )
)
if "%KILLED%"=="1" timeout /t 1 /nobreak >nul

echo.
echo  ------------------------------------------------------------
echo   CHATBOT MAI AI:   http://127.0.0.1:%PORT%
echo   TRANG QUAN TRI:   http://127.0.0.1:%PORT%/admin
echo   TAI LIEU API:     http://127.0.0.1:%PORT%/docs
echo.
echo   Trinh duyet se tu dong mo ngay khi may chu san sang.
echo   Giu cua so nay mo khi su dung. Nhan Ctrl+C de dung.
echo  ------------------------------------------------------------
echo.

start "" powershell -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -Command "$ProgressPreference='SilentlyContinue'; $u='http://127.0.0.1:%PORT%/api/health'; for($i=0;$i -lt 40;$i++){ try { $r=Invoke-WebRequest -UseBasicParsing -Uri $u -TimeoutSec 2; if($r.StatusCode -eq 200){ Start-Process 'http://127.0.0.1:%PORT%'; exit 0 } } catch {}; Start-Sleep -Milliseconds 500 }; exit 1"

"%PY_EXE%" -m uvicorn backend.main:app --host 127.0.0.1 --port %PORT%
if errorlevel 1 goto ServerFailed
goto EndScript

:RunTests
echo.
echo [TEST] Dang chay toan bo bo kiem thu tu dong...
"%PY_EXE%" -m pytest tests -v --ignore=tests/test_mobile_e2e.py
exit /b %errorlevel%

:CheckDone
echo.
echo [CHECK] Tat ca thanh phan trong CHAY.bat deu san sang 100%%!
exit /b 0

:NoPython
echo.
echo [LOI] Khong tim thay Python tren may! Vui long cai Python 3.11+ (chon Add to PATH) va thu lai.
pause
exit /b 1

:NoNode
echo.
echo [LOI] Khong tim thay Node.js/npm de build giao dien Frontend!
pause
exit /b 1

:SetupFailed
echo.
echo [LOI] Qua trinh khoi tao gap su co. Vui long xem thong bao loi phia tren.
pause
exit /b 1

:ServerFailed
echo.
echo [LOI] May chu dung dot ngot. Vui long kiem tra lai hoac chay lai CHAY.bat.
pause
exit /b 1

:EndScript
echo.
echo May chu da dung an toan. Lich su tro chuyen da duoc luu.
pause
exit /b 0
