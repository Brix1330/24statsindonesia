#!/usr/bin/env python3
"""
Kontrak transport + smoke perf untuk build_stats (Fase P1 + P6).

Jalankan: python -B -m pytest tests/test_perf_transport.py -q
          python -B -m unittest tests.test_perf_transport -v

Semua uji luring dan deterministik: HTTP di-mock pada urllib.request.urlopen /
bs.http_get / bs.get_json, time.sleep dimatikan, NOW/START dibekukan, dan
cache hanya di TemporaryDirectory. Uji ini mengunci perilaku AKTUAL kode
produksi apa adanya (termasuk asimetri dan lubang yang teramati), bukan
perilaku ideal.
"""

import gzip
import http.client
import io
import json
import math
import time
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stderr, redirect_stdout
from datetime import UTC, datetime, timedelta
from unittest import mock

# Import modul produksi dari paket osmstatsindonesia (repo root pada sys.path
# saat dijalankan lewat `python -m unittest discover`).
import osmstatsindonesia.build_stats as bs
import osmstatsindonesia.check_output as co

try:
    from tests.test_regression import (
        _freeze_sleep,
        _FrozenBuildStats,
        _gz,
        _quiet,
        _TempCache,
    )
except ModuleNotFoundError:
    from test_regression import (
        _freeze_sleep,
        _FrozenBuildStats,
        _gz,
        _quiet,
        _TempCache,
    )

FROZEN_NOW = datetime(2026, 12, 15, 12, 0, 0, tzinfo=UTC)
FROZEN_START = FROZEN_NOW - timedelta(hours=24)


def _boom(*a, **k):
    raise RuntimeError("meledak-polos")


class _FakeResponse:
    """Respons palsu untuk urllib.request.urlopen.

    Kode produksi hanya memakai .headers.get(), .read(n?) dan protokol
    context manager (with ... as r). read() meniru perilaku file nyata:
    read() tanpa argumen mengembalikan semua sisa; read(n) mengembalikan
    maks. n byte berikutnya lalu b"" pada EOF.
    """

    def __init__(self, body=b"", headers=None):
        self._body = body
        self._pos = 0
        self.headers = headers if headers is not None else {}

    def read(self, size=-1):
        if size is None or size < 0:
            chunk = self._body[self._pos :]
            self._pos = len(self._body)
            return chunk
        chunk = self._body[self._pos : self._pos + size]
        self._pos += len(chunk)
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


# ---------------------------------------------------------------------------
# A. Transport: http_get / get_json
# ---------------------------------------------------------------------------


class TestHttpGet(_FrozenBuildStats):
    # _FrozenBuildStats menonaktifkan bs.time.sleep.

    def test_success_passthrough_and_user_agent_timeout(self):
        seen = {}

        def fake_open(req, timeout=None, **kw):
            seen["req"] = req
            seen["timeout"] = timeout
            return _FakeResponse(b"isi-respons")

        with mock.patch.object(bs.urllib.request, "urlopen", side_effect=fake_open):
            data = bs.http_get("https://contoh.test/a", timeout=37, retries=3)
        self.assertEqual(data, b"isi-respons")
        req = seen["req"]
        self.assertEqual(req.full_url, "https://contoh.test/a")
        # get_header mengembalikan None bila header tidak ada.
        self.assertEqual(req.get_header("User-agent"), bs.USER_AGENT)
        self.assertEqual(seen["timeout"], 37)

    def test_url_error_twice_then_success_three_calls(self):
        # Kegagalan pertama sebagai URLError, kedua sebagai OSError polos:
        # keduanya termasuk NET_ERRORS yang ditangkap http_get.
        calls = {"n": 0}

        def fake_open(req, timeout=None, **kw):
            calls["n"] += 1
            if calls["n"] == 1:
                raise urllib.error.URLError("putus-1")
            if calls["n"] == 2:
                raise OSError("putus-2")
            return _FakeResponse(b"menang")

        with mock.patch.object(bs.urllib.request, "urlopen", side_effect=fake_open):
            data = _quiet(bs.http_get, "https://contoh.test/b")
        self.assertEqual(data, b"menang")
        self.assertEqual(calls["n"], 3)

    def test_persistent_failure_raises_after_default_three_attempts(self):
        calls = {"n": 0}

        def fake_open(req, timeout=None, **kw):
            calls["n"] += 1
            raise urllib.error.URLError("selalu-gagal")

        with mock.patch.object(bs.urllib.request, "urlopen", side_effect=fake_open):
            with self.assertRaises(urllib.error.URLError):
                _quiet(bs.http_get, "https://contoh.test/c")
        self.assertEqual(calls["n"], 3)  # default retries=3

    def test_retry_count_parameter_honored(self):
        # retries=1 berarti tepat 1 percobaan urlopen lalu raise; tanpa
        # retries=0 (range(1,1) kosong) http_get melempar RuntimeError.
        calls = {"n": 0}

        def fake_open(req, timeout=None, **kw):
            calls["n"] += 1
            raise OSError("gagal")

        with mock.patch.object(bs.urllib.request, "urlopen", side_effect=fake_open):
            with self.assertRaises(OSError):
                _quiet(bs.http_get, "https://contoh.test/d", retries=1)
        self.assertEqual(calls["n"], 1)

        calls["n"] = 0
        with mock.patch.object(bs.urllib.request, "urlopen", side_effect=fake_open):
            with self.assertRaises(RuntimeError) as ctx:
                _quiet(bs.http_get, "https://contoh.test/ nol", retries=0)
        self.assertEqual(calls["n"], 0)
        self.assertIn("retries=0", str(ctx.exception))

    def test_content_length_mismatch_retried_then_success(self):
        # Jalur kecil (<1MB): header Content-Length lebih besar dari body
        # -> IncompleteRead -> ditangkap sebagai HTTPException -> retry.
        calls = {"n": 0}

        def fake_open(req, timeout=None, **kw):
            calls["n"] += 1
            if calls["n"] == 1:
                return _FakeResponse(b"pendek", headers={"Content-Length": "99"})
            return _FakeResponse(b"panjang-ok", headers={"Content-Length": "10"})

        with mock.patch.object(bs.urllib.request, "urlopen", side_effect=fake_open):
            data = _quiet(bs.http_get, "https://contoh.test/e")
        self.assertEqual(data, b"panjang-ok")
        self.assertEqual(calls["n"], 2)

    def test_large_download_progress_and_mismatch(self):
        # Jalur besar (>=1MB): membaca per chunk 256KiB; jumlah byte akhir
        # dibandingkan dengan Content-Length, selisih -> IncompleteRead.
        payload = b"x" * (1_000_000 + 4)

        def good_open(req, timeout=None, **kw):
            return _FakeResponse(payload, headers={"Content-Length": str(len(payload))})

        err = io.StringIO()
        with mock.patch.object(bs.urllib.request, "urlopen", side_effect=good_open):
            with redirect_stderr(err):
                data = bs.http_get("https://contoh.test/besar")
        self.assertEqual(data, payload)
        self.assertIn("unduh 10%", err.getvalue())  # progres per 10% dicetak

        def short_open(req, timeout=None, **kw):
            return _FakeResponse(
                b"y" * 100, headers={"Content-Length": str(len(payload))}
            )

        with mock.patch.object(bs.urllib.request, "urlopen", side_effect=short_open):
            with self.assertRaises(http.client.IncompleteRead):
                _quiet(bs.http_get, "https://contoh.test/besar2")

    def test_max_bytes_rejected_without_retry(self):
        # Body melebihi max_bytes -> ValueError langsung, tanpa retry.
        calls = {"n": 0}

        def fake_open(req, timeout=None, **kw):
            calls["n"] += 1
            return _FakeResponse(b"x" * 100)

        with mock.patch.object(bs.urllib.request, "urlopen", side_effect=fake_open):
            with self.assertRaises(ValueError):
                _quiet(bs.http_get, "https://contoh.test/oversize", max_bytes=10)
        self.assertEqual(calls["n"], 1)

    def test_max_bytes_forwarded_via_get_json(self):
        seen = {}

        def fake_http_get(url, **kw):
            seen.update(kw)
            return b'{"a": 3}'

        with mock.patch.object(bs, "http_get", side_effect=fake_http_get):
            out = bs.get_json("https://contoh.test/j4", max_bytes=99)
        self.assertEqual(out, {"a": 3})
        self.assertEqual(seen, {"max_bytes": 99})


class TestGetJson(_FrozenBuildStats):
    def test_bad_json_then_good(self):
        # get_json hanya me-retry JSONDecodeError/UnicodeDecodeError (bukan
        # error jaringan, yang sudah ditangani http_get di lapis bawah).
        with mock.patch.object(bs, "http_get", side_effect=[b"bad", b'{"a":1}']):
            out = _quiet(bs.get_json, "https://contoh.test/j1")
        self.assertEqual(out, {"a": 1})

    def test_persistent_bad_json_raises_after_three_calls(self):
        calls = {"n": 0}

        def fake_http_get(url, **kw):
            calls["n"] += 1
            return b"bukan json"

        with mock.patch.object(bs, "http_get", side_effect=fake_http_get):
            with self.assertRaises(json.JSONDecodeError):
                _quiet(bs.get_json, "https://contoh.test/j2")
        self.assertEqual(calls["n"], 3)

    def test_kwargs_forwarded_to_http_get(self):
        seen = {}

        def fake_http_get(url, **kw):
            seen.update(kw)
            return b'{"a": 2}'

        with mock.patch.object(bs, "http_get", side_effect=fake_http_get):
            out = bs.get_json("https://contoh.test/j3", timeout=60, retries=1)
        self.assertEqual(out, {"a": 2})
        self.assertEqual(seen, {"timeout": 60, "retries": 1})


# ---------------------------------------------------------------------------
# B. current_hour_seq + seq_path
# ---------------------------------------------------------------------------


class TestHourSeq(_FrozenBuildStats, _TempCache):
    def test_parses_sequence_number(self):
        body = b"2026-12-15T11:00:00Z\nsequenceNumber=12345\n"
        with mock.patch.object(bs, "http_get", return_value=body):
            self.assertEqual(_quiet(bs.current_hour_seq), 12345)

    def test_missing_line_runtime_error(self):
        with mock.patch.object(bs, "http_get", return_value=b"tidak-ada-sekuens\n"):
            with self.assertRaises(RuntimeError):
                _quiet(bs.current_hour_seq)

    def test_non_int_value_propagates_value_error(self):
        # Perilaku aktual: int("abc") melempar ValueError mentah yang
        # TIDAK dibungkus RuntimeError; pin apa adanya.
        with mock.patch.object(bs, "http_get", return_value=b"sequenceNumber=abc\n"):
            with self.assertRaises(ValueError):
                _quiet(bs.current_hour_seq)

    def test_seq_path_formatting(self):
        # Formula aktual: f"{seq:09d}" lalu kelompok 3/3/3.
        self.assertEqual(bs.seq_path(0), "000/000/000")
        self.assertEqual(bs.seq_path(1234567), "001/234/567")
        self.assertEqual(bs.seq_path(12345), "000/012/345")
        self.assertEqual(bs.seq_path(999_999_999), "999/999/999")


# ---------------------------------------------------------------------------
# C. fetch_users
# ---------------------------------------------------------------------------


def _user_payload(uid):
    return {
        "users": [
            {
                "user": {
                    "id": uid,
                    "display_name": f"Mapper{uid}",
                    "account_created": "2026-01-01T00:00:00Z",
                    "changesets": {"count": uid},
                }
            }
        ]
    }


class TestFetchUsers(_FrozenBuildStats):
    def test_success_mapping_shape(self):
        def fake(url, **kw):
            return {
                "users": [
                    {
                        "user": {
                            "id": 7,
                            "display_name": "Ada",
                            "account_created": "2025-05-05T00:00:00Z",
                            "changesets": {"count": 42},
                        }
                    },
                    {"user": {"id": 8}},  # tanpa display_name/changesets
                    {"user": {"id": 9, "display_name": "", "changesets": "aneh"}},
                ]
            }

        with mock.patch.object(bs, "get_json", side_effect=fake):
            users = _quiet(bs.fetch_users, [7, 8, 9])
        self.assertEqual(
            users[7],
            {
                "name": "Ada",
                "account_created": "2025-05-05T00:00:00Z",
                "changesets_total": 42,
            },
        )
        self.assertEqual(users[8]["name"], "8")  # fallback str(uid)
        self.assertIsNone(users[8]["changesets_total"])
        self.assertEqual(users[9]["name"], "9")  # display_name kosong -> str(uid)
        self.assertIsNone(users[9]["changesets_total"])  # changesets non-dict

    def test_thousand_uids_ten_chunks(self):
        calls = []

        def fake(url, **kw):
            calls.append(url)
            # Ambil chunk dari query agar payload sesuai permintaan.
            uids = [int(x) for x in url.split("users=")[1].split(",")]
            return {"users": [{"user": {"id": u}} for u in uids]}

        with mock.patch.object(bs, "get_json", side_effect=fake):
            users = _quiet(bs.fetch_users, range(1, 1001))
        self.assertEqual(len(calls), 10)
        self.assertEqual(len(users), 1000)
        self.assertTrue(
            all(c.startswith(f"{bs.OSM_API}/users.json?users=") for c in calls)
        )

    def _chunk_fake(self, fail_chunks):
        """Fake get_json yang gagal (OSError) pada chunk bernomor tertentu."""
        state = {"n": 0}

        def fake(url, **kw):
            state["n"] += 1
            no = state["n"]
            if no in fail_chunks:
                raise OSError(f"chunk {no} gagal")
            uids = [int(x) for x in url.split("users=")[1].split(",")]
            return {"users": [{"user": {"id": u}} for u in uids]}

        return fake, state

    def test_two_of_ten_chunks_fail_partial_tolerated(self):
        # Batas aktual: pct > 20 raise; 2/10 = pas 20% -> ditoleransi.
        fake, state = self._chunk_fake({3, 7})
        with mock.patch.object(bs, "get_json", side_effect=fake):
            users = _quiet(bs.fetch_users, range(1, 1001))
        self.assertEqual(state["n"], 10)
        self.assertEqual(len(users), 800)  # 2 chunk x 100 hilang, sisanya utuh

    def test_three_of_ten_chunks_fail_runtime_error(self):
        fake, _ = self._chunk_fake({1, 5, 10})
        with mock.patch.object(bs, "get_json", side_effect=fake):
            with self.assertRaises(RuntimeError):
                _quiet(bs.fetch_users, range(1, 1001))

    def test_malformed_items_skipped(self):
        payload = {
            "users": [
                "bukan-dict",
                {"user": "bukan-dict"},
                {"user": {"id": None}},
                {"tanpa_user": True},
                {"user": {"id": 5, "display_name": "Lima"}},
            ]
        }
        err = io.StringIO()
        with mock.patch.object(bs, "get_json", return_value=payload):
            with redirect_stderr(err):
                users = bs.fetch_users([5])
        self.assertEqual(set(users), {5})
        self.assertIn("malformed dilewati", err.getvalue())

    def test_users_non_list_yields_empty(self):
        for payload in ({"users": "aneh"}, {}, ["bukan-dict"], None):
            with self.subTest(payload=payload):
                with mock.patch.object(bs, "get_json", return_value=payload):
                    self.assertEqual(_quiet(bs.fetch_users, [1, 2]), {})


# ---------------------------------------------------------------------------
# D. _opsional
# ---------------------------------------------------------------------------


class TestOpsional(_FrozenBuildStats):
    def test_value_passthrough(self):
        err = io.StringIO()
        with redirect_stderr(err):
            out = bs._opsional("SumberX", lambda: 123)
        self.assertEqual(out, 123)
        self.assertEqual(err.getvalue(), "")

    def test_raising_fn_none_and_stderr(self):
        # _opsional mencetak "  ! {nama} gagal: {e}" lalu traceback penuh
        # (traceback.print_exc ke stderr yang sama), lalu mengembalikan None.
        err = io.StringIO()
        with redirect_stderr(err):
            out = bs._opsional("SumberY", _boom)
        self.assertIsNone(out)
        text = err.getvalue()
        self.assertIn("SumberY gagal", text)
        self.assertIn("meledak-polos", text)
        self.assertIn("Traceback", text)


# ---------------------------------------------------------------------------
# E. fetch_forum + _forum_topic
# ---------------------------------------------------------------------------


def _topic(tid, **kw):
    t = {
        "id": tid,
        "slug": f"topik-{tid}",
        "title": f"Judul {tid}",
        "created_at": "2026-12-15T06:00:00Z",  # di dalam jendela beku
        "last_posted_at": "2026-12-15T10:00:00Z",  # di dalam jendela beku
        "bumped_at": "2026-12-15T10:00:00Z",
        "posts_count": 3,
        "views": 10,
        "last_poster_username": "mapper",
    }
    t.update(kw)
    return t


def _cat_page(topics, more=None):
    tl = {"topics": topics}
    if more is not None:
        tl["more_topics_url"] = more
    return {"topic_list": tl}


IN_WINDOW = "2026-12-15T10:00:00Z"  # START=12-14T12:00 <= ini <= NOW=12-15T12:00
OLD = "2026-12-10T10:00:00Z"  # sebelum START
FUTURE = "2026-12-15T13:00:00Z"  # sesudah NOW beku


class TestForumTopic(_FrozenBuildStats):
    def test_fancy_title_fallback_and_url(self):
        t = {
            "id": 9,
            "fancy_title": "Fancy <b>Judul</b>",
            "slug": "judulku",
            "created_at": IN_WINDOW,
            "last_posted_at": IN_WINDOW,
            "posts_count": 2,
            "views": 5,
            "last_poster_username": "ani",
        }
        row = bs._forum_topic(t, "kategori Indonesia")
        self.assertEqual(
            row["title"], "Fancy <b>Judul</b>"
        )  # title kosong -> fancy_title
        self.assertEqual(row["url"], f"{bs.FORUM}/t/judulku/9")
        self.assertEqual(row["source"], "kategori Indonesia")
        self.assertEqual(row["last_posted_at"], IN_WINDOW)

    def test_title_preferred_and_last_fallbacks(self):
        t = {
            "id": 3,
            "title": "Utama",
            "fancy_title": "Cadangan",
            "bumped_at": IN_WINDOW,
        }
        row = bs._forum_topic(t, "pencarian")
        self.assertEqual(row["title"], "Utama")
        self.assertEqual(row["last_posted_at"], IN_WINDOW)  # dari bumped_at
        self.assertIsNone(row["created_at"])

    def test_missing_slug_and_non_dict(self):
        row = bs._forum_topic({"id": 4}, "pencarian")
        self.assertEqual(row["url"], f"{bs.FORUM}/t/topic/4")  # slug default "topic"
        row2 = bs._forum_topic("bukan-dict", "pencarian")
        self.assertIsNone(row2["id"])
        self.assertEqual(row2["url"], f"{bs.FORUM}/t/topic/None")


class TestFetchForum(_FrozenBuildStats):
    def _fake(self, cat_pages, search_result, fail_search=False, cat_error=None):
        """Fake get_json: halaman kategori dibedakan via ?page=, pencarian via /search.json."""
        calls = {"cat": 0, "search": 0}

        def fake(url, **kw):
            if "/search.json" in url:
                calls["search"] += 1
                if fail_search:
                    raise OSError("search down")
                return search_result
            if cat_error is not None:
                raise cat_error
            page = int(url.rsplit("?page=", 1)[1])
            calls["cat"] += 1
            if page < len(cat_pages):
                return cat_pages[page]
            return _cat_page([])

        return fake, calls

    def test_in_window_kept_and_new_flag(self):
        fake, calls = self._fake(
            [_cat_page([_topic(1), _topic(2, created_at=OLD)])],
            {"topics": [], "posts": []},
        )
        with mock.patch.object(bs, "get_json", side_effect=fake):
            out = _quiet(bs.fetch_forum)
        self.assertEqual(out["active_topics"], 2)
        self.assertEqual(out["new_topics"], 1)  # hanya id 1 (created_at di jendela)
        by_id = {r["id"]: r for r in out["topics"]}
        self.assertTrue(by_id[1]["new"])
        self.assertFalse(by_id[2]["new"])
        self.assertEqual(out["category_url"], f"{bs.FORUM}/c/{bs.FORUM_CATEGORY}")
        self.assertEqual(calls["cat"], 1)  # tanpa more_topics_url: 1 halaman

    def test_future_topic_skipped_without_stopping_paging(self):
        page1 = _cat_page([_topic(1, last_posted_at=FUTURE), _topic(2)], more="lanjut")
        page2 = _cat_page([_topic(3)])
        fake, calls = self._fake([page1, page2], {"topics": [], "posts": []})
        with mock.patch.object(bs, "get_json", side_effect=fake):
            out = _quiet(bs.fetch_forum)
        self.assertEqual({r["id"] for r in out["topics"]}, {2, 3})  # 1 dilewati
        self.assertEqual(calls["cat"], 2)  # paging berlanjut ke halaman 2

    def test_unpinned_old_stops_paging(self):
        page1 = _cat_page([_topic(1), _topic(2, last_posted_at=OLD)], more="lanjut")
        page2 = _cat_page([_topic(3)])
        fake, calls = self._fake([page1, page2], {"topics": [], "posts": []})
        with mock.patch.object(bs, "get_json", side_effect=fake):
            out = _quiet(bs.fetch_forum)
        self.assertEqual({r["id"] for r in out["topics"]}, {1})
        self.assertEqual(calls["cat"], 1)  # berhenti: topik lama tak-pin menutup paging

    def test_pinned_old_continues_to_page2(self):
        page1 = _cat_page(
            [_topic(1), _topic(2, last_posted_at=OLD, pinned=True)], more="lanjut"
        )
        page2 = _cat_page([_topic(3)])
        fake, calls = self._fake([page1, page2], {"topics": [], "posts": []})
        with mock.patch.object(bs, "get_json", side_effect=fake):
            out = _quiet(bs.fetch_forum)
        self.assertEqual({r["id"] for r in out["topics"]}, {1, 3})  # 2 lama tak masuk
        self.assertEqual(calls["cat"], 2)

    def test_search_adds_new_and_dedupes_category(self):
        cat = [_topic(1, title="Versi Kategori")]
        search = {
            "topics": [_topic(1, title="Versi Pencarian"), _topic(9)],
            "posts": [
                {"topic_id": 1, "created_at": IN_WINDOW},  # duplikat: kategori menang
                {"topic_id": 9, "created_at": IN_WINDOW},  # baru dari pencarian
                {"topic_id": 9, "created_at": OLD},  # post lama: tak berpengaruh
            ],
        }
        fake, _ = self._fake([_cat_page(cat)], search)
        with mock.patch.object(bs, "get_json", side_effect=fake):
            out = _quiet(bs.fetch_forum)
        by_id = {r["id"]: r for r in out["topics"]}
        self.assertEqual(set(by_id), {1, 9})
        self.assertEqual(by_id[1]["source"], "kategori Indonesia")
        self.assertEqual(by_id[1]["title"], "Versi Kategori")
        self.assertEqual(by_id[9]["source"], "pencarian")

    def test_malformed_skipped(self):
        cat = [
            _topic(1),
            "bukan-dict",
            {"title": "tanpa id"},
            _topic(2, last_posted_at="bukan-waktu"),
            _topic(3, last_posted_at=None, bumped_at=None),
        ]  # keduanya kosong: dilewati
        search = {
            "topics": ["sampah", {"slug": "tanpa-id"}, _topic(9)],
            "posts": [
                "sampah",
                {"topic_id": 9},  # tanpa created_at
                {"topic_id": 9, "created_at": "bukan-waktu"},
                {"topic_id": 9, "created_at": IN_WINDOW},
            ],
        }
        fake, _ = self._fake([_cat_page(cat)], search)
        err = io.StringIO()
        with mock.patch.object(bs, "get_json", side_effect=fake):
            with redirect_stderr(err):
                out = bs.fetch_forum()
        self.assertEqual({r["id"] for r in out["topics"]}, {1, 9})
        self.assertIn("malformed dilewati", err.getvalue())

    def test_active_count_full_list_capped_15(self):
        # Kontrak aktual: active_topics = total semua topik aktif,
        # topics dibatasi 15 teratas (urut last_posted_at desc).
        topics = [_topic(i) for i in range(1, 21)]  # 20 topik
        fake, _ = self._fake([_cat_page(topics)], {"topics": [], "posts": []})
        with mock.patch.object(bs, "get_json", side_effect=fake):
            out = _quiet(bs.fetch_forum)
        self.assertEqual(out["active_topics"], 20)
        self.assertEqual(len(out["topics"]), 15)

    def test_new_boundary_at_start(self):
        # new=True iff created_at >= START (persis START termasuk baru).
        at_start = bs.iso(bs.START)
        before_start = bs.iso(bs.START - timedelta(seconds=1))
        cat = [_topic(1, created_at=at_start), _topic(2, created_at=before_start)]
        fake, _ = self._fake([_cat_page(cat)], {"topics": [], "posts": []})
        with mock.patch.object(bs, "get_json", side_effect=fake):
            out = _quiet(bs.fetch_forum)
        by_id = {r["id"]: r for r in out["topics"]}
        self.assertTrue(by_id[1]["new"])
        self.assertFalse(by_id[2]["new"])

    def test_search_failure_swallowed(self):
        # Asimetri pin: kegagalan search ditelan (except Exception per term),
        # hasil kategori tetap dikembalikan.
        fake, calls = self._fake([_cat_page([_topic(1)])], None, fail_search=True)
        err = io.StringIO()
        with mock.patch.object(bs, "get_json", side_effect=fake):
            with redirect_stderr(err):
                out = bs.fetch_forum()
        self.assertEqual([r["id"] for r in out["topics"]], [1])
        self.assertIn("pencarian forum", err.getvalue())
        self.assertEqual(calls["search"], 1)

    def test_category_failure_propagates(self):
        # Pin: kegagalan kategori PROPAGASI dari fetch_forum (di main dibungkus
        # _opsional). Berbeda dengan search yang ditelan.
        fake, _ = self._fake([], None, cat_error=OSError("kategori down"))
        with mock.patch.object(bs, "get_json", side_effect=fake):
            with self.assertRaises(OSError):
                _quiet(bs.fetch_forum)


# ---------------------------------------------------------------------------
# F. fetch_notes
# ---------------------------------------------------------------------------


def _square_province(
    name="Provinsi Uji", lo_lon=100.0, lo_lat=-5.0, hi_lon=101.0, hi_lat=-4.0
):
    ring = [
        [lo_lon, lo_lat],
        [hi_lon, lo_lat],
        [hi_lon, hi_lat],
        [lo_lon, hi_lat],
        [lo_lon, lo_lat],
    ]
    return {"name": name, "bbox": [lo_lon, lo_lat, hi_lon, hi_lat], "polys": [[ring]]}


def _note_feature(nid, coords, created, closed_at=None, comments=None):
    return {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": coords},
        "properties": {
            "id": nid,
            "date_created": created,
            "closed_at": closed_at,
            "comments": comments
            if comments is not None
            else [{"action": "opened", "text": "tolong cek", "user": "pembuka"}],
        },
    }


class TestFetchNotes(_FrozenBuildStats):
    def setUp(self):
        self.prov = _square_province()
        self.inside = (100.5, -4.5)

    def test_opened_closed_classification_and_closer(self):
        inside = self.inside
        created_in = "2026-12-15T09:00:00Z"  # dalam jendela beku
        closed_in = "2026-12-15T11:00:00Z"  # dalam jendela beku
        features = [
            # Dibuka & ditutup di jendela: masuk opened dan closed; closer =
            # user komentar "closed" TERAKHIR.
            _note_feature(
                1,
                inside,
                created_in,
                closed_in,
                comments=[
                    {"action": "opened", "text": "halo", "user": "pembuka"},
                    {"action": "closed", "text": "", "user": "penutup-awal"},
                    {"action": "closed", "text": "", "user": "penutup-akhir"},
                ],
            ),
            # Dibuat sebelum jendela, ditutup di jendela: HANYA closed.
            _note_feature(2, inside, "2026-12-01T09:00:00Z", closed_in),
            # Dibuka di jendela, tidak ditutup: hanya opened.
            _note_feature(3, inside, created_in),
            # Di luar provinsi: dibuang di region_of.
            _note_feature(4, (99.0, 0.0), created_in),
            # Dibuka sebelum jendela & tidak ditutup di jendela: tidak masuk.
            _note_feature(5, inside, "2026-12-01T09:00:00Z"),
        ]
        calls = []

        def fake(url, **kw):
            calls.append(url)
            return {"features": features}

        with mock.patch.object(bs, "get_json", side_effect=fake):
            out = _quiet(bs.fetch_notes, [self.prov])
        self.assertEqual(out["opened"], 2)
        self.assertEqual(out["closed"], 2)
        opened = {r["id"]: r for r in out["opened_list"]}
        closed = {r["id"]: r for r in out["closed_list"]}
        self.assertEqual(set(opened), {1, 3})
        self.assertEqual(set(closed), {1, 2})
        self.assertEqual(closed[1]["closed_by"], "penutup-akhir")
        self.assertTrue(opened[1]["closed"])
        self.assertEqual(opened[1]["closed_by"], "penutup-akhir")
        self.assertEqual(closed[1]["url"], "https://www.openstreetmap.org/note/1")
        # Tile kotak 5x5 yang menyentuh provinsi ini: tepat 1 panggilan.
        # Tile berangkat dari INDONESIA_BBOX (94.7,-11.2) langkah 5 derajat,
        # jadi tile yang menyentuh [100,-5,101,-4] adalah x=99.7, y=-6.2.
        self.assertEqual(len(calls), 1)
        self.assertIn("notes.json?", calls[0])
        self.assertIn("closed=1", calls[0])
        self.assertIn("limit=10000", calls[0])
        import urllib.parse as _up

        bbox = [
            float(v)
            for v in _up.parse_qs(_up.urlparse(calls[0]).query)["bbox"][0].split(",")
        ]
        self.assertAlmostEqual(bbox[0], 99.7)
        self.assertAlmostEqual(bbox[1], -6.2)
        self.assertAlmostEqual(bbox[2], 104.7)
        self.assertAlmostEqual(bbox[3], -1.2)

    def test_malformed_features_skipped_not_fatal(self):
        created_in = "2026-12-15T09:00:00Z"
        features = [
            "bukan-dict",
            {"properties": "bukan-dict"},
            {"properties": {}},  # tanpa id
            {"properties": {"id": 8}},  # tanpa geometry
            {
                "properties": {"id": 9},
                "geometry": {"coordinates": [100.5]},
            },  # coords <2
            _note_feature(10, self.inside, created_in),  # valid
            _note_feature(11, ["x", "y"], created_in),  # coords non-numerik
        ]
        err = io.StringIO()
        with mock.patch.object(bs, "get_json", return_value={"features": features}):
            with redirect_stderr(err):
                out = bs.fetch_notes([self.prov])
        self.assertEqual(out["opened"], 1)
        self.assertEqual(out["opened_list"][0]["id"], 10)
        self.assertIn("notes malformed", err.getvalue())

    def test_exactly_10000_truncation_warning(self):
        # Fitur duplikat id=1 sebanyak 10000: dedup via dict notes sehingga
        # hasil akhir tetap 1, tetapi peringatan truncation harus tercetak.
        feat = _note_feature(1, self.inside, "2026-12-15T09:00:00Z")
        err = io.StringIO()
        with mock.patch.object(
            bs, "get_json", return_value={"features": [feat] * 10000}
        ):
            with redirect_stderr(err):
                out = bs.fetch_notes([self.prov])
        self.assertIn("PERINGATAN", err.getvalue())
        self.assertIn("10000 feature", err.getvalue())
        self.assertEqual(out["opened"], 1)

    def test_caps_15_and_10(self):
        # Kontrak aktual: opened_list maks 15, closed_list maks 10;
        # field opened/closed tetap total penuh.
        feats = []
        for i in range(1, 21):
            feats.append(
                _note_feature(
                    i, self.inside, "2026-12-15T09:00:00Z", "2026-12-15T11:00:00Z"
                )
            )
        with mock.patch.object(bs, "get_json", return_value={"features": feats}):
            out = _quiet(bs.fetch_notes, [self.prov])
        self.assertEqual(out["opened"], 20)
        self.assertEqual(out["closed"], 20)
        self.assertEqual(len(out["opened_list"]), 15)
        self.assertEqual(len(out["closed_list"]), 10)

    def test_one_tile_exception_others_continue(self):
        # Dua provinsi berjauhan -> dua tile tersentuh. Tile pertama gagal
        # dengan OSError (NET_ERRORS): ditelan, tile kedua tetap diproses.
        far = _square_province(
            name="Jauh", lo_lon=130.0, lo_lat=0.0, hi_lon=131.0, hi_lat=1.0
        )
        calls = {"n": 0}

        def fake(url, **kw):
            calls["n"] += 1
            if calls["n"] == 1:
                raise OSError("tile putus")
            return {
                "features": [_note_feature(77, (130.5, 0.5), "2026-12-15T09:00:00Z")]
            }

        with mock.patch.object(bs, "get_json", side_effect=fake):
            out = _quiet(bs.fetch_notes, [self.prov, far])
        self.assertEqual(calls["n"], 2)
        self.assertEqual(out["opened"], 1)
        self.assertEqual(out["opened_list"][0]["province"], "Jauh")

    def test_non_net_error_tile_propagates(self):
        # Pin asimetri: hanya NET_ERRORS yang ditelan per tile; error lain
        # (mis. RuntimeError dari stub) PROPAGASI keluar fetch_notes.
        def fake(url, **kw):
            raise RuntimeError("bukan-error-jaringan")

        with mock.patch.object(bs, "get_json", side_effect=fake):
            with self.assertRaises(RuntimeError):
                _quiet(bs.fetch_notes, [self.prov])

    def test_regency_labelled_and_province_fallback(self):
        # ADM2 tersedia: titik di dalamnya -> regency berlabel Kab./Kota,
        # provinsi tetap dicatat. Titik di provinsi tetapi di luar ADM2
        # (atau regencies=None) -> regency None, provinsi jadi cadangan.
        kab = _square_province(
            name="Uji Barat", lo_lon=100.0, lo_lat=-5.0, hi_lon=100.6, hi_lat=-4.4
        )
        kota = _square_province(
            name="Kota Uji Timur", lo_lon=100.7, lo_lat=-5.0, hi_lon=101.0, hi_lat=-4.7
        )
        created_in = "2026-12-15T09:00:00Z"
        features = [
            _note_feature(21, (100.3, -4.8), created_in),  # Kab. Uji Barat
            _note_feature(22, (100.85, -4.85), created_in),  # Kota Uji Timur
            _note_feature(23, (100.65, -4.55), created_in),  # di luar ADM2
        ]
        with mock.patch.object(bs, "get_json", return_value={"features": features}):
            out = _quiet(bs.fetch_notes, [self.prov], [kab, kota])
        by_id = {r["id"]: r for r in out["opened_list"]}
        self.assertEqual(by_id[21]["regency"], "Kab. Uji Barat")
        self.assertEqual(by_id[21]["province"], "Provinsi Uji")
        self.assertEqual(by_id[22]["regency"], "Kota Uji Timur")
        self.assertIsNone(by_id[23]["regency"])
        self.assertEqual(by_id[23]["province"], "Provinsi Uji")
        # Tanpa ADM2: regency selalu None (JS jatuh ke provinsi).
        with mock.patch.object(bs, "get_json", return_value={"features": features}):
            out2 = _quiet(bs.fetch_notes, [self.prov])
        self.assertTrue(all(r["regency"] is None for r in out2["opened_list"]))

    def test_no_touching_tile_no_calls(self):
        # Provinsi di luar kotak Indonesia: tak ada tile tersentuh -> nol
        # panggilan jaringan, hasil kosong.
        far_away = _square_province(
            name="Atlantis", lo_lon=0.0, lo_lat=0.0, hi_lon=1.0, hi_lat=1.0
        )
        calls = {"n": 0}

        def fake(url, **kw):
            calls["n"] += 1
            return {"features": []}

        with mock.patch.object(bs, "get_json", side_effect=fake):
            out = _quiet(bs.fetch_notes, [far_away])
        self.assertEqual(calls["n"], 0)
        self.assertEqual(
            out, {"opened": 0, "closed": 0, "opened_list": [], "closed_list": []}
        )


# ---------------------------------------------------------------------------
# G. fetch_tasking_manager
# ---------------------------------------------------------------------------


def _tm_project(pid, updated="2026-12-15T10:00:00Z"):
    return {
        "projectId": pid,
        "name": f"Proyek {pid}",
        "organisationName": "HOT",
        "percentMapped": 50,
        "percentValidated": 25,
        "lastUpdated": updated,
    }


class TestFetchTaskingManager(_FrozenBuildStats):
    def test_host1_fails_host2_used_and_kwargs(self):
        calls = []

        def fake(url, **kw):
            calls.append((url, kw))
            if bs.TM_API_HOSTS[0] in url:
                raise OSError("host1 down")
            return {
                "results": [_tm_project(1), _tm_project(2, updated="bukan-waktu")],
                "pagination": {"total": 2, "pageSize": 2},
            }

        err = io.StringIO()
        with mock.patch.object(bs, "get_json", side_effect=fake):
            with redirect_stderr(err):
                out = bs.fetch_tasking_manager()
        self.assertIsNotNone(out)
        assert out is not None
        self.assertEqual([r["id"] for r in out["projects"]], [1, 2])
        self.assertEqual(out["active_24h"], 1)  # lastUpdated malformed -> False
        self.assertFalse(out["projects"][1]["active_24h"])
        self.assertEqual(len(calls), 2)  # host1 gagal sekali, host2 satu halaman
        for _, kw in calls:
            self.assertEqual(kw, {"timeout": 60, "retries": 1})
        self.assertIn("Tasking Manager", err.getvalue())

    def test_pagination_termination_via_total(self):
        # total=3, pageSize=2: halaman 1 (2 hasil) -> page*eff_size(2) < 3
        # lanjut; halaman 2 (1 hasil, id 3) -> seen(3) >= total(3) berhenti.
        calls = []

        def fake(url, **kw):
            calls.append(url)
            if "page=1" in url:
                return {
                    "results": [_tm_project(1), _tm_project(2)],
                    "pagination": {"total": 3, "pageSize": 2},
                }
            if "page=2" in url:
                return {
                    "results": [_tm_project(3)],
                    "pagination": {"total": 3, "pageSize": 2},
                }
            raise AssertionError("halaman tak terduga: " + url)

        with mock.patch.object(bs, "get_json", side_effect=fake):
            out = _quiet(bs.fetch_tasking_manager)
        self.assertIsNotNone(out)
        assert out is not None
        self.assertEqual(len(calls), 2)
        self.assertEqual([r["id"] for r in out["projects"]], [1, 2, 3])

    def test_pagination_short_page_without_total(self):
        # Tanpa total: pageSize=2, halaman 2 hanya 1 hasil (< pageSize) -> berhenti.
        calls = []

        def fake(url, **kw):
            calls.append(url)
            if "page=1" in url:
                return {
                    "results": [_tm_project(1), _tm_project(2)],
                    "pagination": {"pageSize": 2},
                }
            return {"results": [_tm_project(3)], "pagination": {"pageSize": 2}}

        with mock.patch.object(bs, "get_json", side_effect=fake):
            out = _quiet(bs.fetch_tasking_manager)
        self.assertIsNotNone(out)
        assert out is not None
        self.assertEqual(len(calls), 2)
        self.assertEqual(len(out["projects"]), 3)

    def test_metadata_variant_and_root_variant(self):
        # Varian metadata: total/pageSize di key "metadata".
        def fake_meta(url, **kw):
            if "page=1" in url:
                return {
                    "results": [_tm_project(1)],
                    "metadata": {"total": 1, "pageSize": 1},
                }
            raise AssertionError("tak boleh paging: " + url)

        with mock.patch.object(bs, "get_json", side_effect=fake_meta):
            out = _quiet(bs.fetch_tasking_manager)
        self.assertIsNotNone(out)
        assert out is not None
        self.assertEqual([r["id"] for r in out["projects"]], [1])

        # Varian root: total/pageSize (atau page_size) langsung di root.
        def fake_root(url, **kw):
            if "page=1" in url:
                return {"results": [_tm_project(5)], "total": 1, "page_size": 1}
            raise AssertionError("tak boleh paging: " + url)

        with mock.patch.object(bs, "get_json", side_effect=fake_root):
            out = _quiet(bs.fetch_tasking_manager)
        self.assertIsNotNone(out)
        assert out is not None
        self.assertEqual([r["id"] for r in out["projects"]], [5])

    def test_dedup_project_id(self):
        def fake(url, **kw):
            return {
                "results": [
                    _tm_project(1),
                    _tm_project(1),
                    _tm_project(None),
                    "sampah",
                    _tm_project(2),
                ],
                "pagination": {"total": 2, "pageSize": 10},
            }

        with mock.patch.object(bs, "get_json", side_effect=fake):
            out = _quiet(bs.fetch_tasking_manager)
        self.assertIsNotNone(out)
        assert out is not None
        self.assertEqual([r["id"] for r in out["projects"]], [1, 2])
        self.assertEqual(
            out["projects"][0]["url"], "https://tasks.hotosm.org/projects/1"
        )

    def test_both_hosts_fail_returns_none(self):
        def fake(url, **kw):
            raise OSError("semua host down")

        with mock.patch.object(bs, "get_json", side_effect=fake):
            self.assertIsNone(_quiet(bs.fetch_tasking_manager))

    def test_fifty_page_cap_returns_partial(self):
        # Halaman selalu penuh (1 hasil baru, pageSize=1) tanpa total:
        # berhenti tepat di 50 panggilan dengan baris parsial, bukan raise.
        calls = {"n": 0}

        def fake(url, **kw):
            calls["n"] += 1
            return {
                "results": [_tm_project(calls["n"])],
                "pagination": {"pageSize": 1},
            }  # tanpa total

        err = io.StringIO()
        with mock.patch.object(bs, "get_json", side_effect=fake):
            with redirect_stderr(err):
                out = bs.fetch_tasking_manager()
        self.assertEqual(calls["n"], 50)
        self.assertIsNotNone(out)
        assert out is not None
        self.assertEqual(len(out["projects"]), 10)  # rows[:10]
        self.assertEqual(out["active_24h"], 50)  # dihitung atas semua baris
        self.assertIn("batas 50 halaman", err.getvalue())


# ---------------------------------------------------------------------------
# H. parse_time matrix (drift guard bs.parse_time vs co._parse_time)
# ---------------------------------------------------------------------------

UTC = UTC


def _dt(s):
    return datetime.fromisoformat(s)


# (label, input, hasil UTC yang diharapkan) — dipin dari implementasi aktual;
# kedua implementasi identik dan diuji bersama agar drift tertangkap.
PARSE_OK = [
    ("offset +0700", "2026-12-11T09:00:00+0700", "2026-12-11T02:00:00+00:00"),
    ("offset +07", "2026-12-11T09:00:00+07", "2026-12-11T02:00:00+00:00"),
    ("offset +07:00", "2026-12-11T09:00:00+07:00", "2026-12-11T02:00:00+00:00"),
    ("offset negatif -0500", "2026-12-11T09:00:00-0500", "2026-12-11T14:00:00+00:00"),
    ("bentuk spasi UTC", "2026-12-11 09:00:00 UTC", "2026-12-11T09:00:00+00:00"),
    ("fraksional Z", "2026-12-11T09:00:00.123Z", "2026-12-11T09:00:00.123000+00:00"),
    ("naif dianggap UTC", "2026-12-11T09:00:00", "2026-12-11T09:00:00+00:00"),
    ("spasi dipersingkat ke T", "2026-12-11 09:00:00", "2026-12-11T09:00:00+00:00"),
    ("z huruf kecil", "2026-12-11T09:00:00z", "2026-12-11T09:00:00+00:00"),
]

PARSE_BAD = [
    ("bulan 13", "2026-13-11T09:00:00Z"),
    ("jam 25", "2026-12-11T25:00:00Z"),
    ("tanpa T", "2026-12-11"),
    ("bukan string int", 1700000000),
    ("None", None),
]


class TestParseTimeParity(_FrozenBuildStats):
    def test_valid_matrix_both_identical(self):
        for label, text, expected_iso in PARSE_OK:
            expected = _dt(expected_iso)
            with self.subTest(label=label):
                got_bs = bs.parse_time(text)
                got_co = co._parse_time(text)
                self.assertEqual(got_bs, expected)
                self.assertEqual(got_co, expected)
                self.assertEqual(got_bs, got_co)
                self.assertEqual(got_bs.tzinfo, UTC)

    def test_invalid_matrix_both_raise_value_error(self):
        # Kedua implementasi melempar ValueError untuk semua input buruk
        # (termasuk non-string) — pin, jangan ubah ke TypeError.
        for label, bad in PARSE_BAD:
            with self.subTest(label=label):
                with self.assertRaises(ValueError):
                    bs.parse_time(bad)
                with self.assertRaises(ValueError):
                    co._parse_time(bad)

    def test_offset_hh_without_colon_only_with_T(self):
        # Cabang m2 mensyaratkan "T" ada: "+07" pada bentuk spasi TANPA
        # normalisasi tetap gagal karena text menjadi "...T...+07" lalu
        # fromisoformat menolak offset dua digit di CPython 3.11+.
        # Pin perilaku aktual kedua implementasi (identik).
        text = "2026-12-11T09:00:00+07"
        self.assertEqual(bs.parse_time(text), co._parse_time(text))


# ---------------------------------------------------------------------------
# I. Perf smokes (budget longgar; baseline terukur lihat komentar per uji)
# ---------------------------------------------------------------------------


def _big_osc_gz(n):
    """*.osc.gz sintetis n node dalam satu <create>, changeset 1000..1999.

    Dibangun di luar timer agar biaya fixture tidak mencemari pengukuran.
    Setiap node changeset=1000+(i%1000), timestamp tetap, satu tag highway.
    """
    parts = ["<osmChange><create>"]
    ap = parts.append
    for i in range(1, n + 1):
        cs = 1000 + (i % 1000)
        ap(
            f'<node id="{i}" changeset="{cs}" timestamp="2026-12-15T10:00:00Z">'
            f'<tag k="highway" v="residential"/></node>'
        )
    ap("</create></osmChange>")
    return gzip.compress("".join(parts).encode("utf-8"))


class TestPerfSummarizeDiff(_FrozenBuildStats):
    # Baseline terukur lokal CPython 3.14 (mesin dev): N=200k, gen XML ~0.11s,
    # gzip ~0.80s, sparse ~1.36s, dense ~3.43s. Brief melaporkan sparse 1.58s /
    # dense 2.76s pada pengukuran awal. CI 3.14 diasumsikan <=2x lebih lambat,
    # jadi budget ~5x baseline: sparse <10s, dense <15s. Total waktu tambahan
    # suite dari kelas ini ~5-8s (fixture <1s + dua pass parse).
    N = 200_000

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.raw_gz = _big_osc_gz(cls.N)

    def test_sparse_candidates_fast_and_correct(self):
        # 1% kandidat: 10 dari 1000 changeset (setiap cs muncul N/1000=200x).
        candidates = {1000 + k for k in range(0, 1000, 100)}
        out_buf = io.StringIO()
        t0 = time.perf_counter()
        with redirect_stdout(out_buf):
            summ = bs.summarize_diff(self.raw_gz, candidates)
        elapsed = time.perf_counter() - t0
        print(f"[perf] summarize_diff sparse N={self.N}: {elapsed:.2f}s")
        self.assertLess(elapsed, 10.0)  # baseline 1.36-1.58s lokal; budget ~6x
        self.assertEqual(len(summ), 10)
        self.assertEqual(summ["1000"]["create"], {"node": 200})
        self.assertEqual(summ["1000"]["tags"], {"highway=residential": 200})
        self.assertNotIn("1001", summ)

    def test_dense_candidates_fast_and_correct(self):
        candidates = {1000 + k for k in range(1000)}  # 100%
        out_buf = io.StringIO()
        t0 = time.perf_counter()
        with redirect_stdout(out_buf):
            summ = bs.summarize_diff(self.raw_gz, candidates)
        elapsed = time.perf_counter() - t0
        print(f"[perf] summarize_diff dense N={self.N}: {elapsed:.2f}s")
        self.assertLess(elapsed, 15.0)  # baseline 2.76-3.43s lokal; budget ~4-5x
        self.assertEqual(len(summ), 1000)
        self.assertEqual(summ["1000"]["create"], {"node": 200})
        self.assertEqual(summ["1999"]["create"], {"node": 200})


class TestPerfRegionOf(_FrozenBuildStats):
    # Baseline terukur lokal: 514 regency ring 200 titik x 10.000 titik grid,
    # pass ganda provinsi+regency = 1.86s (brief: 1.36s). Budget <10s.
    # Provinsi sengaja KECIL (radius 2) agar hampir semua titik miss di pass
    # provinsi dan benar-benar menjalankan pass regency penuh -- meniru pola
    # produksi sesungguhnya. Budget 10s (bukan 7s brief) memberi ruang
    # contention saat suite discover penuh berjalan bersamaan di mesin CI.
    def test_double_pass_smoke(self):
        def ring(cx, cy, r, nv=200):
            return [
                [
                    cx + r * math.cos(2 * math.pi * k / nv),
                    cy + r * math.sin(2 * math.pi * k / nv),
                ]
                for k in range(nv)
            ]

        provinces = []
        for pi in range(2):
            pts = ring(105 + pi * 20, 0, 2.0)
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            provinces.append(
                {
                    "name": f"Prov{pi}",
                    "bbox": [min(xs), min(ys), max(xs), max(ys)],
                    "polys": [[pts]],
                }
            )
        regencies = []
        for ri in range(514):
            cx = 95 + (ri % 46)
            cy = -10 + (ri // 46)
            pts = ring(cx, cy, 0.45)
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            regencies.append(
                {
                    "name": f"Reg{ri}",
                    "bbox": [min(xs), min(ys), max(xs), max(ys)],
                    "polys": [[pts]],
                }
            )
        grid = [(95 + (i % 100) * 0.46, -10 + (i // 100) * 0.2) for i in range(10_000)]

        t0 = time.perf_counter()
        hits = 0
        for lon, lat in grid:
            if bs.region_of(lon, lat, provinces) or bs.region_of(lon, lat, regencies):
                hits += 1
        elapsed = time.perf_counter() - t0
        print(f"[perf] region_of double 514x200 10k pts: {elapsed:.2f}s hits={hits}")
        self.assertLess(elapsed, 10.0)  # baseline 1.36-1.86s; budget ~5-7x
        self.assertGreater(hits, 1000)  # titik benar-benar teratribusi, bukan nol


class TestPerfLoadHoursSmoke(_FrozenBuildStats, _TempCache):
    # Smoke murah untuk load_hour_summaries 25 jam (stub pola test_regression):
    # http_get mengembalikan gz mungil, current_hour_seq distub. Menghindari
    # duplikasi berat; target wall <2s.
    def test_mocked_25_hours_under_two_seconds(self):
        xml = _gz(
            "<osmChange><create>"
            '<node id="1" changeset="7" timestamp="2026-12-15T10:00:00Z"/>'
            "</create></osmChange>"
        )
        _quiet_write = None  # hindari impor tak terpakai; semua lewat _quiet
        t0 = time.perf_counter()
        with (
            _freeze_sleep(),
            mock.patch.object(bs, "current_hour_seq", return_value=1000),
            mock.patch.object(bs, "http_get", return_value=xml),
        ):
            summaries, _failed = _quiet(bs.load_hour_summaries, {7})
        elapsed = time.perf_counter() - t0
        print(f"[perf] load_hour_summaries mocked-25: {elapsed:.2f}s")
        self.assertLess(elapsed, 2.0)
        self.assertEqual(len(summaries), 25)
        self.assertTrue(all(s["7"]["create"]["node"] == 1 for s in summaries))
        self.assertTrue((self.tmp / "hours" / "1000.v2.json").exists())
        del _quiet_write


if __name__ == "__main__":
    unittest.main(verbosity=2)
