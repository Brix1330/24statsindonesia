#!/usr/bin/env python3
"""
Agregasi Top 3 Mapper bulanan dari potret harian cache/monthly/.

Potret ditulis build_stats.py sekali sehari (run 00 WIB, catch-up 01 WIB)
sebagai {date, generated_at, window, users}. Skrip ini menjumlahkan satu
bulan kalender WIB, mengurutkan berdasarkan total perubahan (lalu
changeset, lalu nama), dan menulis tiga berkas ke folder output:
  - top3.html     halaman 1080x1080 siap screenshot (Chrome headless)
  - notes.md      badan rilis GitHub (tabel peringkat + metodologi)
  - top3.json     data audit peringkat

Gerbang kelengkapan: lebih dari 2 hari potret hilang dalam bulan target
membatalkan proses (exit != 0) agar penghargaan tidak diumumkan dari
data bolong. Rilis dibuat oleh workflow, bukan skrip ini.

Hanya pustaka standar Python.
"""

import argparse
import calendar
import html
import json
import os
import re
import sys
from datetime import UTC, datetime, timedelta, timezone

from osmstatsindonesia import ROOT
from osmstatsindonesia.build_stats import ADMIN_USERS, MOD_USERS

# Pengguna yang dikecualikan dari penghargaan Top 3 Mapper bulanan.
EXCLUDED_USERS = ADMIN_USERS | MOD_USERS

MONTHLY_DIR = os.path.join(ROOT, "cache", "monthly")
TEMPLATE = os.path.join(ROOT, "assets", "top3-template.html")
BG_ASSET = os.path.join(ROOT, "assets", "top3-map-bg.jpg")

WIB = timezone(timedelta(hours=7))
MONTH_NAMES_ID = [
    "Januari",
    "Februari",
    "Maret",
    "April",
    "Mei",
    "Juni",
    "Juli",
    "Agustus",
    "September",
    "Oktober",
    "November",
    "Desember",
]
MAX_MISSING_DAYS = 2

# Token template (lihat assets/top3-template.html)
TOKENS = (
    "{{MONTH_YEAR}}",
    "{{WINNER_NAME}}",
    "{{WINNER_CHANGES}}",
    "{{WINNER_CHANGESETS}}",
    "{{WINNER_ADDED}}",
    "{{SECOND_NAME}}",
    "{{SECOND_CHANGES}}",
    "{{SECOND_CHANGESETS}}",
    "{{SECOND_ADDED}}",
    "{{THIRD_NAME}}",
    "{{THIRD_CHANGES}}",
    "{{THIRD_CHANGESETS}}",
    "{{THIRD_ADDED}}",
    "{{BG_URI}}",
    "{{FOOTER_SITE}}",
    "{{FOOTER_NOTE}}",
)


def fmt(n):
    """Format bilangan ala Indonesia: 84210 -> "84.210"."""
    return f"{int(n):,}".replace(",", ".")


def _int_nonneg(v):
    return type(v) is int and v >= 0


def previous_month_id(now_wib):
    """Id bulan (YYYY-MM) bulan WIB sebelumnya dari waktu WIB tertentu."""
    first = now_wib.replace(day=1)
    prev = first - timedelta(days=1)
    return f"{prev.year:04d}-{prev.month:02d}"


def parse_month_id(s):
    """'2026-12' -> (2026, 12); bentuk lain melempar ValueError."""
    parts = str(s).split("-")
    if len(parts) != 2 or len(parts[0]) != 4 or len(parts[1]) != 2:
        raise ValueError(f"format bulan tidak valid: {s!r} (harap YYYY-MM)")
    year, month = int(parts[0]), int(parts[1])
    if not (1 <= month <= 12):
        raise ValueError(f"bulan di luar rentang: {s!r}")
    return year, month


def load_snapshots(monthly_dir, year, month):
    """Potret harian satu bulan: {tanggal: dict potret mentah}.

    Berkas tak terbaca/rusak dilewati dengan catatan (diperlakukan sebagai
    hari hilang oleh gerbang kelengkapan).
    """
    prefix = f"{year:04d}-{month:02d}-"
    found = {}
    if not os.path.isdir(monthly_dir):
        return found
    for fname in sorted(os.listdir(monthly_dir)):
        if not (fname.startswith(prefix) and fname.endswith(".json")):
            continue
        date_str = fname[:-5]
        try:
            with open(os.path.join(monthly_dir, fname), encoding="utf-8") as f:
                data = json.load(f)
        except Exception as e:  # noqa: BLE001 - potret korup = hari hilang
            print(
                f"  ! potret {date_str} tidak terbaca ({e}); diabaikan", file=sys.stderr
            )
            continue
        if isinstance(data, dict) and isinstance(data.get("users"), dict):
            found[date_str] = data
        else:
            print(f"  ! potret {date_str} rusak; diabaikan", file=sys.stderr)
    return found


def aggregate(snapshots):
    """Jumlahkan potret harian per pengguna.

    Kunci uid bila ada, selain itu nama. Entri tak valid dilewati.
    Mengembalikan dict kunci -> {name, uid, changes, changesets, added}.
    """
    totals = {}
    for date_str in sorted(snapshots):
        for key, u in snapshots[date_str].get("users", {}).items():
            if not isinstance(u, dict):
                continue
            changes, changesets, added = (
                u.get("changes"),
                u.get("changesets"),
                u.get("added"),
            )
            if not (
                _int_nonneg(changes) and _int_nonneg(changesets) and _int_nonneg(added)
            ):
                continue
            uid = u.get("uid")
            raw_name = u.get("name")
            name = raw_name if isinstance(raw_name, str) and raw_name else str(key)
            if type(uid) is int and uid > 0:
                tkey = ("uid", uid)
            else:
                # Tanpa uid: kunci dari nama ternormalisasi (kunci kamus
                # potret tidak stabil antar-hari).
                tkey = ("name", " ".join(name.lower().split()))
            row = totals.setdefault(
                tkey,
                {
                    "name": name,
                    "uid": uid if type(uid) is int and uid > 0 else None,
                    "changes": 0,
                    "changesets": 0,
                    "added": 0,
                },
            )
            row["name"] = name
            row["changes"] += changes
            row["changesets"] += changesets
            row["added"] += added
    return totals


def rank_top3(totals):
    """Peringkat: total perubahan menang, lalu changeset, lalu nama (a-z).

    Pengguna dalam EXCLUDED_USERS dikecualikan dari hasil ranking.
    """
    filtered = [r for r in totals.values() if r["name"] not in EXCLUDED_USERS]
    rows = sorted(
        filtered,
        key=lambda r: (-r["changes"], -r["changesets"], r["name"].lower()),
    )
    return rows[:3]


def site_url():
    raw = os.environ.get("SITE_URL", "").strip()
    if raw:
        return raw
    owner, _, name = os.environ.get("GITHUB_REPOSITORY", "").partition("/")
    if owner and name:
        return f"https://{owner}.github.io/{name}/"
    return "https://brix1330.github.io/24statsindonesia/"


def site_display(url):
    """Bentuk pendek untuk poster: tanpa protokol dan garis miring akhir."""
    for prefix in ("https://", "http://"):
        if url.startswith(prefix):
            url = url[len(prefix) :]
            break
    return url.rstrip("/")


def file_uri(path):
    # urllib.request.path2pathname-style: quote agar #, ?, spasi aman di CSS url()
    from urllib.parse import quote

    return "file://" + quote(os.path.abspath(path).replace("\\", "/"))


def build_html(template_text, top3, month_upper, footer_site, bg_uri):
    """Isi token template dalam satu lintasan; nama pengguna selalu di-escape.

    Substitusi satu lintasan (re.sub + lookup) memastikan nilai yang sudah
    terisi tidak pernah dipindai ulang, sehingga nama pengguna yang memuat
    literal token (mis. {{SECOND_NAME}}) tidak tertukar token lain.
    """
    values = {
        "{{MONTH_YEAR}}": html.escape(month_upper),
        "{{BG_URI}}": html.escape(bg_uri, quote=True),
        "{{FOOTER_SITE}}": html.escape(footer_site),
        "{{FOOTER_NOTE}}": "Dari jumlah perubahan objek · Terima kasih sudah memetakan!",
    }
    slots = ["WINNER", "SECOND", "THIRD"]
    for slot, row in zip(slots, top3, strict=False):
        values[f"{{{{{slot}_NAME}}}}"] = html.escape(row["name"])
        values[f"{{{{{slot}_CHANGES}}}}"] = fmt(row["changes"])
        values[f"{{{{{slot}_CHANGESETS}}}}"] = fmt(row["changesets"])
        values[f"{{{{{slot}_ADDED}}}}"] = fmt(row["added"])
    missing = [t for t in TOKENS if t in template_text and t not in values]
    if missing:
        raise RuntimeError(f"token template belum terisi: {missing}")
    pattern = re.compile("|".join(re.escape(t) for t in TOKENS))
    return pattern.sub(lambda m: values.get(m.group(0), m.group(0)), template_text)


def release_image_url(month_id):
    """URL aset gambar rilis, dibangun dari repo yang sedang berjalan.

    Aset rilis selalu hidup di github.com (custom domain situs tidak
    berpengaruh). Fork otomatis benar karena owner/repo diambil dari
    GITHUB_REPOSITORY; di luar Actions fallback ke repo ini.
    """
    owner, _, name = os.environ.get("GITHUB_REPOSITORY", "").partition("/")
    if not (owner and name):
        owner, name = "Brix1330", "24statsindonesia"
    return (
        f"https://github.com/{owner}/{name}/releases/download/"
        f"top-mapper-{month_id}/top3-mapper-{month_id}.png"
    )


def md_name(name):
    """Nama aman untuk sel tabel Markdown: tanpa |, backtick, atau baris baru."""
    cleaned = "".join(ch for ch in str(name) if ch not in "|\n\r`")
    return " ".join(cleaned.split()).strip() or "?"


def build_notes(top3, month_title, present_days, total_days, url, image_url=None):
    lines = [
        f"## Top 3 Mapper {month_title}",
        "",
    ]
    if image_url:
        lines.append(f"![Top 3 Mapper {month_title}]({image_url})")
        lines.append("")
    lines += [
        "| Peringkat | Mapper | Perubahan | Unggahan | Data Baru |",
        "| --- | --- | ---: | ---: | ---: |",
    ]
    medals = ["🥇", "🥈", "🥉"]
    for i, r in enumerate(top3[:3], 1):
        lines.append(
            f"| {medals[i - 1]} {i} | {md_name(r['name'])} | {fmt(r['changes'])} | "
            f"{fmt(r['changesets'])} | {fmt(r['added'])} |"
        )
    lines += [
        "",
        "Penghargaan ini merayakan aktivitas kontribusi yang diurutkan dari **jumlah perubahan "
        "objek** terbanyak (dibuat + diubah + dihapus) selama satu bulan kalender. Jika "
        "seri, urutan ditentukan oleh jumlah changeset (unggahan), lalu nama pengguna A–Z. "
        "Setiap perubahan dihitung pada hari kalender WIB dari timestamp elemennya.",
        "",
        f"Kelengkapan data: {present_days}/{total_days} hari.",
        "",
        "Terima kasih kepada semua yang telah memetakan Indonesia bulan ini!",
        "",
        f"Lihat statistik lengkap: {url}",
        "",
        "Data © kontributor OpenStreetMap (ODbL).",
    ]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description="Agregasi Top 3 Mapper bulanan")
    parser.add_argument(
        "--month", help="Bulan target YYYY-MM (bawaan: bulan WIB sebelumnya)"
    )
    parser.add_argument(
        "--monthly-dir", default=MONTHLY_DIR, help="Folder potret harian"
    )
    parser.add_argument(
        "--out-dir",
        default=os.path.join(ROOT, "monthly-out"),
        help="Folder keluaran (top3.html, notes.md, top3.json)",
    )
    args = parser.parse_args()

    now_wib = datetime.now(UTC).astimezone(WIB)
    if args.month:
        year, month = parse_month_id(args.month)
    else:
        year, month = parse_month_id(previous_month_id(now_wib))
    month_id = f"{year:04d}-{month:02d}"
    month_title = f"{MONTH_NAMES_ID[month - 1]} {year}"
    total_days = calendar.monthrange(year, month)[1]
    print(f"Bulan target: {month_id} ({month_title}, {total_days} hari)")

    snapshots = load_snapshots(args.monthly_dir, year, month)
    missing = total_days - len(snapshots)
    if missing > MAX_MISSING_DAYS:
        print(
            f"  ! Data tidak lengkap: {len(snapshots)}/{total_days} hari "
            f"(hilang {missing}, batas {MAX_MISSING_DAYS}). Proses dibatalkan.",
            file=sys.stderr,
        )
        return 1
    if missing:
        print(
            f"  ! Peringatan: {missing} hari hilang dari {total_days} hari bulan ini."
        )

    totals = aggregate(snapshots)
    top3 = rank_top3(totals)
    if len(top3) < 3:
        print(
            f"  ! Hanya {len(top3)} mapper terperingkat; minimal 3 dibutuhkan.",
            file=sys.stderr,
        )
        return 1

    with open(TEMPLATE, encoding="utf-8") as f:
        template_text = f.read()
    url = site_url()
    rendered = build_html(
        template_text, top3, month_title.upper(), site_display(url), file_uri(BG_ASSET)
    )

    os.makedirs(args.out_dir, exist_ok=True)
    with open(os.path.join(args.out_dir, "top3.html"), "w", encoding="utf-8") as f:
        f.write(rendered)
    with open(os.path.join(args.out_dir, "notes.md"), "w", encoding="utf-8") as f:
        f.write(
            build_notes(
                top3,
                month_title,
                len(snapshots),
                total_days,
                url,
                image_url=release_image_url(month_id),
            )
        )
    audit = {
        "month": month_id,
        "month_title": month_title,
        "days_present": len(snapshots),
        "days_total": total_days,
        "missing_days": missing,
        "top3": top3,
    }
    with open(os.path.join(args.out_dir, "top3.json"), "w", encoding="utf-8") as f:
        json.dump(audit, f, ensure_ascii=False, indent=1)
    print(f"Selesai -> {args.out_dir} (top3.html, notes.md, top3.json)")
    for i, r in enumerate(top3, 1):
        print(
            f"  {i}. {r['name']}: {fmt(r['changes'])} perubahan, "
            f"{fmt(r['changesets'])} unggahan, {fmt(r['added'])} data baru"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
