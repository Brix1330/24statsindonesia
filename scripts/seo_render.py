#!/usr/bin/env python3
"""
24hoursosmstatsindonesia - stempel URL situs (SEO)
===================================================
Dijalankan oleh GitHub Actions setiap jam SETELAH build_stats.py.
Mengganti {{SITE_URL}} di site/index.html, site/robots.txt, dan
site/sitemap.xml dengan URL situs yang aktif, lalu menyegarkan
<lastmod> sitemap dari generated_at di site/data.json.

URL ditentukan dari sumber pertama yang tersedia:
  1. Env SITE_URL (repo variable; isi stub ini untuk custom domain,
     mis. https://statistik.example.id/)
  2. GITHUB_REPOSITORY (otomatis di GitHub Actions)
     -> https://<owner>.github.io/<repo>/
  3. Remote git "origin" saat dijalankan lokal
Bila ketiganya tidak menentukan URL, skrip berhenti dengan pesan error.

Token Google Search Console diambil dari env GOOGLE_SITE_VERIFICATION
(repo variable). Kosong = baris meta verifikasi dihapus dari hasil stempel.

File di repo tetap memakai {{SITE_URL}} (placeholder). Hasil stempel
hanya hidup di artefak Pages; jangan commit salinan yang sudah distempel
— jalankan "git checkout -- site/index.html site/robots.txt
site/sitemap.xml" untuk mengembalikan placeholder.

Hanya memakai pustaka standar Python, tidak perlu pip install.
"""

import html as html_lib
import json
import os
import re
import subprocess
import sys
from datetime import UTC, datetime
from xml.sax.saxutils import escape as xml_escape

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site")


def _json_str_fragment(nilai):
    # Fragmen isi string JSON: kutip, backslash, dan karakter kontrol di-escape,
    # lalu "</" dinetralkan agar tidak mengakhiri blok <script> ld+json.
    return json.dumps(nilai, ensure_ascii=False)[1:-1].replace("</", "<\\/")


# Format waktu ISO yang diterima untuk <lastmod>: YYYY-MM-DDThh:mm:ss(Z|±hh:mm)?
POLA_WAKTU = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?$"
)


def site_url():
    raw = os.environ.get("SITE_URL", "").strip()
    if not raw:
        owner, _, name = os.environ.get("GITHUB_REPOSITORY", "").partition("/")
        if owner and name:
            raw = f"https://{owner.lower()}.github.io/{name}/"
    if not raw:
        raw = dari_remote_origin()
    if not raw:
        raise SystemExit(
            "Tidak dapat menentukan URL situs: atur env SITE_URL atau "
            "GITHUB_REPOSITORY, atau konfigurasikan remote git origin."
        )
    if not raw.startswith(("http://", "https://")):
        raw = "https://" + raw
    hasil = raw.rstrip("/") + "/"
    # CR/LF/spasi/karakter kontrol akan merusak robots.txt, atribut HTML, dan
    # XML; gagal dengan jelas lebih baik daripada hasil stempel yang korup.
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in hasil):
        raise SystemExit(
            "URL situs tidak valid: mengandung spasi atau karakter kontrol. "
            "Perbaiki env SITE_URL/GITHUB_REPOSITORY atau remote git origin."
        )
    return hasil


def dari_remote_origin():
    try:
        url = subprocess.check_output(
            ["git", "remote", "get-url", "origin"], text=True, cwd=ROOT
        ).strip()
    except Exception:  # noqa: BLE001 - git tak tersedia: URL situs tak terdeteksi
        return ""
    m = re.search(r"github\.com[:/]([^/]+)/([^/]+?)(?:\.git)?$", url)
    if not m:
        return ""
    return f"https://{m.group(1).lower()}.github.io/{m.group(2)}/"


def generated_at():
    alasan = ""
    try:
        with open(os.path.join(SITE, "data.json"), encoding="utf-8") as f:
            nilai = json.load(f).get("generated_at")
        # Hanya terima string waktu ISO; nilai lain jatuh ke waktu kini agar
        # tidak menyuntik markup ke dalam <lastmod> sitemap.
        if isinstance(nilai, str) and POLA_WAKTU.match(nilai.strip()):
            return nilai.strip()
    except Exception as e:  # noqa: BLE001 - data tak terbaca: jatuh ke waktu kini
        alasan = str(e)
    detail = f" ({alasan})" if alasan else " (kosong)"
    print(
        f"  ! PERINGATAN: generated_at tidak tersedia{detail}; menggunakan waktu kini untuk lastmod",
        file=sys.stderr,
    )
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def simpan(nama, teks):
    path = os.path.join(SITE, nama)
    tmp = f"{path}.{os.getpid()}.tmp"
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            f.write(teks)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def main():
    base = site_url()

    # Escape per-konteks dilakukan sekali di muka. Nilai asli tetap dipakai
    # untuk robots.txt (teks polos; CR/LF sudah ditolak di site_url()).
    # Semua re.sub memakai bentuk fungsi agar backslash pada nilai (mis.
    # \g<1>) tidak pernah ditafsirkan sebagai referensi grup pengganti.
    base_attr = html_lib.escape(base, quote=True)
    base_json = _json_str_fragment(base)
    base_xml = xml_escape(base)

    path = os.path.join(SITE, "index.html")
    with open(path, encoding="utf-8") as f:
        html = f.read()
    # Stempel regex dulu dengan escape sesuai konteks, baru sisa placeholder
    # {{SITE_URL}} (mis. tag lain di luar pola) diganti sebagai atribut HTML.
    # Di index.html saat ini semua {{SITE_URL}} JSON-LD tertangkap pola
    # "@id"/"url" di bawah, jadi sisa hanya konteks atribut.
    verifikasi = os.environ.get("GOOGLE_SITE_VERIFICATION", "").strip()
    verifikasi = verifikasi.replace("\r", "").replace("\n", "")
    if verifikasi:
        verif_escape = html_lib.escape(verifikasi, quote=True)
        html = re.sub(
            r'(<meta[^>]*name="google-site-verification"[^>]*content=")[^"]*(")',
            lambda m: m.group(1) + verif_escape + m.group(2),
            html,
        )
        html = html.replace("{{GOOGLE_SITE_VERIFICATION}}", verif_escape)
    else:
        html = re.sub(
            r'[^\n]*<meta[^>]*name="google-site-verification"[^>]*>\n?', "", html
        )
    html = re.sub(
        r'(<link[^>]*rel="canonical"[^>]*href=")[^"]*(")',
        lambda m: m.group(1) + base_attr + m.group(2),
        html,
    )
    html = re.sub(
        r'(<meta[^>]*property="og:url"[^>]*content=")[^"]*(")',
        lambda m: m.group(1) + base_attr + m.group(2),
        html,
    )
    html = re.sub(
        r'(<meta[^>]*property="og:image"[^>]*content=")[^"]*(")',
        lambda m: m.group(1) + base_attr + "og.png" + m.group(2),
        html,
    )
    html = re.sub(
        r'(<meta[^>]*property="og:image:secure_url"[^>]*content=")[^"]*(")',
        lambda m: m.group(1) + base_attr + "og.png" + m.group(2),
        html,
    )
    html = re.sub(
        r'(<meta[^>]*name="twitter:image"[^>]*content=")[^"]*(")',
        lambda m: m.group(1) + base_attr + "og.png" + m.group(2),
        html,
    )
    # Pola lama memakai [^"#]* sehingga berhenti di "#website"/"#org" dan
    # itu dipertahankan: fragmen sesudah # tetap dari templat. Nilai JSON
    # di-escape agar </script>, kutip, dan backslash tidak merusak blok.
    html = re.sub(
        r'("@id": ")[^"#]*',
        lambda m: m.group(1) + base_json,
        html,
    )
    html = re.sub(
        r'("url": ")[^"]*(")',
        lambda m: m.group(1) + base_json + m.group(2),
        html,
    )
    # Sisa placeholder di luar pola di atas: konteks atribut HTML.
    html = html.replace("{{SITE_URL}}", base_attr)
    simpan("index.html", html)

    path = os.path.join(SITE, "robots.txt")
    with open(path, encoding="utf-8") as f:
        robots = f.read()
    robots = robots.replace("{{SITE_URL}}", base)
    robots = re.sub(
        r"^Sitemap: .*$",
        lambda m: f"Sitemap: {base}sitemap.xml",
        robots,
        flags=re.M,
    )
    simpan("robots.txt", robots)

    path = os.path.join(SITE, "sitemap.xml")
    with open(path, encoding="utf-8") as f:
        sitemap = f.read()
    sitemap = re.sub(
        r"(<loc>)[^<]*(</loc>)",
        lambda m: m.group(1) + base_xml + m.group(2),
        sitemap,
    )
    sitemap = re.sub(
        r"(<lastmod>)[^<]*(</lastmod>)",
        lambda m: m.group(1) + generated_at() + m.group(2),
        sitemap,
    )
    # Sisa placeholder (mis. di luar <loc>): escape XML.
    sitemap = sitemap.replace("{{SITE_URL}}", base_xml)
    simpan("sitemap.xml", sitemap)

    print(f"URL situs distempel: {base}")
    if verifikasi:
        print("Verifikasi Google Search Console distempel")
    else:
        print(
            "Verifikasi Google Search Console dilewati (GOOGLE_SITE_VERIFICATION kosong)"
        )


if __name__ == "__main__":
    main()
