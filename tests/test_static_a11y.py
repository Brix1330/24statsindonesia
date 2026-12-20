#!/usr/bin/env python3
"""
Uji statis aksesibilitas (Section 508 / WCAG 2.0 AA) untuk site/.

Jalankan: python -B -m unittest discover -s tests -v
Hanya membaca site/index.html, site/styles.css, site/app.js — tanpa
jaringan, tanpa browser. Kontras dihitung dengan rumus luminansi relatif
WCAG (sRGB). Rantai var(--x) pada token :root diselesaikan rekursif,
dan color-mix(... 12%, transparent) dikompositkan di atas putih
(bg permukaan kartu).
"""

import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INDEX_HTML = ROOT / "site" / "index.html"
STYLES_CSS = ROOT / "site" / "styles.css"
APP_JS = ROOT / "site" / "app.js"


# ---------------------------------------------------------------------------
# Pengumpulan HTML statis
# ---------------------------------------------------------------------------


class _Collector(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.html_attrs = {}
        self.metas = []
        self.ids = {}  # id -> attrs dict
        self.headings = []  # level int, urutan dokumen
        self.buttons = []  # {"attrs": dict, "text": str}
        self.lucide_icons = []  # attrs dict
        self.images = []  # attrs dict
        self.anchors = []  # attrs dict
        self._open_button = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "html":
            self.html_attrs = a
        elif tag == "meta":
            self.metas.append(a)
        if "id" in a:
            self.ids[a["id"]] = a
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self.headings.append(int(tag[1]))
        elif tag == "button":
            self._open_button = {"attrs": a, "text": []}
        elif tag == "i" and "data-lucide" in a:
            self.lucide_icons.append(a)
        elif tag == "svg" and "icon" in (a.get("class") or "").split():
            # Ikon inline (pengganti runtime Lucide): dekoratif, wajib aria-hidden
            self.lucide_icons.append(a)
        elif tag == "img":
            self.images.append(a)
        if tag == "a":
            self.anchors.append(a)

    def handle_data(self, data):
        if self._open_button is not None:
            self._open_button["text"].append(data)

    def handle_endtag(self, tag):
        if tag == "button" and self._open_button is not None:
            self._open_button["text"] = "".join(self._open_button["text"]).strip()
            self.buttons.append(self._open_button)
            self._open_button = None


def _parse_index():
    c = _Collector()
    c.feed(INDEX_HTML.read_text(encoding="utf-8"))
    return c


# ---------------------------------------------------------------------------
# Token CSS + luminansi WCAG
# ---------------------------------------------------------------------------

_TOKEN_RE = re.compile(r"(--[\w-]+)\s*:\s*([^;]+);")
_HEX_RE = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b")
_Var_RE = re.compile(r"var\(\s*(--[\w-]+)\s*\)")
_MIX_RE = re.compile(
    r"color-mix\(\s*in\s+srgb\s*,\s*(#[0-9a-fA-F]{6}|var\(\s*--[\w-]+\s*\))"
    r"\s+(\d+(?:\.\d+)?)%,\s*transparent\s*\)"
)


def _parse_tokens(css):
    root = re.search(r":root\s*\{(.*?)\n\}", css, re.DOTALL)
    assert root, "blok :root tidak ditemukan"
    return {m.group(1): m.group(2).strip() for m in _TOKEN_RE.finditer(root.group(1))}


def _resolve(tokens, value, _depth=0):
    """Selesaikan var(--x) (rekursif) dan color-mix(<hex> N%, transparent)
    di atas putih menjadi hex #rrggbb. Nilai lain dikembalikan apa adanya."""
    assert _depth < 10, f"rantai var() terlalu dalam: {value!r}"
    value = value.strip()
    m = _Var_RE.fullmatch(value)
    if m:
        return _resolve(tokens, tokens[m.group(1)], _depth + 1)
    m = _MIX_RE.fullmatch(value)
    if m:
        fg = m.group(1)
        if fg.startswith("var"):
            fg = _resolve(tokens, fg, _depth + 1)
        alpha = float(m.group(2)) / 100.0
        rgb = [int(fg[i : i + 2], 16) for i in (1, 3, 5)]
        mixed = [round(alpha * c + (1 - alpha) * 255) for c in rgb]
        return "#" + "".join(f"{c:02x}" for c in mixed)
    if _HEX_RE.fullmatch(value):
        h = value.lower()
        if len(h) == 4:
            h = "#" + "".join(c * 2 for c in h[1:])
        return h
    return value


def _luminance(hex_color):
    h = hex_color.lstrip("#")
    rgb = [int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)]

    def lin(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (lin(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _contrast(fg_hex, bg_hex):
    l1, l2 = sorted((_luminance(fg_hex), _luminance(bg_hex)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


# ---------------------------------------------------------------------------
# Kontrak HTML statis
# ---------------------------------------------------------------------------


class TestStaticHtmlContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = _parse_index()

    def test_html_lang_id(self):
        self.assertEqual(self.doc.html_attrs.get("lang"), "id")

    def test_viewport_present_and_unrestricted(self):
        viewport = [m for m in self.doc.metas if m.get("name") == "viewport"]
        self.assertTrue(viewport, "meta viewport wajib ada")
        content = (viewport[0].get("content") or "").lower()
        self.assertNotIn("maximum-scale", content)
        self.assertNotIn("user-scalable=no", content)
        self.assertNotIn("user-scalable=0", content)

    def test_skip_link_resolves_to_focusable_main(self):
        skip = [a for a in self.doc.anchors if "skip-link" in (a.get("class") or "")]
        self.assertTrue(skip, "tautan lewati (skip-link) wajib ada")
        href = skip[0].get("href") or ""
        self.assertTrue(href.startswith("#") and len(href) > 1, href)
        target = href[1:]
        self.assertIn(target, self.doc.ids)
        self.assertEqual(self.doc.ids[target].get("tabindex"), "-1")

    def test_aria_references_resolve(self):
        for el_id, attrs in self.doc.ids.items():
            for attr in ("aria-labelledby", "aria-controls"):
                if attr in attrs:
                    for ref in (attrs[attr] or "").split():
                        self.assertIn(
                            ref,
                            self.doc.ids,
                            f"{attr}={ref!r} pada #{el_id} tidak menunjuk id yang ada",
                        )

    def test_heading_order_no_skip(self):
        levels = self.doc.headings
        self.assertTrue(levels, "halaman wajib punya heading")
        self.assertEqual(levels[0], 1, "heading pertama harus h1")
        for prev, cur in zip(levels, levels[1:], strict=False):
            self.assertLessEqual(cur - prev, 1, f"lompatan heading h{prev} -> h{cur}")

    def test_every_button_named(self):
        self.assertTrue(self.doc.buttons, "halaman wajib punya tombol")
        for b in self.doc.buttons:
            named = bool(b["text"]) or bool(
                (b["attrs"].get("aria-label") or "").strip()
            )
            self.assertTrue(named, f"tombol tanpa nama teks/aria-label: {b['attrs']}")

    def test_lucide_icons_hidden_from_at(self):
        self.assertTrue(self.doc.lucide_icons)
        for attrs in self.doc.lucide_icons:
            self.assertEqual(
                attrs.get("aria-hidden"),
                "true",
                f"ikon dekoratif wajib aria-hidden=true: {attrs}",
            )

    def test_every_image_has_alt(self):
        for attrs in self.doc.images:
            self.assertIn("alt", attrs, f"<img> tanpa alt: {attrs}")

    def test_map_is_labelled_group_with_text_alternative_list(self):
        self.assertIn("map", self.doc.ids)
        map_attrs = self.doc.ids["map"]
        self.assertEqual(map_attrs.get("role"), "group")
        self.assertTrue((map_attrs.get("aria-label") or "").strip())
        self.assertIn("map-list", self.doc.ids)


# ---------------------------------------------------------------------------
# Kontras token CSS (pasangan nyata menurut aturan di styles.css)
# ---------------------------------------------------------------------------


class TestCssTokensContrast(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.css = STYLES_CSS.read_text(encoding="utf-8")
        cls.tokens = _parse_tokens(cls.css)

    def color_of(self, token):
        value = _resolve(self.tokens, self.tokens[token])
        self.assertTrue(
            _HEX_RE.fullmatch(value), f"{token} tidak terselesaikan ke hex: {value!r}"
        )
        return value

    def assertContrast(self, fg_token, bg_token, minimum):
        fg, bg = self.color_of(fg_token), self.color_of(bg_token)
        ratio = _contrast(fg, bg)
        self.assertGreaterEqual(
            ratio,
            minimum,
            f"{fg_token} ({fg}) di atas {bg_token} ({bg}) = {ratio:.2f}:1 "
            f"< {minimum}:1 (WCAG AA)",
        )
        return ratio

    # -- Teks normal kecil (>= 4.5:1) — pasangan aturan yang sebenarnya --

    def test_body_text_on_surface(self):
        self.assertContrast("--color-text", "--color-surface", 4.5)

    def test_muted_text_on_white(self):
        # .meta, .kpi small, .hint-panel, .rank, footer, .empty, dst.
        self.assertContrast("--color-text-muted", "--color-white", 4.5)

    def test_muted_text_on_ink100(self):
        # Interaksi hover .hint-btn:hover (surface-raised) dan .tag dasar.
        self.assertContrast("--color-text-muted", "--color-surface-raised", 4.5)

    def test_muted_text_on_ink50(self):
        # .banner memakai --ink-50 sebagai latar.
        self.assertContrast("--color-text-muted", "--ink-50", 4.5)

    def test_primary_deep_small_text_on_white(self):
        # .kpi .d.up, .label a:hover(+code), .tag.success (di atas success-muted,
        # diuji terpisah), footer a, skip-link, code.
        self.assertContrast("--color-primary-deep", "--color-white", 4.5)

    def test_primary_deep_on_success_muted(self):
        self.assertContrast("--color-primary-deep", "--color-success-muted", 4.5)

    def test_warning_text_on_white(self):
        # .kpi .d.down di atas permukaan putih kartu.
        self.assertContrast("--color-warning-text", "--color-white", 4.5)

    def test_warning_text_on_warning_container(self):
        # .tag.warn / .tag.lvl-* di atas --color-warning-container.
        self.assertContrast("--color-warning-text", "--color-warning-container", 4.5)

    def test_error_text_on_white(self):
        self.assertContrast("--color-error", "--color-white", 4.5)

    def test_error_text_on_error_muted(self):
        # .tag.lvl-major di atas --color-error-muted.
        self.assertContrast("--color-error", "--color-error-muted", 4.5)

    # -- Teks besar / non-teks (>= 3:1) --

    def test_brand_on_white_large_text_only(self):
        # h1 span (display clamp 32-44px, bold) — teks besar WCAG.
        self.assertContrast("--color-primary", "--color-white", 3.0)

    def test_brand_unchanged(self):
        # Kontrak merek AGENTS.md: token brand tidak diubah demi kontras;
        # yang diganti adalah aturan teks-kecilnya.
        self.assertEqual(self.tokens["--color-brand"].strip(), "#418639")

    def test_warning_nontext_on_white(self):
        # --color-warning kini hanya latar batang .act-change (non-teks).
        self.assertContrast("--color-warning", "--color-white", 3.0)

    # -- Kait aturan: nilai token benar-benar dipakai pada aturan sasaran --

    def _rule_body(self, selector):
        # Selector boleh bagian dari daftar koma (rule body berikutnya);
        # gerbang reduced-motion muncul lebih awal untuk selector yang
        # sama, jadi untuk cek itu cari instance terakhir.
        pat = re.escape(selector) + r"(?:\s*\{|,)"
        matches = list(re.finditer(pat, self.css))
        assert matches, f"aturan {selector} tidak ditemukan"
        last = (
            matches[-1]
            if ":active" in selector or selector.startswith(".map-toast")
            else matches[0]
        )
        m = re.search(r"\{([^}]*)\}", self.css[last.start() :])
        assert m, f"aturan {selector} tidak ditemukan"
        return m.group(1)

    def _rule_body_after(self, selector, after):
        # Aturan awal yang kepalanya di dalam blok @media terpisah jauh:
        # cari mulai sesudah posisi blok @media hover pada selector-nya.
        start = self.css.index(after)
        pat = re.escape(selector) + r"\s*\{([^}]*)\}"
        m = re.search(pat, self.css[start:])
        assert m, f"aturan {selector} tidak ditemukan sesudah {after!r}"
        return m.group(1)

    def test_small_text_rules_use_deep_and_warning_text_tokens(self):
        up = self._rule_body(".kpi .d.up")
        self.assertIn("color: var(--color-primary-deep)", up)
        down = self._rule_body(".kpi .d.down")
        self.assertIn("color: var(--color-warning-text)", down)
        hover = self._rule_body_after(".label a:hover", "@media (hover: hover)")
        self.assertIn("color: var(--color-primary-deep)", hover)
        hover_code = self._rule_body_after(
            ".label a:hover code", "@media (hover: hover)"
        )
        self.assertIn("color: var(--color-primary-deep)", hover_code)

    def test_warning_tag_rule_uses_warning_text(self):
        m = re.search(
            r"\.tag\.warn,\s*\.tag\.lvl-minor,\s*\.tag\.lvl-normal,"
            r"\s*\.tag\.lvl-moderate\s*\{([^}]*)\}",
            self.css,
        )
        assert m, "aturan .tag.warn/.lvl-* tidak ditemukan"
        self.assertIn("background: var(--color-warning-container)", m.group(1))
        self.assertIn("color: var(--color-warning-text)", m.group(1))

    def test_motion_tokens_and_press_feedback(self):
        self.assertEqual(
            self.tokens["--ease-out"].strip(), "cubic-bezier(0.23, 1, 0.32, 1)"
        )
        self.assertEqual(
            self.tokens["--ease-in-out"].strip(), "cubic-bezier(0.77, 0, 0.175, 1)"
        )
        self.assertEqual(
            self.tokens["--ease-drawer"].strip(), "cubic-bezier(0.32, 0.72, 0, 1)"
        )
        self.assertEqual(self.tokens["--duration-press"].strip(), "160ms")
        self.assertEqual(self.tokens["--duration-fast"].strip(), "120ms")
        self.assertEqual(self.tokens["--duration-tooltip"].strip(), "160ms")
        self.assertEqual(self.tokens["--duration-popover"].strip(), "200ms")
        self.assertNotIn("--duration-exit", self.tokens)
        self.assertEqual(self.tokens["--duration-bar"].strip(), "240ms")
        self.assertEqual(self.tokens["--duration-enter"].strip(), "240ms")
        btn = self._rule_body(".btn")
        self.assertIn("transform var(--duration-press) var(--ease-out)", btn)
        active = self._rule_body(".btn:active")
        self.assertIn("transform: scale(0.97)", active)
        hint_btn = self._rule_body(".hint-btn")
        self.assertIn("transform var(--duration-press) var(--ease-out)", hint_btn)
        hint_active = self._rule_body(".hint-btn:active")
        self.assertIn("transform: scale(0.97)", hint_active)

    def test_motion_never_from_scale_zero_or_transition_all(self):
        self.assertNotIn("scale(0)", self.css)
        self.assertNotIn("scaleX(0)", self.css)
        self.assertNotIn("scaleY(0)", self.css)
        # skala awal animasi masuk harus terlihat (≥0.9), bukan dari nol
        self.assertIn("scaleX(0.02)", self.css)
        self.assertIn("scaleY(0.02)", self.css)
        self.assertIn("scale(0.98)", self.css)
        self.assertNotIn("transition: all", self.css)
        # Tanpa will-change permanen untuk transform/opacity.
        self.assertNotIn("will-change", self.css)

    def test_hover_gated_and_popover_origin_aware(self):
        for selector in (
            ".hint-btn:hover",
            ".label a:hover",
            ".label a:hover code",
            ".btn:hover",
            ".hours i:hover",
            ".daily-col:hover .act-create",
            ".daily-col:hover .act-change",
            ".daily-col:hover .act-delete",
            "section:has(.hint:hover)",
        ):
            # Hover semacam ini hanya sah sesudah gerbang @media hover.
            self._rule_body_after(selector, "@media (hover: hover)")
        panel = self._rule_body(".hint-panel")
        self.assertIn("transform-origin: top right", panel)
        self.assertIn("scale(0.96)", panel)
        # Tutup panel/toast lebih cepat dari buka (asimtris exit):
        # dasar memakai --duration-tooltip 160ms, buka --duration-popover 200ms.
        self.assertIn("var(--duration-tooltip)", panel)
        self.assertEqual(self.tokens["--duration-tooltip"].strip(), "160ms")
        self.assertEqual(self.tokens["--duration-popover"].strip(), "200ms")
        toast = self._rule_body(".map-toast")
        self.assertIn("scale(0.96)", toast)
        self.assertIn("var(--duration-tooltip)", toast)
        toast_show = self._rule_body(".map-toast.show")
        self.assertIn("var(--duration-popover)", toast_show)
        open_panel = self._rule_body(".hint.open .hint-panel")
        self.assertIn("var(--duration-popover)", open_panel)
        self.assertIn("var(--ease-out)", open_panel)
        # Origin tombol hint tidak lagi ditarik sepihak: panel memakai
        # origin kartunya sendiri (top right), tombol tanpa transform-origin.
        hint_btn = self._rule_body(".hint-btn")
        self.assertNotIn("transform-origin", hint_btn)
        # Teks/tautan memakai kurva warna standar (ease), bukan ease-out.
        m_anchor = re.search(
            r"(?m)^a\s*\{\s*color: inherit;\s*transition: color var\(--duration-fast\) ease;",
            self.css,
        )
        self.assertIsNotNone(m_anchor, "transisi warna tautan harus ease standar")

    def test_page_enter_one_shot_and_transform_only(self):
        self.assertIn("page-enter-rise", self.css)
        self.assertIn("animation: page-enter-rise", self.css)
        track = self._rule_body("html.page-enter .track i")
        self.assertIn("page-enter-grow-x", track)
        self.assertIn("transform-origin: left center", track)
        hours = self._rule_body("html.page-enter .hours i")
        self.assertIn("page-enter-grow-y", hours)
        self.assertIn("transform-origin: bottom center", hours)

        # Jam: celah tidak seragam atas 24 batang, selesai ≤300ms.
        def delay_ms(selector: str) -> int:
            m = re.search(r"animation-delay:\s*(\d+)ms", self._rule_body(selector))
            assert m is not None, f"animation-delay tidak ditemukan pada {selector}"
            return int(m.group(1))

        hours_delays = [
            delay_ms(f"html.page-enter .hours i:nth-child({i})") for i in range(1, 9)
        ] + [delay_ms("html.page-enter .hours i:nth-child(n + 9)")]
        self.assertEqual(hours_delays, [0, 9, 17, 23, 29, 33, 37, 40, 43])
        self.assertLessEqual(hours_delays[-1] + 240, 300)
        # Kolom tren tidak ikut naik: satu pintu masuk per wadah — segmen
        # batangnya yang tumbuh, kolomnya diam.
        self.assertNotRegex(
            self.css, r"html\.page-enter \.daily-col\s*\{[^}]*animation"
        )
        stack = self._rule_body("html.page-enter .daily-stack i")
        self.assertIn("page-enter-grow-y", stack)
        self.assertIn("@keyframes page-enter-rise", self.css)
        self.assertIn("@keyframes page-enter-grow-x", self.css)
        self.assertIn("@keyframes page-enter-grow-y", self.css)
        # Keyframe muatan tidak menganimasikan properti layout/paint berat.
        keyframes = re.search(
            r"@keyframes page-enter-rise\s*\{(.*?)\n\}", self.css, re.DOTALL
        )
        assert keyframes, "tiga keyframe page-enter harus ada"
        self.assertNotIn("width", keyframes.group(1))
        self.assertNotIn("height", keyframes.group(1))
        delay = self._rule_body("html.page-enter .kpi:nth-child(2)")
        self.assertIn("animation-delay: 64ms", delay)
        # Stagger tidak seragam: celah mengecil mengikuti urutan indeks.
        kpi_delays = [
            delay_ms(f"html.page-enter .kpi:nth-child({i})") for i in range(1, 9)
        ]
        gaps = [b - a for a, b in zip(kpi_delays, kpi_delays[1:], strict=False)]
        self.assertEqual(kpi_delays, [36, 64, 88, 108, 126, 142, 156, 168])
        self.assertTrue(all(g > 0 for g in gaps), gaps)
        self.assertTrue(all(a > b for a, b in zip(gaps, gaps[1:], strict=False)), gaps)
        self.assertLessEqual(kpi_delays[-1] + 240, 420)
        # Urutan penuh delay baris (langkah menengah ikut dipin, bukan
        # hanya jangkar): 0,18,34,47,57,66 lalu batas 73.
        row_steps = {1: 0, 2: 18, 3: 34, 4: 47, 5: 57, 6: 66}
        for child, ms in row_steps.items():
            body = self._rule_body(f"html.page-enter #users .row:nth-child({child})")
            self.assertIn(f"animation-delay: {ms}ms", body, f"baris #{child}")
        # Wadah berawalan (disc/forum/notes/review) mulai di child ke-2.
        disc_body = self._rule_body("html.page-enter #disc .row:nth-child(2)")
        self.assertIn("animation-delay: 0ms", disc_body)
        delay_row = re.search(
            r"#users \.row:nth-child\(2\),[\s\S]*?\{\s*animation-delay: 18ms;\s*\}",
            self.css,
        )
        self.assertIsNotNone(delay_row, "stagger baris 18ms tidak ditemukan")
        delay_cap = re.search(
            r"#users \.row:nth-child\(n \+ 7\)[\s\S]*?\{\s*animation-delay: 73ms;\s*\}",
            self.css,
        )
        self.assertIsNotNone(delay_cap, "batas stagger baris 73ms tidak ditemukan")
        # #org (kartu opsional) ikut semua kelompok delay baris.
        for child in (1, 2, 3, 4, 5, 6):
            self.assertIn(
                f"html.page-enter #org .row:nth-child({child})",
                self.css,
                f"#org child {child}",
            )
        self.assertIn("html.page-enter #org .row:nth-child(n + 7)", self.css)
        # Baris titik awal 0ms, batang mulai 80ms (menumpang fase awal baris).
        track = self._rule_body("html.page-enter .track i")
        self.assertIn("animation-delay: 80ms", track)
        obj = self._rule_body("html.page-enter .obj-bar i")
        self.assertIn("animation-delay: 80ms", obj)

    def test_reduced_motion_fades_not_zeroes(self):
        self.assertIn("@media (prefers-reduced-motion: reduce)", self.css)
        # Gerakan dikurangi, bukan dinolkan: fade opacity tetap ada,
        # transform dari keyframe normal tidak ikut.
        block = re.search(
            r"@media \(prefers-reduced-motion: reduce\)\s*\{(.*?)\n\}",
            self.css,
            re.DOTALL,
        )
        assert block, "blok reduced-motion tidak ditemukan"
        body = block.group(1)
        self.assertIn("animation: page-fade 200ms", body)
        self.assertNotIn("animation: none", body)
        self.assertIn("@keyframes page-fade", self.css)
        fade = re.search(r"@keyframes page-fade\s*\{(.*?)\n  \}", self.css, re.DOTALL)
        assert fade, "keyframe page-fade tidak ditemukan"
        self.assertNotIn("transform", fade.group(1))
        self.assertIn("html.page-enter .kpi", body)
        self.assertIn("page-fade var(--duration-enter)", body)
        self.assertIn(".btn:active", body)
        self.assertIn("transform: none !important", body)
        self.assertIn(".map-toast", body)
        self.assertIn("translateX(-50%) !important", body)
        # Baris berawalan ikut batas stagger (n + 8), bukan hanya jangkar umum.
        self.assertIn("html.page-enter #disc .row:nth-child(n + 8)", self.css)

    def test_focus_visible_outline_present(self):
        m = re.search(r"\*:focus-visible\s*\{([^}]*)\}", self.css)
        assert m, ":focus-visible wajib mendefinisikan outline"
        self.assertIn("outline:", m.group(1))


# ---------------------------------------------------------------------------
# Pola aksesibilitas pada sumber app.js
# ---------------------------------------------------------------------------


class TestAppJsA11yPatterns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = APP_JS.read_text(encoding="utf-8")

    def test_escape_closes_hint_and_refocuses_button(self):
        self.assertRegex(
            self.js,
            r'keydown[\s\S]*?e\.key\s*===\s*["\']Escape["\'][\s\S]*?'
            r"setOpen\(false\)[\s\S]*?btn\.focus\(\)",
        )

    def test_load_more_refocuses_after_rerender(self):
        # Klik muat-lebih: tombol lama diganti render ulang, fokus dipulihkan.
        self.assertRegex(
            self.js,
            r'querySelector\(["\']\.load-more-btn["\']\)'
            r"\s*\??\.focus\(\s*\{\s*preventScroll:\s*true\s*\}\s*\)",
        )
        # Jalur resize (applyLoadMoreFit) juga memulihkan fokus.
        self.assertRegex(
            self.js,
            r'querySelector\(["\']\.load-more-btn["\']\)\?\.focus\(',
        )

    def test_esc_escapes_five_special_chars(self):
        self.assertRegex(self.js, r"const esc = \(s\) =>")
        self.assertRegex(self.js, r"/\[&<>\"'\]/g")
        for entity in ("&amp;", "&lt;", "&gt;", "&quot;", "&#39;"):
            with self.subTest(entity=entity):
                self.assertIn(entity, self.js)

    def test_page_enter_gate_render_scoped(self):
        self.assertRegex(
            self.js,
            r'classList\.add\(["\']page-enter["\']\)',
        )
        self.assertRegex(
            self.js,
            r'classList\.remove\(["\']page-enter["\']\)',
        )
        self.assertEqual(self.js.count('"page-enter"'), 2)
        # Gerbang berbasis render, bukan timer buta: kelas dicabut
        # sesudah render pertama selesai (500ms), langsung saat
        # muat-lebih diklik, dan saat pengambilan data gagal — supaya
        # render ulang sesudahnya tidak memutar ulang animasi masuk.
        self.assertRegex(self.js, r"setTimeout\(dismissPageEnter,\s*500\)")
        self.assertRegex(
            self.js,
            r'btn\.addEventListener\(["\']click["\'][\s\S]*?dismissPageEnter\(\)',
        )
        self.assertRegex(
            self.js,
            r"\.catch\(\(e\) =>\s*\{\s*dismissPageEnter\(\);",
        )
        self.assertRegex(
            self.js,
            r"queueLoadMoreFit\(\);[\s\S]*?setTimeout\(dismissPageEnter,\s*500\)",
        )
        # Timer lama 1200ms tidak boleh kembali (gerbang berbasis render).
        self.assertNotIn("1200", self.js)

    def test_safe_url_requires_https(self):
        self.assertRegex(
            self.js,
            r"const safeUrl = \(u\) =>\s*typeof u === [\"']string[\"'] "
            r"&& u\.trim\(\)\.startsWith\([\"']https://[\"']\)",
        )


if __name__ == "__main__":
    unittest.main()
