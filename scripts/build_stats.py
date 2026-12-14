#!/usr/bin/env python3
"""
24hoursosmstatsindonesia - pengolah data
========================================
Dijalankan oleh GitHub Actions setiap jam. Mengambil data OSM 24 jam terakhir
untuk Indonesia dan menulis site/data.json yang dibaca oleh website.

Sumber data:
  1. OSM API 0.6 /changesets      -> changeset di Indonesia (user, provinsi,
                                      jumlah perubahan, diskusi)
  2. OSM API 0.6 /users           -> tanggal akun dibuat (new mapper)
  3. Replikasi per jam planet.osm -> create / modify / delete dan tag
  4. Osmose                       -> issue / warning yang terdeteksi
  5. geoBoundaries IDN ADM1+ADM2    -> batas provinsi & kabupaten/kota
                                       (diunduh sekali, di-cache)

Hanya memakai pustaka standar Python, tidak perlu pip install.
"""

import argparse
import gzip
import io
import json
import os
import re
import sys
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

# ---------------------------------------------------------------------------
# Pengaturan
# ---------------------------------------------------------------------------

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "cache")
HOURS_DIR = os.path.join(CACHE, "hours")
DEFAULT_OUT = os.path.join(ROOT, "site", "data.json")
PROVINCES_FILE = os.path.join(CACHE, "provinces.geojson")
REGENCIES_FILE = os.path.join(CACHE, "regencies.geojson")

OSM_API = "https://api.openstreetmap.org/api/0.6"
REPL_HOUR = "https://planet.openstreetmap.org/replication/hour"
OSMOSE = "https://osmose.openstreetmap.fr/en/issues/open.json"
GEOBOUNDARIES_API = "https://www.geoboundaries.org/api/current/gbOpen/IDN/ADM1/"
GEOBOUNDARIES_ADM2_API = "https://www.geoboundaries.org/api/current/gbOpen/IDN/ADM2/"

# Forum OSM (Discourse)
FORUM = "https://community.openstreetmap.org"
FORUM_CATEGORY = "communities/id/58"      # kategori Communities > Indonesia
FORUM_SEARCH_TERMS = ["indonesia"]        # dicari juga di kategori lain

# Kotak kasar Indonesia (min_lon, min_lat, max_lon, max_lat)
INDONESIA_BBOX = (94.7, -11.2, 141.1, 6.3)

# Changeset dengan bbox lebih lebar dari ini (derajat) dianggap bukan edit
# lokal (misalnya edit massal lintas negara) dan dilewati.
MAX_CHANGESET_SPAN_DEG = 5.0

# Akun yang dibuat dalam N hari terakhir dihitung sebagai "new mapper".
NEW_MAPPER_DAYS = 30

# Untuk tag kunci ini kita simpan juga nilainya (highway=residential, dst).
VALUE_KEYS = {
    "highway", "building", "amenity", "landuse", "natural", "shop", "leisure",
    "waterway", "place", "railway", "tourism", "man_made", "power", "barrier",
    "surface", "office", "healthcare", "religion", "boundary", "water",
}

USER_AGENT = os.environ.get(
    "OSM_USER_AGENT",
    "24hoursosmstatsindonesia/1.0 (+https://github.com/)",
)

NOW = datetime.now(timezone.utc).replace(microsecond=0)
START = NOW - timedelta(hours=24)


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------

NET_ERRORS = (urllib.error.URLError, OSError, json.JSONDecodeError, UnicodeDecodeError)


def http_get(url, timeout=120, retries=3):
    last = None
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                cl = r.headers.get("Content-Length")
                total = int(cl) if cl and cl.isdigit() else None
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
                        pct = (downloaded * 100) // total
                        if pct >= next_pct:
                            print(f"    unduh {next_pct}% ({downloaded / 1_048_576:.1f} MB)", file=sys.stderr, flush=True)
                            next_pct += 10
                    return buf.getvalue()
                else:
                    return r.read()
        except (urllib.error.URLError, OSError) as e:
            last = e
            print(f"  ! {url} percobaan {attempt}: {e}", file=sys.stderr)
            time.sleep(5 * attempt)
    if last is None:
        raise RuntimeError(f"http_get gagal total untuk {url} (retries={retries})")
    raise last


def get_json(url, **kw):
    return json.loads(http_get(url, **kw))


def iso(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_time(s):
    # menerima "2026-12-11T09:00:00Z", "...00.123Z" dan "2026-12-11 09:00:00 UTC"
    return datetime.strptime(s[:19].replace(" ", "T"), "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# Batas wilayah (provinsi & kabupaten/kota) + point in polygon
# ---------------------------------------------------------------------------

def load_boundaries(path, api_url, label):
    if not os.path.exists(path):
        print(f"Mengunduh batas {label} dari geoBoundaries ...")
        meta = get_json(api_url)
        url = meta.get("simplifiedGeometryGeoJSON") or meta["gjDownloadURL"]
        data = http_get(url, timeout=300)
        os.makedirs(CACHE, exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)
    with open(path, encoding="utf-8") as f:
        gj = json.load(f)

    regions = []
    for feat in gj["features"]:
        props = feat.get("properties", {})
        name = props.get("shapeName") or props.get("name") or "?"
        geom = feat["geometry"]
        polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
        xs = [p[0] for poly in polys for p in poly[0]]
        ys = [p[1] for poly in polys for p in poly[0]]
        regions.append({
            "name": name,
            "polys": polys,
            "bbox": (min(xs), min(ys), max(xs), max(ys)),
        })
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
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def region_of(lon, lat, regions):
    for p in regions:
        b = p["bbox"]
        if not (b[0] <= lon <= b[2] and b[1] <= lat <= b[3]):
            continue
        for poly in p["polys"]:
            if _in_ring(lon, lat, poly[0]) and not any(_in_ring(lon, lat, h) for h in poly[1:]):
                return p["name"]
    return None


def regency_label(name):
    """Nama ADM2 untuk ditampilkan: kabupaten diberi awalan "Kab."."""
    return name if name.startswith("Kota ") else f"Kab. {name}"


# ---------------------------------------------------------------------------
# 1. Changeset di Indonesia (OSM API)
# ---------------------------------------------------------------------------

def fetch_changesets():
    """Semua changeset yang bbox-nya menyentuh kotak Indonesia, 24 jam terakhir."""
    bbox = ",".join(str(v) for v in INDONESIA_BBOX)
    found = {}

    # a) changeset yang sudah ditutup dalam jendela waktu, dipaging mundur
    upper = NOW
    for page in range(1, 201):  # batas aman 200 halaman
        url = (f"{OSM_API}/changesets.json?bbox={bbox}&closed=true"
               f"&time={iso(START)},{iso(upper)}&limit=100")
        batch = get_json(url).get("changesets", [])
        new = 0
        for cs in batch:
            if cs["id"] not in found:
                found[cs["id"]] = cs
                new += 1
        print(f"  changeset halaman {page}: +{new} (total {len(found)})")
        if len(batch) < 100 or new == 0:
            break
        oldest = min(parse_time(cs["created_at"]) for cs in batch)
        if oldest <= START:
            break
        upper = oldest
        time.sleep(1)

    # b) changeset yang masih terbuka
    url = f"{OSM_API}/changesets.json?bbox={bbox}&open=true&limit=100"
    for cs in get_json(url).get("changesets", []):
        found.setdefault(cs["id"], cs)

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
    users = {}
    uids = list(uids)
    total_chunks = (len(uids) + 99) // 100
    failed_chunks = 0
    for chunk_no, i in enumerate(range(0, len(uids), 100), 1):
        chunk = ",".join(str(u) for u in uids[i:i + 100])
        print(f"  user {chunk_no}/{total_chunks}")
        try:
            data = get_json(f"{OSM_API}/users.json?users={chunk}")
        except NET_ERRORS as e:
            failed_chunks += 1
            print(f"  ! gagal ambil user chunk {chunk_no}: {e}", file=sys.stderr)
            continue
        for item in data.get("users", []):
            u = item["user"]
            users[u["id"]] = {
                "name": u.get("display_name"),
                "account_created": u.get("account_created"),
                "changesets_total": (u.get("changesets") or {}).get("count"),
            }
        time.sleep(1)
    if failed_chunks:
        pct = failed_chunks * 100 // max(1, total_chunks)
        print(f"  ! {failed_chunks}/{total_chunks} user chunk(s) gagal ({pct}%)", file=sys.stderr)
        if pct > 20:
            raise RuntimeError(f"Terlalu banyak chunk user gagal: {pct}%")
    return users


# ---------------------------------------------------------------------------
# 3. Create / modify / delete + tag (replikasi per jam)
# ---------------------------------------------------------------------------

def seq_path(seq):
    s = f"{seq:09d}"
    return f"{s[0:3]}/{s[3:6]}/{s[6:9]}"


def current_hour_seq():
    txt = http_get(f"{REPL_HOUR}/state.txt").decode()
    for line in txt.splitlines():
        if line.startswith("sequenceNumber="):
            return int(line.split("=")[1])
    raise RuntimeError("sequenceNumber tidak ditemukan")


def summarize_diff(raw_gz, candidate_ids):
    """Ringkasan per changeset dari satu file .osc.gz, hanya untuk kandidat."""
    per_cs = defaultdict(lambda: {"create": Counter(), "modify": Counter(),
                                  "delete": Counter(), "tags": Counter(),
                                  "first": None, "last": None})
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
            cs_id = int(el.get("changeset", "0"))
            if cs_id in candidate_ids and action:
                s = per_cs[cs_id]
                s[action][tag] += 1
                ts = el.get("timestamp")
                if ts:
                    s["first"] = min(s["first"] or ts, ts)
                    s["last"] = max(s["last"] or ts, ts)
                if action != "delete":
                    for t in el.findall("tag"):
                        k = t.get("k")
                        if k in VALUE_KEYS:
                            s["tags"][f"{k}={t.get('v')}"] += 1
                        else:
                            s["tags"][k] += 1
            el.clear()
        elif tag in ("create", "modify", "delete"):
            action = None
            el.clear()
    # Counter -> dict agar bisa disimpan JSON
    return {str(k): {a: dict(v[a]) for a in ("create", "modify", "delete", "tags")}
            | {"first": v["first"], "last": v["last"]}
            for k, v in per_cs.items()}


def load_hour_summaries(candidate_ids):
    os.makedirs(HOURS_DIR, exist_ok=True)
    latest = current_hour_seq()
    seqs = list(range(latest - 24, latest + 1))  # 25 jam agar tepi jendela tertutup
    summaries = []
    for i, seq in enumerate(seqs, 1):
        path = os.path.join(HOURS_DIR, f"{seq}.json")
        if os.path.exists(path):
            with open(path) as f:
                summaries.append(json.load(f))
            print(f"[{i}/25] diff #{seq}: dari cache")
            continue
        print(f"[{i}/25] diff #{seq}: mengunduh & memproses ...", flush=True)
        raw = http_get(f"{REPL_HOUR}/{seq_path(seq)}.osc.gz", timeout=600)
        summ = summarize_diff(raw, candidate_ids)
        with open(path, "w") as f:
            json.dump(summ, f)
        summaries.append(summ)
        time.sleep(1)
    # buang cache lama
    for name in os.listdir(HOURS_DIR):
        try:
            if int(name.split(".")[0]) < latest - 30:
                os.remove(os.path.join(HOURS_DIR, name))
        except ValueError:
            pass
    return summaries


# ---------------------------------------------------------------------------
# 4. Osmose
# ---------------------------------------------------------------------------

LEVEL_NAME = {1: "major", 2: "normal", 3: "minor"}


def fetch_osmose():
    current = {}
    levels_ok = set()
    for level in (1, 2, 3):
        q = urllib.parse.urlencode({"country": "indonesia*", "item": "xxxx", "level": level})
        try:
            data = get_json(f"{OSMOSE}?{q}", timeout=300)
        except NET_ERRORS as e:
            print(f"  ! Osmose level {level} ({LEVEL_NAME[level]}) gagal: {e}", file=sys.stderr)
            continue
        levels_ok.add(level)
        for g in data.get("errors_groups", []):
            key = f"{g['item']}/{g['class']}"
            row = current.setdefault(key, {
                "item": g["item"], "class": g["class"], "title": g.get("title"),
                "menu": g.get("menu"), "level": LEVEL_NAME[level], "count": 0,
            })
            row["count"] += g.get("count", 0)
        time.sleep(2)

    if 1 not in levels_ok:
        print("  !! PERINGATAN: Osmose level 1 (major) GAGAL — issue kritis mungkin terlewat", file=sys.stderr)

    # Bandingkan dengan snapshot sekitar 24 jam lalu untuk melihat yang baru.
    snap_path = os.path.join(CACHE, "osmose_snapshots.json")
    snaps = []
    if os.path.exists(snap_path):
        with open(snap_path) as f:
            snaps = json.load(f)
    counts_now = {k: v["count"] for k, v in current.items()}
    snaps.append({"time": iso(NOW), "counts": counts_now})
    snaps = [s for s in snaps if parse_time(s["time"]) > NOW - timedelta(hours=30)]
    with open(snap_path, "w") as f:
        json.dump(snaps, f)

    # snapshot tertua yang usianya >= 20 jam dipakai sebagai pembanding
    base = next((s for s in snaps if parse_time(s["time"]) <= NOW - timedelta(hours=20)), None)
    for k, v in current.items():
        v["change_24h"] = (v["count"] - base["counts"].get(k, 0)) if base else None

    rows = list(current.values())
    return {
        "compared_with": base["time"] if base else None,
        "top_open": sorted(rows, key=lambda r: -r["count"])[:10],
        "top_new": sorted([r for r in rows if (r["change_24h"] or 0) > 0],
                          key=lambda r: -r["change_24h"])[:10],
        "total_open": sum(counts_now.values()),
    }


# ---------------------------------------------------------------------------
# 5. Forum OSM (community.openstreetmap.org, Discourse)
# ---------------------------------------------------------------------------

def _forum_topic(t, source):
    return {
        "id": t["id"],
        "title": t.get("title") or t.get("fancy_title"),
        "url": f"{FORUM}/t/{t.get('slug', 'topic')}/{t['id']}",
        "created_at": t.get("created_at"),
        "last_posted_at": t.get("last_posted_at") or t.get("bumped_at"),
        "posts_count": t.get("posts_count"),
        "views": t.get("views"),
        "last_poster": t.get("last_poster_username"),
        "source": source,
    }


def fetch_forum():
    topics = {}

    # a) Topik di kategori Indonesia yang ada aktivitas dalam 24 jam
    for page in range(5):
        data = get_json(f"{FORUM}/c/{FORUM_CATEGORY}/l/latest.json?page={page}")
        batch = data.get("topic_list", {}).get("topics", [])
        older_seen = False
        for t in batch:
            last = t.get("last_posted_at") or t.get("bumped_at")
            if last and parse_time(last) >= START:
                topics[t["id"]] = _forum_topic(t, "kategori Indonesia")
            elif not t.get("pinned"):
                older_seen = True
        if older_seen or not batch or not data["topic_list"].get("more_topics_url"):
            break
        time.sleep(1)

    # b) Topik di kategori lain yang menyebut Indonesia
    day = (START - timedelta(days=1)).strftime("%Y-%m-%d")
    for term in FORUM_SEARCH_TERMS:
        q = urllib.parse.quote(f"{term} after:{day} order:latest")
        try:
            data = get_json(f"{FORUM}/search.json?q={q}")
        except Exception as e:  # noqa: BLE001 - satu istilah gagal tidak membatalkan pencarian lain
            print(f"  ! pencarian forum '{term}' gagal: {e}", file=sys.stderr)
            continue
        tmap = {t["id"]: t for t in data.get("topics", [])}
        for p in data.get("posts", []):
            if parse_time(p["created_at"]) < START:
                continue
            t = tmap.get(p["topic_id"])
            if t and t["id"] not in topics:
                topics[t["id"]] = _forum_topic(t, "pencarian")
        time.sleep(2)

    rows = sorted(topics.values(), key=lambda r: r["last_posted_at"] or "", reverse=True)
    start_s = iso(START)
    for r in rows:
        r["new"] = bool(r["created_at"] and r["created_at"] >= start_s)
    return {
        "category_url": f"{FORUM}/c/{FORUM_CATEGORY}",
        "active_topics": len(rows),
        "new_topics": sum(r["new"] for r in rows),
        "topics": rows[:15],
    }


# ---------------------------------------------------------------------------
# 6. Catatan peta (OSM Notes)
# ---------------------------------------------------------------------------

def fetch_notes(provinces):
    """Catatan yang dibuka atau ditutup dalam 24 jam terakhir.

    API membatasi luas kotak (25 derajat persegi), jadi wilayah Indonesia
    dipecah menjadi kotak 5 x 5 derajat. Kotak yang tidak menyentuh provinsi
    mana pun dilewati.
    """
    minx, miny, maxx, maxy = INDONESIA_BBOX
    notes = {}
    x = minx
    while x < maxx:
        y = miny
        while y < maxy:
            tile = (x, y, min(x + 5, maxx), min(y + 5, maxy))
            touches = any(not (p["bbox"][2] < tile[0] or p["bbox"][0] > tile[2] or
                               p["bbox"][3] < tile[1] or p["bbox"][1] > tile[3])
                          for p in provinces)
            if touches:
                url = (f"{OSM_API}/notes.json?bbox={tile[0]},{tile[1]},{tile[2]},{tile[3]}"
                       f"&closed=1&limit=10000")
                try:
                    for f in get_json(url).get("features", []):
                        notes[f["properties"]["id"]] = f
                except NET_ERRORS as e:
                    print(f"  ! notes bbox={tile[0]},{tile[1]},{tile[2]},{tile[3]}: {e}", file=sys.stderr)
                time.sleep(1)
            y += 5
        x += 5

    opened, closed = [], []
    for f in notes.values():
        p = f["properties"]
        lon, lat = f["geometry"]["coordinates"]
        prov = region_of(lon, lat, provinces)
        if not prov:
            continue
        comments = p.get("comments") or []
        first = comments[0] if comments else {}
        closed_at = p.get("closed_at")
        closer = None
        if closed_at:
            closer = next((c.get("user") for c in reversed(comments) if c.get("action") == "closed"), None)
        row = {
            "id": p["id"],
            "url": f"https://www.openstreetmap.org/note/{p['id']}",
            "province": prov,
            "lat": round(lat, 5), "lon": round(lon, 5),
            "text": (first.get("text") or "")[:160],
            "by": first.get("user") or "anonim",
            "closed": bool(closed_at),
        }
        if p.get("date_created") and parse_time(p["date_created"]) >= START:
            opened_row = row | {"time": p["date_created"]}
            if closed_at:
                opened_row |= {"closed_by": closer or "anonim", "closed_at": closed_at}
            opened.append(opened_row)
        if closed_at and parse_time(closed_at) >= START:
            closed.append(row | {"time": closed_at, "closed_at": closed_at,
                                 "closed_by": closer or "anonim"})

    opened.sort(key=lambda r: r["time"], reverse=True)
    closed.sort(key=lambda r: r["time"], reverse=True)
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
    q = "country=Indonesia&orderBy=last_updated&orderByType=DESC&projectStatuses=PUBLISHED&page=1"
    for host in TM_API_HOSTS:
        try:
            data = get_json(f"{host}/projects/?{q}", timeout=60, retries=1)
        except Exception as e:  # noqa: BLE001 - host gagal tidak membatalkan host cadangan
            print(f"  ! Tasking Manager {host}: {e}", file=sys.stderr)
            continue
        rows = []
        for p in data.get("results", []):
            upd = p.get("lastUpdated")
            rows.append({
                "id": p.get("projectId"),
                "name": p.get("name"),
                "url": f"https://tasks.hotosm.org/projects/{p.get('projectId')}",
                "organisation": p.get("organisationName"),
                "mapped": p.get("percentMapped"),
                "validated": p.get("percentValidated"),
                "last_updated": upd,
                "active_24h": bool(upd and parse_time(upd) >= START),
            })
        return {
            "active_24h": sum(r["active_24h"] for r in rows),
            "projects": rows[:10],
        }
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
    teams = {}
    for team, users in data.items():
        if team.startswith("_"):
            continue
        for u in users:
            teams[u.strip().lower()] = team
    return teams


# ---------------------------------------------------------------------------
# 9. Riwayat untuk tren (retensi 366 hari di cache)
# ---------------------------------------------------------------------------

def update_history(summary):
    path = os.path.join(CACHE, "history.json")
    hist = []
    if os.path.exists(path):
        with open(path) as f:
            hist = json.load(f)
    hist = [h for h in hist if h["time"] != summary["time"]] + [summary]
    hist = [h for h in hist if parse_time(h["time"]) > NOW - timedelta(days=366, hours=2)]
    hist.sort(key=lambda h: h["time"])
    with open(path, "w") as f:
        json.dump(hist, f)

    def closest(target, tolerance_h):
        best = min(hist, key=lambda h: abs((parse_time(h["time"]) - target).total_seconds()))
        diff = abs((parse_time(best["time"]) - target).total_seconds()) / 3600
        return best if diff <= tolerance_h else None

    previous = closest(NOW - timedelta(hours=24), 4)
    daily = []
    for d in range(6, -1, -1):
        target = NOW - timedelta(days=d)
        h = closest(target, 4)
        if h:
            daily.append({"time": h["time"], **{k: h[k] for k in
                          ("contributors", "changesets", "changes", "create", "modify", "delete")}})
        else:
            daily.append({"time": iso(target), **{k: None for k in
                          ("contributors", "changesets", "changes", "create", "modify", "delete")}})
    return {"previous": previous, "daily": daily, "first_record": hist[0]["time"]}


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

HASHTAG_RE = re.compile(r"#[\w][\w\-]*", re.UNICODE)
WIB = timezone(timedelta(hours=7))


def _opsional(nama, fn):
    """Sumber eksternal opsional: kegagalan satu bagian tidak membatalkan build."""
    try:
        return fn()
    except Exception as e:  # noqa: BLE001 - boundary khusus bagian opsional; traceback tetap dicatat
        print(f"  ! {nama} gagal: {e}", file=sys.stderr)
        traceback.print_exc()
        return None


def parse_args():
    parser = argparse.ArgumentParser(description="24hoursosmstatsindonesia - pengolah data")
    parser.add_argument("--out", default=DEFAULT_OUT, help="Output file path (default: site/data.json)")
    return parser.parse_args()


def main():
    args = parse_args()
    out_path = args.out
    out_dir = os.path.dirname(out_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    os.makedirs(CACHE, exist_ok=True)
    print(f"Jendela: {iso(START)} s/d {iso(NOW)}")

    provinces = load_provinces()
    # Batas kabupaten/kota bersifat opsional: tanpa ADM2 kartu kabupaten/kota
    # kosong, tetapi statistik lain tetap jalan.
    regencies = _opsional("Batas kabupaten/kota", load_regencies)

    print("1. Changeset ...")
    raw_cs = fetch_changesets()
    candidate_ids = {cs["id"] for cs in raw_cs}
    changesets = assign_provinces(raw_cs, provinces, regencies)
    id_cs = {cs["id"]: cs for cs in changesets}

    print("2. User ...")
    uids = {cs["uid"] for cs in changesets if "uid" in cs}
    users = fetch_users(uids)

    print("3. Diff per jam ...")
    summaries = load_hour_summaries(candidate_ids)

    actions = {a: Counter() for a in ("create", "modify", "delete")}
    cs_actions = defaultdict(Counter)   # per changeset: create/modify/delete
    tags = Counter()
    start_s = iso(START)
    for summ in summaries:
        for cs_id, s in summ.items():
            cid = int(cs_id)
            if cid not in id_cs:
                continue
            if s.get("last") and s["last"] < start_s:
                continue
            for a in actions:
                actions[a].update(s[a])
                cs_actions[cid][a] += sum(s[a].values())
            tags.update(s["tags"])

    print("4. Osmose ...")
    osmose = _opsional("Osmose", fetch_osmose)

    print("5. Forum OSM ...")
    forum = _opsional("Forum OSM", fetch_forum)

    print("6. Catatan peta ...")
    notes = _opsional("Notes", lambda: fetch_notes(provinces))

    print("7. Tasking Manager ...")
    tasking = _opsional("Tasking Manager", fetch_tasking_manager)

    # --- agregasi ---------------------------------------------------------
    cutoff = NOW - timedelta(days=NEW_MAPPER_DAYS)
    new_uids = {uid for uid, u in users.items()
                if u.get("account_created") and parse_time(u["account_created"]) >= cutoff}

    per_user = defaultdict(lambda: {"changes": 0, "changesets": 0, "provinces": Counter()})
    per_prov = defaultdict(lambda: {"changes": 0, "changesets": 0, "users": set()})
    per_reg = defaultdict(lambda: {"changes": 0, "changesets": 0, "users": set(), "provinces": Counter()})
    discussions, hashtags, editors = [], Counter(), Counter()
    hours = [0] * 24
    points, flagged = [], []
    no_comment = 0
    teams = load_organised_teams()
    team_stats = defaultdict(lambda: {"changes": 0, "changesets": 0, "users": set()})

    for cs in changesets:
        name = cs.get("user", "?")
        uid = cs.get("uid")
        n = cs.get("changes_count", 0)
        t = cs.get("tags") or {}
        comment = (t.get("comment") or "").strip()

        u = per_user[name]
        u["changes"] += n
        u["changesets"] += 1
        u["uid"] = uid
        u["provinces"][cs["province"]] += n

        p = per_prov[cs["province"]]
        p["changes"] += n
        p["changesets"] += 1
        p["users"].add(name)

        reg = cs.get("regency")
        if reg:
            r = per_reg[reg]
            r["changes"] += n
            r["changesets"] += 1
            r["users"].add(name)
            r["provinces"][cs["province"]] += n

        if cs.get("comments_count", 0) > 0:
            discussions.append({"id": cs["id"], "user": name, "province": cs["province"],
                                "comments": cs["comments_count"], "comment": comment[:140]})

        # hashtag: dari tag "hashtags" dan dari teks komentar
        tagset = {h.strip().lower() for h in (t.get("hashtags") or "").split(";") if h.strip()}
        tagset |= {h.lower() for h in HASHTAG_RE.findall(comment)}
        for h in tagset:
            hashtags[h if h.startswith("#") else "#" + h] += 1

        editors[(t.get("created_by") or "?").split(" ")[0].split("/")[0]] += 1

        if cs.get("created_at"):
            hours[parse_time(cs["created_at"]).astimezone(WIB).hour] += n

        lon = (cs["min_lon"] + cs["max_lon"]) / 2
        lat = (cs["min_lat"] + cs["max_lat"]) / 2
        points.append([round(lat, 4), round(lon, 4), n, cs["id"], name])

        # changeset yang perlu dicek
        if len(comment) < 3:
            no_comment += 1
        acts = cs_actions.get(cs["id"], Counter())
        reasons = []
        if acts["delete"] >= 500:
            reasons.append(f"menghapus {acts['delete']} objek")
        elif acts["delete"] >= 100 and acts["delete"] > 0.5 * max(1, sum(acts.values())):
            reasons.append(f"sebagian besar penghapusan ({acts['delete']} objek)")
        if uid in new_uids and n >= 500:
            reasons.append(f"akun baru dengan {n} perubahan")
        if reasons:
            flagged.append({"id": cs["id"], "user": name, "province": cs["province"],
                            "changes": n, "reasons": reasons,
                            "comment": comment[:120] or "(tanpa komentar)"})

        team = teams.get(name.lower())
        if team:
            ts = team_stats[team]
            ts["changes"] += n
            ts["changesets"] += 1
            ts["users"].add(name)

    new_mappers = []
    for uid in new_uids:
        u = users[uid]
        pu = per_user.get(u["name"], {})
        new_mappers.append({
            "name": u["name"],
            "account_created": u["account_created"],
            "changesets_total": u["changesets_total"],
            "changes_24h": pu.get("changes", 0),
            "province": pu["provinces"].most_common(1)[0][0] if pu.get("provinces") else None,
        })

    top_users = sorted(({"user": k, "changes": v["changes"], "changesets": v["changesets"],
                         "uid": v.get("uid")} for k, v in per_user.items()),
                       key=lambda r: -r["changes"])[:10]
    new_names = {m["name"] for m in new_mappers}
    for r in top_users:
        r["new_mapper"] = r["user"] in new_names
        r["changesets_total"] = users.get(r["uid"], {}).get("changesets_total")

    top_prov = sorted(({"province": k, "changes": v["changes"], "changesets": v["changesets"],
                        "users": len(v["users"])} for k, v in per_prov.items()),
                      key=lambda r: -r["changes"])[:10]

    top_reg = sorted(({"regency": regency_label(k),
                        "province": v["provinces"].most_common(1)[0][0],
                        "changes": v["changes"], "changesets": v["changesets"],
                        "users": len(v["users"])} for k, v in per_reg.items()),
                      key=lambda r: -r["changes"])[:10]

    total_changes = sum(cs.get("changes_count", 0) for cs in changesets)
    action_out = {a: {"total": sum(c.values()), "node": c.get("node", 0),
                      "way": c.get("way", 0), "relation": c.get("relation", 0)}
                  for a, c in actions.items()}

    trend = update_history({
        "time": iso(NOW),
        "contributors": len(per_user),
        "changesets": len(changesets),
        "changes": total_changes,
        "create": action_out["create"]["total"],
        "modify": action_out["modify"]["total"],
        "delete": action_out["delete"]["total"],
        "new_mappers": len(new_mappers),
    })

    points.sort(key=lambda r: -r[2])

    out = {
        "generated_at": iso(NOW),
        "window": {"start": iso(START), "end": iso(NOW)},
        "summary": {"changesets": len(changesets), "contributors": len(per_user),
                    "changes": total_changes},
        "trend": trend,
        "top_contributors": top_users,
        "top_tags": [{"tag": k, "count": v} for k, v in tags.most_common(15)],
        "osmose": osmose,
        "actions": action_out,
        "top_provinces": top_prov,
        "top_regencies": top_reg,
        "new_mappers": {
            "definition_days": NEW_MAPPER_DAYS,
            "count": len(new_mappers),
            "list": sorted(new_mappers, key=lambda r: r["account_created"], reverse=True)[:50],
        },
        "discussions": {
            "changesets_with_comments": len(discussions),
            "total_comments": sum(d["comments"] for d in discussions),
            "list": sorted(discussions, key=lambda d: -d["comments"])[:20],
        },
        "top_editors": [{"editor": k, "changesets": v} for k, v in editors.most_common(10)],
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
            ({"team": k, "changes": v["changes"], "changesets": v["changesets"],
              "users": len(v["users"]),
              "share": round(100 * v["changes"] / total_changes, 1) if total_changes else 0}
             for k, v in team_stats.items()),
            key=lambda r: -r["changes"]),
        "organised_configured": bool(teams),
        "forum": forum,
    }

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"Selesai -> {out_path}")


if __name__ == "__main__":
    main()
