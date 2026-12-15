#!/usr/bin/env python3
"""
Kirim ringkasan harian ke channel atau grup Telegram lewat bot.

Butuh dua secret di repo GitHub (Settings -> Secrets and variables -> Actions):
  TELEGRAM_BOT_TOKEN   token dari @BotFather
  TELEGRAM_CHAT_ID     ID channel/grup, misalnya @namachannel atau -1001234567890

Pesan hanya dikirim sekali sehari, pada run yang jatuh di jam
TELEGRAM_HOUR_UTC (bawaan 0 UTC = sekitar 07.00 WIB), kecuali FORCE_TELEGRAM=1.
"""

import html
import json
import math
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "site", "data.json")


def _is_number(n):
    return (
        isinstance(n, (int, float))
        and not isinstance(n, bool)
        and (not isinstance(n, float) or math.isfinite(n))
    )


def _is_int(n):
    return isinstance(n, int) and not isinstance(n, bool)


def fmt(n):
    if not _is_number(n):
        return "–"
    if isinstance(n, float) and not n.is_integer():
        int_part, _, frac = f"{n:,f}".partition(".")
        frac = frac.rstrip("0")
        if frac:
            return f"{int_part.replace(',', '.')},{frac}"
    return f"{int(n):,}".replace(",", ".")


def _as_dict(v):
    return v if isinstance(v, dict) else {}


def _as_list(v):
    return v if isinstance(v, list) else []


def site_url():
    raw = os.environ.get("SITE_URL", "").strip()
    if raw:
        return raw
    owner, _, name = os.environ.get("GITHUB_REPOSITORY", "").partition("/")
    if owner and name:
        return f"https://{owner}.github.io/{name}/"
    return ""


def build_message(d, site_url):
    if not isinstance(d, dict):
        d = {}
    s = _as_dict(d.get("summary"))
    a = _as_dict(d.get("actions"))
    create = _as_dict(a.get("create"))
    modify = _as_dict(a.get("modify"))
    delete = _as_dict(a.get("delete"))
    new_mappers = _as_dict(d.get("new_mappers"))
    e = html.escape
    lines = [
        "🤖 <b>Ringkasan otomatis 24 jam OSM Indonesia</b>",
        "",
    ]

    if _is_number(s.get("contributors")) and _is_number(s.get("changesets")):
        lines.append(
            f"👥 {fmt(s.get('contributors'))} kontributor · {fmt(s.get('changesets'))} changeset"
        )

    if (
        _is_number(create.get("total"))
        and _is_number(modify.get("total"))
        and _is_number(delete.get("total"))
    ):
        lines.append(
            f"➕ {fmt(create.get('total'))} dibuat · ✏️ {fmt(modify.get('total'))} diubah · 🗑 {fmt(delete.get('total'))} dihapus"
        )

    new_count = new_mappers.get("count")
    if _is_number(new_count):
        lines.append(f"🌱 {fmt(new_count)} new mapper")

    def _top_names(key, field):
        names = []
        for item in _as_list(d.get(key)):
            if len(names) >= 3:
                break
            if isinstance(item, dict):
                val = item.get(field)
                if (
                    isinstance(val, (str, int, float))
                    and not isinstance(val, bool)
                    and (not isinstance(val, float) or math.isfinite(val))
                ):
                    text = str(val).strip()
                    if text:
                        names.append(e(text))
        return names

    top = _top_names("top_provinces", "province")
    if top:
        lines.append(f"📍 Provinsi teraktif: {', '.join(top)}")
    top = _top_names("top_regencies", "regency")
    if top:
        lines.append(f"🏙 Kabupaten/kota teraktif: {', '.join(top)}")
    top = _top_names("top_contributors", "user")
    if top:
        lines.append(f"🏅 Kontributor teraktif: {', '.join(top)}")
    notes = _as_dict(d.get("notes"))
    if _is_number(notes.get("opened")) and _is_number(notes.get("closed")):
        lines.append(
            f"📝 Catatan peta: {fmt(notes.get('opened'))} baru, {fmt(notes.get('closed'))} selesai"
        )
    forum = _as_dict(d.get("forum"))
    if _is_number(forum.get("active_topics")):
        lines.append(f"💬 Topik forum aktif: {fmt(forum.get('active_topics'))}")
    rv = _as_dict(d.get("review"))
    if _is_int(rv.get("flagged_count")) and rv["flagged_count"] > 0:
        lines.append(f"⚠️ {fmt(rv['flagged_count'])} changeset layak dicek")
    if _is_number(new_count) and new_count:
        lines += ["", "Ada mapper baru. Yuk sapa mereka lewat halaman statistik 👇"]
    if site_url:
        lines += [
            "",
            f'<a href="{e(site_url, quote=True)}">Lihat statistik lengkap</a>',
        ]
    cleaned = []
    for line in lines:
        if not line and cleaned and not cleaned[-1]:
            continue
        cleaned.append(line)
    while cleaned and not cleaned[-1]:
        cleaned.pop()
    return "\n".join(cleaned)


def main():
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        print("Secret Telegram belum diisi, lewati.")
        return

    hour = int(os.environ.get("TELEGRAM_HOUR_UTC", "0"))
    force = os.environ.get("FORCE_TELEGRAM") == "1"
    now = datetime.now(UTC)
    if not force and now.hour != hour:
        print(f"Bukan jam kirim (sekarang {now.hour} UTC, jadwal {hour} UTC), lewati.")
        return

    with open(DATA, encoding="utf-8") as f:
        d = json.load(f)
    if d.get("sample"):
        print("data.json masih data contoh, lewati.")
        return

    url = site_url()

    body = urllib.parse.urlencode(
        {
            "chat_id": chat,
            "text": build_message(d, url),
            "parse_mode": "HTML",
            "disable_web_page_preview": "true",
        }
    ).encode()
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendMessage", data=body
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            print("Terkirim:", json.loads(r.read()).get("ok"))
    except urllib.error.HTTPError as err:
        # jangan cetak URL (berisi token), cukup pesan dari Telegram
        print("Gagal kirim:", err.code, err.read().decode()[:300], file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
