import json
import os
import tempfile
import unittest
import unittest.mock
from datetime import datetime, timedelta, timezone

# Import modul produksi dari paket osmstatsindonesia (repo root pada sys.path
# saat dijalankan lewat `python -m unittest discover`).
import osmstatsindonesia.build_stats as build_stats
import osmstatsindonesia.monthly_top3 as monthly_top3

WIB = timezone(timedelta(hours=7))


def snap(users):
    return {"users": users}


def write_snapshot(dirpath, date_str, users):
    path = os.path.join(dirpath, f"{date_str}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"date": date_str, "users": users}, f)


class TestRanking(unittest.TestCase):
    def test_total_changes_wins(self):
        totals = monthly_top3.aggregate(
            {
                "2026-12-01": snap(
                    {
                        "1": {
                            "name": "sedikitTapiBanyakUnggahan",
                            "uid": 1,
                            "changes": 100,
                            "changesets": 90,
                            "added": 10,
                        },
                        "2": {
                            "name": "banyakPerubahan",
                            "uid": 2,
                            "changes": 200,
                            "changesets": 5,
                            "added": 150,
                        },
                        "3": {
                            "name": "ketiga",
                            "uid": 3,
                            "changes": 50,
                            "changesets": 3,
                            "added": 40,
                        },
                    }
                ),
            }
        )
        top3 = monthly_top3.rank_top3(totals)
        self.assertEqual(top3[0]["name"], "banyakPerubahan")

    def test_tie_break_changesets_then_name(self):
        totals = monthly_top3.aggregate(
            {
                "2026-12-01": snap(
                    {
                        "1": {
                            "name": "Zeta",
                            "uid": 1,
                            "changes": 100,
                            "changesets": 5,
                            "added": 0,
                        },
                        "2": {
                            "name": "Alpha",
                            "uid": 2,
                            "changes": 100,
                            "changesets": 5,
                            "added": 0,
                        },
                        "3": {
                            "name": "Mid",
                            "uid": 3,
                            "changes": 100,
                            "changesets": 9,
                            "added": 0,
                        },
                    }
                ),
            }
        )
        names = [r["name"] for r in monthly_top3.rank_top3(totals)]
        self.assertEqual(names, ["Mid", "Alpha", "Zeta"])

    def test_multi_day_summation_and_uid_key(self):
        totals = monthly_top3.aggregate(
            {
                "2026-12-01": snap(
                    {
                        "7": {
                            "name": "Lama",
                            "uid": 7,
                            "changes": 10,
                            "changesets": 1,
                            "added": 8,
                        },
                    }
                ),
                "2026-12-02": snap(
                    {
                        "7": {
                            "name": "Baru",
                            "uid": 7,
                            "changes": 15,
                            "changesets": 2,
                            "added": 9,
                        },
                    }
                ),
            }
        )
        self.assertEqual(len(totals), 1)
        row = next(iter(totals.values()))
        self.assertEqual((row["changes"], row["changesets"], row["added"]), (25, 3, 17))
        self.assertEqual(row["name"], "Baru")

    def test_uidless_same_name_merges(self):
        totals = monthly_top3.aggregate(
            {
                "2026-12-01": snap(
                    {
                        "42": {
                            "name": "TanpaUid",
                            "uid": None,
                            "changes": 5,
                            "changesets": 1,
                            "added": 1,
                        },
                    }
                ),
                "2026-12-02": snap(
                    {
                        "lain": {
                            "name": "tanpauid",
                            "uid": None,
                            "changes": 7,
                            "changesets": 1,
                            "added": 2,
                        },
                    }
                ),
            }
        )
        self.assertEqual(len(totals), 1)
        self.assertEqual(next(iter(totals.values()))["changes"], 12)

    def test_invalid_entries_skipped(self):
        totals = monthly_top3.aggregate(
            {
                "2026-12-01": snap(
                    {
                        "1": {
                            "name": "negatif",
                            "uid": 1,
                            "changes": -1,
                            "changesets": 1,
                            "added": 0,
                        },
                        "2": {
                            "name": "ok",
                            "uid": 2,
                            "changes": 5,
                            "changesets": 1,
                            "added": 3,
                        },
                        "3": "bukan dict",
                    }
                ),
            }
        )
        self.assertEqual(len(totals), 1)


class TestCompleteness(unittest.TestCase):
    def test_load_and_missing_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            for day in range(1, 30):  # Desember: 29 dari 31 hari
                write_snapshot(tmp, f"2026-12-{day:02d}", {})
            loaded = monthly_top3.load_snapshots(tmp, 2026, 12)
            self.assertEqual(len(loaded), 29)
            self.assertEqual(31 - len(loaded), 2)  # masih dalam batas gate

    def test_corrupt_snapshot_treated_as_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            write_snapshot(tmp, "2026-12-01", {})
            with open(os.path.join(tmp, "2026-12-02.json"), "w") as f:
                f.write("{rusak")
            loaded = monthly_top3.load_snapshots(tmp, 2026, 12)
            self.assertEqual(list(loaded), ["2026-12-01"])


class TestMonthHelpers(unittest.TestCase):
    def test_parse_month_id(self):
        self.assertEqual(monthly_top3.parse_month_id("2026-12"), (2026, 12))
        for bad in ("2026-13", "26-12", "2026-1"):
            with self.assertRaises(ValueError):
                monthly_top3.parse_month_id(bad)

    def test_previous_month_id(self):
        self.assertEqual(
            monthly_top3.previous_month_id(datetime(2027, 1, 1, 12, 0, tzinfo=WIB)),
            "2026-12",
        )
        self.assertEqual(
            monthly_top3.previous_month_id(datetime(2026, 12, 15, tzinfo=WIB)),
            "2026-11",
        )

    def test_site_display_shortens_url(self):
        self.assertEqual(
            monthly_top3.site_display("https://brix1330.github.io/24statsindonesia/"),
            "brix1330.github.io/24statsindonesia",
        )
        self.assertEqual(monthly_top3.site_display("http://example.com"), "example.com")

    def test_fmt_indonesian(self):
        self.assertEqual(monthly_top3.fmt(84210), "84.210")
        self.assertEqual(monthly_top3.fmt(0), "0")
        self.assertEqual(monthly_top3.fmt(1234567), "1.234.567")


class TestHtmlAndNotes(unittest.TestCase):
    def _top3(self):
        return [
            {
                "name": 'A<b>&"Q"',
                "uid": 1,
                "changes": 84210,
                "changesets": 128,
                "added": 61540,
            },
            {
                "name": "MapperDua",
                "uid": 2,
                "changes": 52830,
                "changesets": 96,
                "added": 38120,
            },
            {
                "name": "MapperTiga",
                "uid": 3,
                "changes": 31460,
                "changesets": 74,
                "added": 22980,
            },
        ]

    def test_html_escapes_and_fills(self):
        template = (
            "{{MONTH_YEAR}}|{{WINNER_NAME}}|{{WINNER_CHANGES}}|"
            "{{SECOND_NAME}}|{{SECOND_ADDED}}|{{THIRD_NAME}}|"
            "{{THIRD_CHANGESETS}}|{{BG_URI}}|{{FOOTER_SITE}}|{{FOOTER_NOTE}}"
        )
        out = monthly_top3.build_html(
            template,
            self._top3(),
            "DESEMBER 2026",
            "https://example.github.io/x/",
            "file:///bg.jpg",
        )
        self.assertIn("A&lt;b&gt;&amp;&quot;Q&quot;", out)
        self.assertIn("84.210", out)
        self.assertNotIn("{{", out)

    def test_token_in_name_not_resubstituted(self):
        top3 = [
            {
                "name": "{{SECOND_NAME}}",
                "uid": 1,
                "changes": 3,
                "changesets": 1,
                "added": 1,
            },
            {"name": "B", "uid": 2, "changes": 2, "changesets": 2, "added": 2},
            {"name": "C", "uid": 3, "changes": 1, "changesets": 3, "added": 3},
        ]
        out = monthly_top3.build_html(
            "{{WINNER_NAME}}|{{SECOND_NAME}}|{{THIRD_NAME}}|{{BG_URI}}|{{FOOTER_SITE}}|{{FOOTER_NOTE}}|{{MONTH_YEAR}}",
            top3,
            "X 2026",
            "s",
            "b",
        )
        self.assertEqual(out.split("|")[0], "{{SECOND_NAME}}")

    def test_notes_sanitizes_name(self):
        top3 = [
            {
                "name": "Evil|Name\n## Hijack`",
                "uid": 1,
                "changes": 3,
                "changesets": 1,
                "added": 1,
            },
            {"name": "B", "uid": 2, "changes": 2, "changesets": 2, "added": 2},
            {"name": "C", "uid": 3, "changes": 1, "changesets": 3, "added": 3},
        ]
        notes = monthly_top3.build_notes(top3, "Desember 2026", 31, 31, "https://x/")
        self.assertNotIn("Evil|Name", notes)
        self.assertNotIn("\n## Hijack", notes)
        self.assertIn("EvilName## Hijack", notes)

    def test_file_uri_quotes_specials(self):
        uri = monthly_top3.file_uri(r"C:\x\a#b c.jpg")
        self.assertIn("%23", uri)
        self.assertIn("%20", uri)

    def test_release_image_url_fork_and_fallback(self):
        with unittest.mock.patch.dict(
            os.environ, {"GITHUB_REPOSITORY": "oranglain/forknya"}
        ):
            self.assertEqual(
                monthly_top3.release_image_url("2026-12"),
                "https://github.com/oranglain/forknya/releases/download/"
                "top-mapper-2026-12/top3-mapper-2026-12.png",
            )
        with unittest.mock.patch.dict(os.environ, {"GITHUB_REPOSITORY": ""}):
            self.assertEqual(
                monthly_top3.release_image_url("2026-12"),
                "https://github.com/Brix1330/24statsindonesia/releases/download/"
                "top-mapper-2026-12/top3-mapper-2026-12.png",
            )

    def test_notes_embeds_image_when_url_given(self):
        notes = monthly_top3.build_notes(
            self._top3(),
            "Desember 2026",
            31,
            31,
            "https://x/",
            image_url="https://github.com/o/r/releases/download/top-mapper-2026-12/top3-mapper-2026-12.png",
        )
        self.assertIn("![Top 3 Mapper Desember 2026](https://github.com/o/r/", notes)
        # Tanpa URL tetap valid (render lokal lama)
        notes2 = monthly_top3.build_notes(
            self._top3(), "Desember 2026", 31, 31, "https://x/"
        )
        self.assertNotIn("![", notes2)

    def test_notes_structure(self):
        notes = monthly_top3.build_notes(
            self._top3(), "Desember 2026", 31, 31, "https://example.github.io/x/"
        )
        self.assertIn("Top 3 Mapper Desember 2026", notes)
        self.assertIn("84.210", notes)
        self.assertIn("31/31 hari", notes)


class TestSnapshotDate(unittest.TestCase):
    def test_hour_zero_and_one(self):
        self.assertEqual(
            build_stats._snapshot_date(datetime(2026, 12, 16, 0, 23, tzinfo=WIB)),
            "2026-12-15",
        )
        self.assertEqual(
            build_stats._snapshot_date(datetime(2026, 12, 16, 1, 23, tzinfo=WIB)),
            "2026-12-15",
        )

    def test_other_hours_none(self):
        self.assertIsNone(
            build_stats._snapshot_date(datetime(2026, 12, 16, 2, 23, tzinfo=WIB))
        )
        self.assertIsNone(
            build_stats._snapshot_date(datetime(2026, 12, 16, 23, 23, tzinfo=WIB))
        )

    def test_month_boundary(self):
        self.assertEqual(
            build_stats._snapshot_date(datetime(2027, 1, 1, 0, 23, tzinfo=WIB)),
            "2026-12-31",
        )


class TestCalendarAttribution(unittest.TestCase):
    """Atribusi kalender WIB berdasarkan timestamp elemen, bukan jendela."""

    def test_day_bounds_wib(self):
        start, end = build_stats._day_bounds_wib("2026-12-15")
        self.assertEqual(start.strftime("%Y-%m-%dT%H:%M"), "2026-12-14T17:00")
        self.assertEqual(end.strftime("%Y-%m-%dT%H:%M"), "2026-12-15T17:00")

    def test_cs_day_counts_splits_midnight(self):
        # Hari target 2026-12-15 WIB = [2026-12-14T17:00Z, 2026-12-15T17:00Z)
        summary = {
            "by_minute": {
                "2026-12-14T16:59": {
                    "create": {"node": 1},
                    "modify": {},
                    "delete": {},
                    "tags": {},
                },  # 23:59 WIB tgl 14
                "2026-12-14T17:00": {
                    "create": {"node": 2},
                    "modify": {},
                    "delete": {},
                    "tags": {},
                },  # 00:00 WIB tgl 15
                "2026-12-15T16:59": {
                    "create": {"way": 3},
                    "modify": {"node": 1},
                    "delete": {},
                    "tags": {},
                },  # 23:59 WIB tgl 15
                "2026-12-15T17:01": {
                    "create": {"node": 5},
                    "modify": {},
                    "delete": {},
                    "tags": {},
                },  # 00:01 WIB tgl 16
                "": {
                    "create": {"node": 7},
                    "modify": {},
                    "delete": {},
                    "tags": {},
                },  # tanpa timestamp
            }
        }
        start, end = build_stats._day_bounds_wib("2026-12-15")
        changes, added, covered = build_stats._cs_day_counts(summary, start, end)
        self.assertTrue(covered)
        self.assertEqual(changes, 6)  # 2 + 3 + 1; 16:59(14), 17:01(16), "" tidak ikut
        self.assertEqual(added, 5)  # hanya create di dalam hari

    def test_cs_day_counts_uncovered(self):
        start, end = build_stats._day_bounds_wib("2026-12-15")
        self.assertEqual(build_stats._cs_day_counts(None, start, end), (0, 0, False))
        self.assertEqual(build_stats._cs_day_counts({}, start, end), (0, 0, False))

    def test_snapshot_excludes_next_day_changeset(self):
        # Changeset dibuat 00:01 WIB tgl 16 tidak masuk potret tgl 15,
        # dan elemennya tidak terhitung di potret tgl 15.
        with tempfile.TemporaryDirectory() as tmp:
            orig = build_stats.MONTHLY_DIR
            build_stats.MONTHLY_DIR = tmp
            try:
                id_cs = {
                    1: {
                        "id": 1,
                        "user": "Lama",
                        "uid": 11,
                        "created_at": "2026-12-14T20:00:00Z",
                        "changes_count": 0,
                    },  # 03:00 WIB tgl 15
                    2: {
                        "id": 2,
                        "user": "Baru",
                        "uid": 22,
                        "created_at": "2026-12-15T17:01:00Z",
                        "changes_count": 9,
                    },  # 00:01 WIB tgl 16
                }
                summaries = [
                    {  # satu file jam memuat kedua changeset
                        "1": {
                            "by_minute": {
                                "2026-12-14T20:00": {
                                    "create": {"node": 4},
                                    "modify": {},
                                    "delete": {},
                                    "tags": {},
                                },
                                "2026-12-15T17:01": {
                                    "create": {"node": 6},
                                    "modify": {},
                                    "delete": {},
                                    "tags": {},
                                },
                            }
                        },
                        "2": {
                            "by_minute": {
                                "2026-12-15T17:01": {
                                    "create": {"node": 8},
                                    "modify": {},
                                    "delete": {},
                                    "tags": {},
                                },
                            }
                        },
                    }
                ]
                now = datetime(2026, 12, 16, 0, 23, tzinfo=WIB)
                build_stats._write_monthly_snapshot(id_cs, summaries, {}, now)
                with open(os.path.join(tmp, "2026-12-15.json"), encoding="utf-8") as f:
                    data = json.load(f)
                self.assertEqual(data["date"], "2026-12-15")
                self.assertEqual(data["window"]["start"], "2026-12-14T17:00:00Z")
                self.assertEqual(
                    set(data["users"]), {"11"}
                )  # uid 22 (00:01 tgl 16) tidak ikut
                row = data["users"]["11"]
                self.assertEqual(
                    row["changes"], 4
                )  # elemen 17:01Z milik tgl 16 tidak ikut
                self.assertEqual(row["added"], 4)
                self.assertEqual(row["changesets"], 1)
            finally:
                build_stats.MONTHLY_DIR = orig


class TestTemplate(unittest.TestCase):
    def test_template_tokens_complete(self):
        path = os.path.join(
            os.path.dirname(__file__), "..", "assets", "top3-template.html"
        )
        with open(path, encoding="utf-8") as f:
            text = f.read()
        top3 = [
            {"name": "Satu", "uid": 1, "changes": 1, "changesets": 2, "added": 3},
            {"name": "Dua", "uid": 2, "changes": 4, "changesets": 5, "added": 6},
            {"name": "Tiga", "uid": 3, "changes": 7, "changesets": 8, "added": 9},
        ]
        out = monthly_top3.build_html(
            text, top3, "DESEMBER 2026", "https://x/", "file:///bg.jpg"
        )
        self.assertNotIn("{{", out)
        # Urutan baris per kartu: Unggahan, Perubahan, Data Baru
        self.assertLess(out.index("Unggahan"), out.index("Perubahan"))
        self.assertLess(out.index("Perubahan"), out.index("Data Baru"))


if __name__ == "__main__":
    unittest.main()
