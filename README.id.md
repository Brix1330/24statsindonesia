# 24 jam OSM Indonesia

**Bahasa Indonesia** | [English](README.md)

[![Build](https://img.shields.io/github/actions/workflow/status/brix1330/24statsindonesia/update.yml?label=build)](https://github.com/brix1330/24statsindonesia/actions/workflows/update.yml)
[![Python 3.14+](https://img.shields.io/badge/python-3.14+-blue)](https://www.python.org/)
[![uv](https://img.shields.io/badge/uv-0.14+-green)](https://docs.astral.sh/uv/)
[![GitHub Pages](https://img.shields.io/badge/pages-live-brightgreen)](https://brix1330.github.io/24statsindonesia/)

Statistik OpenStreetMap Indonesia dalam 24 jam terakhir yang diperbarui otomatis setiap jam melalui pemicu eksternal, atau secara manual melalui workflow dispatch, lalu ditampilkan lewat GitHub Pages.

<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/readme/hero-desktop-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="assets/readme/hero-desktop-light.png">
    <img alt="Tampilan desktop" src="assets/readme/hero-desktop-light.png" width="100%">
  </picture>
  <p><sub><i>Antarmuka desktop</i></sub></p>
</div>

<details>
  <summary>Lihat pratinjau mode tampilan lainnya</summary>
  <br>
  <div align="center">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="assets/readme/hero-desktop-light.png">
      <source media="(prefers-color-scheme: light)" srcset="assets/readme/hero-desktop-dark.png">
      <img alt="Tampilan desktop mode lainnya" src="assets/readme/hero-desktop-dark.png" width="100%">
    </picture>
  </div>
</details>

## Quick start

```bash
# 1. Install dev deps + paket lokal (editable)
uv sync --locked

# 2. Bangun data asli -> site/data/data.json (pertama kali ~15–30 menit)
uv run build-stats

# 3. Stempel SEO URL (hanya artefak Pages)
uv run seo-render

# 4. Sajikan secara lokal
uv run python -m http.server 8000 --bind 127.0.0.1 --directory site
```

Buka `http://127.0.0.1:8000/` atau `http://127.0.0.1:8000/?sample=1` untuk data contoh (dengan banner "data contoh").

## Daftar isi

- [Fitur](#fitur)
- [Cara kerja](#cara-kerja)
- [Menjalankan lokal](#menjalankan-lokal)
- [Deploy (fork)](#deploy-fork)
- [Konfigurasi](#konfigurasi)
- [Penghargaan Top 3 Mapper bulanan](#penghargaan-top-3-mapper-bulanan)
- [Struktur repo](#struktur-repo)
- [Metodologi & batasan](#metodologi--batasan)
- [Atribusi & lisensi data](#atribusi--lisensi-data)

## Fitur

### Aktivitas

- **Ringkasan & perubahan**: jumlah changeset, kontributor, perubahan, serta objek dibuat/diubah/dihapus (node/way/relation).
- **Peta sebaran edit**: titik tengah setiap changeset (Leaflet), diperbesar menurut jumlah perubahan.
- **Top 10 kontributor, provinsi, dan kabupaten/kota**: dari changeset OSM API; provinsi dan kabupaten/kota dari titik tengah bbox changeset.
- **Top kontributor per aksi**: tiga peringkat terbanyak objek dibuat, diubah, dan dihapus (hanya dari changeset yang tercakup diff).
- **Jam paling sibuk (WIB)** dan **tren 7 hari**: dari waktu changeset dan riwayat harian yang disimpan di cache.
- **Tag paling banyak disentuh** (15 teratas): dari replikasi diff per jam.
- **Editor yang dipakai** dan **kampanye/hashtag**: dari tag `created_by`, `hashtags`, dan teks komentar changeset.
- **Proyek Tasking Manager**: proyek HOT _Published_ untuk Indonesia yang terakhir diperbarui (10 teratas).

### Komunitas

- **Mapper baru**: akun berumur kurang dari 1 hari (24 jam, atur via env `NEW_MAPPER_DAYS`) yang mengedit dalam 24 jam terakhir, lengkap dengan tombol **Sapa** untuk mengirim pesan sambutan di OSM.
- **Diskusi changeset**: changeset dalam jendela 24 jam yang memiliki komentar.
- **Topik forum OSM**: topik aktif di kategori Indonesia, ditambah hasil pencarian "indonesia" di kategori lain.
- **Edit terorganisir**: kontribusi tim yang terdaftar di `config/organised_editing.json`.
  - Kotak ini hanya muncul setelah ada tim nyata yang diisi (kunci yang diawali `_` diabaikan).
  - Di data contoh, kotak ini ditampilkan sebagai pratinjau.

### Kualitas data

- **Changeset yang perlu dicek**: ditandai dengan aturan sederhana (lihat [Metodologi & batasan](#metodologi--batasan)); tanda ini petunjuk untuk dilihat, bukan tuduhan.
- **Catatan peta (Notes)**: catatan yang dibuka dan diselesaikan dalam 24 jam terakhir.
- **Issue Osmose**: warning terbuka per level (major/normal/minor), dibandingkan dengan snapshot sekitar 24 jam lalu.

### Bahasa (i18n)

- **Antarmuka dua bahasa**: seluruh UI tersedia dalam Bahasa Indonesia (bawaan) dan English.
- **Deteksi otomatis**: `localStorage` → `navigator.language` → bawaan Indonesia.
- **Tombol bahasa**: tersedia di header (mobile) dan rail (desktop); pilihan disimpan di `localStorage` (`osmstats_lang`).

## Cara kerja

1. GitHub Actions menjalankan `uv run build-stats` otomatis setiap jam melalui pemicu eksternal, dan saat dipicu secara manual (workflow dispatch; Python 3.14, hanya pustaka standar).
2. Skrip itu mengambil berbagai sumber lalu menulis hasilnya ke `site/data/data.json`:
   - changeset yang menyentuh kotak Indonesia dari OSM API;
   - replikasi diff per jam untuk tag dan jumlah created/modified/deleted;
   - profil pengguna, Osmose, forum Discourse, Notes;
   - Tasking Manager dan daftar edit terorganisir.
3. `uv run seo-render` menstempel `{{SITE_URL}}` di `site/index.html`, `site/robots.txt`, dan `site/sitemap.xml` (termasuk menyegarkan `<lastmod>` sitemap dari `generated_at`). Mengisi token Google Search Console ke `<meta name="google-site-verification">` bila variable `GOOGLE_SITE_VERIFICATION` diisi (bila kosong, baris meta dihapus). Placeholder tetap disimpan di repo; hasil stempel hanya hidup di artefak Pages.
4. Folder `site/` diunggah sebagai artefak GitHub Pages. Sisi browser, `site/index.html` adalah kerangka halaman; `site/js/app.js` (dengan `site/css/styles.css`) mengambil `data.json` dan menggambar peta, grafik, dan tabel. Jika `data.json` tidak tersedia, halaman memakai `site/data/sample.data.json` sebagai cadangan. `?sample=1` selalu memaksa data contoh (dengan banner "data contoh").
   Halaman juga menyesuaikan `<meta>` theme-color dan manifest aplikasi web ke preferensi terang/gelap OS (`site.webmanifest` vs `site.dark.webmanifest`) lewat `site/js/theme.js`.

Folder `cache/` (disimpan dengan actions/cache di CI) berisi ringkasan diff per jam, batas provinsi (`provinces.geojson`) dan kabupaten/kota (`regencies.geojson`, ±11 MB, diunduh sekali), snapshot Osmose, dan riwayat tren: supaya tiap jam hanya memproses satu file diff baru. Build berhenti jika lebih dari 20% chunk data pengguna gagal diambil, agar data parsial tidak terbit diam-diam.

## Menjalankan lokal

Syarat: [uv](https://docs.astral.sh/uv/) (>= 0.14) dan Python 3.14+. Hanya pustaka standar yang dipakai, tidak perlu `pip install` manual — `uv sync --locked` memasang semua dev dependensi (ruff) dan menginstal paket lokal secara editable.

### Windows: `run-local.bat`

1. Double-click **`run-local.bat`** (atau jalankan dari Command Prompt / PowerShell).
2. Skrip memeriksa `uv` tersedia, menjalankan `uv sync --locked`, lalu menampilkan **menu interaktif** (Enter = default):
   - `[1]` Data asli terbaru: unduh & proses dari OSM ke `site\data\data.json` via `uv run build-stats` (~15–30 menit pertama kali, setelah itu jauh lebih cepat karena cache dipakai ulang)
   - `[2]` Data asli yang sudah ada: gunakan `site\data\data.json` tanpa unduh (default jika file ada)
   - `[3]` Data contoh: gunakan `site\data\sample.data.json`, buka halaman dengan `?sample=1`
   - `[0]` Keluar
3. **Browser:** Halaman web otomatis terbuka di `http://127.0.0.1:8000/`. Pilihan 3 membuka `?sample=1` untuk menampilkan banner "data contoh".
4. **Mode server saja:** Jalankan `run-local.bat serve` (atau `--server-only`) untuk melewati menu & build, langsung sajikan data yang ada.
5. Port server bisa diubah lewat environment variable `PORT` (bawaan `8000`). Tekan **Ctrl+C** di terminal untuk menghentikan server.

### Lintas platform

```bash
uv sync --locked                      # pasang dev deps + paket lokal (editable)
uv run build-stats                    # bangun data asli -> site/data/data.json (opsional, proses pertama ~15-30 menit)
uv run seo-render                     # stempel SEO URL (hanya artefak Pages)
uv run check-output site/data/data.json    # validasi data.json
uv run monthly-top3 --month 2026-12   # agregasi Top 3 Mapper -> monthly-out/
uv run telegram-summary               # ringkasan Telegram (jika secret diisi)
uv run python -m http.server 8000 --bind 127.0.0.1 --directory site
```

Buka `http://127.0.0.1:8000/` atau `http://127.0.0.1:8000/?sample=1` untuk memakai data contoh tanpa build. `site/data/sample.data.json` adalah data contoh untuk melihat tampilan; `site/data/data.json` adalah output build yang dibuat ulang oleh workflow di CI.

## Deploy (fork)

- [ ] Fork/clone repo ini ke akun GitHub Anda.
- [ ] Buka **Settings → Pages**, pada **Source** pilih **GitHub Actions**.
- [ ] Buka tab **Actions**, pilih workflow **Update statistik 24 jam**, klik **Run workflow**.
- [ ] Jalan pertama butuh sekitar 15–30 menit karena harus memproses 25 file diff. Jalan berikutnya (tiap jam maupun manual) cukup beberapa menit karena cache dipakai ulang.
- [ ] Website ada di `https://<username>.github.io/<repo>/` (untuk repo ini: https://brix1330.github.io/24statsindonesia/).

## Konfigurasi

<details>
<summary>Klik untuk melihat detail konfigurasi</summary>

- **`config/organised_editing.json`** — `{"Nama Tim": ["user1", "user2"]}`: nama tim dan username OSM anggotanya. Kunci yang diawali `_` diabaikan. Daftar resmi ada di wiki OSM _Organised Editing/Activities_.
- **Secret `TELEGRAM_BOT_TOKEN`** — Token bot dari @BotFather (opsional; kosong = ringkasan Telegram dilewati).
- **Secret `TELEGRAM_CHAT_ID`** — `@namachannel` (channel publik) atau ID angka grup, misalnya `-1001234567890`.
- **Variable `TELEGRAM_ENABLED`** — Variable GitHub Actions; atur `true` untuk mengaktifkan job ringkasan Telegram (job dilewati bila tidak diatur).
- **Variable `SITE_URL`** — Opsional, untuk domain khusus. Kosong = otomatis `https://<owner>.github.io/<repo>/`.
- **Variable `GOOGLE_SITE_VERIFICATION`** — Opsional, token `<meta name="google-site-verification">` dari Google Search Console (Settings → Secrets and variables → Actions → Variables, bukan Secrets — token ini memang tampil publik di HTML). Kosong = tag tidak diterbitkan. Isi dengan token milik Anda sendiri per fork; jangan menaruh token situs lain. Lokal: set env ini sebelum menjalankan `uv run seo-render`.
- **Konstanta di `src/osmstatsindonesia/build_stats.py`** — `NEW_MAPPER_DAYS` (bawaan 1; dapat diatur via env `NEW_MAPPER_DAYS`) dan `MAX_CHANGESET_SPAN_DEG` (bawaan 5).

Job ringkasan Telegram berjalan setelah setiap build + deploy (tiap jam melalui pemicu eksternal, atau workflow dispatch manual), tetapi hanya jika `TELEGRAM_ENABLED` diatur ke `true` dan kedua secret `TELEGRAM_BOT_TOKEN` dan `TELEGRAM_CHAT_ID` sudah diisi. Untuk mengirim ringkasan segera, buka tab Actions, pilih **Run workflow**, dan centang **Kirim ringkasan ke Telegram sekarang** (`kirim_telegram`). Token tidak pernah tertulis di kode.

- **Secret `TELEGRAM_FAILURE_BOT_TOKEN` / `TELEGRAM_FAILURE_CHAT_ID`** — Secret Telegram opsional untuk job `notify-failure`, yang mengirim notifikasi kegagalan (dengan URL run) jika job build, deploy, atau Telegram gagal.

</details>

## Penghargaan Top 3 Mapper bulanan

Setiap tanggal 1 pukul 12.23 WIB, workflow **Top 3 Mapper bulanan (Rilis)** menerbitkan gambar peringkat (`top3-mapper-YYYY-MM.png`, 1080×1080) sebagai aset rilis GitHub `top-mapper-YYYY-MM` berjudul _Top 3 Mapper {Bulan Tahun}_, lengkap dengan badan rilis berisi tabel peringkat dan metodologi. Workflow hanya memulihkan cache (tidak menulis), memakai runner standar (gratis di repo publik), dan izin `contents: write` hanya pada job penerbitan.

Sumber datanya adalah potret per-user harian (`cache/monthly/YYYY-MM-DD.json`) yang ditulis `build_stats.py` sekali sehari pada run 00 WIB (catch-up 01 WIB) untuk hari kalender WIB sebelumnya, dengan gerbang kelengkapan: lebih dari 2 hari hilang dalam satu bulan membatalkan penerbitan. Setiap potret diatribusikan per hari kalender WIB dari timestamp elemennya — elemen 00:01 WIB masuk hari barunya, tidak ada geseran jendela maupun hitung ganda. Untuk mencoba tanpa menerbitkan, buka tab Actions, pilih workflow ini, centang **Dry-run**.

Contoh tampilan poster (data contoh, bukan pemenang nyata):

![Contoh poster Top 3 Mapper](assets/readme/top3-mapper-mock.png)

Halaman juga responsif di ponsel:

<div align="center">
  <img src="assets/readme/hero-mobile-light.png" alt="Tampilan mobile mode terang" width="300" />
  &nbsp;&nbsp;&nbsp;&nbsp;
  <img src="assets/readme/hero-mobile-dark.png" alt="Tampilan mobile mode gelap" width="300" />
  <p><sub><i>Antarmuka ponsel</i></sub></p>
</div>

## Struktur repo

<details>
<summary>Klik untuk melihat struktur file</summary>

```
24statsindonesia/
├── .github/workflows/
│   ├── update.yml              # build, stempel SEO, deploy Pages, Telegram (pemicu eksternal tiap jam + dispatch manual)
│   └── monthly-top3.yml        # rilis Top 3 Mapper bulanan (tanggal 1, 12.23 WIB)
├── assets/
│   ├── readme/                 # tangkapan layar README (hero, mock top3)
│   ├── top3-template.html      # template poster 1080x1080 (token {{...}} diisi monthly_top3.py)
│   └── top3-map-bg.jpg         # peta latar poster (opacity rendah)
├── config/
│   └── organised_editing.json  # daftar tim edit terorganisir
├── src/osmstatsindonesia/
│   ├── __init__.py             # paket lokal: ROOT + semua modul entri
│   ├── build_stats.py          # ambil & proses semua data → site/data/data.json (+ potret harian)
│   ├── check_output.py         # validasi JSON build
│   ├── monthly_top3.py         # agregasi Top 3 Mapper → top3.html, notes.md, top3.json
│   ├── seo_render.py           # stempel SITE_URL & verifikasi Google ke index/robots/sitemap
│   └── telegram_summary.py     # ringkasan harian Telegram (opsional)
├── site/
│   ├── index.html              # kerangka halaman
│   ├── 404.html                # halaman tidak ditemukan
│   ├── site.webmanifest        # PWA manifest (terang)
│   ├── site.dark.webmanifest   # PWA manifest (gelap)
│   ├── js/
│   │   ├── app.js              # fetch data.json (fallback sample) & render UI/peta
│   │   ├── i18n.js             # inti i18n: deteksi, pengalihan, terjemahan
│   │   └── locales/
│   │       ├── id.js           # katalog Bahasa Indonesia
│   │       └── en.js           # katalog English
│   ├── css/
│   │   ├── styles.css          # gaya halaman
│   │   └── tokens.css          # token desain
│   ├── data/
│   │   ├── data.json           # output build (CI)
│   │   └── sample.data.json    # data contoh untuk pratinjau lokal
│   └── assets/                 # ikon, favicon, gambar og
├── tests/
│   ├── js/                     # suite node --test (app, i18n, theme)
│   └── test_*.py               # suite pytest (build, seo, a11y, ...)
├── scripts/
│   ├── check.ps1               # gerbang QA penuh (ruff, ty, biome, pytest, node --test)
│   └── minify-site.mjs         # minifier site
├── pyproject.toml              # konfigurasi paket & 5 console script (hatchling + uv)
├── .python-version             # Python 3.14
├── run-local.bat               # launcher server lokal Windows
├── run-top3.bat                # launcher Top 3 Mapper lokal Windows
├── README.md                   # dokumen English
└── README.id.md                # dokumen Bahasa Indonesia
```

</details>

## Metodologi & batasan

<details>
<summary>Klik untuk melihat detail metodologi</summary>

### Geografis

- **Provinsi** ditentukan dari titik tengah kotak (bbox) changeset yang dicocokkan ke poligon provinsi geoBoundaries. Changeset dengan bentang lebih dari 5° pada sumbu mana pun dilewati, dan changeset yang titik tengahnya jatuh di luar semua poligon provinsi tidak dihitung: keduanya biasanya edit massal lintas wilayah atau di laut.
- **Batas provinsi** menggunakan data dari geoBoundaries (cache/provinces.geojson), yang secara bawaan hanya mencakup 34 provinsi (sebelum pemekaran Papua).
- **Kabupaten/kota** ditentukan dengan cara yang sama dari titik tengah bbox changeset yang dicocokkan ke poligon ADM2 geoBoundaries (519 unit: 420 kabupaten, 99 kota; nama kabupaten ditulis dengan awalan «Kab.»). DKI Jakarta terbagi menjadi lima kota administrasi, jadi tidak muncul sebagai satu entri «Kota Jakarta». Changeset yang titik tengahnya jatuh di luar semua poligon ADM2 tersederhanakan tidak masuk hitungan kartu ini, meskipun tetap terhitung pada provinsinya.

### Data changeset & tag

- **Tag "disentuh"** dihitung dari semua tag pada elemen yang dibuat atau diubah. Diff OSM tidak menyimpan versi sebelumnya, jadi tag yang tidak berubah pada elemen yang dimodifikasi ikut terhitung.
- **Created/modified/deleted** hanya untuk changeset kandidat dalam jendela 24 jam yang aktivitasnya masih tercatat di ringkasan diff setelah awal jendela.
- **Changeset yang perlu dicek** hanya ditandai dengan aturan sederhana: penghapusan ≥500 objek, atau penghapusan ≥100 objek sekaligus lebih dari separuh isi changeset, atau akun baru dengan ≥500 perubahan. Tanda ini bukan tuduhan, hanya petunjuk untuk dilihat.

### Issue, catatan, & kualitas

- **Issue Osmose** bukan per 24 jam secara langsung. Website membandingkan jumlah issue terbuka sekarang dengan snapshot sekitar 24 jam lalu. Perbandingan ini baru muncul setelah situs berjalan satu hari. Osmose juga tidak memperbarui setiap provinsi setiap jam, dan kegagalan pada satu level diteruskan sebagai data parsial (terutama level 1/major patut diperhatikan di log build).
- **New mapper** = akun yang dibuat dalam `NEW_MAPPER_DAYS` hari terakhir (bawaan 1 = 24 jam) **dan** mengedit di Indonesia dalam 24 jam terakhir: bukan semua akun baru Indonesia.
- **Diskusi** = changeset dalam jendela 24 jam yang punya komentar. Komentar baru pada changeset lama tidak terhitung.
- **Notes** = catatan dengan `date_created` (dibuka) atau `closed_at` (diselesaikan) dalam 24 jam terakhir. Lokasi yang ditampilkan adalah kabupaten/kota (ADM2) dari koordinat catatan; bila titiknya jatuh di luar poligon ADM2 tersederhanakan (atau batas ADM2 tidak tersedia), provinsi ditampilkan sebagai cadangan.
- **Tasking Manager** = proyek _Published_ untuk Indonesia, diurutkan dari yang terakhir diperbarui. Alamat API-nya bisa berubah (ada dua host cadangan); kalau tidak tersambung, kotaknya menampilkan pesan dan bagian lain tetap jalan.
- **Tren 7 hari** baru terisi setelah situs berjalan beberapa hari, karena riwayat mulai dicatat sejak fitur ini dipasang dan entri diambil dari titik terdekat (toleransi ±4 jam). Hari yang terlewat selama jendela 7 hari terakhir tetap ditampilkan sebagai slot kosong, bukan menghilangkan kolom dari grafik.

### Jadwal

`update.yml` tidak ada pemicu terjadwal (cron): berjalan otomatis setiap jam melalui pemicu eksternal, atau saat dipicu secara manual (workflow dispatch) saja. Jadwal GitHub Actions bisa terlambat beberapa menit saat server GitHub sibuk dan berhenti otomatis kalau repo tidak ada aktivitas selama 60 hari.

</details>

## Atribusi & lisensi data

- **OpenStreetMap (ODbL)** — data © kontributor OpenStreetMap.
- **Osmose** — issue.
- **geoBoundaries (CC BY 4.0)** — batas provinsi dan kabupaten/kota.
- **HOT** — proyek Tasking Manager.
