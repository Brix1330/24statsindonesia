"""24 jam OSM Indonesia — paket pengolah data statistik OpenStreetMap.

Semua modul entri (build_stats, check_output, monthly_top3, seo_render,
telegram_summary) tinggal di paket ini dan mengekspos main() di bawah
if __name__ == "__main__": sys.exit(main()).

ROOT menunjuk ke akun repo (3 tingkat ke atas dari src/osmstatsindonesia/),
didefinisikan sekali di sini agar tidak perlu duplikasi per modul.
"""

import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
