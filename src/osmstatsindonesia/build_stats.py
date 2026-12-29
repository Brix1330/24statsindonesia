#!/usr/bin/env python3
"""
24 jam OSM Indonesia — pengolah data OSM 24 jam terakhir.
Menulis site/data/data.json. Hanya pustaka standar Python.
Sumber: OSM API (changesets, users), replikasi planet.osm, Osmose,
geoBoundaries (batas provinsi/kabupaten, di-cache).
"""

import argparse
import gzip
import http.client
import io
import json
import math
import os
import random
import re
import sys
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

# ---------------------------------------------------------------------------
# Pengaturan
# ---------------------------------------------------------------------------
from osmstatsindonesia import ROOT

CACHE = os.path.join(ROOT, "cache")
HOURS_DIR = os.path.join(CACHE, "hours")
DEFAULT_OUT = os.path.join(ROOT, "site", "data", "data.json")
PROVINCES_FILE = os.path.join(CACHE, "provinces.geojson")
REGENCIES_FILE = os.path.join(CACHE, "regencies.geojson")
MONTHLY_DIR = os.path.join(CACHE, "monthly")

OSM_API = "https://api.openstreetmap.org/api/0.6"
REPL_HOUR = "https://planet.openstreetmap.org/replication/hour"
OSMOSE = "https://osmose.openstreetmap.fr/en/issues/open.json"
GEOBOUNDARIES_API = "https://www.geoboundaries.org/api/current/gbOpen/IDN/ADM1/"
GEOBOUNDARIES_ADM2_API = "https://www.geoboundaries.org/api/current/gbOpen/IDN/ADM2/"

# Forum OSM (Discourse)
FORUM = "https://community.openstreetmap.org"
FORUM_CATEGORY = "communities/id/58"  # kategori Communities > Indonesia
FORUM_SEARCH_TERMS = ["indonesia"]  # dicari juga di kategori lain

# BBox kasar Indonesia (min_lon, min_lat, max_lon, max_lat).
INDONESIA_BBOX = (94.7, -11.2, 141.1, 6.3)

# Changeset bbox >5 derajat = non-lokal, dilewati.
MAX_CHANGESET_SPAN_DEG = 5.0

# Akun <N hari = new mapper (env NEW_MAPPER_DAYS, default 1).
NEW_MAPPER_DAYS = int(os.environ.get("NEW_MAPPER_DAYS", "1"))

# Maks seq diff gagal sebelum build dibatalkan.
MAX_FAILED_SEQS = 2

# Akun admin ditandai di daftar kontributor teratas.
ADMIN_USERS = {
    "Deanna Earley",
    "Dorothea",
    "EdLoach",
    "Firefishy",
    "Gnonthgol",
    "Harry Wood",
    "Lyx",
    "Mateusz Konieczny",
    "Minh Nguyen",
    "Pigsonthewing",
    "Reneman",
    "SomeoneElse",
    "Steve",
    "Tigerfell",
    "ToeBee",
    "TomH",
    "Uboot",
    "Wynndale",
    "Yurik",
}

# Akun moderator ditandai di daftar kontributor teratas.
MOD_USERS = {
    "Anton Khorev",
    "clairedelune",
    "edvac",
    "ElliottPlack",
    "Fizzie-DWG",
    "GeoMechain",
    "Glassman",
    "jeslop",
    "kmpoppe",
    "marczoutendijk",
    "mavl",
    "OSMF Data Working Group",
    "OSMF Redaction Account",
    "pnorman",
    "Polarbear-repair",
    "Redaction Account Bugfix",
    "richlv",
    "RicoElectrico",
    "_sev",
    "skquinn",
    "Stereo",
    "Supaplex",
    "Taya_S",
    "trigpoint",
    "woodpeck",
    "woodpeck_repair",
}

# Simpan juga nilai untuk tag kunci ini.
VALUE_KEYS = {
    "highway",
    "building",
    "amenity",
    "landuse",
    "natural",
    "shop",
    "leisure",
    "waterway",
    "place",
    "railway",
    "tourism",
    "man_made",
    "power",
    "barrier",
    "surface",
    "office",
    "healthcare",
    "religion",
    "boundary",
    "water",
}

USER_AGENT = os.environ.get(
    "OSM_USER_AGENT",
    "24hoursosmstatsindonesia/1.0 (+https://github.com/)",
)

NOW = datetime.now(UTC).replace(microsecond=0)
START = NOW - timedelta(hours=24)


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

NET_ERRORS = (
    urllib.error.URLError,
    OSError,
    http.client.HTTPException,
    json.JSONDecodeError,
    UnicodeDecodeError,
)


def http_get(url, timeout=120, retries=3, max_bytes=None):
    last = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                cl = r.headers.get("Content-Length")
                total = int(cl) if cl and cl.isdigit() else None
                if max_bytes is not None and total is not None and total > max_bytes:
                    raise ValueError(
                        f"Respons {url} melebihi batas ukuran ({total} > {max_bytes} byte)"
                    )
                if total and total >= 1_000_000:
                    chunk_size = 256 * 1024
                    next_pct = 10
                    downloaded = 0
                    buf = io.BytesIO()
                    while True:
                        chunk = r.read(chunk_size)
                        if not chunk:
                            break
                        buf.write(chunk)
                        downloaded += len(chunk)
                        if max_bytes is not None and downloaded > max_bytes:
                            raise ValueError(
                                f"Respons {url} melebihi batas ukuran ({downloaded} > {max_bytes} byte)"
                            )
                        pct = (downloaded * 100) // total
                        if pct >= next_pct:
                            print(
                                f"    unduh {next_pct}% ({downloaded / 1_048_576:.1f} MB)",
                                file=sys.stderr,
                                flush=True,
                            )
                            next_pct += 10
                    data = buf.getvalue()
                    if total is not None and len(data) != total:
                        raise http.client.IncompleteRead(data, total - len(data))
                    return data
                else:
                    if max_bytes is not None:
                        data = r.read(max_bytes + 1)
                        if len(data) > max_bytes:
                            raise ValueError(
                                f"Respons {url} melebihi batas ukuran (>{max_bytes} byte)"
                            )
                    else:
                        data = r.read()
                    if total is not None and len(data) != total:
                        raise http.client.IncompleteRead(data, total - len(data))
                    return data
        except ValueError:
            raise
        except urllib.error.HTTPError as e:
            last = e
            if e.code == 429:
                retry_after = e.headers.get("Retry-After")
                if retry_after is not None:
                    try:
                        wait = int(retry_after)
                    except ValueError:
                        wait = 60
                else:
                    wait = min(60, 5 * attempt * (1 + random.random()))
                print(
                    f"  ! {url} percobaan {attempt}: HTTP 429 rate-limited, "
                    f"menunggu {wait} detik",
                    file=sys.stderr,
                )
                time.sleep(wait)
                continue
            print(f"  ! {url} percobaan {attempt}: {e}", file=sys.stderr)
            time.sleep(5 * attempt)
        except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
            last = e
            print(f"  ! {url} percobaan {attempt}: {e}", file=sys.stderr)
            time.sleep(5 * attempt)
    if last is None:
        raise RuntimeError(f"http_get gagal total untuk {url} (retries={retries})")
    raise last


def get_json(url, **kw):
    last = None
    for attempt in range(1, 4):
        try:
            data = http_get(url, **kw)
            return json.loads(data)
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            last = e
            if attempt >= 3:
                raise
            print(
                f"  ! {url} decode JSON gagal percobaan {attempt}: {e}", file=sys.stderr
            )
            time.sleep(2 * attempt)
    if last is None:
        raise RuntimeError(f"get_json gagal untuk {url}")
    raise last


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_time(s):
    # Terima "2026-12-11T09:00:00Z", offset "+07:00", "... UTC",
    # dan waktu tanpa zona (dianggap UTC).
    if not isinstance(s, str):
        raise ValueError(f"timestamp bukan string: {s!r}")
    text = s.strip()
    if text.endswith(" UTC"):
        text = text[:-4].strip()
    if "T" not in text and " " in text:
        text = text.replace(" ", "T", 1)
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    # fromisoformat terima "+hh:mm"; normalisasi "+hhmm"/"+hh" agar konsisten.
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


def atomic_write_bytes(path, data):
    """Tulis filecache secara atomik: gagal di tengah tidak merusak file lama."""
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    try:
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def atomic_write_json(path, obj, **kw):
    kw["allow_nan"] = False
    atomic_write_bytes(path, json.dumps(obj, **kw).encode("utf-8"))


# ---------------------------------------------------------------------------
# Batas wilayah (provinsi & kabupaten/kota) + point in polygon
# ---------------------------------------------------------------------------


def load_boundaries(path, api_url, label):
    def extract_regions(gdata):
        regions = []
        for feat in gdata["features"]:
            try:
                if not isinstance(feat, dict):
                    continue
                raw_props = feat.get("properties")
                if not isinstance(raw_props, dict):
                    continue
                name = raw_props.get("shapeName") or raw_props.get("name") or "?"
                geom = feat.get("geometry")
                if not isinstance(geom, dict):
                    continue
                coords = geom.get("coordinates")
                polys: Any
                if geom.get("type") == "MultiPolygon":
                    polys = coords
                elif geom.get("type") == "Polygon":
                    polys = [coords]
                else:
                    # Tipe geometri tak duga dilewati.
                    continue
                if not isinstance(polys, list) or not polys:
                    raise ValueError("struktur poligon tidak valid atau kosong")
                for poly in polys:
                    if not isinstance(poly, list) or not poly:
                        raise ValueError("struktur poligon tidak valid atau kosong")
                    for ring in poly:
                        if not isinstance(ring, list) or not ring:
                            raise ValueError("struktur ring tidak valid atau kosong")
                        for point in ring:
                            if not isinstance(point, list | tuple) or len(point) < 2:
                                raise ValueError("titik koordinat tidak valid")
                            lon, lat = point[0], point[1]
                            if (
                                type(lon) is bool
                                or type(lat) is bool
                                or not isinstance(lon, int | float)
                                or not isinstance(lat, int | float)
                            ):
                                raise ValueError("koordinat bukan angka")
                            if not math.isfinite(lon) or not math.isfinite(lat):
                                raise ValueError("koordinat tidak berhingga")
                            if not (-180 <= lon <= 180 and -90 <= lat <= 90):
                                raise ValueError("koordinat di luar rentang lon/lat")
                xs = [p[0] for poly in polys for p in poly[0]]
                ys = [p[1] for poly in polys for p in poly[0]]
                if not xs:
                    continue
            except (KeyError, IndexError, TypeError, ValueError, AttributeError) as e:
                print(f"  ! Fitur batas {label} dilewati: {e}", file=sys.stderr)
                continue
            regions.append(
                {
                    "name": name,
                    "polys": polys,
                    "bbox": (min(xs), min(ys), max(xs), max(ys)),
                }
            )
        return regions

    regions = None
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                gj = json.load(f)
            if (
                not isinstance(gj, dict)
                or not isinstance(gj.get("features"), list)
                or not gj.get("features")
            ):
                raise ValueError("struktur features tidak valid atau kosong")
            regions = extract_regions(gj)
            if not regions:
                raise ValueError("tidak ada region valid dalam cache")
        except Exception as e:  # noqa: BLE001 - cache korup dipulihkan dengan unduh ulang
            print(
                f"  ! Cache batas {label} korup ({e}); mengunduh ulang ...",
                file=sys.stderr,
            )
            regions = None
    if regions is None:
        print(f"Mengunduh batas {label} dari geoBoundaries ...")
        meta = get_json(api_url)
        url = meta.get("simplifiedGeometryGeoJSON") or meta.get("gjDownloadURL")
        if not url:
            raise RuntimeError(
                f"URL unduhan batas {label} tidak ditemukan di metadata geoBoundaries"
            )
        parsed = urllib.parse.urlparse(str(url))
        if parsed.scheme != "https" or parsed.hostname != "www.geoboundaries.org":
            raise RuntimeError(
                f"URL unduhan batas {label} di luar allowlist geoBoundaries: {url!r}"
            )
        data = http_get(url, timeout=300, max_bytes=50 * 1024 * 1024)
        # Validasi sebelum masuk cache.
        gj = json.loads(data.decode("utf-8"))
        if (
            not isinstance(gj, dict)
            or not isinstance(gj.get("features"), list)
            or not gj.get("features")
        ):
            raise RuntimeError(
                f"Unduhan batas {label} tidak berisi daftar features yang valid/tidak kosong"
            )
        regions = extract_regions(gj)
        if not regions:
            raise RuntimeError(f"Unduhan batas {label} tidak berisi region valid")
        atomic_write_bytes(path, data)

    print(f"  {len(regions)} {label} dimuat")
    return regions


def load_provinces():
    return load_boundaries(PROVINCES_FILE, GEOBOUNDARIES_API, "provinsi")


def load_regencies():
    return load_boundaries(REGENCIES_FILE, GEOBOUNDARIES_ADM2_API, "kabupaten/kota")


def _in_ring(x, y, ring):
    inside = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i][0], ring[i][1]
        xj, yj = ring[j][0], ring[j][1]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (
            (yj - yi) or 1e-12
        ) + xi:
            inside = not inside
        j = i
    return inside


def region_of(lon, lat, regions):
    for p in regions:
        b = p["bbox"]
        if not (b[0] <= lon <= b[2] and b[1] <= lat <= b[3]):
            continue
        for poly in p["polys"]:
            if _in_ring(lon, lat, poly[0]) and not any(
                _in_ring(lon, lat, h) for h in poly[1:]
            ):
                return p["name"]
    return None


def regency_label(name):
    """Nama ADM2 untuk ditampilkan: kabupaten diberi awalan "Kab."."""
    return name if name.startswith("Kota ") else f"Kab. {name}"


# ---------------------------------------------------------------------------
# 1. Changeset di Indonesia (OSM API)
# ---------------------------------------------------------------------------


def fetch_changesets(fetch_start=None):
    """Changeset yang bbox-nya menyentuh Indonesia, 24 jam terakhir.

    fetch_start memperlebar batas waktu untuk run snapshot bulanan;
    pemanggil saring ke jendela dashboard saat agregasi.
    """
    time_start = fetch_start or START
    found = {}

    def absorb(batch):
        new = 0
        if not isinstance(batch, list):
            raise RuntimeError("changesets: batch bukan list")
        for cs in batch:
            if not isinstance(cs, dict):
                raise RuntimeError("changesets: entri bukan dict")
            cid = cs.get("id")
            if type(cid) is not int or cid <= 0:
                raise RuntimeError(f"changesets: id tidak valid: {cid!r}")
            if cid not in found:
                found[cid] = cs
                new += 1
        return new

    def oldest_created(batch):
        times = []
        if not isinstance(batch, list):
            return None
        for cs in batch:
            if not isinstance(cs, dict):
                continue
            raw = cs.get("created_at")
            if not raw:
                continue
            try:
                times.append(parse_time(raw))
            except ValueError, TypeError:
                continue
        return min(times) if times else None

    def split_bbox(box):
        minx, miny, maxx, maxy = box
        if (maxx - minx) >= (maxy - miny):
            mid = (minx + maxx) / 2
            return [(minx, miny, mid, maxy), (mid, miny, maxx, maxy)]
        mid = (miny + maxy) / 2
        return [(minx, miny, maxx, mid), (minx, mid, maxx, maxy)]

    def page_changesets(box, cursor, depth, closed):
        # closed: cursor batas atas time (mulai NOW); terbuka: cursor batas to (mulai None).
        # Halaman macet dipecah per sub-bbox (maks kedalaman 5) dengan kursor sama.
        bbox_s = ",".join(str(v) for v in box)
        cap = 500 if closed else 200
        label = "changeset" if closed else "changeset terbuka"
        cur = cursor
        for page in range(1, cap + 1):
            if closed:
                url = (
                    f"{OSM_API}/changesets.json?bbox={bbox_s}&closed=true"
                    f"&time={iso(time_start)},{iso(cur)}&limit=100"
                )
            elif cur is None:
                url = f"{OSM_API}/changesets.json?bbox={bbox_s}&open=true&limit=100"
            else:
                url = (
                    f"{OSM_API}/changesets.json?bbox={bbox_s}&open=true"
                    f"&from={iso(START)},{iso(cur)}&limit=100"
                )
            payload = get_json(url)
            if not isinstance(payload, dict):
                raise RuntimeError("changesets: payload bukan dict")
            batch = payload.get("changesets", [])
            if not isinstance(batch, list):
                raise RuntimeError("changesets: changesets bukan list")
            new = absorb(batch)
            print(f"  {label} halaman {page}: +{new} (total {len(found)})")
            if len(batch) < 100:
                return
            stuck = new == 0
            oldest = None
            if not stuck:
                oldest = oldest_created(batch)
                stuck = oldest is None or (cur is not None and oldest >= cur)
            if not closed and oldest is not None and oldest < START:
                # API mengurutkan changeset terbuka terbaru dulu; bila yang
                # paling lama sudah di luar jendela 24 jam, sisa halaman
                # juga di luar. Hentikan paging untuk hemat panggilan API.
                return
            if stuck:
                if depth >= 5:
                    raise RuntimeError(
                        f"paging {label} macet pada bbox={bbox_s} kedalaman={depth}"
                    )
                print(
                    f"  ! paging {label} macet pada bbox={bbox_s} kedalaman={depth}: "
                    f"memecah bbox menjadi dua dan melanjutkan dengan kursor yang sama",
                    file=sys.stderr,
                )
                for sub in split_bbox(box):
                    page_changesets(sub, cur, depth + 1, closed)
                return
            cur = oldest
            time.sleep(1)
        else:
            kind = "tertutup" if closed else "terbuka"
            raise RuntimeError(
                f"paging changeset {kind} mencapai batas halaman untuk bbox={bbox_s}"
            )

    # a) Changeset tertutup dalam jendela, paging mundur per created_at.
    page_changesets(INDONESIA_BBOX, NOW, 0, True)

    # b) Changeset terbuka, paging mundur per created_at.
    page_changesets(INDONESIA_BBOX, None, 0, False)

    if not found:
        raise RuntimeError("Tidak ada changeset ditemukan; dianggap kegagalan inti")
    print(f"  {len(found)} changeset menyentuh kotak Indonesia")
    return list(found.values())


def assign_provinces(changesets, provinces, regencies=None):
    result = []
    for cs in changesets:
        if "min_lon" not in cs:
            continue
        span = max(cs["max_lon"] - cs["min_lon"], cs["max_lat"] - cs["min_lat"])
        if span > MAX_CHANGESET_SPAN_DEG:
            continue
        lon = (cs["min_lon"] + cs["max_lon"]) / 2
        lat = (cs["min_lat"] + cs["max_lat"]) / 2
        prov = region_of(lon, lat, provinces)
        if prov:
            cs["province"] = prov
            if regencies:
                cs["regency"] = region_of(lon, lat, regencies)
            result.append(cs)
    print(f"  {len(result)} changeset berpusat di provinsi Indonesia")
    if regencies:
        n_reg = sum(1 for cs in result if cs.get("regency"))
        print(f"  {n_reg} changeset berpusat di kabupaten/kota Indonesia")
    return result


# ---------------------------------------------------------------------------
# 2. New mapper (OSM API /users)
# ---------------------------------------------------------------------------


def fetch_users(uids):
    users: dict[str, Any] = {}
    uids = list(uids)
    total_chunks = (len(uids) + 99) // 100
    failed_chunks = 0
    skipped_items = 0
    for chunk_no, i in enumerate(range(0, len(uids), 100), 1):
        chunk = ",".join(str(u) for u in uids[i : i + 100])
        print(f"  user {chunk_no}/{total_chunks}")
        try:
            data = get_json(f"{OSM_API}/users.json?users={chunk}")
        except NET_ERRORS as e:
            failed_chunks += 1
            print(f"  ! gagal ambil user chunk {chunk_no}: {e}", file=sys.stderr)
            continue
        items = data.get("users", []) if isinstance(data, dict) else []
        if not isinstance(items, list):
            items = []
        for item in items:
            if not isinstance(item, dict):
                skipped_items += 1
                continue
            u = item.get("user")
            if not isinstance(u, dict):
                skipped_items += 1
                continue
            uid = u.get("id")
            if uid is None:
                skipped_items += 1
                continue
            cs_total = u.get("changesets")
            users[uid] = {
                "name": u.get("display_name") or str(uid),
                "account_created": u.get("account_created"),
                "changesets_total": cs_total.get("count")
                if isinstance(cs_total, dict)
                else None,
            }
        time.sleep(1)
    if skipped_items:
        print(f"  ! {skipped_items} item user malformed dilewati", file=sys.stderr)
    if failed_chunks:
        pct = failed_chunks * 100 / max(1, total_chunks)
        print(
            f"  ! {failed_chunks}/{total_chunks} user chunk(s) gagal ({pct:g}%)",
            file=sys.stderr,
        )
        if pct > 20:
            raise RuntimeError(f"Terlalu banyak chunk user gagal: {pct:g}%")
    return users


# ---------------------------------------------------------------------------
# 3. Create / modify / delete + tag (replikasi per jam)
# ---------------------------------------------------------------------------


def seq_path(seq):
    s = f"{seq:09d}"
    return f"{s[0:3]}/{s[3:6]}/{s[6:9]}"


def current_hour_seq():
    try:
        txt = http_get(f"{REPL_HOUR}/state.txt").decode()
    except Exception as e:  # noqa: BLE001 - endpoint tak terjangkau, coba cadangan cache
        print(
            f"  ! Gagal ambil sequenceNumber dari Planet: {e}",
            file=sys.stderr,
        )
        txt = None
    if txt is not None:
        for line in txt.splitlines():
            if line.startswith("sequenceNumber="):
                return int(line.split("=")[1])
    # Fallback: seq tertinggi yang sudah ada di cache diff
    if os.path.isdir(HOURS_DIR):
        cached_seqs = []
        for name in os.listdir(HOURS_DIR):
            try:
                cached_seqs.append(int(name.split(".")[0]))
            except ValueError:
                pass
        if cached_seqs:
            return max(cached_seqs)
    raise RuntimeError(
        "sequenceNumber tidak ditemukan dan tidak ada cache diff sebagai cadangan"
    )


def _empty_bucket():
    return {
        "create": Counter(),
        "modify": Counter(),
        "delete": Counter(),
        "tags": Counter(),
    }


def _minute_key(ts):
    """Kunci bucket menit YYYY-MM-DDTHH:MM; selain itu "" (tanpa timestamp)."""
    if not isinstance(ts, str) or len(ts) < 16:
        return ""
    if ts[4] != "-" or ts[7] != "-" or ts[10] != "T" or ts[13] != ":":
        return ""
    digits = ts[0:4] + ts[5:7] + ts[8:10] + ts[11:13] + ts[14:16]
    if not digits.isdigit():
        return ""
    hour = int(ts[11:13])
    minute = int(ts[14:16])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return ""
    return ts[:16]


def summarize_diff(raw_gz, candidate_ids):
    """Ringkasan per changeset dari satu .osc.gz, hanya kandidat.

    Hitungan juga per menit (by_minute) untuk saring jendela [START, NOW]
    dari cache; bucket "" = elemen tanpa timestamp.
    """
    per_cs: defaultdict[int, dict[str, Any]] = defaultdict(
        lambda: {
            "create": Counter(),
            "modify": Counter(),
            "delete": Counter(),
            "tags": Counter(),
            "first": None,
            "last": None,
            "by_minute": defaultdict(_empty_bucket),
        }
    )
    action = None
    stream = gzip.GzipFile(fileobj=io.BytesIO(raw_gz))
    elem_count = 0
    for event, el in ET.iterparse(stream, events=("start", "end")):
        tag = el.tag
        if event == "start":
            if tag in ("create", "modify", "delete"):
                action = tag
            continue
        if tag in ("node", "way", "relation"):
            elem_count += 1
            if elem_count % 50_000 == 0:
                print(f"      ... {elem_count} elemen diproses", flush=True)
            try:
                raw_cs = el.get("changeset", "0")
                cs_id = int(raw_cs) if raw_cs is not None else None
                if cs_id is None or cs_id not in candidate_ids or not action:
                    continue
                s = per_cs[cs_id]
                s[action][tag] += 1
                ts = el.get("timestamp")
                if ts:
                    s["first"] = min(s["first"] or ts, ts)
                    s["last"] = max(s["last"] or ts, ts)
                bucket = s["by_minute"][_minute_key(ts)]
                bucket[action][tag] += 1
                if action != "delete":
                    for t in el.findall("tag"):
                        k = t.get("k")
                        if k is None:
                            continue
                        v = t.get("v")
                        if k in VALUE_KEYS and v is None:
                            continue
                        key = f"{k}={v}" if k in VALUE_KEYS else k
                        s["tags"][key] += 1
                        bucket["tags"][key] += 1
            except ValueError, TypeError:
                pass
            finally:
                el.clear()
        elif tag in ("create", "modify", "delete"):
            action = None
            el.clear()
    # Counter -> dict agar bisa disimpan JSON
    return {
        str(k): {a: dict(v[a]) for a in ("create", "modify", "delete", "tags")}
        | {
            "first": v["first"],
            "last": v["last"],
            "by_minute": {
                m: {a: dict(b[a]) for a in ("create", "modify", "delete", "tags")}
                for m, b in v["by_minute"].items()
            },
        }
        for k, v in per_cs.items()
    }


def _clean_counts(raw):
    if not isinstance(raw, dict):
        return {}
    return {k: v for k, v in raw.items() if type(v) is int and v >= 0}


def _apply_summary_entry(s, start_min, end_min, actions, cs_counter, tags, hours=None):
    """Terapkan entri changeset ke akumulator agregasi.

    Hanya bucket per menit dalam [start_min, end_min] dihitung; bucket ""
    selalu ikut. Kembalikan jumlah elemen masuk.
    """
    total = 0
    if not isinstance(s, dict):
        return 0
    if "by_minute" in s:
        buckets = s.get("by_minute")
        if not isinstance(buckets, dict) or not buckets:
            return 0
        for minute, b in buckets.items():
            if not isinstance(b, dict):
                continue
            if minute and not isinstance(minute, str):
                continue
            if minute and not (start_min <= minute <= end_min):
                continue
            for a in actions:
                counts = _clean_counts(b.get(a) or {})
                actions[a].update(counts)
                cs_counter[a] += sum(counts.values())
                total += sum(counts.values())
            tags.update(_clean_counts(b.get("tags") or {}))
            if hours is not None and isinstance(minute, str) and len(minute) >= 13:
                try:
                    hours[(int(minute[11:13]) + 7) % 24] += sum(
                        sum(_clean_counts(b.get(a) or {}).values()) for a in actions
                    )
                except ValueError, TypeError:
                    pass
        return total
    # Format lama (seharusnya sudah divalidasi ulang saat load): saring kasar per changeset
    if s.get("last") and isinstance(s.get("last"), str) and s["last"][:16] < start_min:
        return 0
    for a in actions:
        counts = _clean_counts(s.get(a) or {})
        actions[a].update(counts)
        cs_counter[a] += sum(counts.values())
        total += sum(counts.values())
    tags.update(_clean_counts(s.get("tags") or {}))
    return total


def _summary_format_ok(summ):
    """Cache v2: tiap entri butuh bucket per menit tak kosong; {} sah."""
    if not isinstance(summ, dict):
        return False
    for cs_id, s in summ.items():
        # Kunci harus string digit kanonik positif (hasil str(id) saat tulis cache).
        if not isinstance(cs_id, str) or not cs_id.isascii() or not cs_id.isdigit():
            return False
        try:
            cid = int(cs_id)
        except ValueError:
            return False
        if cid <= 0 or cs_id != str(cid):
            return False
        if not isinstance(s, dict):
            return False
        buckets = s.get("by_minute")
        if not isinstance(buckets, dict) or not buckets:
            return False
        for field in ("create", "modify", "delete", "tags"):
            raw = s.get(field)
            if not isinstance(raw, dict):
                return False
            for v in raw.values():
                if type(v) is not int or v < 0:
                    return False
        for fl in ("first", "last"):
            if fl in s and s[fl] is not None and not isinstance(s[fl], str):
                return False
        for mk, b in buckets.items():
            if mk != "" and _minute_key(mk) != mk:
                return False
            if not isinstance(b, dict):
                return False
            for field in ("create", "modify", "delete", "tags"):
                raw = b.get(field)
                if not isinstance(raw, dict):
                    return False
                for v in raw.values():
                    if type(v) is not int or v < 0:
                        return False
    return True


def load_hour_summaries(candidate_ids):
    os.makedirs(HOURS_DIR, exist_ok=True)
    latest = current_hour_seq()
    seqs = list(range(latest - 24, latest + 1))  # 25 jam agar tepi jendela tertutup
    summaries = []
    failed = []
    for i, seq in enumerate(seqs, 1):
        path = os.path.join(HOURS_DIR, f"{seq}.v2.json")
        summ = None
        try:
            if os.path.exists(path):
                try:
                    with open(path) as f:
                        cached = json.load(f)
                    if _summary_format_ok(cached):
                        summ = cached
                        print(f"[{i}/25] diff #{seq}: dari cache")
                    else:
                        print(
                            f"[{i}/25] diff #{seq}: format cache lama, menghitung ulang ..."
                        )
                except Exception as e:  # noqa: BLE001 - cache korup dihitung ulang dari jaringan
                    print(
                        f"[{i}/25] diff #{seq}: cache korup ({e}), menghitung ulang ...",
                        file=sys.stderr,
                    )
            if summ is None:
                print(f"[{i}/25] diff #{seq}: mengunduh & memproses ...", flush=True)
                raw = http_get(f"{REPL_HOUR}/{seq_path(seq)}.osc.gz", timeout=600)
                summ = summarize_diff(raw, candidate_ids)
                if not _summary_format_ok(summ):
                    raise RuntimeError("format ringkasan hasil parse tidak valid")
                try:
                    atomic_write_json(path, summ)
                except Exception as e:  # noqa: BLE001 - gagal tulis cache tidak membatalkan ringkasan
                    print(f"  ! Gagal menulis cache diff #{seq}: {e}", file=sys.stderr)
                time.sleep(1)
        except Exception as e:  # noqa: BLE001 - seq gagal dicatat; seq lain tetap dikumpulkan
            failed.append(seq)
            print(f"[{i}/25] diff #{seq}: GAGAL ({e})", file=sys.stderr)
            continue
        summaries.append(summ)
    # buang cache lama
    for name in os.listdir(HOURS_DIR):
        try:
            if int(name.split(".")[0]) < latest - 30:
                os.remove(os.path.join(HOURS_DIR, name))
        except ValueError:
            pass
    if len(failed) > MAX_FAILED_SEQS:
        raise RuntimeError(
            f"Terlalu banyak diff gagal: {len(failed)} seq ({failed}); build dibatalkan"
        )
    elif failed:
        print(
            f"  ! {len(failed)} diff gagal (toleransi {MAX_FAILED_SEQS}); "
            "lanjut dengan data parsial",
            file=sys.stderr,
        )
    return summaries, len(failed)


def _load_candidate_union():
    """Gabungan candidate_ids 48 jam terakhir dari run sebelumnya.

    Ringkasan jam baru dihitung untuk gabungan ini (bukan hanya kandidat run
    ini) agar changeset baru tidak kehilangan elemen di cache jam lama.
    Agregasi tetap saring ke changeset run ini.
    """
    path = os.path.join(CACHE, "candidate_ids.json")
    if not os.path.exists(path):
        return {}
    try:
        with open(path) as f:
            data = json.load(f)
    except Exception as e:  # noqa: BLE001 - gabungan korup dimulai dari kosong
        print(
            f"  ! Cache gabungan kandidat korup ({e}); mulai dari kosong",
            file=sys.stderr,
        )
        return {}
    if not isinstance(data, dict):
        return {}
    cutoff = NOW - timedelta(hours=48)
    union = {}
    for cid, seen in data.items():
        try:
            seen_dt = parse_time(seen)
            clamped = seen
            if seen_dt > NOW:
                seen_dt = NOW
                clamped = iso(NOW)
            if seen_dt >= cutoff:
                union[int(cid)] = clamped
        except ValueError, TypeError:
            continue
    return _trim_candidate_union(union)


def _trim_candidate_union(union, limit=5000):
    if len(union) <= limit:
        return union

    def sort_key(item):
        try:
            return parse_time(item[1])
        except ValueError, TypeError:
            return datetime.min.replace(tzinfo=UTC)

    newest = sorted(union.items(), key=sort_key, reverse=True)[:limit]
    return dict(newest)


def _save_candidate_union(union, current_ids):
    seen = iso(NOW)
    for cid in current_ids:
        union[cid] = seen
    trimmed = _trim_candidate_union(union)
    if trimmed is not union:
        union.clear()
        union.update(trimmed)
    try:
        atomic_write_json(
            os.path.join(CACHE, "candidate_ids.json"),
            {str(k): v for k, v in union.items()},
        )
    except Exception as e:  # noqa: BLE001 - kegagalan mencatat gabungan tidak membatalkan build
        print(f"  ! Gabungan kandidat gagal disimpan: {e}", file=sys.stderr)


# ---------------------------------------------------------------------------
# 4. Osmose
# ---------------------------------------------------------------------------

LEVEL_NAME = {1: "major", 2: "normal", 3: "minor"}


def fetch_osmose():
    current = {}
    levels_ok = set()
    skipped_groups = 0
    for level in (1, 2, 3):
        q = urllib.parse.urlencode(
            {"country": "indonesia*", "item": "xxxx", "level": level}
        )
        try:
            data = get_json(f"{OSMOSE}?{q}", timeout=300)
        except NET_ERRORS as e:
            print(
                f"  ! Osmose level {level} ({LEVEL_NAME[level]}) gagal: {e}",
                file=sys.stderr,
            )
            continue
        if not isinstance(data, dict):
            print(
                f"  ! Osmose level {level} payload bukan dict; dilewati",
                file=sys.stderr,
            )
            time.sleep(2)
            continue
        groups = data.get("errors_groups")
        if not isinstance(groups, list):
            print(
                f"  ! Osmose level {level} errors_groups bukan list; dilewati",
                file=sys.stderr,
            )
            time.sleep(2)
            continue
        levels_ok.add(level)
        for g in groups:
            try:
                if not isinstance(g, dict):
                    skipped_groups += 1
                    continue
                item, klass = g.get("item"), g.get("class")
                if type(item) is not int or type(klass) is not int:
                    skipped_groups += 1
                    continue
                title, menu = g.get("title"), g.get("menu")
                if (title is not None and not isinstance(title, str)) or (
                    menu is not None and not isinstance(menu, str)
                ):
                    skipped_groups += 1
                    continue
                raw_count = g.get("count", 0)
                if raw_count is None or type(raw_count) is bool:
                    skipped_groups += 1
                    continue
                if type(raw_count) is int:
                    cnt = raw_count
                elif (
                    type(raw_count) is float
                    and math.isfinite(raw_count)
                    and raw_count == int(raw_count)
                ):
                    cnt = int(raw_count)
                else:
                    skipped_groups += 1
                    continue
                if cnt < 0:
                    skipped_groups += 1
                    continue
                key = f"{item}/{klass}"
                row = current.setdefault(
                    key,
                    {
                        "item": item,
                        "class": klass,
                        "title": title,
                        "menu": menu,
                        "level": LEVEL_NAME[level],
                        "count": 0,
                    },
                )
                row["count"] += cnt
            except Exception:  # noqa: BLE001 - satu grup malformed tidak membatalkan seksi
                skipped_groups += 1
                continue
        time.sleep(2)
    if skipped_groups:
        print(f"  ! {skipped_groups} grup Osmose malformed dilewati", file=sys.stderr)

    if 1 not in levels_ok:
        print(
            "  !! PERINGATAN: Osmose level 1 (major) GAGAL — issue kritis mungkin terlewat",
            file=sys.stderr,
        )
    if not levels_ok:
        # Semua level gagal: bukan data kosong yang sah, melainkan tidak terjangkau.
        # Frontend menampilkan keadaan "tidak bisa dihubungi" untuk None.
        print(
            "  ! Osmose semua level gagal; seksi ditandai tidak terjangkau",
            file=sys.stderr,
        )
        return None
    if not current:
        print(
            "  ! Osmose: payload valid berbentuk baik tetapi tanpa grup valid; "
            "seksi ditandai tidak terjangkau",
            file=sys.stderr,
        )
        return None

    # Bandingkan dengan snapshot ~24 jam lalu untuk lihat yang baru.
    # Snapshot disimpan hanya bila semua level berhasil (hindari baseline parsial).
    snap_path = os.path.join(CACHE, "osmose_snapshots.json")
    snaps = []
    if os.path.exists(snap_path):
        try:
            with open(snap_path) as f:
                loaded = json.load(f)
            if isinstance(loaded, list):
                snaps = loaded
            else:
                print(
                    "  ! osmose_snapshots.json bukan list; mulai dari kosong",
                    file=sys.stderr,
                )
        except Exception as e:  # noqa: BLE001 - snapshot korup dimulai dari kosong
            print(
                f"  ! osmose_snapshots.json korup ({e}); mulai dari kosong",
                file=sys.stderr,
            )
    valid_snaps = []
    for s in snaps:
        try:
            # Hanya snapshot v2 layak jadi baseline.
            if (
                isinstance(s, dict)
                and s.get("v") == 2
                and isinstance(s.get("counts"), dict)
                and all(type(v) is int and v >= 0 for v in s["counts"].values())
            ):
                parse_time(s["time"])
                valid_snaps.append(s)
        except Exception:  # noqa: BLE001 - snapshot rusak dilewati
            continue
    snaps = valid_snaps
    counts_now = {k: v["count"] for k, v in current.items()}

    # Baseline: snapshot >=20 jam, terdekat 24 jam lalu.
    target = NOW - timedelta(hours=24)
    eligible = [s for s in snaps if parse_time(s["time"]) <= NOW - timedelta(hours=20)]
    base = min(
        eligible,
        key=lambda s: abs((parse_time(s["time"]) - target).total_seconds()),
        default=None,
    )

    if levels_ok == {1, 2, 3}:
        snaps = [s for s in snaps if s["time"] != iso(NOW)]
        snaps.append({"time": iso(NOW), "v": 2, "counts": counts_now})
        snaps = [s for s in snaps if parse_time(s["time"]) > NOW - timedelta(hours=30)]
        atomic_write_json(snap_path, snaps)
    else:
        print(
            f"  ! Osmose parsial (level berhasil: {sorted(levels_ok)}); snapshot tidak disimpan, tanpa pembanding",
            file=sys.stderr,
        )
        base = None
    for k, v in current.items():
        v["change_24h"] = (v["count"] - base["counts"].get(k, 0)) if base else None

    rows = list(current.values())
    return {
        "has_baseline": base is not None,
        "compared_with": base["time"] if base else None,
        "top_open": sorted(rows, key=lambda r: -r["count"])[:10],
        "top_new": sorted(
            [r for r in rows if (r["change_24h"] or 0) > 0],
            key=lambda r: -r["change_24h"],
        )[:10],
        "total_open": sum(counts_now.values()),
    }


# ---------------------------------------------------------------------------
# 5. Forum OSM (community.openstreetmap.org, Discourse)
# ---------------------------------------------------------------------------


def _forum_topic(t, source):
    if not isinstance(t, dict):
        t = {}
    return {
        "id": t.get("id"),
        "title": t.get("title") or t.get("fancy_title"),
        "url": f"{FORUM}/t/{t.get('slug') or 'topic'}/{t.get('id')}",
        "created_at": t.get("created_at"),
        "last_posted_at": t.get("last_posted_at") or t.get("bumped_at"),
        "posts_count": t.get("posts_count"),
        "views": t.get("views"),
        "last_poster": t.get("last_poster_username"),
        "source": source,
    }


def fetch_forum():
    topics: dict[str, Any] = {}
    malformed = 0

    # a) Topik di kategori Indonesia yang ada aktivitas dalam 24 jam
    last_more_url = None
    capped = False
    for page in range(5):
        data = get_json(f"{FORUM}/c/{FORUM_CATEGORY}/l/latest.json?page={page}")
        if not isinstance(data, dict):
            data = {}
        raw_topic_list = data.get("topic_list")
        topic_list = raw_topic_list if isinstance(raw_topic_list, dict) else {}
        batch = topic_list.get("topics", [])
        if not isinstance(batch, list):
            batch = []
        last_more_url = topic_list.get("more_topics_url")
        older_seen = False
        for t in batch:
            try:
                if not isinstance(t, dict):
                    malformed += 1
                    continue
                if t.get("id") is None:
                    malformed += 1
                    continue
                last = t.get("last_posted_at") or t.get("bumped_at")
                if not last:
                    continue
                try:
                    last_dt = parse_time(last)
                except ValueError, TypeError:
                    malformed += 1
                    continue
                if last_dt > NOW:
                    # Aktivitas selama build berjalan (sesudah NOW dibekukan): lewati
                    # tanpa dianggap lebih tua, agar paging tidak berhenti prematur.
                    continue
                if last_dt >= START:
                    topics[t["id"]] = _forum_topic(t, "kategori Indonesia")
                elif not t.get("pinned"):
                    older_seen = True
            except Exception:  # noqa: BLE001 - satu topik malformed tidak membatalkan seksi
                malformed += 1
                continue
        if older_seen or not batch or not last_more_url:
            break
        if page == 4:
            capped = bool(last_more_url)
        time.sleep(1)
    else:
        capped = bool(last_more_url)
    if capped:
        print(
            "  ! paging forum mencapai batas 5 halaman dan masih ada more_topics_url; "
            "topik berikutnya mungkin terlewat",
            file=sys.stderr,
        )

    # b) Topik di kategori lain yang menyebut Indonesia
    day = (START - timedelta(days=1)).strftime("%Y-%m-%d")
    for term in FORUM_SEARCH_TERMS:
        q = urllib.parse.quote(f"{term} after:{day} order:latest")
        try:
            data = get_json(f"{FORUM}/search.json?q={q}")
        except Exception as e:  # noqa: BLE001 - satu istilah gagal tidak membatalkan pencarian lain
            print(f"  ! pencarian forum '{term}' gagal: {e}", file=sys.stderr)
            continue
        if not isinstance(data, dict):
            data = {}
        tmap = {}
        raw_topics = data.get("topics", [])
        if isinstance(raw_topics, list):
            for t in raw_topics:
                if isinstance(t, dict) and t.get("id") is not None:
                    tmap[t["id"]] = t
                else:
                    malformed += 1
        raw_posts = data.get("posts", [])
        if isinstance(raw_posts, list):
            for p in raw_posts:
                try:
                    if not isinstance(p, dict):
                        malformed += 1
                        continue
                    created = p.get("created_at")
                    if not created:
                        malformed += 1
                        continue
                    try:
                        created_dt = parse_time(created)
                    except ValueError, TypeError:
                        malformed += 1
                        continue
                    if not (START <= created_dt <= NOW):
                        continue
                    t = tmap.get(p.get("topic_id"))
                    if t and t.get("id") is not None and t["id"] not in topics:
                        topics[t["id"]] = _forum_topic(t, "pencarian")
                except Exception:  # noqa: BLE001 - satu post malformed tidak membatalkan seksi
                    malformed += 1
                    continue
        time.sleep(2)
    if malformed:
        print(f"  ! {malformed} entri forum malformed dilewati", file=sys.stderr)

    rows = sorted(
        topics.values(), key=lambda r: r["last_posted_at"] or "", reverse=True
    )
    for r in rows:
        is_new = False
        if r.get("created_at"):
            try:
                is_new = parse_time(r["created_at"]) >= START
            except ValueError, TypeError:
                is_new = False
        r["new"] = bool(is_new)
    return {
        "category_url": f"{FORUM}/c/{FORUM_CATEGORY}",
        "active_topics": len(rows),
        "new_topics": sum(r["new"] for r in rows),
        "topics": rows[:15],
    }


# ---------------------------------------------------------------------------
# 6. Catatan peta (OSM Notes)
# ---------------------------------------------------------------------------


def fetch_notes(provinces, regencies=None):
    """Catatan dibuka/ditutup dalam 24 jam terakhir.

    Indonesia dipecah kotak 5x5 derajat (API batasi 25 derajat persegi).
    Kotak tanpa provinsi dilewati. ADM2 = regency, provinsi = cadangan.
    """
    minx, miny, maxx, maxy = INDONESIA_BBOX
    notes: dict[str, Any] = {}
    skipped_notes = 0
    x = minx
    while x < maxx:
        y = miny
        while y < maxy:
            tile = (x, y, min(x + 5, maxx), min(y + 5, maxy))
            touches = any(
                not (
                    p["bbox"][2] < tile[0]
                    or p["bbox"][0] > tile[2]
                    or p["bbox"][3] < tile[1]
                    or p["bbox"][1] > tile[3]
                )
                for p in provinces
            )
            if touches:
                url = (
                    f"{OSM_API}/notes.json?bbox={tile[0]},{tile[1]},{tile[2]},{tile[3]}"
                    f"&closed=1&limit=10000"
                )
                try:
                    payload = get_json(url)
                    features = (
                        payload.get("features", []) if isinstance(payload, dict) else []
                    )
                    if not isinstance(features, list):
                        features = []
                    if len(features) == 10000:
                        print(
                            f"  ! PERINGATAN: notes tile {tile} bbox={tile[0]},{tile[1]},{tile[2]},{tile[3]} "
                            f"mengembalikan tepat 10000 feature; kemungkinan terpotong (truncation), "
                            f"sebagian catatan pada tile ini mungkin terlewat",
                            file=sys.stderr,
                        )
                    for f in features:
                        try:
                            if not isinstance(f, dict):
                                skipped_notes += 1
                                continue
                            props = f.get("properties")
                            if not isinstance(props, dict) or props.get("id") is None:
                                skipped_notes += 1
                                continue
                            notes[props["id"]] = f
                        except Exception:  # noqa: BLE001 - satu feature malformed dilewati
                            skipped_notes += 1
                            continue
                except NET_ERRORS as e:
                    print(
                        f"  ! notes bbox={tile[0]},{tile[1]},{tile[2]},{tile[3]}: {e}",
                        file=sys.stderr,
                    )
                time.sleep(1)
            y += 5
        x += 5

    opened, closed = [], []
    for f in notes.values():
        try:
            if not isinstance(f, dict):
                skipped_notes += 1
                continue
            p = f.get("properties")
            if not isinstance(p, dict) or p.get("id") is None:
                skipped_notes += 1
                continue
            geom = f.get("geometry")
            if not isinstance(geom, dict):
                skipped_notes += 1
                continue
            coords = geom.get("coordinates")
            if not isinstance(coords, list | tuple) or len(coords) < 2:
                skipped_notes += 1
                continue
            lon, lat = coords[0], coords[1]
            # Koordinat harus numerik; round() melempar bila tidak.
            prov = region_of(lon, lat, provinces)
            if not prov:
                continue
            reg = region_of(lon, lat, regencies) if regencies else None
            comments = p.get("comments") or []
            if not isinstance(comments, list):
                comments = []
            first = comments[0] if comments else {}
            if not isinstance(first, dict):
                first = {}
            closed_at_raw = p.get("closed_at")
            closed_dt = parse_time(closed_at_raw) if closed_at_raw else None
            closed_in_window = bool(closed_dt is not None and START <= closed_dt <= NOW)
            closer = None
            if closed_in_window:
                closer = next(
                    (
                        c.get("user")
                        for c in reversed(comments)
                        if isinstance(c, dict) and c.get("action") == "closed"
                    ),
                    None,
                )
            text_val = first.get("text") or ""
            if not isinstance(text_val, str):
                text_val = str(text_val)
            row = {
                "id": p["id"],
                "url": f"https://www.openstreetmap.org/note/{p['id']}",
                "province": prov,
                "regency": regency_label(reg) if reg else None,
                "lat": round(lat, 5),
                "lon": round(lon, 5),
                "text": text_val[:160],
                "by": first.get("user") or "anonim",
                "closed": closed_in_window,
            }
            date_created = p.get("date_created")
            created_dt = parse_time(date_created) if date_created else None
            if created_dt is not None and START <= created_dt <= NOW:
                opened_row = row | {"time": date_created}
                if closed_in_window:
                    opened_row |= {
                        "closed_by": closer or "anonim",
                        "closed_at": closed_at_raw,
                    }
                opened.append(opened_row)
            if closed_in_window:
                closed.append(
                    row
                    | {
                        "time": closed_at_raw,
                        "closed_at": closed_at_raw,
                        "closed_by": closer or "anonim",
                    }
                )
        except Exception:  # noqa: BLE001 - satu feature malformed tidak membatalkan seksi notes
            skipped_notes += 1
            continue
    if skipped_notes:
        print(
            f"  ! {skipped_notes} catatan/feature notes malformed dilewati",
            file=sys.stderr,
        )

    opened.sort(key=lambda r: parse_time(r["time"]), reverse=True)
    closed.sort(key=lambda r: parse_time(r["time"]), reverse=True)
    return {
        "opened": len(opened),
        "closed": len(closed),
        "opened_list": opened[:15],
        "closed_list": closed[:10],
    }


# ---------------------------------------------------------------------------
# 7. Proyek HOT Tasking Manager di Indonesia
# ---------------------------------------------------------------------------

TM_API_HOSTS = [
    "https://tasking-manager-production-api.hotosm.org/api/v2",
    "https://tasking-manager-tm4-production-api.hotosm.org/api/v2",
]


def fetch_tasking_manager():
    for host in TM_API_HOSTS:
        try:
            rows = []
            seen_ids = set()
            capped = False
            for page in range(1, 51):
                q = (
                    f"country=Indonesia&orderBy=last_updated&orderByType=DESC"
                    f"&projectStatuses=PUBLISHED&page={page}"
                )
                data = get_json(f"{host}/projects/?{q}", timeout=60, retries=1)
                if not isinstance(data, dict):
                    data = {}
                results = data.get("results", [])
                if not isinstance(results, list):
                    results = []
                meta = {}
                for container in (data.get("pagination"), data.get("metadata"), data):
                    if isinstance(container, dict) and (
                        "total" in container or "pageSize" in container
                    ):
                        meta = container
                        break
                total = None
                page_size = None
                try:
                    if meta.get("total") is not None:
                        total = int(meta["total"])
                except ValueError, TypeError:
                    total = None
                try:
                    raw_ps = meta.get("pageSize")
                    if raw_ps is None:
                        raw_ps = meta.get("page_size")
                    if raw_ps is not None:
                        page_size = int(raw_ps)
                except ValueError, TypeError:
                    page_size = None
                if not results:
                    break
                for p in results:
                    if not isinstance(p, dict):
                        continue
                    pid = p.get("projectId")
                    if pid is None or pid in seen_ids:
                        continue
                    seen_ids.add(pid)
                    upd = p.get("lastUpdated")
                    active = False
                    if upd:
                        try:
                            active = bool(START <= parse_time(upd) <= NOW)
                        except ValueError, TypeError:
                            active = False
                    rows.append(
                        {
                            "id": pid,
                            "name": p.get("name"),
                            "url": f"https://tasks.hotosm.org/projects/{pid}",
                            "organisation": p.get("organisationName"),
                            "mapped": p.get("percentMapped"),
                            "validated": p.get("percentValidated"),
                            "last_updated": upd,
                            "active_24h": active,
                        }
                    )
                if total is not None:
                    effective_size = page_size if page_size else len(results)
                    if len(seen_ids) >= total:
                        break
                    if effective_size and page * effective_size >= total:
                        break
                if page_size is not None and len(results) < page_size:
                    break
                if page >= 50:
                    capped = True
                    break
                time.sleep(1)
            else:
                capped = True
            if capped:
                print(
                    "  ! paging Tasking Manager mencapai batas 50 halaman",
                    file=sys.stderr,
                )
            return {
                "active_24h": sum(int(r["active_24h"]) for r in rows),
                "projects": rows[:10],
            }
        except Exception as e:  # noqa: BLE001 - host gagal tidak membatalkan host cadangan
            print(f"  ! Tasking Manager {host}: {e}", file=sys.stderr)
            continue
    return None


# ---------------------------------------------------------------------------
# 8. Edit terorganisir (diisi manual di config/organised_editing.json)
# ---------------------------------------------------------------------------


def load_organised_teams():
    path = os.path.join(ROOT, "config", "organised_editing.json")
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    teams: dict[str, Any] = {}
    for team, users in data.items():
        if team.startswith("_"):
            continue
        for u in users:
            teams[u.strip().lower()] = team
    return teams


# ---------------------------------------------------------------------------
# 9. Riwayat untuk tren (retensi 366 hari di cache)
# ---------------------------------------------------------------------------


def update_history(summary, persist=True):
    path = os.path.join(CACHE, "history.json")
    hist = []
    if os.path.exists(path):
        try:
            with open(path) as f:
                loaded = json.load(f)
            if isinstance(loaded, list):
                hist = loaded
            else:
                print("  ! history.json bukan list; mulai dari kosong", file=sys.stderr)
        except Exception as e:  # noqa: BLE001 - riwayat korup dimulai dari kosong
            print(f"  ! history.json korup ({e}); mulai dari kosong", file=sys.stderr)
    valid = []
    for h in hist:
        try:
            if not isinstance(h, dict):
                continue
            parse_time(h["time"])
            core = (
                "contributors",
                "changesets",
                "changes",
                "create",
                "modify",
                "delete",
            )
            if (
                all(k in h for k in core)
                and all(type(h[k]) is int and h[k] >= 0 for k in core)
                and (
                    "new_mappers" not in h
                    or (type(h["new_mappers"]) is int and h["new_mappers"] >= 0)
                )
            ):
                cmd_total = h["create"] + h["modify"] + h["delete"]
                if h.get("changes") != cmd_total:
                    h["changes"] = cmd_total
                valid.append(h)
        except Exception:  # noqa: BLE001 - entri rusak dilewati
            continue
    hist = [h for h in valid if h["time"] != summary["time"]] + [summary]
    hist = [
        h for h in hist if parse_time(h["time"]) > NOW - timedelta(days=366, hours=2)
    ]
    hist.sort(key=lambda h: h["time"])
    if persist:
        atomic_write_json(path, hist)

    def closest(target, tolerance_h):
        best = min(
            hist, key=lambda h: abs((parse_time(h["time"]) - target).total_seconds())
        )
        diff = abs((parse_time(best["time"]) - target).total_seconds()) / 3600
        return best if diff <= tolerance_h else None

    previous = closest(NOW - timedelta(hours=24), 4)
    daily = []
    for d in range(6, -1, -1):
        target = NOW - timedelta(days=d)
        h = closest(target, 4)
        if h:
            daily.append(
                {
                    "time": h["time"],
                    **{
                        k: h[k]
                        for k in (
                            "contributors",
                            "changesets",
                            "changes",
                            "create",
                            "modify",
                            "delete",
                        )
                    },
                }
            )
        else:
            daily.append(
                {
                    "time": iso(target),
                    **{
                        k: None
                        for k in (
                            "contributors",
                            "changesets",
                            "changes",
                            "create",
                            "modify",
                            "delete",
                        )
                    },
                }
            )
    return {"previous": previous, "daily": daily, "first_record": hist[0]["time"]}


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

HASHTAG_RE = re.compile(r"#[\w][\w\-]*", re.UNICODE)
WIB = timezone(timedelta(hours=7))


def _snapshot_date(now_wib):
    """Tanggal snapshot bulanan (WIB).

    Run 00/01 WIB memotret hari WIB sebelumnya; selain itu None.
    """
    if now_wib.hour not in (0, 1):
        return None
    return (now_wib - timedelta(days=1)).strftime("%Y-%m-%d")


def _day_bounds_wib(date_str):
    """Batas [awal, akhir) hari WIB sebagai UTC.

    00:00 WIB = 17:00 UTC hari sebelumnya; akhir = awal + 24 jam.
    """
    start_wib = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=WIB)
    start_utc = start_wib.astimezone(UTC)
    return start_utc, start_utc + timedelta(days=1)


def _cs_day_counts(summary, start_utc, end_utc):
    """(changes, added, covered) untuk elemen dengan timestamp di dalam hari.

    Bucket UTC YYYY-MM-DDTHH:MM dalam [awal, akhir) dihitung; bucket ""
    tidak diatribusikan ke hari.
    """
    changes = added = 0
    covered = False
    if not isinstance(summary, dict):
        return changes, added, covered
    buckets = summary.get("by_minute")
    if not isinstance(buckets, dict):
        return changes, added, covered
    covered = True
    lo = start_utc.strftime("%Y-%m-%dT%H:%M")
    hi = end_utc.strftime("%Y-%m-%dT%H:%M")
    for minute, b in buckets.items():
        if not isinstance(b, dict) or not minute or not isinstance(minute, str):
            continue
        if not (lo <= minute < hi):
            continue
        for action in ("create", "modify", "delete"):
            counts = _clean_counts(b.get(action) or {})
            n = sum(counts.values())
            changes += n
            if action == "create":
                added += n
    return changes, added, covered


def _write_monthly_snapshot(id_cs, summaries, users, now):
    """Simpan potret per-user untuk satu hari kalender WIB penuh.

    Atribusi per timestamp elemen (bukan jendela bergulir). Satu file per
    tanggal di cache/monthly/ (run 00 WIB, catch-up 01 WIB). Gagal tulis
    dicatat, tidak membatalkan build. Retensi 400 hari.
    """
    try:
        now_wib = now.astimezone(WIB)
        date_str = _snapshot_date(now_wib)
        if date_str is None:
            return
        os.makedirs(MONTHLY_DIR, exist_ok=True)
        path = os.path.join(MONTHLY_DIR, f"{date_str}.json")
        if os.path.exists(path):
            return
        day_start, day_end = _day_bounds_wib(date_str)
        # Gabungkan ringkasan per changeset (satu changeset bisa tersebar
        # di beberapa file jam); day-count dihitung dari bucket menit gabungan.
        by_cs: dict[int, list[Any]] = {}
        for summ in summaries:
            if not isinstance(summ, dict):
                continue
            for cs_id, s in summ.items():
                try:
                    cid = int(cs_id)
                except ValueError, TypeError:
                    continue
                if cid in id_cs:
                    by_cs.setdefault(cid, []).append(s)
        day_per_user: defaultdict[str, dict[str, Any]] = defaultdict(
            lambda: {
                "changes": 0,
                "changesets": 0,
                "added": 0,
                "name": None,
                "uid": None,
            }
        )
        for cid, cs in id_cs.items():
            try:
                created_dt = parse_time(cs.get("created_at") or "")
            except ValueError, TypeError:
                continue
            if not (day_start <= created_dt < day_end):
                continue
            name = cs.get("user", "?")
            uid = cs.get("uid")
            if uid is None:
                continue
            merged = {"by_minute": {}}
            for s in by_cs.get(cid, []):
                if isinstance(s, dict) and isinstance(s.get("by_minute"), dict):
                    for mk, bk in s["by_minute"].items():
                        cur = merged["by_minute"].setdefault(
                            mk, {"create": {}, "modify": {}, "delete": {}, "tags": {}}
                        )
                        if isinstance(bk, dict):
                            for action in ("create", "modify", "delete", "tags"):
                                part = bk.get(action) or {}
                                if isinstance(part, dict):
                                    for k, v in part.items():
                                        if type(v) is int and v >= 0:
                                            cur[action][k] = cur[action].get(k, 0) + v
            changes, added, covered = _cs_day_counts(merged, day_start, day_end)
            if not covered:
                # Tanpa rincian diff: pakai changes_count changeset, Data Baru 0.
                changes = cs.get("changes_count") or 0
                if type(changes) is not int or changes < 0:
                    changes = 0
                added = 0
            u = day_per_user[uid]
            u["changes"] += changes
            u["changesets"] += 1
            u["added"] += added
            u["uid"] = uid
            rec = users.get(uid) if isinstance(users, dict) else None
            u["name"] = (
                rec["name"] if isinstance(rec, dict) and rec.get("name") else name
            )
        out_users: dict[str, Any] = {}
        for uid_key, v in day_per_user.items():
            if not (
                type(v["changes"]) is int
                and v["changes"] >= 0
                and type(v["changesets"]) is int
                and v["changesets"] >= 0
                and type(v["added"]) is int
                and v["added"] >= 0
            ):
                continue
            out_users[str(uid_key)] = {
                "name": v.get("name") or str(uid_key),
                "uid": v.get("uid"),
                "changes": v["changes"],
                "changesets": v["changesets"],
                "added": v["added"],
            }
        atomic_write_json(
            path,
            {
                "date": date_str,
                "generated_at": iso(now),
                "window": {"start": iso(day_start), "end": iso(day_end)},
                "users": out_users,
            },
            ensure_ascii=False,
        )
        print(f"  Snapshot bulanan {date_str}: {len(out_users)} pengguna")
        # Buang potret lama (retensi 400 hari).
        cutoff = now_wib.date() - timedelta(days=400)
        for fname in os.listdir(MONTHLY_DIR):
            try:
                fname_date = (
                    parse_time(fname[:-5] + "T00:00:00Z").astimezone(WIB).date()
                )
                if fname.endswith(".json") and fname_date < cutoff:
                    os.remove(os.path.join(MONTHLY_DIR, fname))
            except ValueError, TypeError:
                continue
    except Exception as e:  # noqa: BLE001 - potret gagal tidak membatalkan build
        print(f"  ! Snapshot bulanan gagal disimpan: {e}", file=sys.stderr)


def _opsional(nama, fn):
    """Sumber eksternal opsional: kegagalan satu bagian tidak membatalkan build."""
    try:
        return fn()
    except Exception as e:  # noqa: BLE001 - boundary khusus bagian opsional; traceback tetap dicatat
        print(f"  ! {nama} gagal: {e}", file=sys.stderr)
        traceback.print_exc()
        return None


def _load_previous_data(path):
    """Muat data.json run lalu sebagai baseline perbandingan peringkat.

    Dibaca sebelum ditimpa. None bila belum ada/run pertama atau rusak.
    """
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:  # noqa: BLE001 - berkas rusak tidak membatalkan build
        print(
            f"  ! Data sebelumnya tidak bisa dibaca ({e}); perbandingan peringkat dilewati",
            file=sys.stderr,
        )
        return None
    return data if isinstance(data, dict) else None


def _peta_peringkat(daftar, kunci):
    """Map kunci tampilan -> peringkat (1-based) dari satu daftar ranked."""
    peta = {}
    if not isinstance(daftar, list):
        return peta
    for i, entri in enumerate(daftar, 1):
        if isinstance(entri, dict) and entri.get(kunci) is not None:
            peta[entri[kunci]] = i
    return peta


def _sematkan_prev_rank(rows, prev_data, nama_daftar, kunci):
    """Tempelkan prev_rank (int atau None) dan stabil (bool) pada setiap baris.

    stabil True = entri juga diam di peringkat yang sama run lalu.
    """
    peta = _peta_peringkat(prev_data.get(nama_daftar) if prev_data else None, kunci)
    prev_list = prev_data.get(nama_daftar) if prev_data else None
    stabil = {}
    if isinstance(prev_list, list):
        for i, entri in enumerate(prev_list, 1):
            k = entri.get(kunci)
            if k is not None:
                stabil[k] = entri.get("prev_rank") == i
    for r in rows:
        if isinstance(r, dict):
            key = r.get(kunci)
            r["prev_rank"] = peta.get(key)
            r["stabil"] = bool(key is not None and stabil.get(key))


def parse_args():
    parser = argparse.ArgumentParser(
        description="24hoursosmstatsindonesia - pengolah data"
    )
    parser.add_argument(
        "--out",
        default=DEFAULT_OUT,
        help="Output file path (default: site/data/data.json)",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    out_path = args.out
    out_dir = os.path.dirname(out_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    os.makedirs(CACHE, exist_ok=True)
    # Data run lalu sebagai baseline ranking; dibaca sebelum out_path ditimpa.
    prev_data = _load_previous_data(out_path)
    print(f"Jendela: {iso(START)} s/d {iso(NOW)}")

    provinces = load_provinces()
    if not provinces:
        raise RuntimeError("Batas provinsi kosong; build dibatalkan")
    # Batas kabupaten/kota opsional: tanpa ADM2 kartu kosong, statistik lain tetap jalan.
    regencies = _opsional("Batas kabupaten/kota", load_regencies)

    # Run potret (00/01 WIB): lebarkan fetch ke awal hari WIB target; agregasi saring guard per-changeset.
    _snap_date = _snapshot_date(NOW.astimezone(WIB))
    fetch_start = _day_bounds_wib(_snap_date)[0] if _snap_date else None
    if fetch_start is not None and fetch_start >= START:
        fetch_start = None

    print("1. Changeset ...")
    # Provinsi dan changeset inti; kegagalan membatalkan build.
    raw_cs = fetch_changesets(fetch_start)
    candidate_ids = {cs["id"] for cs in raw_cs}
    changesets = assign_provinces(raw_cs, provinces, regencies)
    id_cs = {cs["id"]: cs for cs in changesets}

    print("2. User ...")
    uids = {cs["uid"] for cs in changesets if "uid" in cs}
    users = fetch_users(uids)

    print("3. Diff per jam ...")
    candidate_union = _load_candidate_union()
    _save_candidate_union(candidate_union, candidate_ids)
    summaries, hours_failed = load_hour_summaries(candidate_ids | set(candidate_union))

    actions: dict[str, Any] = {a: Counter() for a in ("create", "modify", "delete")}
    cs_actions: defaultdict[int, Any] = defaultdict(
        Counter
    )  # per changeset: create/modify/delete dalam jendela
    tags: Counter[Any] = Counter()
    hours = [0] * 24
    start_min = iso(START)[:16]
    end_min = iso(NOW)[:16]
    covered_ids = set()
    apply_failures = []
    for summ in summaries:
        if not isinstance(summ, dict):
            continue
        for cs_id, s in summ.items():
            try:
                cid = int(cs_id)
            except ValueError, TypeError:
                continue
            if cid not in id_cs:
                continue
            covered_ids.add(cid)
            try:
                _apply_summary_entry(
                    s, start_min, end_min, actions, cs_actions[cid], tags, hours
                )
            except Exception as e:  # noqa: BLE001 - entri korup dicatat, agregasi lain lanjut
                apply_failures.append(cs_id)
                print(
                    f"  ! Entri ringkasan changeset {cs_id} gagal diterapkan: {e}",
                    file=sys.stderr,
                )
    if apply_failures:
        raise RuntimeError(
            f"Gagal menerapkan entri ringkasan untuk changeset: {apply_failures}"
        )
    changesets_without_diff = sum(
        1 for cs in changesets if cs.get("id") not in covered_ids
    )

    print("4. Osmose ...")
    osmose = _opsional("Osmose", fetch_osmose)

    print("5. Forum OSM ...")
    forum = _opsional("Forum OSM", fetch_forum)

    print("6. Catatan peta ...")
    notes = _opsional("Notes", lambda: fetch_notes(provinces, regencies))

    print("7. Tasking Manager ...")
    tasking = _opsional("Tasking Manager", fetch_tasking_manager)

    # --- agregasi ---------------------------------------------------------
    cutoff = NOW - timedelta(days=NEW_MAPPER_DAYS)
    new_uids = set()
    for uid, u in users.items():
        if not isinstance(u, dict):
            continue
        created_raw = u.get("account_created")
        if not created_raw:
            continue
        try:
            created_dt = parse_time(created_raw)
        except ValueError, TypeError:
            print(
                f"  ! account_created malformed untuk uid {uid} dilewati: {created_raw!r}",
                file=sys.stderr,
            )
            continue
        if created_dt >= cutoff:
            new_uids.add(uid)

    per_user: defaultdict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "changes": 0,
            "changesets": 0,
            "added": 0,
            "modified": 0,
            "deleted": 0,
            "provinces": Counter(),
            "name": None,
            "uid": None,
        }
    )
    per_prov: defaultdict[str, dict[str, Any]] = defaultdict(
        lambda: {"changes": 0, "changesets": 0, "users": set()}
    )
    per_reg: defaultdict[str, dict[str, Any]] = defaultdict(
        lambda: {"changes": 0, "changesets": 0, "users": set(), "provinces": Counter()}
    )
    discussions, hashtags, editors = [], Counter(), Counter()
    points, flagged = [], []
    no_comment = 0
    teams = load_organised_teams()
    team_stats: defaultdict[str, dict[str, Any]] = defaultdict(
        lambda: {"changes": 0, "changesets": 0, "users": set()}
    )

    for cs in changesets:
        # Guard fetch lebar (run potret): changeset sebelum jendela = snapshot kalender, bukan dashboard.
        if fetch_start is not None:
            try:
                if parse_time(cs.get("created_at") or "") < START:
                    continue
            except ValueError, TypeError:
                pass
        name = cs.get("user", "?")
        uid = cs.get("uid")
        # Perubahan hanya dari diff (jendela 24 jam); changeset tak tercakup = 0. Team share pakai diff_n saja.
        acts = cs_actions.get(cs["id"], Counter())
        diff_n = sum(acts.values())
        covered = cs["id"] in covered_ids
        n = diff_n if covered else 0
        user_key = uid if uid is not None else name
        t = cs.get("tags") or {}
        if not isinstance(t, dict):
            t = {}
        comment = (
            (t.get("comment") or "").strip()
            if isinstance(t.get("comment"), str)
            else ""
        )

        u = per_user[user_key]
        u["changes"] += n
        u["changesets"] += 1
        # Data Baru hanya dari diff; changeset tak ter-cover = 0.
        if covered:
            u["added"] += acts["create"]
            u["modified"] += acts["modify"]
            u["deleted"] += acts["delete"]
        u["uid"] = uid
        user_record = users.get(uid) if uid is not None else None
        if isinstance(user_record, dict) and user_record.get("name"):
            u["name"] = user_record["name"]
        else:
            u["name"] = name
        u["provinces"][cs["province"]] += n

        p = per_prov[cs["province"]]
        p["changes"] += n
        p["changesets"] += 1
        p["users"].add(user_key)

        reg = cs.get("regency")
        if reg:
            r = per_reg[reg]
            r["changes"] += n
            r["changesets"] += 1
            r["users"].add(user_key)
            r["provinces"][cs["province"]] += n

        if cs.get("comments_count", 0) > 0:
            discussions.append(
                {
                    "id": cs["id"],
                    "user": name,
                    "province": cs["province"],
                    "comments": cs["comments_count"],
                    "comment": comment[:140],
                }
            )

        # hashtag: dari tag "hashtags" dan dari teks komentar
        tagset = {
            h.strip().lower() for h in (t.get("hashtags") or "").split(";") if h.strip()
        }
        tagset |= {h.lower() for h in HASHTAG_RE.findall(comment)}
        for h in tagset:
            hashtags[h if h.startswith("#") else "#" + h] += 1

        editors[(t.get("created_by") or "?").split(" ")[0].split("/")[0]] += 1

        lon = (cs["min_lon"] + cs["max_lon"]) / 2
        lat = (cs["min_lat"] + cs["max_lat"]) / 2
        points.append([round(lat, 4), round(lon, 4), n, cs["id"], name])

        # changeset yang perlu dicek
        if len(comment) < 3:
            no_comment += 1
        reasons = []
        if acts["delete"] >= 500:
            reasons.append(f"menghapus {acts['delete']} objek")
        elif acts["delete"] >= 100 and acts["delete"] > 0.5 * max(1, diff_n):
            reasons.append(f"sebagian besar penghapusan ({acts['delete']} objek)")
        if covered and uid in new_uids and diff_n >= 500:
            reasons.append(f"akun baru dengan {diff_n} perubahan")
        if reasons:
            flagged.append(
                {
                    "id": cs["id"],
                    "user": name,
                    "province": cs["province"],
                    "changes": diff_n if covered else n,
                    "reasons": reasons,
                    "comment": comment[:120] or "(tanpa komentar)",
                }
            )

        team = teams.get(name.lower()) if isinstance(name, str) else None
        if team:
            ts = team_stats[team]
            ts["changes"] += diff_n
            ts["changesets"] += 1
            ts["users"].add(user_key)

    new_mappers: list[dict[str, Any]] = []
    for uid in new_uids:
        u = users[uid]
        pu = per_user.get(uid, {})
        new_mappers.append(
            {
                "name": pu.get("name") or u.get("name") or str(uid),
                "account_created": u.get("account_created"),
                "changesets_total": u.get("changesets_total"),
                "changes_24h": pu.get("changes", 0),
                "province": pu["provinces"].most_common(1)[0][0]
                if pu.get("provinces")
                else None,
            }
        )

    def _top_user_row(k, v):
        display = v.get("name") or (k if isinstance(k, str) else str(k))
        return {
            "user": display,
            "changes": v["changes"],
            "changesets": v["changesets"],
            "uid": v.get("uid"),
            "is_admin": False,
        }

    def _top_action_row(k, v, field):
        display = v.get("name") or (k if isinstance(k, str) else str(k))
        return {
            "user": display,
            field: v[field],
            "changesets": v["changesets"],
            "uid": v.get("uid"),
        }

    def _top_action_list(field):
        return sorted(
            (_top_action_row(k, v, field) for k, v in per_user.items()),
            key=lambda r: -r[field],
        )[:10]

    top_adders = _top_action_list("added")
    top_modifiers = _top_action_list("modified")
    top_deleters = _top_action_list("deleted")

    top_users = sorted(
        (_top_user_row(k, v) for k, v in per_user.items()), key=lambda r: -r["changes"]
    )[:10]
    new_names = {m["name"] for m in new_mappers}
    for r in top_users:
        if r.get("uid") is not None:
            r["new_mapper"] = r["uid"] in new_uids
        else:
            r["new_mapper"] = r["user"] in new_names
        r["is_admin"] = r["user"] in ADMIN_USERS
        record = users.get(r["uid"]) if r.get("uid") is not None else None
        r["changesets_total"] = (
            record.get("changesets_total") if isinstance(record, dict) else None
        )

    top_prov = sorted(
        (
            {
                "province": k,
                "changes": v["changes"],
                "changesets": v["changesets"],
                "users": len(v["users"]),
            }
            for k, v in per_prov.items()
        ),
        key=lambda r: -int(r["changes"]),
    )[:10]

    top_reg = sorted(
        (
            {
                "regency": regency_label(k),
                "province": v["provinces"].most_common(1)[0][0],
                "changes": v["changes"],
                "changesets": v["changesets"],
                "users": len(v["users"]),
            }
            for k, v in per_reg.items()
        ),
        key=lambda r: -int(r["changes"]),
    )[:10]

    action_out = {
        a: {
            "total": sum(c.values()),
            "node": c.get("node", 0),
            "way": c.get("way", 0),
            "relation": c.get("relation", 0),
        }
        for a, c in actions.items()
    }
    # Total perubahan = jumlah aksi diff dalam jendela (konsisten dengan tren).
    total_changes = sum(v["total"] for v in action_out.values())

    history_summary = {
        "time": iso(NOW),
        "contributors": len(per_user),
        "changesets": len(changesets),
        "changes": total_changes,
        "create": action_out["create"]["total"],
        "modify": action_out["modify"]["total"],
        "delete": action_out["delete"]["total"],
        "new_mappers": len(new_mappers),
    }
    trend = update_history(history_summary, persist=False)

    points.sort(key=lambda r: -r[2])

    out = {
        "generated_at": iso(NOW),
        "window": {"start": iso(START), "end": iso(NOW)},
        "hours_failed": hours_failed,
        "summary": {
            "changesets": len(changesets),
            "contributors": len(per_user),
            "changes": total_changes,
            "changesets_without_diff": changesets_without_diff,
        },
        "trend": trend,
        "top_contributors": top_users,
        "top_adders": top_adders,
        "top_modifiers": top_modifiers,
        "top_deleters": top_deleters,
        "top_tags": [{"tag": k, "count": v} for k, v in tags.most_common(15)],
        "osmose": osmose,
        "actions": action_out,
        "top_provinces": top_prov,
        "top_regencies": top_reg,
        "new_mappers": {
            "definition_days": NEW_MAPPER_DAYS,
            "count": len(new_mappers),
            "list": sorted(
                new_mappers, key=lambda r: r["account_created"], reverse=True
            )[:50],
        },
        "discussions": {
            "changesets_with_comments": len(discussions),
            "total_comments": sum(d["comments"] for d in discussions),
            "list": sorted(discussions, key=lambda d: -d["comments"])[:20],
        },
        "top_editors": [
            {"editor": k, "changesets": v} for k, v in editors.most_common(10)
        ],
        "hashtags": [{"tag": k, "changesets": v} for k, v in hashtags.most_common(15)],
        "hours_wib": hours,
        "map_points": points[:1500],
        "review": {
            "flagged": sorted(flagged, key=lambda r: -r["changes"])[:20],
            "flagged_count": len(flagged),
            "no_comment": no_comment,
        },
        "notes": notes,
        "tasking_manager": tasking,
        "organised_editing": sorted(
            (
                {
                    "team": k,
                    "changes": v["changes"],
                    "changesets": v["changesets"],
                    "users": len(v["users"]),
                    "share": round(100 * v["changes"] / total_changes, 1)
                    if total_changes
                    else 0,
                }
                for k, v in team_stats.items()
            ),
            key=lambda r: -int(r["changes"]),
        ),
        "organised_configured": bool(teams),
        "forum": forum,
    }

    # Tempelkan prev_rank (indikator naik/turun) per baris ranked; null = baru/tanpa data lalu.
    _sematkan_prev_rank(
        out.get("top_contributors") or [], prev_data, "top_contributors", "user"
    )
    _sematkan_prev_rank(out.get("top_adders") or [], prev_data, "top_adders", "user")
    _sematkan_prev_rank(
        out.get("top_modifiers") or [], prev_data, "top_modifiers", "user"
    )
    _sematkan_prev_rank(
        out.get("top_deleters") or [], prev_data, "top_deleters", "user"
    )
    _sematkan_prev_rank(
        out.get("top_provinces") or [], prev_data, "top_provinces", "province"
    )
    _sematkan_prev_rank(
        out.get("top_regencies") or [], prev_data, "top_regencies", "regency"
    )
    _sematkan_prev_rank(
        out.get("organised_editing") or [],
        prev_data,
        "organised_editing",
        "team",
    )
    # Osmose: bandingkan judul issue dengan daftar yang sama pada run sebelumnya.
    osmose = out.get("osmose")
    if isinstance(osmose, dict):
        prev_osmose = prev_data.get("osmose") if isinstance(prev_data, dict) else None
        prev_list = None
        if isinstance(prev_osmose, dict):
            cand = prev_osmose.get("top_new")
            prev_list = (
                cand if isinstance(cand, list) and cand else prev_osmose.get("top_open")
            )
        peta = _peta_peringkat(prev_list, "title")
        stabil = {}
        if isinstance(prev_list, list):
            for i, entri in enumerate(prev_list, 1):
                k = entri.get("title")
                if k is not None:
                    stabil[k] = entri.get("prev_rank") == i
        for daftar in ("top_new", "top_open"):
            lst = osmose.get(daftar)
            if isinstance(lst, list):
                for r in lst:
                    if isinstance(r, dict):
                        key = r.get("title")
                        r["prev_rank"] = peta.get(key)
                        r["stabil"] = bool(key is not None and stabil.get(key))

    # Gerbang publikasi: validasi in-memory; inti gagal sudah naik exception, tidak ada tulis parsial.
    try:
        from osmstatsindonesia.check_output import validasi as _validasi_out

        _pelanggaran = _validasi_out(out)
        if _pelanggaran:
            raise RuntimeError(f"Validasi output gagal: {_pelanggaran}")
    except ImportError:
        print(
            "  ! check_output.validasi tidak tersedia; melewati gerbang in-memory",
            file=sys.stderr,
        )

    update_history(history_summary, persist=True)
    _write_monthly_snapshot(id_cs, summaries, users, NOW)
    atomic_write_json(out_path, out, ensure_ascii=False, indent=1)
    print(f"Selesai -> {out_path}")


if __name__ == "__main__":
    main()
