#!/usr/bin/env python3
"""
24hoursosmstatsindonesia - validator data.json (gerbang CI)
============================================================
Memvalidasi data.json hasil build_stats.py sebelum stempel SEO/deploy:
kunci wajib, jendela waktu, summary, actions, hours_wib, tren, dan
struktur wadah producer lainnya.
Satu argumen opsional: path berkas (default site/data.json).
Keluar 0 bila valid; selain itu daftar pelanggaran ditulis ke stderr, keluar 1.
Kunci ekstra diizinkan agar format bisa berkembang tanpa menggagalkan gerbang.
Hanya memakai pustaka standar Python.
"""

import json
import math
import re
import sys
from datetime import UTC, datetime, timedelta

# Kunci atas persis seperti dict `out` di src/osmstatsindonesia/build_stats.py.
# ("sample" tidak ada di sana - hanya di sample.data.json - jadi bukan wajib.)
KUNCI_WAJIB = (
    "generated_at",
    "window",
    "summary",
    "trend",
    "top_contributors",
    "top_tags",
    "osmose",
    "actions",
    "top_provinces",
    "top_regencies",
    "new_mappers",
    "discussions",
    "top_editors",
    "hashtags",
    "hours_wib",
    "map_points",
    "review",
    "notes",
    "tasking_manager",
    "organised_editing",
    "organised_configured",
    "forum",
)
FIELD_ACTIONS = ("total", "node", "way", "relation")
FIELD_SUMMARY = ("contributors", "changesets", "changes", "changesets_without_diff")
FIELD_TREN = ("contributors", "changesets", "changes", "create", "modify", "delete")


def _angka(v):
    if isinstance(v, bool):
        return False
    if isinstance(v, int):
        return True
    if isinstance(v, float):
        return math.isfinite(v)
    return False


def _int_nonneg(v):
    return type(v) is int and v >= 0


def _int_signed(v):
    return type(v) is int


def _parse_time(s):
    # menerima "2026-12-11T09:00:00Z", "...00.123Z", offset "+07:00",
    # "2026-12-11 09:00:00 UTC", dan waktu tanpa zona (dianggap UTC).
    if not isinstance(s, str):
        raise ValueError(f"timestamp bukan string: {s!r}")
    text = s.strip()
    if text.endswith(" UTC"):
        text = text[:-4].strip()
    if "T" not in text and " " in text:
        text = text.replace(" ", "T", 1)
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    # fromisoformat menerima offset "+hh:mm" tetapi tidak selalu "+hhmm"/"+hh";
    # dua bentuk terakhir dinormalisasi agar perilaku konsisten antar versi.
    m = re.search(r"([+-])(\d{2})(\d{2})$", text)
    if m and ":" not in text[m.start() :]:
        text = text[: m.start()] + f"{m.group(1)}{m.group(2)}:{m.group(3)}"
    else:
        m2 = re.search(r"([+-])(\d{2})$", text)
        if m2 and "T" in text:
            text = text[: m2.start()] + f"{m2.group(1)}{m2.group(2)}:00"
    if "T" not in text:
        raise ValueError(f"timestamp tidak valid: {s!r}")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        raise ValueError(f"timestamp tidak valid: {s!r}") from None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _parse_time_or_none(s):
    try:
        return _parse_time(s)
    except ValueError, TypeError, OverflowError:
        return None


def _tolak_konstanta(nama):
    raise ValueError(f"konstanta JSON tidak sah: {nama}")


def validasi(data):
    pelanggaran = []
    if not isinstance(data, dict):
        return ["akar JSON bukan objek"]

    for kunci in KUNCI_WAJIB:
        if kunci not in data:
            pelanggaran.append(f"kunci wajib '{kunci}' tidak ada")

    gen_dt = None
    if "generated_at" in data:
        gen_dt = _parse_time_or_none(data["generated_at"])
        if gen_dt is None:
            pelanggaran.append(
                f"generated_at harus waktu ISO parseable (sekarang: {data['generated_at']!r})"
            )

    if "window" in data:
        window = data["window"]
        if not isinstance(window, dict):
            pelanggaran.append("window bukan objek")
        else:
            start_dt = _parse_time_or_none(window.get("start"))
            end_dt = _parse_time_or_none(window.get("end"))
            if "start" not in window:
                pelanggaran.append("window.start tidak ada")
            elif start_dt is None:
                pelanggaran.append(
                    f"window.start harus waktu ISO parseable (sekarang: {window.get('start')!r})"
                )
            if "end" not in window:
                pelanggaran.append("window.end tidak ada")
            elif end_dt is None:
                pelanggaran.append(
                    f"window.end harus waktu ISO parseable (sekarang: {window.get('end')!r})"
                )
            if start_dt is not None and end_dt is not None:
                if not start_dt < end_dt:
                    pelanggaran.append("window.start harus sebelum window.end")
                elif end_dt - start_dt != timedelta(hours=24):
                    pelanggaran.append("window harus tepat 24 jam")
                if gen_dt is not None and end_dt != gen_dt:
                    pelanggaran.append("window.end harus sama dengan generated_at")

    summary_valid = {}
    if "summary" in data:
        summary = data["summary"]
        if not isinstance(summary, dict):
            pelanggaran.append("summary bukan objek")
        else:
            for f in FIELD_SUMMARY:
                if f not in summary:
                    pelanggaran.append(f"summary.{f} tidak ada")
                elif not _int_nonneg(summary[f]):
                    pelanggaran.append(
                        f"summary.{f} harus int >= 0 (sekarang: {summary[f]!r})"
                    )
                else:
                    summary_valid[f] = summary[f]
            if (
                "changesets" in summary_valid
                and "changesets_without_diff" in summary_valid
                and summary_valid["changesets_without_diff"]
                > summary_valid["changesets"]
            ):
                pelanggaran.append(
                    "summary.changesets_without_diff harus <= summary.changesets "
                    f"(sekarang: {summary_valid['changesets_without_diff']!r} > {summary_valid['changesets']!r})"
                )

    action_totals = {}
    if "actions" in data:
        actions = data["actions"]
        if not isinstance(actions, dict):
            pelanggaran.append("actions bukan objek")
        else:
            for nama in ("create", "modify", "delete"):
                sub = actions.get(nama)
                if not isinstance(sub, dict):
                    pelanggaran.append(f"actions.{nama} tidak ada atau bukan objek")
                    continue
                nilai = {}
                for f in FIELD_ACTIONS:
                    if f not in sub:
                        pelanggaran.append(f"actions.{nama}.{f} tidak ada")
                    elif not _int_nonneg(sub[f]):
                        pelanggaran.append(
                            f"actions.{nama}.{f} harus int >= 0 (sekarang: {sub[f]!r})"
                        )
                    else:
                        nilai[f] = sub[f]
                if "total" in nilai:
                    action_totals[nama] = nilai["total"]
                if (
                    len(nilai) == 4
                    and nilai["total"]
                    != nilai["node"] + nilai["way"] + nilai["relation"]
                ):
                    pelanggaran.append(
                        f"actions.{nama}.total harus sama dengan node+way+relation "
                        f"(sekarang: {nilai['total']!r} != {nilai['node'] + nilai['way'] + nilai['relation']!r})"
                    )
    if "changes" in summary_valid and len(action_totals) == 3:
        total_aksi = sum(action_totals.values())
        if summary_valid["changes"] != total_aksi:
            pelanggaran.append(
                f"summary.changes harus sama dengan jumlah total actions "
                f"(sekarang: {summary_valid['changes']!r} != {total_aksi!r})"
            )

    if "hours_wib" in data:
        hours = data["hours_wib"]
        if not isinstance(hours, list):
            pelanggaran.append("hours_wib bukan list")
        else:
            if len(hours) != 24:
                pelanggaran.append(
                    f"hours_wib harus tepat 24 slot (sekarang: {len(hours)})"
                )
            for i, v in enumerate(hours):
                if not _int_nonneg(v):
                    pelanggaran.append(
                        f"hours_wib[{i}] harus int >= 0 (sekarang: {v!r})"
                    )

    def cek_entri_tren(entri, label):
        if not isinstance(entri, dict):
            pelanggaran.append(f"{label} harus objek")
            return None, None
        dt = _parse_time_or_none(entri.get("time"))
        if dt is None:
            pelanggaran.append(
                f"{label}.time harus waktu ISO parseable (sekarang: {entri.get('time')!r})"
            )
        hilang = [f for f in FIELD_TREN if f not in entri]
        if hilang:
            pelanggaran.append(f"{label} kekurangan field: {', '.join(hilang)}")
            return dt, None
        nilai = {f: entri[f] for f in FIELD_TREN}
        if all(_int_nonneg(v) for v in nilai.values()):
            if nilai["changes"] != nilai["create"] + nilai["modify"] + nilai["delete"]:
                pelanggaran.append(
                    f"{label}.changes harus sama dengan create+modify+delete "
                    f"(sekarang: {nilai['changes']!r} != {nilai['create'] + nilai['modify'] + nilai['delete']!r})"
                )
            return dt, nilai
        if all(v is None for v in nilai.values()):
            return dt, None
        pelanggaran.append(
            f"{label} field intinya harus semua int >= 0 atau semua None"
        )
        return dt, None

    if "trend" in data:
        trend = data["trend"]
        if not isinstance(trend, dict):
            pelanggaran.append("trend bukan objek")
        else:
            if "first_record" not in trend:
                pelanggaran.append("trend.first_record tidak ada")
            elif _parse_time_or_none(trend["first_record"]) is None:
                pelanggaran.append(
                    f"trend.first_record harus waktu ISO parseable (sekarang: {trend['first_record']!r})"
                )
            if "previous" not in trend:
                pelanggaran.append("trend.previous tidak ada")
            elif trend["previous"] is not None:
                previous = trend["previous"]
                if not isinstance(previous, dict):
                    pelanggaran.append("trend.previous harus null atau objek")
                else:
                    cek_entri_tren(previous, "trend.previous")
                    if "new_mappers" in previous and not _int_nonneg(
                        previous["new_mappers"]
                    ):
                        pelanggaran.append(
                            f"trend.previous.new_mappers harus int >= 0 "
                            f"(sekarang: {previous['new_mappers']!r})"
                        )
            daily = trend.get("daily")
            if not isinstance(daily, list):
                pelanggaran.append("trend.daily tidak ada atau bukan list")
            else:
                if len(daily) != 7:
                    pelanggaran.append(
                        f"trend.daily harus tepat 7 entri (sekarang: {len(daily)})"
                    )
                hasil = [
                    cek_entri_tren(entri, f"trend.daily[{i}]")
                    for i, entri in enumerate(daily)
                ]
                if len(daily) == 7:
                    dt6, nilai6 = hasil[6]
                    if nilai6 is not None:
                        if dt6 is not None and gen_dt is not None and dt6 != gen_dt:
                            pelanggaran.append(
                                "trend.daily[6].time harus sama dengan generated_at"
                            )
                        for f in ("contributors", "changesets", "changes"):
                            if f in summary_valid and nilai6[f] != summary_valid[f]:
                                pelanggaran.append(
                                    f"trend.daily[6].{f} harus sama dengan summary.{f} "
                                    f"(sekarang: {nilai6[f]!r} != {summary_valid[f]!r})"
                                )
                        for f in ("create", "modify", "delete"):
                            if f in action_totals and nilai6[f] != action_totals[f]:
                                pelanggaran.append(
                                    f"trend.daily[6].{f} harus sama dengan actions.{f}.total "
                                    f"(sekarang: {nilai6[f]!r} != {action_totals[f]!r})"
                                )

    kontainer_numerik = {
        "top_contributors": ("changes", "changesets"),
        "top_adders": ("added", "changesets"),
        "top_modifiers": ("modified", "changesets"),
        "top_deleters": ("deleted", "changesets"),
        "top_tags": ("count",),
        "top_provinces": ("changes", "changesets", "users"),
        "top_regencies": ("changes", "changesets", "users"),
        "top_editors": ("changesets",),
        "hashtags": ("changesets",),
        "organised_editing": ("changes", "changesets", "users"),
    }
    for nama, fields in kontainer_numerik.items():
        if nama not in data:
            continue
        wadah = data[nama]
        if not isinstance(wadah, list):
            pelanggaran.append(f"{nama} bukan list")
            continue
        for i, entri in enumerate(wadah):
            if not isinstance(entri, dict):
                pelanggaran.append(f"{nama}[{i}] harus objek")
                continue
            for f in fields:
                if f in entri and not _int_nonneg(entri[f]):
                    pelanggaran.append(
                        f"{nama}[{i}].{f} harus int >= 0 (sekarang: {entri[f]!r})"
                    )
            if nama == "organised_editing" and "share" in entri:
                share = entri["share"]
                if not _angka(share) or not 0 <= share <= 100:
                    pelanggaran.append(
                        f"{nama}[{i}].share harus angka berhingga 0..100 (sekarang: {share!r})"
                    )

    if "map_points" in data:
        points = data["map_points"]
        if not isinstance(points, list):
            pelanggaran.append("map_points bukan list")
        else:
            for i, pt in enumerate(points):
                if not isinstance(pt, list) or len(pt) != 5:
                    pelanggaran.append(f"map_points[{i}] harus list tepat 5 elemen")
                    continue
                if not _angka(pt[0]) or not -90 <= pt[0] <= 90:
                    pelanggaran.append(
                        f"map_points[{i}][0] (lat) harus angka berhingga -90..90 (sekarang: {pt[0]!r})"
                    )
                if not _angka(pt[1]) or not -180 <= pt[1] <= 180:
                    pelanggaran.append(
                        f"map_points[{i}][1] (lon) harus angka berhingga -180..180 (sekarang: {pt[1]!r})"
                    )
                if not _int_nonneg(pt[2]):
                    pelanggaran.append(
                        f"map_points[{i}][2] harus int >= 0 (sekarang: {pt[2]!r})"
                    )
                if not (type(pt[3]) is int and pt[3] > 0):
                    pelanggaran.append(
                        f"map_points[{i}][3] harus int > 0 (sekarang: {pt[3]!r})"
                    )
                # pt[4] (user) tidak diperiksa.

    objek_wajib = {
        "new_mappers": (("count",), ("list",)),
        "discussions": (("changesets_with_comments", "total_comments"), ("list",)),
        "review": (("flagged_count", "no_comment"), ("flagged",)),
    }
    for nama, (fields_count, fields_list) in objek_wajib.items():
        if nama not in data:
            continue
        obj = data[nama]
        if not isinstance(obj, dict):
            pelanggaran.append(f"{nama} harus objek")
            continue
        for f in fields_count:
            if f in obj and not _int_nonneg(obj[f]):
                pelanggaran.append(f"{nama}.{f} harus int >= 0 (sekarang: {obj[f]!r})")
        for f in fields_list:
            if f in obj and not isinstance(obj[f], list):
                pelanggaran.append(f"{nama}.{f} harus list")
        if nama == "new_mappers" and "definition_days" in obj:
            if not (type(obj["definition_days"]) is int and obj["definition_days"] > 0):
                pelanggaran.append(
                    f"new_mappers.definition_days harus int > 0 (sekarang: {obj['definition_days']!r})"
                )

    for nama in ("notes", "forum", "tasking_manager", "osmose"):
        if nama in data and data[nama] is not None and not isinstance(data[nama], dict):
            pelanggaran.append(f"{nama} harus null atau objek")

    notes = data.get("notes")
    if isinstance(notes, dict):
        for f in ("opened", "closed"):
            if f in notes and not _int_nonneg(notes[f]):
                pelanggaran.append(f"notes.{f} harus int >= 0 (sekarang: {notes[f]!r})")
        for f in ("opened_list", "closed_list"):
            if f in notes and not isinstance(notes[f], list):
                pelanggaran.append(f"notes.{f} harus list")

    forum = data.get("forum")
    if isinstance(forum, dict):
        forum_valid = {}
        for f in ("active_topics", "new_topics"):
            if f in forum:
                if not _int_nonneg(forum[f]):
                    pelanggaran.append(
                        f"forum.{f} harus int >= 0 (sekarang: {forum[f]!r})"
                    )
                else:
                    forum_valid[f] = forum[f]
        if (
            "active_topics" in forum_valid
            and "new_topics" in forum_valid
            and forum_valid["new_topics"] > forum_valid["active_topics"]
        ):
            pelanggaran.append(
                "forum.new_topics harus <= forum.active_topics "
                f"(sekarang: {forum_valid['new_topics']!r} > {forum_valid['active_topics']!r})"
            )
        if "topics" in forum and not isinstance(forum["topics"], list):
            pelanggaran.append("forum.topics harus list")

    tm = data.get("tasking_manager")
    if isinstance(tm, dict):
        if "active_24h" in tm and not _int_nonneg(tm["active_24h"]):
            pelanggaran.append(
                f"tasking_manager.active_24h harus int >= 0 (sekarang: {tm['active_24h']!r})"
            )
        if "projects" in tm and not isinstance(tm["projects"], list):
            pelanggaran.append("tasking_manager.projects harus list")

    osmose = data.get("osmose")
    if isinstance(osmose, dict):
        if "total_open" in osmose and not _int_nonneg(osmose["total_open"]):
            pelanggaran.append(
                f"osmose.total_open harus int >= 0 (sekarang: {osmose['total_open']!r})"
            )
        if "has_baseline" in osmose and type(osmose["has_baseline"]) is not bool:
            pelanggaran.append(
                f"osmose.has_baseline harus bool (sekarang: {osmose['has_baseline']!r})"
            )
        compared_dt = None
        dibandingkan_invalid = False
        if "compared_with" in osmose and osmose["compared_with"] is not None:
            compared_dt = _parse_time_or_none(osmose["compared_with"])
            if compared_dt is None:
                dibandingkan_invalid = True
                pelanggaran.append(
                    f"osmose.compared_with harus null atau waktu ISO parseable "
                    f"(sekarang: {osmose['compared_with']!r})"
                )
        if (
            osmose.get("has_baseline") is True
            and compared_dt is None
            and not dibandingkan_invalid
        ):
            pelanggaran.append(
                "osmose.compared_with harus ada dan parseable bila has_baseline true"
            )
        for f in ("top_open", "top_new"):
            if f not in osmose:
                continue
            daftar = osmose[f]
            if not isinstance(daftar, list):
                pelanggaran.append(f"osmose.{f} harus list")
                continue
            for i, item in enumerate(daftar):
                if not isinstance(item, dict):
                    pelanggaran.append(f"osmose.{f}[{i}] harus objek")
                    continue
                if "count" in item and not _int_nonneg(item["count"]):
                    pelanggaran.append(
                        f"osmose.{f}[{i}].count harus int >= 0 (sekarang: {item['count']!r})"
                    )
                if "change_24h" in item:
                    change = item["change_24h"]
                    if change is not None and not _int_signed(change):
                        pelanggaran.append(
                            f"osmose.{f}[{i}].change_24h harus int atau null (sekarang: {change!r})"
                        )

    if (
        "organised_configured" in data
        and type(data["organised_configured"]) is not bool
    ):
        pelanggaran.append(
            f"organised_configured harus bool (sekarang: {data['organised_configured']!r})"
        )

    return pelanggaran


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    if len(argv) > 2:
        print("pemakaian: check_output.py [path-data.json]", file=sys.stderr)
        return 1
    path = argv[1] if len(argv) == 2 else "site/data.json"

    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f, parse_constant=_tolak_konstanta)
    except FileNotFoundError:
        print(f"berkas tidak ditemukan: {path}", file=sys.stderr)
        return 1
    except (json.JSONDecodeError, ValueError) as e:
        print(f"JSON tidak valid di {path}: {e}", file=sys.stderr)
        return 1
    except OSError as e:
        print(f"gagal membaca {path}: {e}", file=sys.stderr)
        return 1

    pelanggaran = validasi(data)
    if pelanggaran:
        print(f"{path}: {len(pelanggaran)} pelanggaran:", file=sys.stderr)
        for p in pelanggaran:
            print(f"- {p}", file=sys.stderr)
        return 1
    print(f"OK: {path} valid")
    return 0


if __name__ == "__main__":
    sys.exit(main())
