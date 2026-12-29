#!/usr/bin/env python3
"""
Regresi stdlib-only untuk kontrak final build_stats / check_output / telegram.

Jalankan: python -B -m unittest discover -s tests -v

Semua uji deterministik dan luring: tidak ada jaringan, tidak ada sleep
nyata (time.sleep dipatch), berkas hanya di TemporaryDirectory, dan
NOW/START dibekukan lewat atribut modul. Mengimpor modul produksi tidak
menulis berkas.
"""

import copy
import gzip
import io
import json
import sys
import tempfile
import types
import unittest
from collections import Counter
from collections.abc import Callable
from contextlib import redirect_stderr, redirect_stdout
from datetime import UTC, datetime, timedelta
from datetime import datetime as _dt
from pathlib import Path
from unittest import mock

# Import modul produksi dari paket osmstatsindonesia (repo root pada sys.path
# saat dijalankan lewat `python -m unittest discover`).
ROOT = Path(__file__).resolve().parent.parent

import osmstatsindonesia.build_stats as bs  # noqa: E402
import osmstatsindonesia.check_output as co  # noqa: E402
import osmstatsindonesia.telegram_summary as tg  # noqa: E402


def _quiet(fn, *args, **kwargs):
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        return fn(*args, **kwargs)


MINIMAL_GEN = "2026-12-15T12:00:00Z"


def minimal_valid():
    """Dokumen valid terkecil yang memenuhi semua invarian check_output."""
    daily = [
        {
            "time": f"2026-12-{day:02d}T12:00:00Z",
            "contributors": None,
            "changesets": None,
            "changes": None,
            "create": None,
            "modify": None,
            "delete": None,
        }
        for day in range(9, 15)
    ]
    daily.append(
        {
            "time": MINIMAL_GEN,
            "contributors": 2,
            "changesets": 3,
            "changes": 10,
            "create": 3,
            "modify": 4,
            "delete": 3,
        }
    )
    return {
        "generated_at": MINIMAL_GEN,
        "window": {"start": "2026-12-14T12:00:00Z", "end": MINIMAL_GEN},
        "summary": {
            "contributors": 2,
            "changesets": 3,
            "changes": 10,
            "changesets_without_diff": 1,
        },
        "trend": {
            "first_record": "2026-12-09T12:00:00Z",
            "previous": None,
            "daily": daily,
        },
        "top_contributors": [],
        "top_tags": [],
        "osmose": None,
        "actions": {
            "create": {"total": 3, "node": 2, "way": 1, "relation": 0},
            "modify": {"total": 4, "node": 4, "way": 0, "relation": 0},
            "delete": {"total": 3, "node": 3, "way": 0, "relation": 0},
        },
        "top_provinces": [],
        "top_regencies": [],
        "new_mappers": {"count": 0, "list": []},
        "discussions": {
            "changesets_with_comments": 0,
            "total_comments": 0,
            "list": [],
        },
        "top_editors": [],
        "hashtags": [],
        "hours_wib": [0] * 24,
        "map_points": [],
        "review": {"flagged_count": 0, "no_comment": 0, "flagged": []},
        "notes": None,
        "tasking_manager": None,
        "organised_editing": [],
        "organised_configured": False,
        "forum": None,
    }


def _shift_year(obj, year="2000"):
    if isinstance(obj, str):
        return obj.replace("2026-", f"{year}-")
    if isinstance(obj, dict):
        return {k: _shift_year(v, year) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_shift_year(v, year) for v in obj]
    return obj


def _valid_summary_entry():
    bucket = {"create": {"node": 1}, "modify": {}, "delete": {}, "tags": {}}
    return {
        "create": {"node": 1},
        "modify": {},
        "delete": {},
        "tags": {},
        "by_minute": {"2026-12-15T10:00": bucket},
    }


def _fresh_actions():
    return {a: Counter() for a in ("create", "modify", "delete")}


def _gz(xml_text):
    return gzip.compress(xml_text.encode("utf-8"))


FROZEN_NOW = datetime(2026, 12, 15, 12, 0, 0, tzinfo=UTC)
FROZEN_START = FROZEN_NOW - timedelta(hours=24)


def _freeze_sleep():
    """Patch time.sleep modul produksi agar tidak ada jeda nyata di uji."""
    return mock.patch.object(bs.time, "sleep", lambda *a, **k: None)


class _FrozenBuildStats(unittest.TestCase):
    """Bekukan NOW/START dan matikan sleep nyata untuk satu kelas uji."""

    _saved_now: datetime
    _saved_start: datetime
    _saved_sleep: Callable[[float], None]

    @classmethod
    def setUpClass(cls):
        cls._saved_now = bs.NOW
        cls._saved_start = bs.START
        cls._saved_sleep = bs.time.sleep
        try:
            bs.NOW = FROZEN_NOW
            bs.START = FROZEN_START
            bs.time.sleep = lambda *a, **k: None
        except Exception:
            # Mutasi setengah jadi tidak boleh bocor ke proses lain.
            bs.NOW = cls._saved_now
            bs.START = cls._saved_start
            bs.time.sleep = cls._saved_sleep
            raise

    @classmethod
    def tearDownClass(cls):
        bs.NOW = cls._saved_now
        bs.START = cls._saved_start
        bs.time.sleep = cls._saved_sleep


class _TempCache(unittest.TestCase):
    """Arahkan CACHE/HOURS_DIR modul ke TemporaryDirectory per uji."""

    def setUp(self):
        self._saved_cache = bs.CACHE
        self._saved_hours = bs.HOURS_DIR
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        bs.CACHE = str(self.tmp)
        bs.HOURS_DIR = str(self.tmp / "hours")

    def tearDown(self):
        bs.CACHE = self._saved_cache
        bs.HOURS_DIR = self._saved_hours
        self._tmp.cleanup()


# ---------------------------------------------------------------------------
# check_output.validasi
# ---------------------------------------------------------------------------


class TestValidasi(unittest.TestCase):
    def setUp(self):
        self.doc = minimal_valid()

    def test_valid_sample_passes(self):
        sample = json.loads(
            (ROOT / "site" / "data" / "sample.data.json").read_text(encoding="utf-8")
        )
        self.assertEqual(co.validasi(sample), [])

    def test_minimal_valid_passes(self):
        self.assertEqual(co.validasi(self.doc), [])

    def test_non_dict_root_rejected(self):
        self.assertTrue(co.validasi(["bukan", "objek"]))
        self.assertTrue(co.validasi(None))

    def test_bogus_generated_at_rejected(self):
        self.doc["generated_at"] = "bukan-waktu"
        violations = co.validasi(self.doc)
        self.assertTrue(any("generated_at" in v for v in violations), violations)

    def test_nonstring_generated_at_rejected(self):
        for bad in (1700000000, None, True, ["2026-12-15T12:00:00Z"]):
            with self.subTest(bad=bad):
                doc = minimal_valid()
                doc["generated_at"] = bad
                violations = co.validasi(doc)
                self.assertTrue(
                    any("generated_at" in v for v in violations), violations
                )

    def test_stale_format_generated_at_rejected(self):
        # Format usang (tanpa 'T', zona teks) bukan ISO parseable menurut
        # parser validator: harus ditolak walau isinya tanggal lama.
        self.doc["generated_at"] = "15/12/2026 12:00"
        violations = co.validasi(self.doc)
        self.assertTrue(any("generated_at" in v for v in violations), violations)

    def test_old_but_consistent_window_passes(self):
        # Kontrak: validator TIDAK menolak kemurnian jam dinding. Dokumen
        # tahun-2000 yang konsisten (window tepat 24 jam, end == generated_at,
        # tren selaras) harus tetap lolos.
        self.assertEqual(co.validasi(_shift_year(minimal_valid())), [])

    def test_missing_summary_field_rejected(self):
        for field in co.FIELD_SUMMARY:
            with self.subTest(field=field):
                doc = minimal_valid()
                del doc["summary"][field]
                violations = co.validasi(doc)
                self.assertTrue(
                    any(f"summary.{field}" in v for v in violations), violations
                )

    def test_float_summary_counts_rejected(self):
        for field in co.FIELD_SUMMARY:
            with self.subTest(field=field):
                doc = minimal_valid()
                doc["summary"][field] = float(doc["summary"][field])
                violations = co.validasi(doc)
                self.assertTrue(
                    any(f"summary.{field}" in v for v in violations), violations
                )

    def test_bool_summary_count_rejected(self):
        # bool bukan int sah: satu field bool -> tepat satu pelanggaran int,
        # tanpa pelanggaran silang lanjutan (field itu absen dari summary_valid).
        for field in co.FIELD_SUMMARY:
            with self.subTest(field=field):
                doc = minimal_valid()
                doc["summary"][field] = True
                self.assertEqual(
                    co.validasi(doc),
                    [f"summary.{field} harus int >= 0 (sekarang: True)"],
                )

    def test_changesets_without_diff_exceeds_changesets_rejected(self):
        self.doc["summary"]["changesets_without_diff"] = 99
        self.assertEqual(
            co.validasi(self.doc),
            [
                "summary.changesets_without_diff harus <= summary.changesets "
                "(sekarang: 99 > 3)"
            ],
        )

    def test_changesets_without_diff_equal_changesets_passes(self):
        self.doc["summary"]["changesets_without_diff"] = self.doc["summary"][
            "changesets"
        ]
        self.assertEqual(co.validasi(self.doc), [])

    def test_action_total_mismatch_rejected(self):
        # Total create +1 tanpa node: hanya invarian total=node+way+relation
        # yang gagal; summary.changes & tren hari-6 dikompensasi ikut +1.
        self.doc["actions"]["create"]["total"] += 1
        self.doc["summary"]["changes"] += 1
        self.doc["trend"]["daily"][6]["create"] += 1
        self.doc["trend"]["daily"][6]["changes"] += 1
        self.assertEqual(
            co.validasi(self.doc),
            [
                "actions.create.total harus sama dengan node+way+relation "
                "(sekarang: 4 != 3)"
            ],
        )

    def test_summary_changes_mismatch_rejected(self):
        # Naikkan node+total create bersamaan: total internal konsisten,
        # tetapi summary.changes tidak lagi sama dengan jumlah actions.
        self.doc["actions"]["create"]["node"] += 5
        self.doc["actions"]["create"]["total"] += 5
        violations = co.validasi(self.doc)
        self.assertTrue(any("summary.changes" in v for v in violations), violations)

    def test_float_action_counts_rejected(self):
        self.doc["actions"]["modify"]["node"] = 4.0
        violations = co.validasi(self.doc)
        self.assertTrue(any("actions.modify.node" in v for v in violations), violations)

    def test_window_not_24h_rejected(self):
        self.doc["window"]["start"] = "2026-12-14T12:00:01Z"
        violations = co.validasi(self.doc)
        self.assertTrue(any("window" in v for v in violations), violations)

    def test_window_end_mismatch_rejected(self):
        self.doc["generated_at"] = "2026-12-15T13:00:00Z"
        self.doc["trend"]["daily"][6]["time"] = "2026-12-15T13:00:00Z"
        violations = co.validasi(self.doc)
        self.assertTrue(any("window.end" in v for v in violations), violations)

    def test_wrong_section_types_rejected(self):
        cases = [
            ("summary", []),
            ("actions", []),
            ("hours_wib", {}),
            ("trend", []),
            ("window", "bukan-objek"),
            ("top_contributors", {}),
            ("map_points", {}),
            ("new_mappers", []),
            ("organised_configured", "ya"),
        ]
        for key, bad in cases:
            with self.subTest(key=key):
                doc = minimal_valid()
                doc[key] = bad
                violations = co.validasi(doc)
                self.assertTrue(any(key in v for v in violations), (key, violations))

    def test_trend_daily_must_be_seven(self):
        self.doc["trend"]["daily"] = self.doc["trend"]["daily"][:6]
        violations = co.validasi(self.doc)
        self.assertTrue(any("trend.daily" in v for v in violations), violations)

    def test_trend_mixed_none_and_int_rejected(self):
        self.doc["trend"]["daily"][0]["contributors"] = 5  # sisanya None
        violations = co.validasi(self.doc)
        self.assertTrue(any("trend.daily[0]" in v for v in violations), violations)

    def test_trend_last_day_mismatch_rejected(self):
        # contributors hari-6 +1: changes tetap create+modify+delete dan
        # create/modify/delete tetap sama dengan actions, jadi hanya
        # cross-check contributors vs summary yang gagal (tepat satu).
        self.doc["trend"]["daily"][6]["contributors"] += 1
        self.assertEqual(
            co.validasi(self.doc),
            [
                "trend.daily[6].contributors harus sama dengan summary.contributors "
                "(sekarang: 3 != 2)"
            ],
        )

    def test_trend_create_crosscheck_pinned(self):
        # Geser tren create/changes + summary.changes +1 dan kompensasi
        # jumlah actions lewat modify (total+node): cross-check create
        # gagal, dan modify ikut gagal karena totalnya bergeser — keduanya
        # dipin persis, tanpa pelanggaran lain.
        self.doc["trend"]["daily"][6]["create"] += 1
        self.doc["trend"]["daily"][6]["changes"] += 1
        self.doc["summary"]["changes"] += 1
        self.doc["actions"]["modify"]["node"] += 1
        self.doc["actions"]["modify"]["total"] += 1
        self.assertEqual(
            co.validasi(self.doc),
            [
                "trend.daily[6].create harus sama dengan actions.create.total "
                "(sekarang: 4 != 3)",
                "trend.daily[6].modify harus sama dengan actions.modify.total "
                "(sekarang: 4 != 5)",
            ],
        )

    def test_missing_required_key_rejected(self):
        del self.doc["hours_wib"]
        violations = co.validasi(self.doc)
        self.assertTrue(any("hours_wib" in v for v in violations), violations)

    def test_extra_keys_allowed(self):
        self.doc["sample"] = True
        self.doc["future_field"] = {"apa": 1}
        self.assertEqual(co.validasi(self.doc), [])


# ---------------------------------------------------------------------------
# build_stats: batas wilayah (fail-closed saat unduhan tak valid)
# ---------------------------------------------------------------------------


class TestBoundaries(unittest.TestCase):
    def test_invalid_features_skipped_valid_kept(self):
        good = {
            "type": "Feature",
            "properties": {"shapeName": "Jawa Barat"},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[100, -5], [101, -5], [101, -4], [100, -5]]],
            },
        }
        bad_type = {
            "type": "Feature",
            "properties": {"shapeName": "PointPlace"},
            "geometry": {"type": "Point", "coordinates": [100, -5]},
        }
        bad_coord = {
            "type": "Feature",
            "properties": {"shapeName": "BadCoord"},
            "geometry": {
                "type": "Polygon",
                "coordinates": [[[999, -5], [101, -5], [101, -4], [999, -5]]],
            },
        }
        payload = json.dumps(
            {"type": "FeatureCollection", "features": [bad_type, good, bad_coord]}
        ).encode()
        with tempfile.TemporaryDirectory() as td:
            path = str(Path(td) / "provinces.geojson")
            with (
                mock.patch.object(
                    bs,
                    "get_json",
                    return_value={
                        "gjDownloadURL": "https://www.geoboundaries.org/g.json"
                    },
                ),
                mock.patch.object(bs, "http_get", return_value=payload),
            ):
                regions = _quiet(bs.load_boundaries, path, "http://api", "provinsi")
            self.assertEqual([r["name"] for r in regions], ["Jawa Barat"])
            self.assertTrue(Path(path).exists())

    def test_download_without_valid_region_raises_and_no_cache(self):
        bad_only = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"shapeName": "Bad"},
                    "geometry": {"type": "Point", "coordinates": [0, 0]},
                }
            ],
        }
        payload = json.dumps(bad_only).encode()
        with tempfile.TemporaryDirectory() as td:
            path = str(Path(td) / "provinces.geojson")
            with (
                mock.patch.object(
                    bs,
                    "get_json",
                    return_value={
                        "gjDownloadURL": "https://www.geoboundaries.org/g.json"
                    },
                ),
                mock.patch.object(bs, "http_get", return_value=payload),
            ):
                with self.assertRaises(RuntimeError) as ctx:
                    _quiet(bs.load_boundaries, path, "http://api", "provinsi")
            self.assertEqual(
                str(ctx.exception),
                "Unduhan batas provinsi tidak berisi region valid",
            )
            self.assertFalse(Path(path).exists())

    def test_download_url_outside_allowlist_raises_and_no_fetch(self):
        # URL dari metadata geoBoundaries hanya boleh https di host allowlist.
        for bad_url in (
            "http://x/g.json",
            "https://jahat.example/g.json",
            "file:///etc/passwd",
        ):
            with tempfile.TemporaryDirectory() as td:
                path = str(Path(td) / "provinces.geojson")
                with (
                    mock.patch.object(
                        bs, "get_json", return_value={"gjDownloadURL": bad_url}
                    ),
                    mock.patch.object(bs, "http_get") as fetch,
                ):
                    with self.assertRaises(RuntimeError) as ctx:
                        _quiet(bs.load_boundaries, path, "http://api", "provinsi")
                self.assertIn("di luar allowlist", str(ctx.exception))
                fetch.assert_not_called()
                self.assertFalse(Path(path).exists())


# ---------------------------------------------------------------------------
# build_stats: paging changeset (fail-closed)
# ---------------------------------------------------------------------------


class TestFetchChangesets(_FrozenBuildStats):
    def test_stuck_paging_raises(self):
        batch = [{"id": i + 1, "created_at": bs.iso(bs.NOW)} for i in range(100)]
        with mock.patch.object(
            bs, "get_json", return_value={"changesets": copy.deepcopy(batch)}
        ):
            with self.assertRaises(RuntimeError) as ctx:
                _quiet(bs.fetch_changesets)
        # Paging macet memecah bbox sampai kedalaman 5 lalu gagal total.
        self.assertIn("paging changeset macet", str(ctx.exception))
        self.assertIn("kedalaman=5", str(ctx.exception))

    def test_page_cap_raises(self):
        calls = {"n": 0}

        def fake_get_json(url, **kwargs):
            calls["n"] += 1
            created = bs.iso(bs.NOW - timedelta(minutes=calls["n"]))
            base = calls["n"] * 1000
            return {
                "changesets": [
                    {"id": base + j, "created_at": created} for j in range(100)
                ]
            }

        with mock.patch.object(bs, "get_json", side_effect=fake_get_json):
            with self.assertRaises(RuntimeError) as ctx:
                _quiet(bs.fetch_changesets)
        # Pin kontrak: cap paging tertutup = 500 halaman (build_stats page_changesets).
        self.assertEqual(calls["n"], 500)  # pin kontrak
        self.assertIn("mencapai batas halaman", str(ctx.exception))
        self.assertIn("tertutup", str(ctx.exception))

    def test_empty_result_raises(self):
        with mock.patch.object(bs, "get_json", return_value={"changesets": []}):
            with self.assertRaises(RuntimeError) as ctx:
                _quiet(bs.fetch_changesets)
        self.assertEqual(
            str(ctx.exception),
            "Tidak ada changeset ditemukan; dianggap kegagalan inti",
        )

    def test_malformed_batch_raises(self):
        cases = [
            ({"changesets": "bukan-list"}, "changesets: changesets bukan list"),
            (["bukan-dict"], "changesets: payload bukan dict"),
            ({"changesets": [{"id": "x"}]}, "changesets: id tidak valid: 'x'"),
        ]
        for payload, pesan in cases:
            with self.subTest(payload=payload):
                with mock.patch.object(bs, "get_json", return_value=payload):
                    with self.assertRaises(RuntimeError) as ctx:
                        _quiet(bs.fetch_changesets)
                self.assertEqual(str(ctx.exception), pesan)


# ---------------------------------------------------------------------------
# build_stats: diff harian (summarize_diff, cache v2, apply, candidate union)
# ---------------------------------------------------------------------------


# Berkas replikasi .osc.gz planet tidak membawa namespace xmlns pada
# <osmChange>; sintetik ini meniru format tersebut agar tag ElementTree
# polos ("create"/"node"/...) seperti yang diparsing summarize_diff nyata.
def _parity_xml():
    return (
        "<osmChange>"
        "<create>"
        '<node id="1" changeset="111" timestamp="2026-12-15T10:00:00Z">'
        '<tag k="highway" v="residential"/><tag k="name" v="Jalan"/>'
        "</node>"
        '<node id="2" changeset="111" timestamp="2026-12-16T00:30:00Z">'
        '<tag k="highway" v="service"/>'
        "</node>"
        '<node id="3" changeset="bogus" timestamp="2026-12-15T10:00:00Z"/>'
        '<node id="4" changeset="999" timestamp="2026-12-15T10:05:00Z">'
        '<tag k="building" v="yes"/>'
        "</node>"
        "</create>"
        "<modify>"
        '<way id="5" changeset="111" timestamp="2026-12-15T11:00:30Z">'
        '<tag k="building" v="yes"/>'
        "</way>"
        "</modify>"
        "<delete>"
        '<node id="6" changeset="444" timestamp="2026-12-15T12:00:00Z">'
        '<tag k="building" v="yes"/>'
        "</node>"
        "</delete>"
        "</osmChange>"
    )


class TestSummarizeDiff(unittest.TestCase):
    def test_bad_diff_element_skipped_good_kept(self):
        summ = bs.summarize_diff(_gz(_parity_xml()), {111, 444})
        self.assertEqual(set(summ), {"111", "444"})
        self.assertEqual(summ["111"]["create"], {"node": 2})
        self.assertNotIn("999", summ)

    def test_delete_tags_excluded(self):
        summ = bs.summarize_diff(_gz(_parity_xml()), {111, 444})
        self.assertEqual(summ["444"]["by_minute"]["2026-12-15T12:00"]["tags"], {})
        self.assertEqual(summ["444"]["tags"], {})

    def test_value_keys_expand_plain_keys_stay(self):
        summ = bs.summarize_diff(_gz(_parity_xml()), {111})
        tags = summ["111"]["tags"]
        self.assertEqual(tags["highway=residential"], 1)
        self.assertEqual(tags["name"], 1)
        self.assertNotIn("highway", tags)

    def test_bad_gzip_raises(self):
        with self.assertRaises(Exception) as ctx:
            bs.summarize_diff(b"ini bukan gzip", {111})
        self.assertIn("Not a gzipped file", str(ctx.exception))


class TestSummaryFormatAndLoad(_TempCache):
    def test_float_counts_rejected(self):
        entry = _valid_summary_entry()
        entry["create"]["node"] = 1.0
        self.assertFalse(bs._summary_format_ok({"7": entry}))

    def test_bool_and_negative_counts_rejected(self):
        for bad in (True, -1, "1"):
            with self.subTest(bad=bad):
                entry = _valid_summary_entry()
                entry["by_minute"]["2026-12-15T10:00"]["create"]["node"] = bad
                self.assertFalse(bs._summary_format_ok({"7": entry}))

    def test_valid_and_empty_summaries_accepted(self):
        self.assertTrue(bs._summary_format_ok({"7": _valid_summary_entry()}))
        self.assertTrue(bs._summary_format_ok({}))

    def test_load_hours_recomputes_float_cache(self):
        # Cache v2 dengan count float harus ditolak dan dihitung ulang dari
        # "jaringan" (http_get stub), lalu cache ditulis ulang sebagai int.
        hours = self.tmp / "hours"
        hours.mkdir(parents=True, exist_ok=True)
        latest = 1000
        path = hours / f"{latest}.v2.json"
        bad_entry = _valid_summary_entry()
        bad_entry["create"]["node"] = 1.0
        path.write_text(json.dumps({"7": bad_entry}), encoding="utf-8")
        xml = _gz(
            "<osmChange><create>"
            '<node id="1" changeset="7" timestamp="2026-12-15T10:00:00Z"/>'
            "</create></osmChange>"
        )
        with (
            _freeze_sleep(),
            mock.patch.object(bs, "current_hour_seq", return_value=latest),
            mock.patch.object(bs, "http_get", return_value=xml),
        ):
            summaries, hours_failed = _quiet(bs.load_hour_summaries, {7})
        # Pin kontrak: 25 jam (latest-24..latest) di load_hour_summaries.
        self.assertEqual(len(summaries), 25)  # pin kontrak
        self.assertEqual(hours_failed, 0)
        rewritten = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(rewritten["7"]["create"]["node"], 1)
        self.assertIs(type(rewritten["7"]["create"]["node"]), int)

    def test_load_hours_bad_gzip_records_seq_and_no_bad_cache(self):
        hours = self.tmp / "hours"
        hours.mkdir(parents=True, exist_ok=True)
        latest = 1000
        xml = _gz(
            "<osmChange><create>"
            '<node id="1" changeset="7" timestamp="2026-12-15T10:00:00Z"/>'
            "</create></osmChange>"
        )

        failing = (latest, latest - 1, latest - 2)

        def fake_http_get(url, **kwargs):
            # Toleransi gagal: >2 seq harus gagal untuk memicu RuntimeError.
            if any(f"{bs.seq_path(seq)}.osc.gz" in url for seq in failing):
                return b"bukan gzip"
            return xml

        with (
            _freeze_sleep(),
            mock.patch.object(bs, "current_hour_seq", return_value=latest),
            mock.patch.object(bs, "http_get", side_effect=fake_http_get),
        ):
            with self.assertRaises(RuntimeError) as ctx:
                _quiet(bs.load_hour_summaries, {7})
        self.assertIn(str(latest), str(ctx.exception))
        self.assertFalse((hours / f"{latest}.v2.json").exists())

    def test_load_hours_http_failure_records_seq(self):
        xml = _gz(
            "<osmChange><create>"
            '<node id="1" changeset="7" timestamp="2026-12-15T10:00:00Z"/>'
            "</create></osmChange>"
        )
        latest = 2000

        failing = (latest, latest - 1, latest - 2)

        def fake_http_get(url, **kwargs):
            # Toleransi gagal: >2 seq harus gagal untuk memicu RuntimeError.
            if any(f"{bs.seq_path(seq)}.osc.gz" in url for seq in failing):
                raise OSError("jaringan putus")
            return xml

        with (
            _freeze_sleep(),
            mock.patch.object(bs, "current_hour_seq", return_value=latest),
            mock.patch.object(bs, "http_get", side_effect=fake_http_get),
        ):
            with self.assertRaises(RuntimeError) as ctx:
                _quiet(bs.load_hour_summaries, {7})
        self.assertIn(str(latest), str(ctx.exception))


class TestApplySummaryEntry(unittest.TestCase):
    def setUp(self):
        self.start_min = "2026-12-14T12:00"
        self.end_min = "2026-12-15T12:00"

    def _apply(self, entry, hours=None):
        actions = _fresh_actions()
        cs_counter = Counter()
        tags = Counter()
        total = bs._apply_summary_entry(
            entry, self.start_min, self.end_min, actions, cs_counter, tags, hours
        )
        return total, actions, cs_counter, tags

    def test_in_window_minute_applied(self):
        entry = {
            "by_minute": {
                "2026-12-15T10:00": {
                    "create": {"node": 2},
                    "modify": {"way": 1},
                    "delete": {},
                    "tags": {"highway=residential": 1},
                }
            }
        }
        total, actions, cs_counter, tags = self._apply(entry)
        self.assertEqual(total, 3)
        self.assertEqual(actions["create"], Counter({"node": 2}))
        self.assertEqual(cs_counter["modify"], 1)
        self.assertEqual(tags["highway=residential"], 1)

    def test_out_of_window_minute_excluded(self):
        entry = {
            "by_minute": {
                "2026-12-16T00:30": {
                    "create": {"node": 5},
                    "modify": {},
                    "delete": {},
                    "tags": {"highway=service": 1},
                },
                "2026-12-14T11:59": {
                    "create": {"node": 7},
                    "modify": {},
                    "delete": {},
                    "tags": {},
                },
            }
        }
        total, actions, cs_counter, tags = self._apply(entry)
        self.assertEqual(total, 0)
        self.assertEqual(sum(actions["create"].values()), 0)

    def test_no_timestamp_bucket_always_applied(self):
        entry = {
            "by_minute": {
                "": {
                    "create": {"node": 3},
                    "modify": {},
                    "delete": {},
                    "tags": {"name": 1},
                }
            }
        }
        total, actions, cs_counter, tags = self._apply(entry)
        self.assertEqual(total, 3)
        self.assertEqual(actions["create"]["node"], 3)

    def test_legacy_coarse_filter_uses_last(self):
        stale = {
            "create": {"node": 9},
            "modify": {},
            "delete": {},
            "tags": {},
            "last": "2026-12-10T00:00:00Z",
        }
        total, actions, _, _ = self._apply(stale)
        self.assertEqual(total, 0)
        fresh = dict(stale, create={"node": 2}, last="2026-12-15T01:00:00Z")
        total, actions, _, _ = self._apply(fresh)
        self.assertEqual(total, 2)

    def test_bucket_at_start_and_end_min_applied(self):
        # Batas jendela inklusif: start_min <= minute <= end_min.
        for menit, harus in ((self.start_min, 2), (self.end_min, 3)):
            with self.subTest(menit=menit):
                entry = {
                    "by_minute": {
                        menit: {
                            "create": {"node": harus},
                            "modify": {},
                            "delete": {},
                            "tags": {},
                        }
                    }
                }
                total, actions, _, _ = self._apply(entry)
                self.assertEqual(total, harus)
                self.assertEqual(actions["create"]["node"], harus)

    def test_bucket_one_minute_outside_excluded(self):
        for menit in ("2026-12-14T11:59", "2026-12-15T12:01"):
            with self.subTest(menit=menit):
                entry = {
                    "by_minute": {
                        menit: {
                            "create": {"node": 5},
                            "modify": {},
                            "delete": {},
                            "tags": {},
                        }
                    }
                }
                total, actions, _, _ = self._apply(entry)
                self.assertEqual(total, 0)
                self.assertEqual(sum(actions["create"].values()), 0)

    def test_legacy_last_equal_start_min_applied(self):
        # Filter kasar format lama: last[:16] < start_min -> buang; == ikut.
        entry = {
            "create": {"node": 2},
            "modify": {},
            "delete": {},
            "tags": {},
            "last": "2026-12-14T12:00:00Z",
        }
        total, actions, _, _ = self._apply(entry)
        self.assertEqual(total, 2)
        self.assertEqual(actions["create"]["node"], 2)
        basi = dict(entry, last="2026-12-14T11:59:00Z")
        total, _, _, _ = self._apply(basi)
        self.assertEqual(total, 0)

    def test_bad_counts_filtered(self):
        entry = {
            "by_minute": {
                "2026-12-15T10:00": {
                    "create": {"node": 2, "way": 1.0, "relation": True},
                    "modify": {"node": -3},
                    "delete": {},
                    "tags": {"name": 1, "source": "2"},
                }
            }
        }
        total, actions, cs_counter, tags = self._apply(entry)
        self.assertEqual(total, 2)
        self.assertEqual(actions["create"], Counter({"node": 2}))
        self.assertEqual(tags, Counter({"name": 1}))

    def test_empty_by_minute_returns_zero(self):
        self.assertEqual(self._apply({"by_minute": {}})[0], 0)
        self.assertEqual(self._apply("bukan-dict")[0], 0)

    def test_delete_tags_excluded_via_apply(self):
        # summarize_diff tidak mencatat tag delete; entri v2 hasil parse
        # dengan demikian membawa tags kosong untuk bucket delete.
        summ = bs.summarize_diff(_gz(_parity_xml()), {444})
        total, actions, _, tags = self._apply(summ["444"])
        self.assertEqual(total, 1)
        self.assertEqual(actions["delete"]["node"], 1)
        self.assertEqual(tags, Counter())


class TestParityHeadReference(unittest.TestCase):
    """Parity H-07: referensi agregasi HEAD-like di memori vs jalur nyata.

    Referensi menghitung elemen .osc.gz yang timestamp menitnya di dalam
    [START, NOW] (bucket "" selalu ikut) langsung dari XML. Jalur nyata:
    summarize_diff -> strip by_minute (input format-lama) -> _apply_summary_entry
    harus memberi total yang sama untuk elemen bertimestamp in-window.
    """

    START_MIN = "2026-12-14T12:00"
    END_MIN = "2026-12-15T12:00"

    def _reference(self, summaries):
        total = 0
        for entry in summaries:
            for minute, bucket in entry["by_minute"].items():
                if minute and not (self.START_MIN <= minute <= self.END_MIN):
                    continue
                for action in ("create", "modify", "delete"):
                    total += sum(bucket[action].values())
        return total

    def test_in_window_parity(self):
        summ = bs.summarize_diff(_gz(_parity_xml()), {111, 444})
        expected = self._reference(list(summ.values()))
        actions = _fresh_actions()
        cs_counter = Counter()
        tags = Counter()
        actual = 0
        for entry in summ.values():
            actual += bs._apply_summary_entry(
                entry, self.START_MIN, self.END_MIN, actions, cs_counter, tags
            )
        self.assertEqual(actual, expected)
        # In-window: node#1 create 10:00, way#5 modify 11:00, node#6 delete
        # 12:00 = 3. Node#2 (2026-12-16) di luar jendela tidak dihitung.
        self.assertEqual(expected, 3)

    def test_old_format_strip_by_minute_same_in_window_total(self):
        summ = bs.summarize_diff(_gz(_parity_xml()), {111})
        legacy = {
            k: {f: v for f, v in entry.items() if f != "by_minute"}
            for k, entry in summ.items()
        }
        # Format lama menyaring kasar via `last`: entry 111 punya elemen
        # out-of-window (2026-12-16) sehingga `last` sesudah jendela -> tetap
        # diterapkan penuh oleh filter kasar. Total harus sama dengan total
        # mentah format lama (create 2 + modify 1).
        actions = _fresh_actions()
        cs_counter = Counter()
        tags = Counter()
        total = bs._apply_summary_entry(
            legacy["111"], self.START_MIN, self.END_MIN, actions, cs_counter, tags
        )
        self.assertEqual(total, 3)


class TestMinuteKeyAndCandidateUnion(_FrozenBuildStats, _TempCache):
    def test_minute_key_valid_timestamp(self):
        self.assertEqual(bs._minute_key("2026-12-15T10:30:00Z"), "2026-12-15T10:30")

    def test_minute_key_hour23_valid(self):
        # Jam 23 menit terakhir hari tetap kunci sah (batas atas 0..23).
        self.assertEqual(bs._minute_key("2026-12-15T23:59:00Z"), "2026-12-15T23:59")

    def test_minute_key_invalid_hour_and_minute(self):
        self.assertEqual(bs._minute_key("2026-12-15T24:00:00Z"), "")
        self.assertEqual(bs._minute_key("2026-12-15T10:60:00Z"), "")

    def test_minute_key_nonstring_and_malformed(self):
        for bad in (None, 123, "2026-12-15 10:30:00", "pendek"):
            with self.subTest(bad=bad):
                self.assertEqual(bs._minute_key(bad), "")

    def test_trim_union_keeps_newest_at_limit(self):
        union = {}
        base = bs.NOW - timedelta(days=2)
        for i in range(6):
            union[i + 1] = bs.iso(base + timedelta(hours=i))
        trimmed = bs._trim_candidate_union(dict(union), limit=3)
        self.assertEqual(set(trimmed), {4, 5, 6})

    def test_load_union_drops_stale_and_invalid(self):
        old = bs.iso(bs.NOW - timedelta(hours=49))
        fresh = bs.iso(bs.NOW - timedelta(hours=1))
        future = bs.iso(bs.NOW + timedelta(hours=5))
        (self.tmp / "candidate_ids.json").write_text(
            json.dumps({"1": old, "2": fresh, "3": "bukan-waktu", "4": future}),
            encoding="utf-8",
        )
        union = _quiet(bs._load_candidate_union)
        self.assertEqual(set(union), {2, 4})
        self.assertEqual(union[4], bs.iso(bs.NOW))  # masa depan dijepit ke NOW

    def test_load_union_missing_file_is_empty(self):
        self.assertEqual(_quiet(bs._load_candidate_union), {})

    def test_load_union_cutoff_48h_inclusive(self):
        # Cutoff = NOW-48j: tepat di cutoff ikut (>=), 1 detik di luar buang.
        cutoff = bs.NOW - timedelta(hours=48)
        data = {
            "1": bs.iso(cutoff),
            "2": bs.iso(cutoff + timedelta(seconds=1)),
            "3": bs.iso(cutoff - timedelta(seconds=1)),
        }
        (self.tmp / "candidate_ids.json").write_text(json.dumps(data), encoding="utf-8")
        union = _quiet(bs._load_candidate_union)
        self.assertEqual(set(union), {1, 2})
        self.assertEqual(union[1], data["1"])


class TestFrozenRestore(unittest.TestCase):
    def test_setupclass_failure_restores_globals(self):
        # Gagal setelah bs.NOW terassign tidak boleh meracuni proses.
        gagal = {"sekali": True}

        class Aneh(types.ModuleType):
            def __setattr__(self, nama, nilai):
                if nama == "START" and gagal["sekali"]:
                    gagal["sekali"] = False
                    raise RuntimeError("gagal suntik")
                return super().__setattr__(nama, nilai)

        palsu = Aneh("bs_palsu")
        gagal["sekali"] = False
        palsu.NOW = _dt(2000, 1, 1, tzinfo=UTC)
        palsu.START = _dt(1999, 1, 1, tzinfo=UTC)
        palsu.time = bs.time
        gagal["sekali"] = True
        now_sebelum, start_sebelum, sleep_sebelum = bs.NOW, bs.START, bs.time.sleep
        try:
            with mock.patch.object(sys.modules[__name__], "bs", palsu):
                with self.assertRaises(RuntimeError) as ctx:
                    _FrozenBuildStats.setUpClass()
            self.assertIn("gagal suntik", str(ctx.exception))
            self.assertIs(palsu.NOW, _FrozenBuildStats._saved_now)
            self.assertIs(palsu.START, _FrozenBuildStats._saved_start)
            self.assertIs(palsu.time.sleep, _FrozenBuildStats._saved_sleep)
        finally:
            gagal["sekali"] = False
            bs.NOW, bs.START, bs.time.sleep = now_sebelum, start_sebelum, sleep_sebelum


# ---------------------------------------------------------------------------
# build_stats: Osmose (fail-closed per level, skip grup malformed)
# ---------------------------------------------------------------------------


class TestOsmose(_FrozenBuildStats, _TempCache):
    def _stub_levels(self, level1=None, level2=None, level3=None):
        def fake(url, **kwargs):
            if "level=1" in url:
                if isinstance(level1, Exception):
                    raise level1
                return level1
            if "level=2" in url:
                if isinstance(level2, Exception):
                    raise level2
                return level2
            if isinstance(level3, Exception):
                raise level3
            return level3

        return fake

    def test_malformed_groups_skipped_valid_merged(self):
        payload1 = {
            "errors_groups": [
                {"item": 100, "class": 1001, "title": "A", "menu": "M", "count": 5},
                {"item": 101, "class": 1002, "title": "B", "menu": "M", "count": 3.0},
                {"item": 100, "class": 1001, "title": "A", "menu": "M", "count": 2},
                "sampah",
                {"item": "x", "class": 1, "count": 9},
                {"item": 104, "class": 1004, "count": 2.5},
                {"item": 105, "class": 1005, "count": True},
                {"item": 106, "class": 1006, "count": -4},
                {"item": 107, "class": 1007, "title": 123, "count": 9},
            ]
        }
        payload2 = {
            "errors_groups": [
                {"item": 200, "class": 2001, "title": "C", "menu": "N", "count": 4}
            ]
        }
        with mock.patch.object(
            bs,
            "get_json",
            side_effect=self._stub_levels(payload1, payload2, {"errors_groups": []}),
        ):
            result = _quiet(bs.fetch_osmose)
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result["total_open"], 14)
        counts = {r["item"]: r["count"] for r in result["top_open"]}
        self.assertEqual(counts, {100: 7, 101: 3, 200: 4})

    def test_malformed_payload_level_failed_others_ok(self):
        good = {
            "errors_groups": [
                {"item": 100, "class": 1001, "title": "A", "menu": "M", "count": 1}
            ]
        }
        with mock.patch.object(
            bs,
            "get_json",
            side_effect=self._stub_levels(good, ["bukan-dict"], {"errors_groups": []}),
        ):
            result = _quiet(bs.fetch_osmose)
        self.assertIsNotNone(result)
        assert result is not None
        self.assertEqual(result["total_open"], 1)
        self.assertFalse((self.tmp / "osmose_snapshots.json").exists())

    def test_all_levels_failed_returns_none(self):
        boom = OSError("down")
        with mock.patch.object(
            bs, "get_json", side_effect=self._stub_levels(boom, boom, boom)
        ):
            self.assertIsNone(_quiet(bs.fetch_osmose))

    def test_all_empty_valid_levels_returns_none_no_snapshot(self):
        empty = {"errors_groups": []}
        with mock.patch.object(
            bs, "get_json", side_effect=self._stub_levels(empty, empty, empty)
        ):
            self.assertIsNone(_quiet(bs.fetch_osmose))
        self.assertFalse((self.tmp / "osmose_snapshots.json").exists())


# ---------------------------------------------------------------------------
# telegram_summary
# ---------------------------------------------------------------------------


class TestTelegram(unittest.TestCase):
    def test_fmt_missing_and_bad_values(self):
        for bad in (None, "12", True, float("nan"), float("inf")):
            with self.subTest(bad=bad):
                self.assertEqual(tg.fmt(bad), "–")

    def test_fmt_numbers(self):
        self.assertEqual(tg.fmt(0), "0")
        self.assertEqual(tg.fmt(1234567), "1.234.567")
        self.assertEqual(tg.fmt(1.5), "1,5")

    def test_empty_data_never_fabricates_zero(self):
        for data in ({}, None, {"summary": {"contributors": "x"}}):
            with self.subTest(data=data):
                msg = tg.build_message(data, "")
                self.assertNotIn("0 kontributor", msg)
                self.assertNotIn("0 changeset", msg)
                self.assertNotIn("0 new mapper", msg)
                self.assertNotIn("dibuat", msg)

    def test_partial_counts_omit_dependent_lines(self):
        data = {"summary": {"contributors": 10}}  # changesets hilang
        msg = tg.build_message(data, "")
        self.assertNotIn("kontributor", msg)

    def test_valid_counts_rendered(self):
        data = {
            "summary": {"contributors": 1234, "changesets": 42},
            "actions": {
                "create": {"total": 1},
                "modify": {"total": 2},
                "delete": {"total": 3},
            },
            "new_mappers": {"count": 0},
        }
        msg = tg.build_message(data, "")
        self.assertIn("1.234 kontributor · 42 changeset", msg)
        self.assertIn("1 dibuat", msg)
        self.assertIn("0 new mapper", msg)

    def test_top_names_filter_then_slice_three(self):
        data = {
            "top_provinces": [
                {"province": None},
                {"province": "   "},
                {"province": "Aceh"},
                {"province": "Bali"},
                {"province": ["bukan-teks"]},
                {"province": "Jawa Barat"},
                {"province": "Jawa Timur"},
            ]
        }
        msg = tg.build_message(data, "")
        self.assertIn("Aceh, Bali, Jawa Barat", msg)
        self.assertNotIn("Jawa Timur", msg)

    def test_top_names_escaped_and_href_escaped(self):
        data = {"top_provinces": [{"province": "<b>Aceh</b>"}]}
        url = 'https://contoh.test/?a=1&b="x"<y>'
        msg = tg.build_message(data, url)
        self.assertIn("&lt;b&gt;Aceh&lt;/b&gt;", msg)
        self.assertIn(
            '<a href="https://contoh.test/?a=1&amp;b=&quot;x&quot;&lt;y&gt;">', msg
        )
        self.assertNotIn('b="x"', msg)


if __name__ == "__main__":
    unittest.main()
