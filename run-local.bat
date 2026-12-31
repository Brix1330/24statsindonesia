@echo off
setlocal EnableExtensions EnableDelayedExpansion

:: ============================================================
:: 24hoursosmstatsindonesia - Jalankan server lokal (Windows)
:: ============================================================
:: Skrip ini:
::   [1/4] Memeriksa uv (>= 0.14.0) dan Python (>= 3.14)
::   [2/4] Pilih data (default: 2 jika data.json ada, else 1)
::   [3/4] Bangun data (hanya pilihan 1: unduh & proses dari OSM)
::         Pertama kali ~15-30 menit; berikutnya cache digunakan ulang.
::   [4/4] Jalankan HTTP server di http://127.0.0.1:8000/ (default PORT=8000)
::         Server dijalankan di jendela terpisah dan diminimalkan.
::         Browser dibuka hanya setelah server yang menyajikan folder site
::         berhasil diverifikasi melalui berkas probe sementara.
::   Pilihan 1/2: data asli (site\data\data.json)
::   Pilihan 3: data contoh (site\data\sample.data.json) dengan ?sample=1
::   serve / --server-only: lewati menu dan build; sajikan data yang tersedia
::   Data contoh tidak pernah ditimpa. Data asli di-gitignore.
:: ============================================================

cd /d "%~dp0"
if errorlevel 1 (
    echo.
    echo ERROR: Tidak dapat masuk ke folder skrip.
    pause
    exit /b 1
)

echo.
echo ============================================================
echo  24hoursosmstatsindonesia - Server Lokal (Windows)
echo ============================================================
echo Folder: %CD%
echo Mulai:  %DATE% %TIME%
echo ------------------------------------------------------------

:: Parse argumen
set "SERVE_ONLY=0"
if /i "%~1"=="serve" set "SERVE_ONLY=1"
if /i "%~1"=="--server-only" set "SERVE_ONLY=1"

:: Port (dapat diatur melalui environment variable PORT)
if not defined PORT set "PORT=8000"

:: ============================================================
:: [1/4] Periksa uv dan Python
:: ============================================================
echo.
echo [1/4] Memeriksa uv dan Python ...

where uv >nul 2>&1
if errorlevel 1 goto :UV_NOT_FOUND

:: Pastikan versi uv memenuhi minimum yang didokumentasikan.
powershell -NoProfile -Command "$raw = & uv --version 2>&1; if ($LASTEXITCODE -ne 0) { exit 2 }; $text = ($raw -join ' ').Trim(); if ($text -notmatch '^uv\s+(\d+\.\d+\.\d+)') { Write-Output 'ERROR: Tidak dapat membaca versi uv.'; exit 2 }; $v = [version]$Matches[1]; Write-Output ('Versi terdeteksi: uv ' + $v); if ($v -lt [version]'0.14.0') { Write-Output 'ERROR: Diperlukan uv >= 0.14.0.'; exit 1 }"
if errorlevel 1 goto :UV_VERSION_ERROR

:: Sync dependensi dan instal paket lokal. Output sengaja tidak disembunyikan.
echo.
echo [1/4b] Sync dependensi dan paket lokal via uv ...
uv sync --locked
if errorlevel 1 goto :SYNC_ERROR

:: Verifikasi interpreter yang benar-benar dipilih oleh uv.
:: Ini juga menangkap konfigurasi requires-python yang terlalu longgar.
echo.
echo Memeriksa interpreter Python dari environment proyek ...
uv run --no-sync python -c "import sys; print('Python terpilih: ' + sys.version.split()[0]); raise SystemExit(0 if sys.version_info >= (3, 14) else 1)"
if errorlevel 1 goto :PYTHON_VERSION_ERROR

echo OK: environment proyek siap.

:: ============================================================
:: [2/4] Pilih data (dilewati dalam mode serve-only)
:: ============================================================
set "DATA_MODE="
if "!SERVE_ONLY!"=="1" goto :SERVER_STEP

:MENU_LOOP
echo.
echo ============================================================
echo  [2/4] PILIH SUMBER DATA
echo ============================================================
echo.
echo   [1] Data asli terbaru         -- unduh dan proses dari OSM
echo   [2] Data asli yang sudah ada  -- tanpa unduh
echo   [3] Data contoh               -- tanpa unduh
echo   [0] Keluar
echo.

:: Default: 2 jika data.json ada, selain itu 1.
set "DEFAULT_CHOICE=1"
if exist "site\data\data.json" set "DEFAULT_CHOICE=2"
set "CHOICE=!DEFAULT_CHOICE!"
set /p "CHOICE=Pilih [1/2/3/0] (Enter = !DEFAULT_CHOICE!): "

:: Validasi pilihan tanpa GOTO dari dalam blok IF.
set "DATA_MODE="
set "WARN_MISSING=0"
if "!CHOICE!"=="1" set "DATA_MODE=BUILD"
if "!CHOICE!"=="2" (
    if exist "site\data\data.json" (
        set "DATA_MODE=EXISTING"
    ) else (
        set "WARN_MISSING=1"
    )
)
if "!CHOICE!"=="3" set "DATA_MODE=SAMPLE"
if "!CHOICE!"=="0" goto :USER_EXIT
if "!WARN_MISSING!"=="1" goto :WARN_MISSING
if not defined DATA_MODE goto :INVALID_CHOICE

if "!DATA_MODE!"=="BUILD" goto :BUILD_STEP
goto :SERVER_STEP

:WARN_MISSING
echo.
echo PERINGATAN: Data asli belum tersedia (site\data\data.json tidak ditemukan).
echo Pilih [1] untuk membangun data dari OSM, atau [3] untuk data contoh.
echo.
goto :MENU_LOOP

:INVALID_CHOICE
echo.
echo Pilihan tidak dikenal.
echo.
goto :MENU_LOOP

:USER_EXIT
echo.
echo Batal.
pause
exit /b 0

:: ============================================================
:: [3/4] Bangun data (hanya untuk DATA_MODE=BUILD)
:: ============================================================
:BUILD_STEP
echo.
echo [3/4] Membangun data statistik (site\data\data.json) ...
echo.
echo Catatan:
echo   - Pertama kali dapat membutuhkan ~15-30 menit untuk unduh dan proses diff.
echo   - Run berikutnya lebih cepat jika cache tersedia.
echo   - Jangan tutup jendela ini saat proses berjalan.
echo   - Data contoh (site\data\sample.data.json) tidak akan ditimpa.
echo   - Output produksi ditulis ke site\data\data.json (di-gitignore).
echo.

uv run --no-sync build-stats --out site\data\data.json
set "BUILD_EXIT=!ERRORLEVEL!"
if not "!BUILD_EXIT!"=="0" goto :BUILD_ERROR

echo.
echo Data asli berhasil dibuat: site\data\data.json

:: ============================================================
:: [4/4] Jalankan HTTP server
:: ============================================================
:SERVER_STEP
echo.
echo [4/4] Menyiapkan HTTP server ...

:: Tentukan sumber data yang harus disajikan.
set "SAMPLE_FLAG=0"
if "!DATA_MODE!"=="SAMPLE" (
    set "SAMPLE_FLAG=1"
    echo Data yang disajikan: site\data\sample.data.json ^(DATA CONTOH^)
) else if "!DATA_MODE!"=="EXISTING" (
    echo Data yang disajikan: site\data\data.json ^(DATA ASLI yang sudah ada^)
) else if "!DATA_MODE!"=="BUILD" (
    echo Data yang disajikan: site\data\data.json ^(DATA ASLI baru dibangun^)
) else if "!SERVE_ONLY!"=="1" (
    if exist "site\data\data.json" (
        echo Data yang disajikan: site\data\data.json ^(DATA ASLI -- mode serve-only^)
    ) else (
        set "SAMPLE_FLAG=1"
        echo Data yang disajikan: site\data\sample.data.json ^(DATA CONTOH -- fallback serve-only^)
    )
)

:: Validasi file yang dipilih sebelum memulai server.
set "REQUIRED_DATA=site\data\data.json"
if "!SAMPLE_FLAG!"=="1" set "REQUIRED_DATA=site\data\sample.data.json"
if not exist "!REQUIRED_DATA!" goto :DATA_FILE_MISSING

:: Validasi PORT (integer 1-65535) sebelum digunakan dalam perintah lain.
powershell -NoProfile -Command "$p = 0; if ($env:PORT -notmatch '^[0-9]{1,5}$' -or -not [int]::TryParse($env:PORT, [ref]$p) -or $p -lt 1 -or $p -gt 65535) { exit 1 }"
if errorlevel 1 goto :INVALID_PORT

echo.
echo Server: http://127.0.0.1:!PORT!/
echo Server akan dibuka di jendela terpisah (diminimalkan).
echo Browser hanya dibuka setelah server berhasil diverifikasi.
echo.

:: Tolak port yang sudah digunakan sebelum mencoba menjalankan server.
powershell -NoProfile -Command "if (Test-NetConnection -ComputerName 127.0.0.1 -Port ([int]$env:PORT) -WarningAction SilentlyContinue -InformationLevel Quiet) { exit 0 } else { exit 1 }"
if not errorlevel 1 goto :PORT_IN_USE

:: Buat file probe unik di folder yang akan disajikan oleh HTTP server.
:: Respons HTTP harus berisi token ini agar server lain pada port tersebut
:: tidak keliru dianggap sebagai server yang baru diluncurkan.
set "PROBE_NAME=.__run_local_probe_!RANDOM!_!RANDOM!.txt"
set "PROBE_TOKEN=!RANDOM!-!RANDOM!-!RANDOM!-!RANDOM!"
> "site\!PROBE_NAME!" echo(!PROBE_TOKEN!
if not exist "site\!PROBE_NAME!" goto :PROBE_CREATE_ERROR

start "24statsindonesia server" /min cmd /k "uv run --no-sync python -u -m http.server !PORT! --bind 127.0.0.1 --directory site"

:: Verifikasi melalui HTTP, bukan hanya TCP. Ini memastikan listener menyajikan
:: file unik yang baru dibuat di folder site. Timeout maksimum sekitar 20 detik.
powershell -NoProfile -Command "$deadline = (Get-Date).AddSeconds(20); $url = 'http://127.0.0.1:{0}/{1}' -f $env:PORT, $env:PROBE_NAME; while ((Get-Date) -lt $deadline) { try { $r = Invoke-WebRequest -UseBasicParsing -Uri $url -TimeoutSec 2 -ErrorAction Stop; if ($r.StatusCode -eq 200 -and $r.Content.Trim() -ceq $env:PROBE_TOKEN) { exit 0 } } catch { }; Start-Sleep -Milliseconds 500 }; exit 1"
if errorlevel 1 goto :SERVER_START_ERROR

del /q "site\!PROBE_NAME!" >nul 2>&1
goto :SERVER_READY

:SERVER_READY
echo Server terkonfirmasi menyajikan folder site di http://127.0.0.1:!PORT!/

:: Buka browser dengan flag sample jika diperlukan.
if "!SAMPLE_FLAG!"=="1" (
    start "" "http://127.0.0.1:!PORT!/?sample=1"
) else (
    start "" "http://127.0.0.1:!PORT!/"
)

echo.
echo Browser dibuka. Server tetap berjalan di jendela terpisah.
echo Untuk menghentikan server, tekan Ctrl+C di jendela server, lalu tutup jendelanya.
echo.
echo Data asli (jika dibangun): site\data\data.json
echo Data contoh (tidak diubah): site\data\sample.data.json
echo Cache diff per jam: cache\hours\
echo.
pause
endlocal
exit /b 0

:: ============================================================
:: Error handlers
:: ============================================================
:UV_NOT_FOUND
echo.
echo ERROR: uv tidak ditemukan di PATH.
echo Install: https://docs.astral.sh/uv/getting-started/installation/
echo.
pause
exit /b 1

:UV_VERSION_ERROR
echo.
echo ERROR: uv versi 0.14.0 atau lebih baru diperlukan.
echo.
pause
exit /b 1

:SYNC_ERROR
echo.
echo ERROR: Gagal menjalankan 'uv sync --locked'. Lihat pesan uv di atas.
echo.
pause
exit /b 1

:PYTHON_VERSION_ERROR
echo.
echo ERROR: uv tidak menjalankan Python 3.14 atau lebih baru untuk proyek ini.
echo Periksa 'requires-python' di pyproject.toml dan konfigurasi Python uv.
echo.
pause
exit /b 1

:BUILD_ERROR
echo.
echo ============================================================
echo GAGAL membangun data (exit code !BUILD_EXIT!).
echo ============================================================
echo Periksa pesan build di atas dan kondisi site\data\data.json.
echo Skrip tidak mengasumsikan file output tetap tidak berubah ketika build gagal.
echo.
pause
exit /b 1

:DATA_FILE_MISSING
echo.
echo ERROR: Berkas data yang dipilih tidak ditemukan: !REQUIRED_DATA!
if "!SAMPLE_FLAG!"=="1" echo Pastikan berkas data contoh tersedia di repository.
if "!SAMPLE_FLAG!"=="0" echo Jalankan pilihan [1] untuk membangun data asli dari OSM.
echo.
pause
exit /b 1

:INVALID_PORT
echo.
echo ERROR: PORT harus berupa angka antara 1 dan 65535.
echo Contoh: set PORT=8001 ^& run-local.bat
echo.
pause
exit /b 1

:PORT_IN_USE
echo.
echo ERROR: Port !PORT! sudah digunakan oleh aplikasi lain.
echo Skrip berhenti tanpa membuka browser atau mengganggu server yang ada.
echo Jalankan lagi dengan port lain, misalnya:
echo   set PORT=8001 ^& run-local.bat
echo.
pause
exit /b 1

:PROBE_CREATE_ERROR
echo.
echo ERROR: Tidak dapat membuat file probe sementara di folder site.
echo Periksa izin tulis pada folder site.
echo.
pause
exit /b 1

:SERVER_START_ERROR
del /q "site\!PROBE_NAME!" >nul 2>&1
echo.
echo ERROR: Server tidak dapat diverifikasi dalam 20 detik.
echo Browser tidak dibuka. Periksa jendela "24statsindonesia server" untuk error.
echo Jika server sebenarnya berjalan, hentikan dengan Ctrl+C sebelum mencoba lagi.
echo.
pause
exit /b 1
