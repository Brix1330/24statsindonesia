@echo off
setlocal EnableDelayedExpansion

:: ============================================================
:: 24hoursosmstatsindonesia - Jalankan server lokal (Windows)
:: ============================================================
:: Skrip ini:
::   [1/4] Memeriksa uv (>= 0.14) dan Python (>= 3.14)
::   [2/4] Pilih data (menu interaktif, default: 2 jika data.json ada, else 1)
::   [3/4] Bangun data (hanya pilihan 1: unduh & proses dari OSM ke site\data\data.json)
::         Pertama kali ~15-30 menit (cache dibangun). Berikutnya jauh lebih cepat.
::   [4/4] Jalankan HTTP server di http://127.0.0.1:8000/ (default PORT=8000)
::         Server di jendela terpisah (diminimalkan); browser dibuka setelah
::         port terkonfirmasi mendengarkan. Port yang sudah terpakai
::         dideteksi dulu dan skrip berhenti tanpa membuka browser.
::         - Pilihan 1/2: data asli (site\data\data.json)
::         - Pilihan 3: data contoh (site\data\sample.data.json) -> URL dibuka dengan ?sample=1
::         - Mode serve / --server-only: lewati menu & build, sajikan data yg ada
::   Data contoh (sample.data.json) tidak pernah ditimpa.
::   Data asli (data.json) di-gitignore, hanya ada lokal.
:: ============================================================

cd /d "%~dp0"

echo.
echo ============================================================
echo  24hoursosmstatsindonesia - Server Lokal (Windows)
echo ============================================================
echo Folder: %CD%
echo Mulai:  %DATE% %TIME%
echo ------------------------------------------------------------

:: Parse argumen
set "SERVE_ONLY=0"
if "%~1"=="serve" set "SERVE_ONLY=1"
if "%~1"=="--server-only" set "SERVE_ONLY=1"

:: Port (bisa di-set via environment variable PORT)
if not defined PORT set "PORT=8000"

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
:: [2/4] Pilih data (menu interaktif) - lewati jika mode serve
:: ============================================================
set "DATA_MODE="

if "!SERVE_ONLY!"=="1" (
    goto :SERVER_STEP
)

:MENU_LOOP
echo.
echo ============================================================
echo  [2/4] PILIH SUMBER DATA
echo ============================================================
echo.
echo   [1] Data asli terbaru       -- unduh ^& proses dari OSM (site\data\data.json)
echo   [2] Data asli yang sudah ada  -- site\data\data.json, tanpa unduh
echo   [3] Data contoh               -- site\data\sample.data.json, tanpa unduh
echo   [0] Keluar
echo.

:: Tentukan default: 2 jika data.json ada, else 1
set "DEFAULT_CHOICE=1"
if exist "site\data\data.json" set "DEFAULT_CHOICE=2"

:: Read choice with set /p (if user presses Enter, CHOICE retains DEFAULT_CHOICE)
set "CHOICE=%DEFAULT_CHOICE%"
set /p "CHOICE=Pilih [1/2/3/0] (Enter = %DEFAULT_CHOICE%): "

:: Validasi input - use normal %CHOICE% expansion (variable already set, no delayed expansion needed)
if "%CHOICE%"=="1" (
    set "DATA_MODE=BUILD"
    goto :BUILD_STEP
)
if "%CHOICE%"=="2" (
    if exist "site\data\data.json" (
        set "DATA_MODE=EXISTING"
        goto :SERVER_STEP
    ) else (
        echo.
        echo PERINGATAN: Belum ada data asli ^(site\data\data.json tidak ditemukan^).
        echo Pilih [1] untuk mengunduh dari OSM, atau [3] untuk data contoh.
        echo.
        goto :MENU_LOOP
    )
)
if "%CHOICE%"=="3" (
    set "DATA_MODE=SAMPLE"
    goto :SERVER_STEP
)
if "%CHOICE%"=="0" (
    echo.
    echo Batal.
    pause
    exit /b 0
)

echo.
echo Pilihan tidak dikenal.
goto :MENU_LOOP

:: ============================================================
:: [3/4] Bangun data (hanya untuk DATA_MODE=BUILD)
:: ============================================================
:BUILD_STEP
echo.
echo [3/4] Membangun data statistik ^(site\data\data.json^) ...
echo.
echo Catatan:
echo   - Pertama kali butuh ~15-30 menit: mengunduh ^& memproses 25 file diff
echo     per jam dari planet.openstreetmap.org ke folder cache^.
echo   - Run berikutnya jauh lebih cepat ^(cache dipakai ulang^).
echo   - JANGAN tutup jendela ini saat proses berjalan.
echo   - Data contoh ^(site\data\sample.data.json^) TIDAK akan ditimpa.
echo   - Data asli hanya ditulis di site\data\data.json ^(di-gitignore^).
echo.

uv run build-stats --out site\data\data.json
set "BUILD_EXIT=!ERRORLEVEL!"
if !BUILD_EXIT! neq 0 (
    echo.
    echo ============================================================
    echo GAGAL membangun data ^(exit code !BUILD_EXIT!^).
    echo ============================================================
    echo Data asli ^(site\data\data.json^) ^& data contoh ^(site\data\sample.data.json^)
    echo tidak berubah karena script hanya menulis di akhir.
    echo.
    pause
    exit /b 1
)
echo.
echo Data asli berhasil dibuat: site\data\data.json

:: ============================================================
:: [4/4] Jalankan HTTP server
:: ============================================================
:SERVER_STEP
echo.
echo [4/4] Menjalankan HTTP server ...

if "!DATA_MODE!"=="SAMPLE" (
    echo Data yang disajikan: site\data\sample.data.json ^(DATA CONTOH -- paksa ?sample=1^)
    set "SAMPLE_FLAG=1"
) else if "!DATA_MODE!"=="EXISTING" (
    echo Data yang disajikan: site\data\data.json ^(DATA ASLI yang sudah ada^)
    set "SAMPLE_FLAG=0"
) else if "!DATA_MODE!"=="BUILD" (
    echo Data yang disajikan: site\data\data.json ^(DATA ASLI baru dibangun^)
    set "SAMPLE_FLAG=0"
) else if "!SERVE_ONLY!"=="1" (
    if exist "site\data\data.json" (
        echo Data yang disajikan: site\data\data.json ^(DATA ASLI -- mode serve-only^)
        set "SAMPLE_FLAG=0"
    ) else (
        echo Data yang disajikan: site\data\sample.data.json ^(DATA CONTOH / fallback -- mode serve-only^)
        set "SAMPLE_FLAG=1"
    )
)

echo.
echo Server: http://127.0.0.1:!PORT!/
echo Server dijalankan di jendela terpisah ^(diminimalkan^); browser dibuka
echo setelah port terkonfirmasi mendengarkan.
echo.

:: Port sudah dipakai program lain? Berhenti tanpa membuka browser ke server
:: yang salah, dan tanpa mengganggu server yang sedang berjalan itu.
powershell -NoProfile -Command "if (Test-NetConnection -ComputerName 127.0.0.1 -Port !PORT! -WarningAction SilentlyContinue -InformationLevel Quiet) { exit 0 } else { exit 1 }"
if errorlevel 1 goto :PORT_BEBAS

echo ERROR: Port !PORT! sudah dipakai program/server lain di mesin ini.
echo Skrip berhenti tanpa membuka browser dan tanpa mengganggu server itu.
echo Tutup server lama tersebut, atau jalankan lagi dengan port lain, misalnya:
echo   set PORT=8001 ^& run-local.bat
pause
exit /b 1

:PORT_BEBAS
start "24statsindonesia server" /min cmd /c "uv run python -u -m http.server !PORT! --bind 127.0.0.1 --directory site"

:: Tunggu sampai server benar-benar mendengarkan, maks 20 detik.
powershell -NoProfile -Command "$batas=(Get-Date).AddSeconds(20); while ((Get-Date) -lt $batas) { if (Test-NetConnection -ComputerName 127.0.0.1 -Port !PORT! -WarningAction SilentlyContinue -InformationLevel Quiet) { exit 0 }; Start-Sleep -Milliseconds 500 }; exit 1"
if not errorlevel 1 goto :SERVER_SIAP

echo ERROR: Server tidak mulai mendengarkan di port !PORT! dalam 20 detik.
echo Cek jendela server ^"24statsindonesia server^" untuk pesan error-nya.
echo Browser tidak dibuka.
pause
exit /b 1

:SERVER_SIAP
echo Server terkonfirmasi mendengarkan di http://127.0.0.1:!PORT!/

:: Buka browser dengan flag sample jika perlu
if "!SAMPLE_FLAG!"=="1" (
    start "" "http://127.0.0.1:!PORT!/?sample=1"
) else (
    start "" "http://127.0.0.1:!PORT!/"
)

echo.
echo Browser dibuka. Server tetap berjalan di jendela terpisah
echo ^"24statsindonesia server^" ^(diminimalkan^).
echo Tekan tombol apa saja untuk menutup jendela ini; server tetap berjalan.
echo Untuk berhenti sepenuhnya, tutup juga jendela server terpisahnya.
echo.
echo Data asli ^(jika dibangun^): site\data\data.json
echo Data contoh ^(tidak terubah^): site\data\sample.data.json
echo Cache diff per jam: cache\hours\
echo.
pause
endlocal
