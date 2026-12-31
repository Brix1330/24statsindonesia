# 24 jam OSM Indonesia

[Bahasa Indonesia](README.id.md) | **English**

[![Build](https://img.shields.io/github/actions/workflow/status/brix1330/24statsindonesia/update.yml?label=build)](https://github.com/brix1330/24statsindonesia/actions/workflows/update.yml)
[![Python 3.14+](https://img.shields.io/badge/python-3.14+-blue)](https://www.python.org/)
[![uv](https://img.shields.io/badge/uv-0.14+-green)](https://docs.astral.sh/uv/)
[![GitHub Pages](https://img.shields.io/badge/pages-live-brightgreen)](https://brix1330.github.io/24statsindonesia/)

OpenStreetMap Indonesia statistics for the last 24 hours, updated automatically every hour via an external trigger, or manually via workflow dispatch, then displayed via GitHub Pages.

<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/readme/hero-desktop-dark.png">
    <source media="(prefers-color-scheme: light)" srcset="assets/readme/hero-desktop-light.png">
    <img alt="Desktop view" src="assets/readme/hero-desktop-light.png" width="100%">
  </picture>
  <p><sub><i>Desktop interface</i></sub></p>
</div>

<details>
  <summary>See preview of other display modes</summary>
  <br>
  <div align="center">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="assets/readme/hero-desktop-light.png">
      <source media="(prefers-color-scheme: light)" srcset="assets/readme/hero-desktop-dark.png">
      <img alt="Desktop view, other mode" src="assets/readme/hero-desktop-dark.png" width="100%">
    </picture>
  </div>
</details>

## Quick start

```bash
# 1. Install dev deps + local package (editable)
uv sync --locked

# 2. Build real data -> site/data/data.json (first run ~15-30 min)
uv run build-stats

# 3. Stamp SEO URLs (Pages artifact only)
uv run seo-render

# 4. Serve locally
uv run python -m http.server 8000 --bind 127.0.0.1 --directory site
```

Open `http://127.0.0.1:8000/` or `http://127.0.0.1:8000/?sample=1` for sample data (with the "sample data" banner).

## Table of contents

- [Features](#features)
- [How it works](#how-it-works)
- [Run locally](#run-locally)
- [Deploy (fork)](#deploy-fork)
- [Configuration](#configuration)
- [Monthly Top 3 Mapper award](#monthly-top-3-mapper-award)
- [Repo structure](#repo-structure)
- [Methodology & limitations](#methodology--limitations)
- [Data attribution & license](#data-attribution--license)

## Features

### Activity

- **Summary & changes**: number of changesets, contributors, changes, and objects created/modified/deleted (node/way/relation).
- **Edit distribution map**: centroid of each changeset (Leaflet), sized by number of changes.
- **Top 10 contributors, provinces, and regencies/cities**: from the OSM changeset API; provinces and regencies/cities from the changeset bbox centroid.
- **Top contributors per action**: three rankings for most objects created, modified, and deleted (only from changesets covered by the diff).
- **Busiest hour (WIB)** and **7-day trend**: from changeset timestamps and daily history stored in cache.
- **Most-touched tags** (top 15): from hourly diff replication.
- **Editors used** and **campaigns/hashtags**: from the `created_by` tag, `hashtags`, and changeset comment text.
- **Tasking Manager projects**: the 10 most recently updated HOT _Published_ projects for Indonesia.

### Community

- **New mappers**: accounts younger than 1 day (24 hours, configurable via env `NEW_MAPPER_DAYS`) that edited in the last 24 hours, with a **Say Hi** button to send a welcome message on OSM.
- **Changeset discussions**: changesets within the 24-hour window that have comments.
- **OSM forum topics**: active topics in the Indonesia category, plus search results for "indonesia" in other categories.
- **Organised editing**: team contributions listed in `config/organised_editing.json`.
  - This box only appears once real teams are filled in (keys prefixed with `_` are ignored).
  - In sample data, this box is shown as a preview.

### Data quality

- **Changesets to review**: flagged by simple rules (see [Methodology & limitations](#methodology--limitations)); these are hints to look at, not accusations.
- **Map notes**: notes opened and resolved in the last 24 hours.
- **Osmose issues**: open warnings by level (major/normal/minor), compared with a snapshot from about 24 hours ago.

### Language (i18n)

- **Bilingual UI**: the entire interface is available in Indonesian (default) and English.
- **Auto-detection**: `localStorage` → `navigator.language` → defaults to Indonesian.
- **Language toggle**: available in the header (mobile) and rail (desktop); the choice is saved in `localStorage` (`osmstats_lang`).

## How it works

1. GitHub Actions runs `uv run build-stats` automatically every hour via an external trigger, and when triggered manually (workflow dispatch; Python 3.14, standard library only).
2. The script fetches various sources and writes the results to `site/data/data.json`:
   - changesets touching the Indonesia bounding box from the OSM API;
   - hourly diff replication for tags and created/modified/deleted counts;
   - user profiles, Osmose, Discourse forum, Notes;
   - Tasking Manager and the organised editing list.
3. `uv run seo-render` stamps `{{SITE_URL}}` into `site/index.html`, `site/robots.txt`, and `site/sitemap.xml` (including refreshing the sitemap `<lastmod>` from `generated_at`). It fills the Google Search Console token into `<meta name="google-site-verification">` if the `GOOGLE_SITE_VERIFICATION` variable is set (if empty, the meta line is removed). Placeholders remain in the repo; stamped results only live in the Pages artifact.
4. The `site/` folder is uploaded as a GitHub Pages artifact. In the browser, `site/index.html` is the page skeleton; `site/js/app.js` (with `site/css/styles.css`) fetches `data.json` and draws the map, charts, and tables. If `data.json` is unavailable, the page falls back to `site/data/sample.data.json`. `?sample=1` always forces sample data (with the "sample data" banner).
   The page also adapts its theme-color `<meta>` and web app manifest to the OS light/dark preference (`site.webmanifest` vs `site.dark.webmanifest`) via `site/js/theme.js`.

The `cache/` folder (stored with actions/cache in CI) holds hourly diff summaries, province boundaries (`provinces.geojson`) and regency/city boundaries (`regencies.geojson`, ~11 MB, downloaded once), the Osmose snapshot, and trend history: so each hour only one new diff file is processed. The build stops if more than 20% of user data chunks fail to fetch, so partial data is never published silently.

## Run locally

Requirements: [uv](https://docs.astral.sh/uv/) (>= 0.14) and Python 3.14+. Only the standard library is used, no manual `pip install` needed — `uv sync --locked` installs all dev dependencies (ruff) and installs the local package in editable mode.

### Windows: `run-local.bat`

1. Double-click **`run-local.bat`** (or run from Command Prompt / PowerShell).
2. The script checks that `uv` is available, runs `uv sync --locked`, then shows an **interactive menu** (Enter = default):
   - `[1]` Latest real data: download & process from OSM into `site\data\data.json` via `uv run build-stats` (~15-30 min first time, much faster afterwards as cache is reused)
   - `[2]` Existing real data: use `site\data\data.json` without downloading (default if the file exists)
   - `[3]` Sample data: use `site\data\sample.data.json`, open the page with `?sample=1`
   - `[0]` Exit
3. **Browser:** the web page opens automatically at `http://127.0.0.1:8000/`. Option 3 opens `?sample=1` to show the "sample data" banner.
4. **Server-only mode:** run `run-local.bat serve` (or `--server-only`) to skip the menu & build and serve existing data directly.
5. Server port can be changed via the `PORT` environment variable (default `8000`). Press **Ctrl+C** in the terminal to stop the server.

### Cross-platform

```bash
uv sync --locked                      # install dev deps + local package (editable)
uv run build-stats                    # build real data -> site/data/data.json (optional, first run ~15-30 min)
uv run seo-render                     # stamp SEO URLs (Pages artifact only)
uv run check-output site/data/data.json    # validate data.json
uv run monthly-top3 --month 2026-12   # aggregate Top 3 Mapper -> monthly-out/
uv run telegram-summary               # Telegram summary (if secret is set)
uv run python -m http.server 8000 --bind 127.0.0.1 --directory site
```

Open `http://127.0.0.1:8000/` or `http://127.0.0.1:8000/?sample=1` to use sample data without building. `site/data/sample.data.json` is sample data for previewing the UI; `site/data/data.json` is the build output regenerated by the workflow in CI.

## Deploy (fork)

- [ ] Fork/clone this repo into your GitHub account.
- [ ] Open **Settings → Pages**, under **Source** select **GitHub Actions**.
- [ ] Open the **Actions** tab, select the **Update statistik 24 jam** workflow, click **Run workflow**.
- [ ] First run takes about 15-30 minutes because it must process 25 diff files. Subsequent hourly and manual runs take only a few minutes because the cache is reused.
- [ ] The website is at `https://<username>.github.io/<repo>/` (for this repo: https://brix1330.github.io/24statsindonesia/).

## Configuration

<details>
<summary>Click to view configuration details</summary>

- **`config/organised_editing.json`** — `{"Team Name": ["user1", "user2"]}`: team name and OSM usernames of members. Keys prefixed with `_` are ignored. The official list is on the OSM wiki _Organised Editing/Activities_.
- **Secret `TELEGRAM_BOT_TOKEN`** — Bot token from @BotFather (optional; empty = Telegram summary skipped).
- **Secret `TELEGRAM_CHAT_ID`** — `@channelname` (public channel) or numeric group ID, e.g. `-1001234567890`.
- **Variable `TELEGRAM_ENABLED`** — GitHub Actions variable; set to `true` to enable the Telegram summary job (otherwise the `telegram` job is skipped).
- **Variable `SITE_URL`** — Optional, for a custom domain. Empty = auto `https://<owner>.github.io/<repo>/`.
- **Variable `GOOGLE_SITE_VERIFICATION`** — Optional, the `<meta name="google-site-verification">` token from Google Search Console (Settings → Secrets and variables → Actions → Variables, not Secrets — this token is meant to be public in the HTML). Empty = tag not published. Use your own token per fork; do not put another site's token. Locally: set this env before running `uv run seo-render`.
- **Constants in `src/osmstatsindonesia/build_stats.py`** — `NEW_MAPPER_DAYS` (default 1; configurable via env `NEW_MAPPER_DAYS`) and `MAX_CHANGESET_SPAN_DEG` (default 5).

The Telegram summary job runs after each build + deploy (hourly via an external trigger, or manual workflow dispatch), but only when `TELEGRAM_ENABLED` is set to `true` and both `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` secrets are set. To send a summary immediately, open the Actions tab, select **Run workflow**, and check **Send Telegram summary now** (`kirim_telegram`). The token is never written into the code.

- **Secret `TELEGRAM_FAILURE_BOT_TOKEN` / `TELEGRAM_FAILURE_CHAT_ID`** — Optional Telegram secrets for the `notify-failure` job, which sends a failure notification (with run URL) if the build, deploy, or Telegram job fails.

</details>

## Monthly Top 3 Mapper award

On the 1st at 12:23 WIB, the **Monthly Top 3 Mapper (Release)** workflow publishes a ranking image (`top3-mapper-YYYY-MM.png`, 1080×1080) as a GitHub release asset `top-mapper-YYYY-MM` titled _Top 3 Mapper {Month Year}_, complete with a release body containing the ranking table and methodology. The workflow only restores the cache (no writes), uses a standard runner (free on public repos), and `contents: write` permission is granted only on the publishing job.

Its data source is the daily per-user snapshot (`cache/monthly/YYYY-MM-DD.json`) written by `build_stats.py` once a day on the 00 WIB run (catch-up 01 WIB) for the previous WIB calendar day, with a completeness gate: more than 2 missing days in a month cancels publishing. Each snapshot is attributed per WIB calendar day from element timestamps — an element at 00:01 WIB counts toward the new day, with no window shifting or double counting. To try without publishing, open the Actions tab, select this workflow, check **Dry-run**.

Example poster (sample data, not real winners):

![Sample Top 3 Mapper poster](assets/readme/top3-mapper-mock.png)

The page is also responsive on phones:

<div align="center">
  <img src="assets/readme/hero-mobile-light.png" alt="Mobile light mode view" width="300" />
  &nbsp;&nbsp;&nbsp;&nbsp;
  <img src="assets/readme/hero-mobile-dark.png" alt="Mobile dark mode view" width="300" />
  <p><sub><i>Mobile interface</i></sub></p>
</div>

## Repo structure

<details>
<summary>Click to view file structure</summary>

```
24statsindonesia/
├── .github/workflows/
│   ├── update.yml              # build, SEO stamp, Pages deploy, Telegram (hourly external trigger + manual dispatch)
│   └── monthly-top3.yml        # monthly Top 3 Mapper release (1st, 12:23 WIB)
├── assets/
│   ├── readme/                 # README screenshots (hero, top3 mock)
│   ├── top3-template.html      # 1080x1080 poster template (tokens {{...}} filled by monthly_top3.py)
│   └── top3-map-bg.jpg         # poster background map (low opacity)
├── config/
│   └── organised_editing.json  # organised editing team list
├── src/osmstatsindonesia/
│   ├── __init__.py             # local package: ROOT + all entry modules
│   ├── build_stats.py          # fetch & process all data → site/data/data.json (+ daily snapshots)
│   ├── check_output.py         # validate build JSON
│   ├── monthly_top3.py         # aggregate Top 3 Mapper → top3.html, notes.md, top3.json
│   ├── seo_render.py           # stamp SITE_URL & Google verification into index/robots/sitemap
│   └── telegram_summary.py     # daily Telegram summary (optional)
├── site/
│   ├── index.html              # page skeleton
│   ├── 404.html                # not-found page
│   ├── site.webmanifest        # PWA manifest (light)
│   ├── site.dark.webmanifest   # PWA manifest (dark)
│   ├── js/
│   │   ├── app.js              # fetch data.json (fallback sample) & render UI/map
│   │   ├── i18n.js             # i18n core: detection, switching, translations
│   │   └── locales/
│   │       ├── id.js           # Indonesian catalog
│   │       └── en.js           # English catalog
│   ├── css/
│   │   ├── styles.css          # page styles
│   │   └── tokens.css          # design tokens
│   ├── data/
│   │   ├── data.json           # build output (CI)
│   │   └── sample.data.json    # sample data for local preview
│   └── assets/                 # icons, favicons, og image
├── tests/
│   ├── js/                     # node --test suites (app, i18n, theme)
│   └── test_*.py               # pytest suites (build, seo, a11y, ...)
├── scripts/
│   ├── check.ps1               # full QA gate (ruff, ty, biome, pytest, node --test)
│   └── minify-site.mjs         # site minifier
├── pyproject.toml              # package config & 5 console scripts (hatchling + uv)
├── .python-version             # Python 3.14
├── run-local.bat               # Windows local server launcher
├── run-top3.bat                # Windows Top 3 Mapper launcher
├── README.md                   # English docs
└── README.id.md                # Indonesian docs
```

</details>

## Methodology & limitations

<details>
<summary>Click to view methodology details</summary>

### Geography

- **Provinces** are determined from the changeset bbox centroid matched against geoBoundaries province polygons. Changesets spanning more than 5° on either axis are skipped, and changesets whose centroid falls outside all province polygons are not counted: both are usually mass edits across regions or at sea.
- **Province boundaries** use geoBoundaries data (cache/provinces.geojson), which by default covers only 34 provinces (before the Papua split).
- **Regencies/cities** are determined the same way from the changeset bbox centroid matched against geoBoundaries ADM2 polygons (519 units: 420 regencies, 99 cities; regency names written with the "Kab." prefix). DKI Jakarta is split into five administrative cities, so it does not appear as a single "Kota Jakarta" entry. Changesets whose centroid falls outside all simplified ADM2 polygons are excluded from this card, although they still count toward their province.

### Changeset & tag data

- **"Touched" tags** are counted from all tags on created or modified elements. The OSM diff does not store previous versions, so unchanged tags on modified elements are also counted.
- **Created/modified/deleted** counts only for candidate changesets within the 24-hour window whose activity is still recorded in the diff summary after the window start.
- **Changesets to review** are flagged only by simple rules: deletion of >=500 objects, or deletion of >=100 objects at once making up more than half the changeset, or a new account with >=500 changes. These flags are not accusations, just hints to look at.

### Issues, notes, & quality

- **Osmose issues** are not directly per-24-hours. The website compares the current open issue count with a snapshot from about 24 hours ago. This comparison only appears after the site has run for one day. Osmose also does not update every province every hour, and failure on a single level is forwarded as partial data (especially level 1/major should be watched in build logs).
- **New mapper** = an account created within `NEW_MAPPER_DAYS` days (default 1 = 24 hours) **and** editing in Indonesia within the last 24 hours: not all new Indonesian accounts.
- **Discussions** = changesets within the 24-hour window that have comments. New comments on old changesets are not counted.
- **Notes** = notes with `date_created` (opened) or `closed_at` (resolved) within the last 24 hours. The displayed location is the regency/city (ADM2) from the note coordinates; if the point falls outside the simplified ADM2 polygon (or ADM2 boundaries are unavailable), the province is shown as fallback.
- **Tasking Manager** = _Published_ projects for Indonesia, sorted by last update. The API endpoint can change (two fallback hosts); if unreachable, the box shows a message and other parts keep running.
- **7-day trend** only fills in after the site has run for a few days, since history is recorded from when the feature was added and entries are taken from the nearest point (tolerance ±4 hours). Days missed during the last 7-day window are still shown as empty slots, rather than dropping columns from the chart.

### Schedule

`update.yml` has no scheduled (cron) trigger: it runs automatically every hour via an external trigger, or when triggered manually (workflow dispatch) only. Scheduled GitHub Actions workflows can be delayed by several minutes when GitHub servers are busy and stop automatically if the repo has no activity for 60 days.

</details>

## Data attribution & license

- **OpenStreetMap (ODbL)** — data © OpenStreetMap contributors.
- **Osmose** — issues.
- **geoBoundaries (CC BY 4.0)** — province and regency/city boundaries.
- **HOT** — Tasking Manager projects.
