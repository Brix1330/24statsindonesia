#!/usr/bin/env python3
"""
Cakupan P1+P4: main/geo/validator-populated untuk build_stats & check_output.

Jalankan: python -B -m unittest discover -s tests -v
          python -m pytest tests/test_build_main.py -q

Semua uji deterministik dan luring: tanpa jaringan, sleep nyata dipatch
lewat _FrozenBuildStats, berkas hanya di TemporaryDirectory, NOW/START
dibekukan. Helper dipakai ulang dari test_regression bila bisa diimpor;
bila impor antar-modul uji rapuh, salinan minimalnya ada di fallback.
"""

import copy
import io
import json
import sys
import tempfile
import unittest
from collections.abc import Callable
from contextlib import redirect_stderr, redirect_stdout
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import mock

# Import modul produksi dari scripts/ tanpa memasang paket apa pun.
ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
TESTS = ROOT / "tests"
for _p in (str(SCRIPTS), str(TESTS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import build_stats as bs  # noqa: E402
import check_output as co  # noqa: E402

try:
    import test_regression as _tr

    _quiet = _tr._quiet
    _FrozenBuildStats = _tr._FrozenBuildStats  # pyright: ignore[reportAssignmentType] — kelas impor; objek runtime sama
    _TempCache = _tr._TempCache  # pyright: ignore[reportAssignmentType] — kelas impor; objek runtime sama
    FROZEN_NOW = _tr.FROZEN_NOW
    FROZEN_START = _tr.FROZEN_START
    minimal_valid = _tr.minimal_valid
except Exception:  # salinan minimal bila impor test_regression tidak tersedia

    def _quiet(fn, *args, **kwargs):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return fn(*args, **kwargs)

    FROZEN_NOW = datetime(2026, 12, 15, 12, 0, 0, tzinfo=UTC)
    FROZEN_START = FROZEN_NOW - timedelta(hours=24)
    MINIMAL_GEN = "2026-12-15T12:00:00Z"

    def minimal_valid():
        daily = [
            {
                "time": f"2026-12-{d:02d}T12:00:00Z",
                "contributors": None,
                "changesets": None,
                "changes": None,
                "create": None,
                "modify": None,
                "delete": None,
            }
            for d in range(9, 15)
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

    class _FrozenBuildStats(unittest.TestCase):
        _saved_now: datetime
        _saved_start: datetime
        _saved_sleep: Callable[[float], None]

        @classmethod
        def setUpClass(cls):
            cls._saved_now, cls._saved_start, cls._saved_sleep = (
                bs.NOW,
                bs.START,
                bs.time.sleep,
            )
            bs.NOW, bs.START = FROZEN_NOW, FROZEN_START
            bs.time.sleep = lambda *a, **k: None

        @classmethod
        def tearDownClass(cls):
            bs.NOW, bs.START, bs.time.sleep = (
                cls._saved_now,
                cls._saved_start,
                cls._saved_sleep,
            )

    class _TempCache(unittest.TestCase):
        def setUp(self):
            self._saved_cache, self._saved_hours = bs.CACHE, bs.HOURS_DIR
            self._tmp = tempfile.TemporaryDirectory()
            self.tmp = Path(self._tmp.name)
            bs.CACHE, bs.HOURS_DIR = str(self.tmp), str(self.tmp / "hours")

        def tearDown(self):
            bs.CACHE, bs.HOURS_DIR = self._saved_cache, self._saved_hours
            self._tmp.cleanup()


# ---------------------------------------------------------------------------
# Geometri sintetik bersama (pola dict region seperti load_boundaries:
# {"name", "polys": [[ring_luar, lubang...], ...], "bbox"}; bbox hanya dari
# ring luar, meniru build_stats.py:256-267)
# ---------------------------------------------------------------------------

LUAR = [[100, -5], [110, -5], [110, 5], [100, 5], [100, -5]]
REGENSI_RING = [[102, -2], [104, -2], [104, 2], [102, 2], [102, -2]]


def _region(name, polys):
    xs = [p[0] for poly in polys for p in poly[0]]
    ys = [p[1] for poly in polys for p in poly[0]]
    return {"name": name, "polys": polys, "bbox": (min(xs), min(ys), max(xs), max(ys))}


def _provinsi(lubang=None):
    return _region("Provinsi Uji", [[LUAR] + ([lubang] if lubang else [])])


def _kabupaten():
    return _region("Cianjur", [[REGENSI_RING]])


# ---------------------------------------------------------------------------
# A. region_of / _in_ring
# ---------------------------------------------------------------------------


class TestRegionOf(unittest.TestCase):
    def test_inside_and_outside_square(self):
        reg = [_provinsi()]
        self.assertEqual(bs.region_of(105, 0, reg), "Provinsi Uji")
        self.assertEqual(bs.region_of(100.1, -4.9, reg), "Provinsi Uji")
        self.assertIsNone(bs.region_of(115, 0, reg))
        self.assertIsNone(bs.region_of(95, 0, reg))
        self.assertIsNone(bs.region_of(105, 8, reg))
        self.assertIsNone(bs.region_of(105, -8, reg))

    def test_edges_and_corners_actual_half_open(self):
        # _in_ring adalah ray-casting setengah-terbuka (build_stats.py:317):
        # tepi selatan & barat TERMASUK, tepi utara & timur TIDAK, dari
        # empat sudut hanya barat-daya yang termasuk. Assert perilaku nyata.
        reg = [_provinsi()]
        kasus = {
            (105, -5): "Provinsi Uji",  # tepi selatan
            (100, 0): "Provinsi Uji",  # tepi barat
            (105, 5): None,  # tepi utara
            (110, 0): None,  # tepi timur
            (100, -5): "Provinsi Uji",  # sudut barat-daya
            (110, -5): None,  # sudut tenggara
            (100, 5): None,  # sudut barat-laut
            (110, 5): None,  # sudut timur-laut
        }
        for (lon, lat), harap in kasus.items():
            with self.subTest(lon=lon, lat=lat):
                self.assertEqual(bs.region_of(lon, lat, reg), harap)

    def test_concave_notch_outside_despite_bbox(self):
        # Poligon L: lekukan barat-laut di luar ring tapi di dalam bbox.
        ring_l = [
            [100, -5],
            [110, -5],
            [110, 5],
            [105, 5],
            [105, 0],
            [100, 0],
            [100, -5],
        ]
        reg = [_region("Berlekuk", [[ring_l]])]
        self.assertIsNone(bs.region_of(102, 2.5, reg))  # di lekukan
        self.assertEqual(bs.region_of(107, 2.5, reg), "Berlekuk")
        self.assertEqual(bs.region_of(102, -2.5, reg), "Berlekuk")

    def test_holed_polygon(self):
        lubang = [[103, -2], [107, -2], [107, 2], [103, 2], [103, -2]]
        reg = [_provinsi(lubang)]
        self.assertIsNone(bs.region_of(105, 0, reg))  # di dalam lubang
        self.assertEqual(bs.region_of(101, 0, reg), "Provinsi Uji")
        self.assertEqual(bs.region_of(109, 0, reg), "Provinsi Uji")
        self.assertEqual(bs.region_of(105, 4, reg), "Provinsi Uji")
        # Ring lubang sendiri (poly[1:]) memang diperiksa region_of:329.
        self.assertTrue(bs._in_ring(105, 0, lubang))
        self.assertFalse(bs._in_ring(101, 0, lubang))

    def test_multipolygon_two_islands(self):
        barat = [[100, -5], [105, -5], [105, 5], [100, 5], [100, -5]]
        timur = [[115, -5], [120, -5], [120, 5], [115, 5], [115, -5]]
        reg = [_region("Multi", [[barat], [timur]])]
        self.assertEqual(bs.region_of(102, 0, reg), "Multi")
        self.assertEqual(bs.region_of(117, 0, reg), "Multi")
        self.assertIsNone(bs.region_of(110, 0, reg))  # di antara pulau

    def test_overlapping_first_match_wins(self):
        a, b = _provinsi(), _region("Kedua", [[LUAR]])
        b["name"] = "Kedua"
        self.assertEqual(bs.region_of(105, 0, [a, b]), "Provinsi Uji")
        self.assertEqual(bs.region_of(105, 0, [b, a]), "Kedua")

    def test_bbox_prefilter_short_circuits_ring(self):
        # Bbox sengaja menyempit: titik di dalam ring tapi di luar bbox
        # harus None karena preffilter bbox (build_stats.py:326).
        reg = _provinsi()
        reg["bbox"] = (100, -5, 103, 5)
        self.assertTrue(bs._in_ring(105, 0, LUAR))
        self.assertIsNone(bs.region_of(105, 0, [reg]))
        self.assertEqual(bs.region_of(101, 0, [reg]), "Provinsi Uji")

    def test_empty_regions(self):
        self.assertIsNone(bs.region_of(105, 0, []))


# ---------------------------------------------------------------------------
# A. assign_provinces
# ---------------------------------------------------------------------------


def _cs(cid, lon1, lon2, lat1, lat2, **kw):
    d = {
        "id": cid,
        "uid": kw.pop("uid", cid),
        "user": kw.pop("user", f"user{cid}"),
        "min_lon": lon1,
        "max_lon": lon2,
        "min_lat": lat1,
        "max_lat": lat2,
        "changes_count": kw.pop("changes_count", 0),
        "comments_count": kw.pop("comments_count", 0),
        "tags": kw.pop("tags", {}),
    }
    d.update(kw)
    return d


class TestAssignProvinces(unittest.TestCase):
    def test_centered_inside_province_but_outside_regency(self):
        cs = _cs(
            1, 104.5, 105.5, -0.5, 0.5
        )  # pusat (105, 0): di provinsi, di luar kabupaten (102..104)
        hasil = _quiet(bs.assign_provinces, [cs], [_provinsi()], [_kabupaten()])
        self.assertEqual(len(hasil), 1)
        self.assertEqual(cs["province"], "Provinsi Uji")
        self.assertIsNone(cs["regency"])

    def test_centered_inside_regency(self):
        cs = _cs(1, 102.5, 103.5, -0.5, 0.5)  # pusat (103, 0) di kabupaten
        hasil = _quiet(bs.assign_provinces, [cs], [_provinsi()], [_kabupaten()])
        self.assertEqual(len(hasil), 1)
        self.assertEqual(cs["province"], "Provinsi Uji")
        self.assertEqual(cs["regency"], "Cianjur")

    def test_outside_province_excluded(self):
        cs = _cs(1, 114.5, 115.5, -0.5, 0.5)  # pusat (115, 0)
        hasil = _quiet(bs.assign_provinces, [cs], [_provinsi()], [_kabupaten()])
        self.assertEqual(hasil, [])
        self.assertNotIn("province", cs)

    def test_span_over_5deg_excluded_even_if_centered_inside(self):
        lebar = _cs(1, 100.5, 107.5, -0.5, 0.5)  # span lon 7, pusat di dalam
        tinggi = _cs(2, 104.5, 105.5, -5.0, 5.5)  # span lat 10.5
        hasil = _quiet(bs.assign_provinces, [lebar, tinggi], [_provinsi()])
        self.assertEqual(hasil, [])

    def test_span_exactly_5deg_included(self):
        # Batasnya `>` bukan `>=` (build_stats.py:455): span tepat 5 lolos.
        cs = _cs(1, 102.5, 107.5, -0.5, 0.5)  # span lon 5.0, pusat (105, 0)
        hasil = _quiet(bs.assign_provinces, [cs], [_provinsi()])
        self.assertEqual(len(hasil), 1)
        lewat = _cs(2, 102.5, 107.6, -0.5, 0.5)  # span 5.1
        self.assertEqual(_quiet(bs.assign_provinces, [lewat], [_provinsi()]), [])

    def test_no_min_lon_skipped(self):
        cs = {"id": 1, "max_lon": 105, "min_lat": -1, "max_lat": 1}
        self.assertEqual(_quiet(bs.assign_provinces, [cs], [_provinsi()]), [])

    def test_partial_bbox_raises_keyerror(self):
        # Perilaku nyata: hanya "min_lon" yang diperiksa (baris 452); bbox
        # parsial sesudahnya meledak KeyError. Dicatat sebagai kecurigaan di
        # laporan; produksi mengandalkan bbox OSM API selalu lengkap.
        cs = {"id": 1, "min_lon": 103.0}
        with self.assertRaises(KeyError):
            _quiet(bs.assign_provinces, [cs], [_provinsi()])

    def test_regencies_none_and_empty_paths(self):
        for regencies in (None, []):
            with self.subTest(regencies=regencies):
                cs = _cs(1, 102.5, 103.5, -0.5, 0.5)
                hasil = _quiet(bs.assign_provinces, [cs], [_provinsi()], regencies)
                self.assertEqual(len(hasil), 1)
                self.assertEqual(cs["province"], "Provinsi Uji")
                self.assertNotIn("regency", cs)


# ---------------------------------------------------------------------------
# B. update_history
# ---------------------------------------------------------------------------


def _hist_entry(waktu, **kw):
    entri = {
        "time": waktu,
        "contributors": 5,
        "changesets": 6,
        "changes": 15,
        "create": 7,
        "modify": 5,
        "delete": 3,
        "new_mappers": 2,
    }
    entri.update(kw)
    return entri


def _uji_summary():
    return {
        "time": bs.iso(FROZEN_NOW),
        "contributors": 2,
        "changesets": 3,
        "changes": 10,
        "create": 3,
        "modify": 4,
        "delete": 3,
        "new_mappers": 1,
    }


class TestUpdateHistory(_FrozenBuildStats, _TempCache):
    def _seed(self, entri):
        (self.tmp / "history.json").write_text(json.dumps(entri), encoding="utf-8")

    def _baca(self):
        return json.loads((self.tmp / "history.json").read_text(encoding="utf-8"))

    def test_valid_wrong_changes_malformed_and_old_pruned(self):
        t24 = bs.iso(FROZEN_NOW - timedelta(hours=24))
        t13 = bs.iso(FROZEN_NOW - timedelta(days=2))
        t360 = bs.iso(FROZEN_NOW - timedelta(days=360))
        t400 = bs.iso(FROZEN_NOW - timedelta(days=400))
        batas = FROZEN_NOW - timedelta(days=366, hours=2)
        t_batas_pas = bs.iso(batas)  # tepat di batas: gugur
        t_batas_lewat = bs.iso(batas + timedelta(hours=1))  # 1 jam di dalam: sah
        self._seed(
            [
                _hist_entry(t24),
                _hist_entry(
                    t13, changes=999, create=1, modify=2, delete=3
                ),  # salah -> 6
                _hist_entry(t13, contributors=8),  # duplikat waktu non-summary
                _hist_entry(t360),
                _hist_entry(t400),
                _hist_entry(t_batas_pas),
                _hist_entry(t_batas_lewat),
                "bukan-dict",
                _hist_entry("bukan-waktu"),
                {"time": t13, "contributors": 1},  # field inti kurang
                _hist_entry(t13, create=1.0),  # float_count
                _hist_entry(t13, modify=-1),  # negatif
                _hist_entry(t13, new_mappers=-1),  # new_mappers negatif
                _hist_entry(t13, new_mappers="x"),  # new_mappers bukan int
            ]
        )
        tren = _quiet(bs.update_history, _uji_summary())
        tersimpan = self._baca()
        waktu_tersimpan = [h["time"] for h in tersimpan]
        # entri sah selamat; yang gugur: 400 hari, tepat batas, semua malformed
        self.assertIn(t24, waktu_tersimpan)
        self.assertIn(t360, waktu_tersimpan)
        self.assertIn(t_batas_lewat, waktu_tersimpan)
        self.assertNotIn(t400, waktu_tersimpan)
        self.assertNotIn(t_batas_pas, waktu_tersimpan)
        self.assertNotIn("bukan-waktu", waktu_tersimpan)
        # changes salah dihitung ulang dari create+modify+delete
        entri13 = [h for h in tersimpan if h["time"] == t13 and h["create"] == 1]
        self.assertEqual(len(entri13), 1)
        self.assertEqual(entri13[0]["changes"], 6)
        # duplikat waktu antar-entri lama TIDAK didedupe (perilaku nyata):
        # dua entri t13 yang sah sama-sama tertahan.
        self.assertEqual(waktu_tersimpan.count(t13), 2)
        # previous = entri 24 jam lalu yang sah
        self.assertIsNotNone(tren["previous"])
        self.assertEqual(tren["previous"]["time"], t24)
        self.assertEqual(tren["previous"]["changes"], 15)
        # daily[4] menargetkan 2 hari lalu: entri hasil hitung ulang yang
        # menang closest() (keduanya berjarak sama; min() mengambil yang
        # pertama dalam urutan tersortir stabil = urutan berkas).
        self.assertEqual(tren["daily"][4]["time"], t13)
        self.assertEqual(tren["daily"][4]["changes"], 6)
        self.assertEqual(tren["first_record"], waktu_tersimpan[0])

    def test_summary_duplicate_time_replaced(self):
        # Entri lama bersebutan waktu dengan summary diganti summary (dedupe
        # satu-satunya di update_history, build_stats.py:1390).
        sekarang = bs.iso(FROZEN_NOW)
        self._seed(
            [
                _hist_entry(
                    sekarang,
                    contributors=99,
                    changes=999,
                    create=300,
                    modify=300,
                    delete=399,
                )
            ]
        )
        tren = _quiet(bs.update_history, _uji_summary())
        tersimpan = self._baca()
        self.assertEqual([h["time"] for h in tersimpan].count(sekarang), 1)
        terakhir = tersimpan[-1]
        self.assertEqual(terakhir["contributors"], 2)
        self.assertEqual(terakhir["changes"], 10)
        self.assertEqual(tren["daily"][6]["contributors"], 2)
        self.assertEqual(tren["daily"][6]["changes"], 10)
        self.assertEqual(tren["first_record"], sekarang)

    def test_closest_within_4h_picked_outside_none(self):
        def previous_dengan(jarak):
            t = bs.iso(FROZEN_NOW - timedelta(hours=24) + jarak)
            self._seed([_hist_entry(t)])
            return _quiet(bs.update_history, _uji_summary())["previous"]

        # di dalam toleransi +/-4 jam, termasuk tepat 4 jam (<=, baris 1399)
        self.assertIsNotNone(previous_dengan(timedelta(hours=3, minutes=30)))
        self.assertIsNotNone(previous_dengan(timedelta(hours=4)))
        self.assertIsNotNone(previous_dengan(-timedelta(hours=4)))
        # di luar toleransi: previous None
        self.assertIsNone(previous_dengan(timedelta(hours=4, seconds=1)))
        self.assertIsNone(previous_dengan(timedelta(hours=6)))

    def test_daily_slot_within_4h_picked_at_4h30_none(self):
        # N11: loop daily build_stats.py:1403-1405 memakai closest(target, 4)
        # yang sama dengan previous (:1401) tetapi jalur None-pad-nya
        # (:1409-1411) belum pernah tersentuh: target daily[5] = NOW-1 hari,
        # entri berjarak 4,5 jam harus GAGAL menjadi slot itu (None), sedangkan
        # entri tepat 4 jam MASUK. Summary (NOW) selalu ada untuk daily[6].
        tren = None
        cases = (
            (timedelta(hours=4), True),
            (timedelta(hours=4, minutes=30), False),
            (-timedelta(hours=4, minutes=30), False),
        )
        for jarak, terpilih in cases:
            with self.subTest(jarak=jarak, terpilih=terpilih):
                waktu = bs.iso(FROZEN_NOW - timedelta(days=1) + jarak)
                self._seed([_hist_entry(waktu, contributors=77)])
                tren = _quiet(bs.update_history, _uji_summary())
                slot = tren["daily"][5]
                if terpilih:
                    self.assertEqual(slot["time"], waktu)
                    self.assertEqual(slot["contributors"], 77)
                else:
                    self.assertEqual(
                        slot["time"], bs.iso(FROZEN_NOW - timedelta(days=1))
                    )
                    for f in (
                        "contributors",
                        "changesets",
                        "changes",
                        "create",
                        "modify",
                        "delete",
                    ):
                        self.assertIsNone(slot[f], f)
        # summary tetap mengisi slot hari ini pada kasus terakhir
        assert tren is not None
        self.assertEqual(tren["daily"][6]["changes"], 10)

    def test_missing_days_become_none_entries(self):
        # Hanya summary: semua hari lampau None, hari ini dari summary.
        tren = _quiet(bs.update_history, _uji_summary())
        self.assertIsNone(tren["previous"])
        self.assertEqual(tren["first_record"], bs.iso(FROZEN_NOW))
        field_tren = (
            "contributors",
            "changesets",
            "changes",
            "create",
            "modify",
            "delete",
        )
        for i in range(6):
            entri = tren["daily"][i]
            target = FROZEN_NOW - timedelta(days=6 - i)
            self.assertEqual(entri["time"], bs.iso(target))
            for f in field_tren:
                self.assertIsNone(entri[f])
        hari_ini = tren["daily"][6]
        self.assertEqual(hari_ini["time"], bs.iso(FROZEN_NOW))
        self.assertEqual(hari_ini["changes"], 10)
        self.assertEqual(hari_ini["create"], 3)

    def test_corrupt_and_nonlist_json_fresh_start(self):
        for isi in ("{bukan json", '{"bukan": "list"}', "42"):
            with self.subTest(isi=isi):
                (self.tmp / "history.json").write_text(isi, encoding="utf-8")
                tren = _quiet(bs.update_history, _uji_summary())
                self.assertIsNone(tren["previous"])
                self.assertEqual(tren["first_record"], bs.iso(FROZEN_NOW))
                tersimpan = self._baca()
                self.assertEqual(len(tersimpan), 1)
                self.assertEqual(tersimpan[0]["time"], bs.iso(FROZEN_NOW))

    def test_persist_false_leaves_file_untouched(self):
        t24 = bs.iso(FROZEN_NOW - timedelta(hours=24))
        self._seed([_hist_entry(t24)])
        sebelum = (self.tmp / "history.json").read_bytes()
        tren = _quiet(bs.update_history, _uji_summary(), persist=False)
        self.assertEqual((self.tmp / "history.json").read_bytes(), sebelum)
        # hasil tetap dihitung dari berkas lama walau tidak ditulis
        self.assertEqual(tren["previous"]["time"], t24)
        # tanpa berkas sama sekali: persist=False tidak menciptakan berkas
        (self.tmp / "history.json").unlink()
        _quiet(bs.update_history, _uji_summary(), persist=False)
        self.assertFalse((self.tmp / "history.json").exists())


# ---------------------------------------------------------------------------
# C. Integrasi main()
# ---------------------------------------------------------------------------


def _fixture_changesets(fetch_start=None):
    return [
        _cs(
            101,
            102.5,
            103.5,
            -0.5,
            0.5,
            uid=11,
            user="alice",
            changes_count=999,  # diabaikan: tercakup diff, per-user dari diff
            tags={
                "comment": "memperbaiki jalan rusak",
                "created_by": "iD Editor/2.0",
                "hashtags": "",
            },
        ),
        _cs(
            102,
            108.5,
            109.5,
            -0.5,
            0.5,
            uid=22,
            user="bob",
            changes_count=7,
            comments_count=2,  # tak tercakup: fallback 7
            tags={"comment": "memperbaiki halte", "created_by": "JOSM/1.0"},
        ),
        _cs(
            103,
            102.5,
            103.5,
            -0.5,
            0.5,
            uid=33,
            user="newbie",
            changes_count=1,
            tags={"comment": "x"},
        ),  # hapus massal, akun baru
    ]


def _fixture_summaries(candidate_ids):
    def bucket(create, modify, delete, tags):
        return {"create": create, "modify": modify, "delete": delete, "tags": tags}

    entri101 = {
        "create": {"node": 3},
        "modify": {"way": 1},
        "delete": {},
        "tags": {"highway=residential": 2},
        "by_minute": {
            # 02:00 UTC -> slot WIB 9; 10:00 UTC -> slot 17
            "2026-12-15T02:00": bucket(
                {"node": 2}, {"way": 1}, {}, {"highway=residential": 2}
            ),
            "2026-12-15T10:00": bucket({"node": 1}, {}, {}, {}),
        },
    }
    entri103 = {
        "create": {"node": 10},
        "modify": {},
        "delete": {"node": 600},
        "tags": {},
        "by_minute": {
            # 12:00 UTC -> slot WIB 19, tepat di end_min jendela
            "2026-12-15T12:00": bucket({"node": 10}, {}, {"node": 600}, {}),
        },
    }
    return [{"101": entri101, "103": entri103}]


def _fixture_users(uids):
    return {
        11: {
            "name": "alice",
            "account_created": "2020-01-01T00:00:00Z",
            "changesets_total": 100,
        },
        22: {
            "name": "bob",
            "account_created": "2020-06-01T00:00:00Z",
            "changesets_total": 50,
        },
        33: {
            "name": "newbie",
            "account_created": bs.iso(FROZEN_NOW - timedelta(days=10)),
            "changesets_total": 1,
        },
    }


def _fixture_osmose():
    return {
        "has_baseline": True,
        "compared_with": "2026-12-14T12:00:00Z",
        "top_open": [
            {
                "item": 1170,
                "class": 11701,
                "title": "Jalan x bangunan",
                "menu": "Highway",
                "level": "major",
                "count": 150,
                "change_24h": 50,
            }
        ],
        "top_new": [
            {
                "item": 1170,
                "class": 11701,
                "title": "Jalan x bangunan",
                "menu": "Highway",
                "level": "major",
                "count": 150,
                "change_24h": 50,
            }
        ],
        "total_open": 150,
    }


class TestMainIntegration(_FrozenBuildStats, _TempCache):
    def setUp(self):
        super().setUp()
        # Konstanta impor-waktu (build_stats.py:47-48) tidak disentuh
        # _TempCache: arahkan sendiri ke tmp dan pulihkan di tearDown.
        self._saved_prov = bs.PROVINCES_FILE
        self._saved_reg = bs.REGENCIES_FILE
        self._saved_default_out = bs.DEFAULT_OUT
        bs.PROVINCES_FILE = str(self.tmp / "provinces.geojson")
        bs.REGENCIES_FILE = str(self.tmp / "regencies.geojson")
        bs.DEFAULT_OUT = str(self.tmp / "data.json")
        self.out_path = self.tmp / "data.json"

    def tearDown(self):
        bs.PROVINCES_FILE = self._saved_prov
        bs.REGENCIES_FILE = self._saved_reg
        bs.DEFAULT_OUT = self._saved_default_out
        super().tearDown()

    def _stubs(self, **timpa):
        stubs = {
            "load_provinces": lambda: [_provinsi()],
            "load_regencies": lambda: [_kabupaten()],
            "fetch_changesets": _fixture_changesets,
            "fetch_users": _fixture_users,
            "fetch_osmose": _fixture_osmose,
            "fetch_forum": lambda: {
                "active_topics": 2,
                "new_topics": 1,
                "topics": [{"id": 1, "title": "topik"}],
            },
            "fetch_notes": lambda provinces, regencies=None: {
                "opened": 1,
                "closed": 0,
                "opened_list": [],
                "closed_list": [],
            },
            "fetch_tasking_manager": lambda: {"active_24h": 1, "projects": []},
            "load_hour_summaries": _fixture_summaries,
            "load_organised_teams": lambda: {},
        }
        stubs.update(timpa)
        return stubs

    def _jalankan_main(self, stubs, tangkap=False):
        patches = [mock.patch.object(bs, nama, nilai) for nama, nilai in stubs.items()]
        argv = mock.patch.object(
            sys, "argv", ["build_stats.py", "--out", str(self.out_path)]
        )
        for p in patches:
            p.start()
        argv.start()
        try:
            if tangkap:
                out_buf, err_buf = io.StringIO(), io.StringIO()
                with redirect_stdout(out_buf), redirect_stderr(err_buf):
                    bs.main()
                return out_buf.getvalue(), err_buf.getvalue()
            _quiet(bs.main)
            return "", ""
        finally:
            argv.stop()
            for p in patches:
                p.stop()

    def test_main_populated_output_valid_and_consistent(self):
        self._jalankan_main(self._stubs())
        out = json.loads(self.out_path.read_text(encoding="utf-8"))
        self.assertEqual(co.validasi(out), [])

        # summary == jumlah actions; tren hari ini == summary/actions
        self.assertEqual(out["summary"]["changes"], 614)
        self.assertEqual(
            out["summary"]["changes"],
            sum(out["actions"][a]["total"] for a in ("create", "modify", "delete")),
        )
        self.assertEqual(
            out["actions"]["create"], {"total": 13, "node": 13, "way": 0, "relation": 0}
        )
        self.assertEqual(out["actions"]["modify"]["total"], 1)
        self.assertEqual(out["actions"]["delete"]["total"], 600)
        self.assertEqual(out["summary"]["contributors"], 3)
        self.assertEqual(out["summary"]["changesets"], 3)
        # 102 tak tercakup ringkasan jam
        self.assertEqual(out["summary"]["changesets_without_diff"], 1)

        # hours_wib: cabang WIB _apply (UTC+7): 02->9, 10->17, 12->19
        self.assertEqual(len(out["hours_wib"]), 24)
        self.assertEqual(out["hours_wib"][9], 3)
        self.assertEqual(out["hours_wib"][17], 1)
        self.assertEqual(out["hours_wib"][19], 610)
        self.assertEqual(sum(out["hours_wib"]), 614)

        # fallback changes_count hanya untuk yang tak tercakup:
        # urutan map_points per n: 103 diff 610, 102 fallback 7, 101 diff 4
        self.assertEqual(
            [(p[3], p[2]) for p in out["map_points"]], [(103, 610), (102, 7), (101, 4)]
        )
        self.assertEqual(
            [c["user"] for c in out["top_contributors"]], ["newbie", "bob", "alice"]
        )
        self.assertEqual(
            [c["new_mapper"] for c in out["top_contributors"]], [True, False, False]
        )

        # top kontributor per aksi; bob tak ter-cover diff jadi 0 di ketiganya
        self.assertEqual(
            [c["user"] for c in out["top_adders"]], ["newbie", "alice", "bob"]
        )
        self.assertEqual([c["added"] for c in out["top_adders"]], [10, 3, 0])
        self.assertEqual(out["top_modifiers"][0]["user"], "alice")
        self.assertEqual(out["top_modifiers"][0]["modified"], 1)
        self.assertEqual(out["top_deleters"][0]["user"], "newbie")
        self.assertEqual(out["top_deleters"][0]["deleted"], 600)

        # provinsi/kabupaten terisi dari assign nyata
        self.assertEqual(out["top_provinces"][0]["province"], "Provinsi Uji")
        self.assertEqual(out["top_provinces"][0]["changes"], 621)
        self.assertEqual(out["top_regencies"][0]["regency"], "Kab. Cianjur")
        self.assertEqual(out["top_regencies"][0]["changes"], 614)
        self.assertEqual(out["top_tags"], [{"tag": "highway=residential", "count": 2}])

        # akun baru + review mass-delete
        self.assertEqual(out["new_mappers"]["count"], 1)
        self.assertEqual(out["new_mappers"]["definition_days"], 30)
        self.assertEqual(out["new_mappers"]["list"][0]["name"], "newbie")
        self.assertEqual(out["new_mappers"]["list"][0]["changes_24h"], 610)
        self.assertEqual(out["review"]["flagged_count"], 1)
        self.assertEqual(out["review"]["flagged"][0]["id"], 103)
        self.assertEqual(
            out["review"]["flagged"][0]["reasons"],
            ["menghapus 600 objek", "akun baru dengan 610 perubahan"],
        )
        self.assertEqual(out["review"]["no_comment"], 1)  # hanya 103 ("x")
        self.assertEqual(out["discussions"]["changesets_with_comments"], 1)
        self.assertEqual(out["discussions"]["total_comments"], 2)
        self.assertEqual(out["discussions"]["list"][0]["id"], 102)

        # tren dari update_history persist=False lalu True di CACHE tmp
        self.assertIsNone(out["trend"]["previous"])
        self.assertEqual(out["trend"]["daily"][6]["changes"], 614)
        self.assertEqual(out["trend"]["daily"][6]["delete"], 600)
        self.assertTrue((self.tmp / "history.json").exists())

    def test_optional_fetcher_failure_completes_with_none_section(self):
        def osmose_mati():
            raise RuntimeError("osmose mati")

        _, err = self._jalankan_main(
            self._stubs(fetch_osmose=osmose_mati), tangkap=True
        )
        out = json.loads(self.out_path.read_text(encoding="utf-8"))
        self.assertIsNone(out["osmose"])  # via _opsional, build tetap selesai
        self.assertEqual(co.validasi(out), [])
        self.assertIn("Osmose gagal", err)

    def test_regency_loader_failure_completes_without_regencies(self):
        def batas_mati():
            raise RuntimeError("batas mati")

        self._jalankan_main(self._stubs(load_regencies=batas_mati))
        out = json.loads(self.out_path.read_text(encoding="utf-8"))
        self.assertEqual(out["top_regencies"], [])
        self.assertEqual(len(out["map_points"]), 3)
        self.assertEqual(co.validasi(out), [])

    def test_fetch_changesets_failure_writes_no_output(self):
        def cs_mati(fetch_start=None):
            raise RuntimeError("changesets mati")

        with self.assertRaises(RuntimeError):
            self._jalankan_main(self._stubs(fetch_changesets=cs_mati))
        # inti gagal sebelum titik tulis atomik mana pun (build_stats.py:1457)
        self.assertFalse(self.out_path.exists())
        self.assertFalse((self.tmp / "history.json").exists())

    def test_empty_provinces_aborts_without_output(self):
        with self.assertRaises(RuntimeError):
            self._jalankan_main(self._stubs(load_provinces=lambda: []))
        self.assertFalse(self.out_path.exists())


# ---------------------------------------------------------------------------
# D. validasi pada seksi terpopulasi (basis site/sample.data.json)
# ---------------------------------------------------------------------------


def _sample():
    return json.loads((ROOT / "site" / "sample.data.json").read_text(encoding="utf-8"))


class TestValidasiPopulatedSections(unittest.TestCase):
    def setUp(self):
        self.doc = _sample()

    def _tolak(self, mutasi, potongan):
        doc = copy.deepcopy(self.doc)
        mutasi(doc)
        violations = co.validasi(doc)
        self.assertTrue(any(potongan in v for v in violations), (potongan, violations))

    def test_sample_baseline_valid(self):
        self.assertEqual(co.validasi(self.doc), [])

    def test_map_points_mutations(self):
        def lat_999(d):
            d["map_points"][0][0] = 999

        def lat_teks(d):
            d["map_points"][0][0] = "x"

        def len_enam(d):
            d["map_points"][0].append("ekstra")

        def lon_di_luar(d):
            d["map_points"][0][1] = 181

        self._tolak(lat_999, "map_points[0][0]")
        self._tolak(lat_teks, "map_points[0][0]")
        self._tolak(lon_di_luar, "map_points[0][1]")
        self._tolak(len_enam, "map_points[0] harus list tepat 5 elemen")
        for bad_lon in (-181, "x", None, True):
            with self.subTest(bad_lon=bad_lon):
                self._tolak(
                    lambda d, v=bad_lon: d["map_points"][0].__setitem__(1, v),
                    "map_points[0][1]",
                )

    def test_hours_wib_mutations(self):
        self._tolak(
            lambda d: d.__setitem__("hours_wib", d["hours_wib"][:23]),
            "hours_wib harus tepat 24 slot",
        )
        self._tolak(lambda d: d["hours_wib"].__setitem__(0, -1), "hours_wib[0]")
        self._tolak(lambda d: d["hours_wib"].__setitem__(0, 1.5), "hours_wib[0]")
        self._tolak(lambda d: d["hours_wib"].__setitem__(3, True), "hours_wib[3]")

    def test_notes_mutations(self):
        self._tolak(lambda d: d["notes"].__setitem__("opened", "3"), "notes.opened")
        self._tolak(
            lambda d: d["notes"].__setitem__("opened_list", {}),
            "notes.opened_list harus list",
        )
        self._tolak(
            lambda d: d["notes"].__setitem__("closed_list", None),
            "notes.closed_list harus list",
        )

    def test_forum_mutations(self):
        # sample: active_topics=12, new_topics=7
        self._tolak(
            lambda d: d["forum"].__setitem__("new_topics", 13),
            "forum.new_topics harus <=",
        )
        self._tolak(
            lambda d: d["forum"].__setitem__("topics", "bukan-list"),
            "forum.topics harus list",
        )
        self._tolak(
            lambda d: d["forum"].__setitem__("active_topics", -1), "forum.active_topics"
        )
        self._tolak(
            lambda d: d["forum"].__setitem__("new_topics", 1.5), "forum.new_topics"
        )

    def test_forum_new_topics_equals_active_passes(self):
        # M26: check_output.py:367 memakai `>` sehingga
        # new_topics == active_topics SAH; mutasi `>=` hanya tertangkap
        # oleh kasus kesetaraan ini (12 == 12 pada sample).
        doc = copy.deepcopy(self.doc)
        doc["forum"]["new_topics"] = doc["forum"]["active_topics"]
        violations = co.validasi(doc)
        self.assertFalse(any("forum.new_topics" in v for v in violations), violations)
        self.assertEqual(violations, [])
        # Kontras satu di atas batas: tepat satu pelanggaran baru.
        doc["forum"]["new_topics"] = doc["forum"]["active_topics"] + 1
        violations = co.validasi(doc)
        self.assertEqual(len(violations), len(co.validasi(self.doc)) + 1)
        self.assertTrue(any("forum.new_topics harus <=" in v for v in violations))

    def test_tasking_manager_mutations(self):
        self._tolak(
            lambda d: d["tasking_manager"].__setitem__("active_24h", 1.5),
            "tasking_manager.active_24h",
        )
        self._tolak(
            lambda d: d["tasking_manager"].__setitem__("projects", {}),
            "tasking_manager.projects harus list",
        )

    def test_osmose_mutations(self):
        def baseline_tanpa_compared(d):
            d["osmose"]["has_baseline"] = True
            d["osmose"]["compared_with"] = None

        self._tolak(baseline_tanpa_compared, "osmose.compared_with harus ada")
        self._tolak(
            lambda d: d["osmose"].__setitem__("has_baseline", "ya"),
            "osmose.has_baseline harus bool",
        )
        self._tolak(
            lambda d: d["osmose"].__setitem__("total_open", -1), "osmose.total_open"
        )
        self._tolak(
            lambda d: d["osmose"]["top_open"][0].__setitem__("count", -1),
            "osmose.top_open[0].count",
        )
        self._tolak(
            lambda d: d["osmose"]["top_open"][0].__setitem__("change_24h", 1.5),
            "osmose.top_open[0].change_24h harus int atau null",
        )
        self._tolak(
            lambda d: d["osmose"].__setitem__("top_open", {}),
            "osmose.top_open harus list",
        )

    def test_osmose_empty_dict_currently_passes_documented_gap(self):
        # Kesenjangan nyata (check_output.py:382-418): semua field osmose
        # opsional (`if f in osmose`), jadi {} lolos walau tak berbentuk
        # seksi osmose sama sekali. Assert perilaku kini; lihat laporan.
        doc = copy.deepcopy(self.doc)
        doc["osmose"] = {}
        self.assertEqual(co.validasi(doc), [])

    def test_trend_previous_new_mappers_mutation(self):
        self._tolak(
            lambda d: d["trend"]["previous"].__setitem__("new_mappers", -1),
            "trend.previous.new_mappers",
        )
        self._tolak(
            lambda d: d["trend"]["previous"].__setitem__("new_mappers", 1.5),
            "trend.previous.new_mappers",
        )

    def test_definition_days_mutations(self):
        for bad in (0, -1, "30", 30.0):
            with self.subTest(bad=bad):
                self._tolak(
                    lambda d, v=bad: d["new_mappers"].__setitem__("definition_days", v),
                    "new_mappers.definition_days",
                )

    def test_organised_share_mutations(self):
        for bad in (True, float("nan"), float("inf"), 101, -1, "7.5"):
            with self.subTest(bad=bad):
                self._tolak(
                    lambda d, v=bad: d["organised_editing"][0].__setitem__("share", v),
                    "organised_editing[0].share",
                )


# ---------------------------------------------------------------------------
# E. check_output.main(argv)
# ---------------------------------------------------------------------------


class TestCheckOutputMain(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _run(self, argv):
        out_buf, err_buf = io.StringIO(), io.StringIO()
        with redirect_stdout(out_buf), redirect_stderr(err_buf):
            code = co.main(argv)
        return code, out_buf.getvalue(), err_buf.getvalue()

    def test_missing_file_returns_1(self):
        path = self.tmp / "tidak-ada.json"
        code, _, err = self._run(["check_output.py", str(path)])
        self.assertEqual(code, 1)
        self.assertIn("tidak ditemukan", err)

    def test_malformed_json_returns_1(self):
        path = self.tmp / "rusak.json"
        path.write_text("{bukan json", encoding="utf-8")
        code, _, err = self._run(["check_output.py", str(path)])
        self.assertEqual(code, 1)
        self.assertIn("JSON tidak valid", err)

    def test_nan_and_infinity_literals_rejected(self):
        # parse_constant=_tolak_konstanta (check_output.py:435) menolak
        # literal NaN/Infinity yang diterima json.load baku.
        for teks in (
            '{"generated_at": NaN}',
            '{"generated_at": Infinity}',
            '{"generated_at": -Infinity}',
        ):
            with self.subTest(teks=teks):
                path = self.tmp / "nan.json"
                path.write_text(teks, encoding="utf-8")
                code, _, err = self._run(["check_output.py", str(path)])
                self.assertEqual(code, 1)
                self.assertIn("konstanta JSON tidak sah", err)

    def test_valid_sample_returns_0(self):
        path = ROOT / "site" / "sample.data.json"
        code, out, _ = self._run(["check_output.py", str(path)])
        self.assertEqual(code, 0)
        self.assertIn("valid", out)

    def test_invalid_document_returns_1_with_violations(self):
        doc = minimal_valid()
        doc["summary"]["changes"] = 9999  # tidak sama dengan jumlah actions
        path = self.tmp / "invalid.json"
        path.write_text(json.dumps(doc), encoding="utf-8")
        code, _, err = self._run(["check_output.py", str(path)])
        self.assertEqual(code, 1)
        self.assertIn("pelanggaran", err)
        self.assertIn("summary.changes", err)

    def test_wrong_argc_returns_usage_1(self):
        code, _, err = self._run(["check_output.py", "a.json", "b.json"])
        self.assertEqual(code, 1)
        self.assertIn("pemakaian", err)


# ---------------------------------------------------------------------------
# F. Baseline Osmose dari osmose_snapshots.json v2
# ---------------------------------------------------------------------------


class TestOsmoseBaseline(_FrozenBuildStats, _TempCache):
    def _payload_level(self, level):
        payloads = {
            1: {
                "errors_groups": [
                    {
                        "item": 1170,
                        "class": 11701,
                        "title": "Highway intersecting building",
                        "menu": "Highway",
                        "count": 150,
                    }
                ]
            },
            2: {
                "errors_groups": [
                    {
                        "item": 3030,
                        "class": 303001,
                        "title": "Typo in tag",
                        "menu": "Tag",
                        "count": 40,
                    }
                ]
            },
            3: {"errors_groups": []},
        }
        return payloads[level]

    def _fake_get_json(self, url, **kwargs):
        for level in (1, 2, 3):
            if f"level={level}" in url:
                return self._payload_level(level)
        raise AssertionError(url)

    def test_baseline_24h_gives_numeric_change(self):
        t_base = bs.iso(FROZEN_NOW - timedelta(hours=24))
        t_muda = bs.iso(FROZEN_NOW - timedelta(hours=5))  # <20 jam: bukan baseline
        t_rusak = bs.iso(FROZEN_NOW - timedelta(hours=23))  # v2 tapi count float
        t_lama = bs.iso(FROZEN_NOW - timedelta(hours=26))  # v1: dibuang
        (self.tmp / "osmose_snapshots.json").write_text(
            json.dumps(
                [
                    {"time": t_lama, "v": 1, "counts": {"1170/11701": 1}},
                    {"time": t_rusak, "v": 2, "counts": {"1170/11701": 1.5}},
                    {"time": t_muda, "v": 2, "counts": {"1170/11701": 999}},
                    {
                        "time": t_base,
                        "v": 2,
                        "counts": {"1170/11701": 100, "3030/303001": 50},
                    },
                ]
            ),
            encoding="utf-8",
        )
        with mock.patch.object(bs, "get_json", side_effect=self._fake_get_json):
            hasil = _quiet(bs.fetch_osmose)
        assert hasil is not None
        self.assertTrue(hasil["has_baseline"])
        self.assertEqual(hasil["compared_with"], t_base)
        self.assertEqual(hasil["total_open"], 190)
        baris = {f"{r['item']}/{r['class']}": r for r in hasil["top_open"]}
        self.assertEqual(baris["1170/11701"]["change_24h"], 50)  # 150 - 100
        self.assertEqual(baris["3030/303001"]["change_24h"], -10)  # 40 - 50
        # top_new hanya yang berubah positif
        self.assertEqual(
            [f"{r['item']}/{r['class']}" for r in hasil["top_new"]], ["1170/11701"]
        )
        # snapshot baru (v2, waktu NOW) ditambahkan; v1 & rusak tidak tertahan
        tersimpan = json.loads(
            (self.tmp / "osmose_snapshots.json").read_text(encoding="utf-8")
        )
        waktu = [s["time"] for s in tersimpan]
        self.assertIn(bs.iso(FROZEN_NOW), waktu)
        self.assertNotIn(t_lama, waktu)
        self.assertNotIn(t_rusak, waktu)
        snap_now = [s for s in tersimpan if s["time"] == bs.iso(FROZEN_NOW)][0]
        self.assertEqual(snap_now["v"], 2)
        self.assertEqual(snap_now["counts"], {"1170/11701": 150, "3030/303001": 40})
        # hasil baseline lolos validator sebagai seksi osmose populated
        doc = minimal_valid()
        doc["osmose"] = hasil
        self.assertEqual(co.validasi(doc), [])

    def test_no_snapshot_no_baseline(self):
        with mock.patch.object(bs, "get_json", side_effect=self._fake_get_json):
            hasil = _quiet(bs.fetch_osmose)
        assert hasil is not None
        self.assertFalse(hasil["has_baseline"])
        self.assertIsNone(hasil["compared_with"])
        for r in hasil["top_open"]:
            self.assertIsNone(r["change_24h"])
        self.assertEqual(hasil["top_new"], [])

    def test_corrupt_snapshot_fresh_start(self):
        (self.tmp / "osmose_snapshots.json").write_text("{rusak", encoding="utf-8")
        with mock.patch.object(bs, "get_json", side_effect=self._fake_get_json):
            hasil = _quiet(bs.fetch_osmose)
        assert hasil is not None
        self.assertFalse(hasil["has_baseline"])
        self.assertEqual(hasil["total_open"], 190)

    def test_baseline_exactly_20h_old_is_eligible(self):
        # M24: eligibilitas baseline `<= NOW - 20 jam` (build_stats.py:948).
        # Snapshot tepat 20 jam adalah kandidat sah (terdekat ke target
        # 24 jam); mutasi ke 21 jam menggugurkannya dan change_24h menjadi
        # None. Fixture lama (5/23-rusak/24/26 jam) tidak menyentuh batas ini.
        t20 = bs.iso(FROZEN_NOW - timedelta(hours=20))
        (self.tmp / "osmose_snapshots.json").write_text(
            json.dumps(
                [
                    {
                        "time": t20,
                        "v": 2,
                        "counts": {"1170/11701": 100, "3030/303001": 50},
                    },
                ]
            ),
            encoding="utf-8",
        )
        with mock.patch.object(bs, "get_json", side_effect=self._fake_get_json):
            hasil = _quiet(bs.fetch_osmose)
        assert hasil is not None
        self.assertTrue(hasil["has_baseline"])
        self.assertEqual(hasil["compared_with"], t20)
        baris = {f"{r['item']}/{r['class']}": r for r in hasil["top_open"]}
        self.assertEqual(baris["1170/11701"]["change_24h"], 50)  # 150 - 100
        self.assertEqual(baris["3030/303001"]["change_24h"], -10)  # 40 - 50


# ---------------------------------------------------------------------------
# G. _apply_summary_entry: diskriminator by_minute kosong (M35)
# ---------------------------------------------------------------------------


class TestApplySummaryEntryEmptyByMinute(unittest.TestCase):
    def _akumulator(self):
        actions = {a: bs.Counter() for a in ("create", "modify", "delete")}
        return actions, bs.Counter(), bs.Counter()

    def test_empty_by_minute_applies_nothing_and_returns_zero(self):
        # by_minute kosong adalah format v2 (build_stats.py:639-642):
        # entri harus berhenti di situ — counter warisan di level atas
        # TIDAK boleh jatuh ke jalur legacy (:664-673).
        actions, cs_counter, tags = self._akumulator()
        hours = [0] * 24
        entri = {"by_minute": {}, "create": {"node": 5}, "tags": {"name": 3}}
        hasil = bs._apply_summary_entry(
            entri,
            bs.iso(FROZEN_NOW - timedelta(hours=24))[:16],
            bs.iso(FROZEN_NOW)[:16],
            actions,
            cs_counter,
            tags,
            hours,
        )
        self.assertEqual(hasil, 0)
        for a in ("create", "modify", "delete"):
            self.assertEqual(actions[a], bs.Counter(), a)
        self.assertEqual(cs_counter, bs.Counter())
        self.assertEqual(tags, bs.Counter())
        self.assertEqual(hours, [0] * 24)

    def test_legacy_entry_without_by_minute_still_applies(self):
        # Kontrol: TANPA kunci by_minute, jalur legacy tetap menerapkan
        # counter level atas (build_stats.py:664-673).
        actions, cs_counter, tags = self._akumulator()
        entri = {"create": {"node": 5}, "tags": {"name": 3}}
        hasil = bs._apply_summary_entry(
            entri,
            bs.iso(FROZEN_NOW - timedelta(hours=24))[:16],
            bs.iso(FROZEN_NOW)[:16],
            actions,
            cs_counter,
            tags,
        )
        self.assertEqual(hasil, 5)
        self.assertEqual(actions["create"]["node"], 5)
        self.assertEqual(cs_counter["create"], 5)
        self.assertEqual(tags["name"], 3)


if __name__ == "__main__":
    unittest.main()
