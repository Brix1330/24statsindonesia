@echo off
setlocal EnableDelayedExpansion

:: ============================================================
:: 24jam OSM Indonesia - Top 3 Mapper bulanan (Windows)
:: ============================================================
:: Skrip ini:
::   [1/4] Memeriksa uv (>= 0.14) dan Python (>= 3.14)
::   [2/4] Pilih bulan target (Enter = bulan WIB sebelumnya)
::         Ketik "demo" untuk bulan contoh sintetis (31 hari palsu,
::         aman untuk melihat tampilan tanpa data asli)
::   [3/4] Agregasi uv run monthly-top3 -> monthly-out\
::   [4/4] Render PNG 1080x1080 dengan Chrome headless,
::         lalu buka gambar hasilnya
:: Output di-gitignore (folder monthly-out\).
:: Rilis GitHub tidak dibuat oleh skrip ini; itu tugas workflow
:: .github\workflows\monthly-top3.yml (tanggal 1, 12.23 WIB).
:: ============================================================

cd /d "%~dp0"

echo.
echo ============================================================
echo  24 jam OSM Indonesia - Top 3 Mapper Bulanan (Lokal)
echo ============================================================
echo Folder: %CD%
echo Mulai:  %DATE% %TIME%
echo ------------------------------------------------------------

:: ============================================================
:: [1/4] Cek uv dan Python
:: ============================================================
echo.
echo [1/4] Memeriksa uv dan Python ...

:: Cek uv tersedia
where uv >nul 2>&1
if errorlevel 1 (
    echo.
    echo ERROR: uv tidak ditemukan di PATH.
    echo.
    echo Silakan install uv dari https://docs.astral.sh/uv/getting-started/installation/
    echo atau jalankan: powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
    echo.
    pause
    exit /b 1
)
echo OK: uv ditemukan
uv --version

:: Cek Python via uv
uv python list 2>&1 | findstr /i "3.14" >nul 2>&1
if errorlevel 1 (
    echo.
    echo Peringatan: Python 3.14 belum terdaftar di uv. Mencoba sistem PATH ...
    set "PYTHON="
    py -3 -c "import sys; print(sys.version)" >nul 2>&1
    if errorlevel 1 (
        where python >nul 2>&1
        if errorlevel 1 (
            echo.
            echo ERROR: Python 3.14+ tidak ditemukan.
            echo.
            echo Silakan install Python 3.14+ dari https://www.python.org/downloads/
            echo Penting: centang "Add Python to PATH" saat instalasi.
            echo.
            pause
            exit /b 1
        ) else (
            set "PYTHON=python"
        )
    ) else (
        set "PYTHON=py -3"
    )
)

:: Sync deps + editable install via uv
echo.
echo [1/4b] Sync dependensi dan paket lokal via uv ...
uv sync --locked >nul 2>&1
if errorlevel 1 (
    echo.
    echo ERROR: gagal menjalankan 'uv sync --locked'.
    echo.
    pause
    exit /b 1
)
echo OK: .venv siap

:: ============================================================
:: [2/4] Pilih bulan target
:: ============================================================
echo.
echo [2/4] PILIH BULAN TARGET
echo.
echo   Enter kosong  = bulan WIB sebelumnya ^(dari cache\monthly\^)
echo   YYYY-MM       = bulan tertentu, misalnya 2026-12
echo   demo          = bulan contoh sintetis 31 hari
echo.

set "MONTH_ARG="
set /p "MONTH_ARG=Bulan (Enter/ YYYY-MM / demo): "

:: Bandingkan awalan 4 karakter (toleran CR/spasi dari pipe)
if /i "!MONTH_ARG:~0,4!"=="demo" goto :DEMO_STEP

if defined MONTH_ARG (
    set "MONTH_FLAG=--month !MONTH_ARG!"
) else (
    set "MONTH_FLAG="
)

goto :AGGREGATE_STEP

:: ============================================================
:: Demo: tulis 31 potret palsu ke folder temp, render darinya
:: ============================================================
:DEMO_STEP
echo.
echo Mode demo: membuat 31 potret harian sintetis di %TEMP%\top3-demo\snaps ...
uv run python -c "import json,os; d=os.path.join(os.environ['TEMP'],'top3-demo','snaps'); os.makedirs(d,exist_ok=True); u={'101':{'name':'MapperSatu','uid':101,'changes':2800,'changesets':4,'added':2100},'102':{'name':'MapperDua','uid':102,'changes':1800,'changesets':3,'added':1300},'103':{'name':'MapperTiga','uid':103,'changes':1100,'changesets':2,'added':800},'104':{'name':'MapperEmpat','uid':104,'changes':500,'changesets':1,'added':300}}; [json.dump({'date':f'2026-12-{day:02d}','users':u}, open(os.path.join(d,f'2026-12-{day:02d}.json'),'w')) for day in range(1,32)]; print('demo snaps:', len(os.listdir(d)))"
if errorlevel 1 (
    echo.
    echo ERROR: gagal membuat data demo.
    pause
    exit /b 1
)
set "MONTH_FLAG=--month 2026-12 --monthly-dir=%TEMP%\top3-demo\snaps"

:: ============================================================
:: [3/4] Agregasi
:: ============================================================
:AGGREGATE_STEP
echo.
echo [3/4] Mengagregasi potret bulanan ...

uv run monthly-top3 %MONTH_FLAG% --out-dir monthly-out
set "AGG_EXIT=!ERRORLEVEL!"
if !AGG_EXIT! neq 0 (
    echo.
    echo ============================================================
    echo GAGAL agregasi ^(exit code !AGG_EXIT!^).
    echo ============================================================
    echo Penyebab umum: potret harian cache\monthly\ belum lengkap
    echo ^(lebih dari 2 hari hilang^). Isi cache bulanan terisi oleh
    echo build_stats.py jam 00.23 WIB setiap hari setelah deploy,
    echo atau gunakan mode demo di atas.
    echo.
    pause
    exit /b 1
)

:: ============================================================
:: [4/4] Render PNG (Chrome headless) + buka hasil
:: ============================================================
echo.
echo [4/4] Merender PNG dengan browser ...

set "CHROME="
if exist "%ProgramFiles%\Google\Chrome\Application\chrome.exe" set "CHROME=%ProgramFiles%\Google\Chrome\Application\chrome.exe"
if defined CHROME goto :CHROME_FOUND
if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" set "CHROME=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
if defined CHROME goto :CHROME_FOUND
if exist "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe" set "CHROME=%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"
if defined CHROME goto :CHROME_FOUND
if exist "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe" set "CHROME=%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
:CHROME_FOUND

if not defined CHROME (
    echo.
    echo PERINGATAN: Chrome/Edge tidak ditemukan untuk render PNG.
    echo HTML hasil agregasi tetap tersimpan di monthly-out\top3.html,
    echo silakan buka manual di browser.
    echo.
    pause
    exit /b 0
)

:: Tentukan nama PNG dari top3.json (bulan terpilih)
for /f "tokens=1,2 delims=:," %%a in ('findstr /C:"\"month\":" monthly-out\top3.json') do set "MONTH_ID=%%b"
set "MONTH_ID=!MONTH_ID: =!"
set "MONTH_ID=!MONTH_ID:"=!"
if not defined MONTH_ID set "MONTH_ID=bulan-ini"
set "PNG_NAME=top3-mapper-!MONTH_ID!.png"

echo Chrome: !CHROME!
set "HTML_URL=file:///%CD:\=/%/monthly-out/top3.html"
"!CHROME!" --headless=new --disable-gpu --no-sandbox --hide-scrollbars --force-device-scale-factor=1 --window-size=1080,1080 --virtual-time-budget=8000 --screenshot="!CD!\monthly-out\!PNG_NAME!" "!HTML_URL!" >nul 2>&1
ping -n 3 127.0.0.1 >nul

if exist "!CD!\monthly-out\!PNG_NAME!" (
    echo.
    echo Berhasil: monthly-out\!PNG_NAME!
    start "" "!CD!\monthly-out\!PNG_NAME!"
) else (
    echo.
    echo PERINGATAN: PNG tidak terbuat. HTML tetap ada di
    echo monthly-out\top3.html ^(buka manual untuk render^).
)

echo.
echo Berkas lain: monthly-out\notes.md ^(badan rilis^), monthly-out\top3.json ^(audit^)
echo.
pause
endlocal
