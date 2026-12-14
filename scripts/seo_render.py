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
  4. SITE_URL_DEFAULT di bawah ini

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
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site")
SITE_URL_DEFAULT = "https://brix1330.github.io/24statsindonesia/"


def site_url():
    raw = os.environ.get("SITE_URL", "").strip()
    if not raw:
        owner, _, name = os.environ.get("GITHUB_REPOSITORY", "").partition("/")
        if owner and name:
            raw = f"https://{owner.lower()}.github.io/{name}/"
    if not raw:
        raw = dari_remote_origin()
    if not raw:
        raw = SITE_URL_DEFAULT
    if not raw.startswith(("http://", "https://")):
        raw = "https://" + raw
    return raw.rstrip("/") + "/"


def dari_remote_origin():
    try:
        url = subprocess.check_output(
            ["git", "remote", "get-url", "origin"], text=True, cwd=ROOT
        ).strip()
    except Exception:
        return ""
    m = re.search(r"github\.com[:/]([^/]+)/([^/]+?)(?:\.git)?$", url)
    if not m:
        return ""
    return f"https://{m.group(1).lower()}.github.io/{m.group(2)}/"


def generated_at():
    try:
        with open(os.path.join(SITE, "data.json"), encoding="utf-8") as f:
            nilai = json.load(f).get("generated_at")
        if nilai:
            return nilai
    except Exception:
        pass
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def simpan(nama, teks):
    with open(os.path.join(SITE, nama), "w", encoding="utf-8", newline="\n") as f:
        f.write(teks)


def main():
    base = site_url()

    path = os.path.join(SITE, "index.html")
    with open(path, encoding="utf-8") as f:
        html = f.read()
    html = html.replace("{{SITE_URL}}", base)
    verifikasi = os.environ.get("GOOGLE_SITE_VERIFICATION", "").strip()
    if verifikasi:
        html = html.replace(
            "{{GOOGLE_SITE_VERIFICATION}}", html_lib.escape(verifikasi, quote=True)
        )
        html = re.sub(
            r'(<meta[^>]*name="google-site-verification"[^>]*content=")[^"]*(")',
            rf"\g<1>{html_lib.escape(verifikasi, quote=True)}\g<2>",
            html,
        )
    else:
        html = re.sub(
            r'[^\n]*<meta[^>]*name="google-site-verification"[^>]*>\n?', "", html
        )
    html = re.sub(
        r'(<link[^>]*rel="canonical"[^>]*href=")[^"]*(")', rf"\g<1>{base}\g<2>", html
    )
    html = re.sub(
        r'(<meta[^>]*property="og:url"[^>]*content=")[^"]*(")', rf"\g<1>{base}\g<2>", html
    )
    html = re.sub(
        r'(<meta[^>]*property="og:image"[^>]*content=")[^"]*(")',
        rf"\g<1>{base}og.png\g<2>",
        html,
    )
    html = re.sub(
        r'(<meta[^>]*name="twitter:image"[^>]*content=")[^"]*(")',
        rf"\g<1>{base}og.png\g<2>",
        html,
    )
    html = re.sub(r'("@id": ")[^"#]*', rf"\g<1>{base}", html)
    html = re.sub(r'("url": ")[^"]*(")', rf"\g<1>{base}\g<2>", html)
    simpan("index.html", html)

    path = os.path.join(SITE, "robots.txt")
    with open(path, encoding="utf-8") as f:
        robots = f.read()
    robots = robots.replace("{{SITE_URL}}", base)
    robots = re.sub(r"^Sitemap: .*$", f"Sitemap: {base}sitemap.xml", robots, flags=re.M)
    simpan("robots.txt", robots)

    path = os.path.join(SITE, "sitemap.xml")
    with open(path, encoding="utf-8") as f:
        sitemap = f.read()
    sitemap = sitemap.replace("{{SITE_URL}}", base)
    sitemap = re.sub(r"(<loc>)[^<]*(</loc>)", rf"\g<1>{base}\g<2>", sitemap)
    sitemap = re.sub(r"(<lastmod>)[^<]*(</lastmod>)", rf"\g<1>{generated_at()}\g<2>", sitemap)
    simpan("sitemap.xml", sitemap)

    print(f"URL situs distempel: {base}")
    if verifikasi:
        print("Verifikasi Google Search Console distempel")
    else:
        print("Verifikasi Google Search Console dilewati (GOOGLE_SITE_VERIFICATION kosong)")


if __name__ == "__main__":
    main()
