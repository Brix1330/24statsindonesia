#!/usr/bin/env python3
"""
Uji untuk stempel SEO (scripts/seo_render.py): regresi injeksi escape.

Fokus: nilai SITE_URL/GITHUB_REPOSITORY/token verifikasi/generated_at tidak
boleh menembus konteks HTML, JSON-LD, XML, atau robots.txt, dan urutan
backslash seperti \\g<1> tidak boleh crash atau mengembang sebagai grup
re.sub. Semua uji luring, berkas hanya di TemporaryDirectory.

Jalankan: python -B -m unittest discover -s tests -v
       atau: python -m pytest tests/test_seo_render.py -q
"""

import html as html_lib
import io
import json
import os
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

# Import modul produksi dari scripts/ tanpa memasang paket apa pun.
ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

import seo_render as sr  # noqa: E402


# Miniatur site/index.html dari target stempel script yang nyata.
INDEX_HTML = """<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<title>24 Jam OSM Indonesia</title>
<link rel="canonical" href="{{SITE_URL}}">
<meta name="google-site-verification" content="{{GOOGLE_SITE_VERIFICATION}}">
<meta property="og:url" content="{{SITE_URL}}">
<meta property="og:image" content="{{SITE_URL}}og.png">
<meta name="twitter:image" content="{{SITE_URL}}og.png">
<script type="application/ld+json">
{
  "@context": "https://schema.org",
  "@type": "WebSite",
  "@id": "{{SITE_URL}}#website",
  "url": "{{SITE_URL}}",
  "name": "24 Jam OSM Indonesia",
  "publisher": {
    "@type": "Organization",
    "@id": "{{SITE_URL}}#org",
    "name": "24 Jam OSM Indonesia",
    "url": "{{SITE_URL}}"
  }
}
</script>
<link rel="icon" href="{{SITE_URL}}favicon.svg">
</head>
<body><p>isi</p></body>
</html>
"""

# Miniatur site/robots.txt dan site/sitemap.xml.
ROBOTS_TXT = """User-agent: *
Allow: /

Sitemap: {{SITE_URL}}sitemap.xml
"""

SITEMAP_XML = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url>
    <loc>{{SITE_URL}}</loc>
    <lastmod>2026-12-12T17:23:31Z</lastmod>
    <changefreq>hourly</changefreq>
    <priority>1.0</priority>
  </url>
</urlset>
"""

GENERATED_AT = "2026-12-15T07:26:06Z"
BASE_NORMAL = "https://owner.github.io/repo/"


def _json_ld(teks):
    """Ekstrak dan parse blok ld+json pertama dari teks HTML."""
    m = re.search(r'<script type="application/ld\+json">(.*?)</script>', teks, re.S)
    assert m, "blok ld+json tidak ditemukan"
    return json.loads(m.group(1))


def _attr(teks, pola):
    m = re.search(pola, teks)
    assert m, f"pola tidak ditemukan: {pola}"
    return m.group(1)


class SeoRenderTest(unittest.TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmpdir.cleanup)
        site = Path(self._tmpdir.name) / "site"
        site.mkdir()
        (site / "index.html").write_text(INDEX_HTML, encoding="utf-8")
        (site / "robots.txt").write_text(ROBOTS_TXT, encoding="utf-8")
        (site / "sitemap.xml").write_text(SITEMAP_XML, encoding="utf-8")
        (site / "data.json").write_text(
            json.dumps({"generated_at": GENERATED_AT}), encoding="utf-8"
        )
        # Arahkan modul ke fixture site/ sementara; env dibersihkan per uji.
        self._site_lama = sr.SITE
        sr.SITE = str(site)
        self.addCleanup(setattr, sr, "SITE", self._site_lama)
        env = mock.patch.dict(os.environ, {}, clear=True)
        env.start()
        self.addCleanup(env.stop)

    # --- util ---
    def jalankan_main(self):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            sr.main()

    def baca(self, nama):
        return (Path(sr.SITE) / nama).read_text(encoding="utf-8")

    def tulis_data(self, data):
        (Path(sr.SITE) / "data.json").write_text(
            json.dumps(data), encoding="utf-8"
        )

    # --- site_url(): presedensi dan normalisasi ---
    def test_site_url_bare_domain_dapat_skema_dan_slash(self):
        os.environ["SITE_URL"] = "example.id"
        self.assertEqual(sr.site_url(), "https://example.id/")

    def test_site_url_path_dan_slash_berlebih(self):
        os.environ["SITE_URL"] = "https://example.id/sub///"
        self.assertEqual(sr.site_url(), "https://example.id/sub/")
        os.environ["SITE_URL"] = "example.id/sub"
        self.assertEqual(sr.site_url(), "https://example.id/sub/")

    def test_site_url_prioritas_di_atas_github_repository(self):
        os.environ["SITE_URL"] = "https://custom.example/"
        os.environ["GITHUB_REPOSITORY"] = "Owner/Repo"
        self.assertEqual(sr.site_url(), "https://custom.example/")

    def test_site_url_dari_github_repository_lowercase(self):
        os.environ["GITHUB_REPOSITORY"] = "Owner/Repo-Name"
        self.assertEqual(
            sr.site_url(), "https://owner.github.io/Repo-Name/"
        )

    def test_site_url_dari_remote_ssh(self):
        os.environ.pop("SITE_URL", None)
        os.environ.pop("GITHUB_REPOSITORY", None)
        with mock.patch.object(
            sr.subprocess, "check_output", return_value="git@github.com:Owner/Repo.git\n"
        ):
            self.assertEqual(sr.site_url(), "https://owner.github.io/Repo/")

    def test_site_url_dari_remote_https(self):
        os.environ.pop("SITE_URL", None)
        os.environ.pop("GITHUB_REPOSITORY", None)
        with mock.patch.object(
            sr.subprocess,
            "check_output",
            return_value="https://github.com/Owner/Repo.git\n",
        ):
            self.assertEqual(sr.site_url(), "https://owner.github.io/Repo/")

    def test_site_url_remote_non_github_gagal(self):
        os.environ.pop("SITE_URL", None)
        os.environ.pop("GITHUB_REPOSITORY", None)
        with mock.patch.object(
            sr.subprocess,
            "check_output",
            return_value="https://gitlab.example/owner/repo.git\n",
        ):
            with self.assertRaises(SystemExit):
                sr.site_url()

    def test_site_url_newline_atau_spasi_gagal(self):
        for nilai in (
            "https://example.id/\ninjected",
            "https://example.id/\r\ninjected",
            "https://example.id/a b",
            "https://example.id/a\tb",
        ):
            with self.subTest(nilai=nilai):
                os.environ["SITE_URL"] = nilai
                with self.assertRaises(SystemExit):
                    sr.site_url()

    # --- jalur bahagia: identitas byte untuk URL normal ---
    def test_happy_path_stempel_lengkap(self):
        os.environ["SITE_URL"] = BASE_NORMAL
        os.environ["GOOGLE_SITE_VERIFICATION"] = "token-123_ABC"
        self.jalankan_main()

        html = self.baca("index.html")
        self.assertNotIn("{{SITE_URL}}", html)
        self.assertNotIn("{{GOOGLE_SITE_VERIFICATION}}", html)
        self.assertEqual(
            _attr(html, r'rel="canonical" href="([^"]*)"'), BASE_NORMAL
        )
        self.assertEqual(
            _attr(html, r'property="og:url" content="([^"]*)"'), BASE_NORMAL
        )
        self.assertEqual(
            _attr(html, r'property="og:image" content="([^"]*)"'),
            BASE_NORMAL + "og.png",
        )
        self.assertEqual(
            _attr(html, r'name="twitter:image" content="([^"]*)"'),
            BASE_NORMAL + "og.png",
        )
        self.assertEqual(
            _attr(html, r'name="google-site-verification" content="([^"]*)"'),
            "token-123_ABC",
        )
        # Sisa placeholder di luar pola regex: konteks atribut HTML.
        self.assertEqual(
            _attr(html, r'href="(https://owner\.github\.io/repo/favicon\.svg)"'),
            BASE_NORMAL + "favicon.svg",
        )

        ld = _json_ld(html)
        self.assertEqual(ld["@id"], BASE_NORMAL + "#website")
        self.assertEqual(ld["url"], BASE_NORMAL)
        self.assertEqual(ld["publisher"]["@id"], BASE_NORMAL + "#org")
        self.assertEqual(ld["publisher"]["url"], BASE_NORMAL)

        sitemap = self.baca("sitemap.xml")
        self.assertNotIn("{{SITE_URL}}", sitemap)
        akar = ET.fromstring(sitemap)
        ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        self.assertEqual(akar.findtext(".//sm:loc", namespaces=ns), BASE_NORMAL)
        self.assertEqual(
            akar.findtext(".//sm:lastmod", namespaces=ns), GENERATED_AT
        )

        robots = self.baca("robots.txt")
        self.assertNotIn("{{SITE_URL}}", robots)
        self.assertIn(f"Sitemap: {BASE_NORMAL}sitemap.xml", robots)

    # --- regresi injeksi ---
    def test_injeksi_script_di_atribut_html(self):
        jahat = 'https://example.test/"><script>alert(1)</script>'
        os.environ["SITE_URL"] = jahat
        self.jalankan_main()
        html = self.baca("index.html")
        self.assertNotIn("<script>alert(1)</script>", html)
        # Kutip dan tag di-escape: href tetap satu atribut utuh (site_url()
        # menormalkan slash akhir, jadi nilai terstempel adalah jahat + "/").
        terstempel = html_lib.escape(jahat + "/", quote=True)
        self.assertIn(terstempel, html)
        href = _attr(html, r'rel="canonical" href="([^"]*)"')
        self.assertEqual(href, terstempel)
        self.assertIn("&quot;", href)
        self.assertNotIn("<", href)

    def test_injeksi_script_di_json_ld(self):
        jahat = 'https://example.test/</script><script>alert(1)</script>'
        os.environ["SITE_URL"] = jahat
        self.jalankan_main()
        html = self.baca("index.html")
        self.assertNotIn("</script><script>alert(1)</script>", html)
        blok = re.search(
            r'<script type="application/ld\+json">(.*?)</script>', html, re.S
        )
        assert blok, "blok ld+json tidak ditemukan"
        self.assertNotIn("</script>", blok.group(1))
        ld = json.loads(blok.group(1))
        # Nilai di-decode kembali persis seperti input (setelah site_url()
        # menormalkan slash akhir).
        self.assertEqual(ld["url"], jahat + "/")
        self.assertEqual(ld["@id"], jahat + "/#website")

    def test_backslash_grup_re_sub_tidak_crash_dan_literal(self):
        # \\g<1>, \\1, \\x, dan backslash di akhir dahulu meledakkan re.sub
        # string (re.error) atau mengembang menjadi isi grup.
        for jahat in (
            r"https://example.test/\g<1>",
            r"https://example.test/\1",
            r"https://example.test/\x41",
            "https://example.test/backslash\\",
        ):
            with self.subTest(nilai=jahat):
                os.environ["SITE_URL"] = jahat
                self.jalankan_main()  # tidak boleh re.error
                html = self.baca("index.html")
                self.assertIn(html_lib.escape(jahat, quote=True), html)
                # Kembalikan fixture untuk subTest berikutnya.
                (Path(sr.SITE) / "index.html").write_text(
                    INDEX_HTML, encoding="utf-8"
                )
                (Path(sr.SITE) / "robots.txt").write_text(
                    ROBOTS_TXT, encoding="utf-8"
                )
                (Path(sr.SITE) / "sitemap.xml").write_text(
                    SITEMAP_XML, encoding="utf-8"
                )

    def test_token_verifikasi_di_escape_dan_backslash_literal(self):
        os.environ["SITE_URL"] = BASE_NORMAL
        os.environ["GOOGLE_SITE_VERIFICATION"] = 'x"><script>alert(1)</script>'
        self.jalankan_main()
        html = self.baca("index.html")
        self.assertNotIn("<script>alert(1)</script>", html)
        konten = _attr(
            html, r'name="google-site-verification" content="([^"]*)"'
        )
        self.assertEqual(konten, html_lib.escape(
            'x"><script>alert(1)</script>', quote=True
        ))
        self.assertIn("&quot;", konten)
        self.assertIn("&gt;", konten)

        # Token berisi pola grup re.sub harus tampil literal, bukan crash.
        (Path(sr.SITE) / "index.html").write_text(INDEX_HTML, encoding="utf-8")
        os.environ["GOOGLE_SITE_VERIFICATION"] = r"tok\g<2>\1\x"
        self.jalankan_main()
        html = self.baca("index.html")
        # HTML-escape mengubah < dan > pada \g<2>, tetapi backslash tetap
        # literal (bukti bentuk fungsi: tidak error, tidak mengembang grup).
        self.assertIn(r"tok\g&lt;2&gt;\1\x", html)

    def test_injeksi_sitemap_xml_valid(self):
        jahat = "https://example.test/</loc><loc>https://jahat.example/"
        os.environ["SITE_URL"] = jahat
        self.jalankan_main()
        sitemap = self.baca("sitemap.xml")
        # Harus tetap XML valid dengan tepat satu <loc> asli.
        akar = ET.fromstring(sitemap)
        ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        locs = akar.findall(".//sm:loc", ns)
        self.assertEqual(len(locs), 1)
        # Input sudah berakhir "/", jadi site_url() tidak menambah slash lagi.
        self.assertEqual(locs[0].text, jahat)
        self.assertNotIn("</loc><loc>https://jahat", sitemap)

    def test_injeksi_robots_newline_ditolak_tanpa_stempel(self):
        os.environ["SITE_URL"] = "https://example.id/\ninjected"
        indeks_sebelum = self.baca("index.html")
        robots_sebelum = self.baca("robots.txt")
        sitemap_sebelum = self.baca("sitemap.xml")
        with self.assertRaises(SystemExit):
            self.jalankan_main()
        # Validasi di site_url() terjadi sebelum berkas mana pun ditulis.
        self.assertEqual(self.baca("index.html"), indeks_sebelum)
        self.assertEqual(self.baca("robots.txt"), robots_sebelum)
        self.assertEqual(self.baca("sitemap.xml"), sitemap_sebelum)

    # --- perilaku lama yang dipin: token kosong & generated_at rusak ---
    def test_verifikasi_kosong_hapus_baris_meta(self):
        os.environ["SITE_URL"] = BASE_NORMAL
        os.environ.pop("GOOGLE_SITE_VERIFICATION", None)
        self.jalankan_main()
        html = self.baca("index.html")
        self.assertNotIn("google-site-verification", html)
        self.assertNotIn("{{GOOGLE_SITE_VERIFICATION}}", html)

    def test_generated_at_valid_diterima_apadanya(self):
        self.tulis_data({"generated_at": "2026-01-02T03:04:05+07:00"})
        self.assertEqual(sr.generated_at(), "2026-01-02T03:04:05+07:00")
        self.tulis_data({"generated_at": GENERATED_AT})
        self.assertEqual(sr.generated_at(), GENERATED_AT)

    def test_generated_at_rusak_jatuh_ke_waktu_kini(self):
        pola_kini = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
        for data in (
            {"generated_at": "bukan-waktu"},
            {"generated_at": "</lastmod><script>alert(1)</script>"},
            {"generated_at": 12345},
            {"generated_at": None},
            {},
        ):
            with self.subTest(data=data):
                self.tulis_data(data)
                with redirect_stderr(io.StringIO()):
                    nilai = sr.generated_at()
                self.assertRegex(nilai, pola_kini)

        # data.json hilang sama sekali juga tidak crash.
        (Path(sr.SITE) / "data.json").unlink()
        with redirect_stderr(io.StringIO()):
            self.assertRegex(sr.generated_at(), pola_kini)


if __name__ == "__main__":
    unittest.main()
