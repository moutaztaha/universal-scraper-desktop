# UniversalScraper Desktop

An extensible **Windows desktop web scraping & offline archiving application** built with **PySide6** and powered by **[Scrapling](https://github.com/D4Vinci/Scrapling)**.

Enter target URLs, manage authentication securely via Windows Credential Manager, crawl paginated listings with a two-stage pipeline, download and deduplicate images locally, and browse your offline SQLite archive with instant search and numerical size sorting.

> **Note:** Renamed from *Scrapling* locally to `universal-scraper-desktop` to avoid confusion with the upstream **Scrapling** library that powers its fetcher and selector layer.

---

## Features

- **Decoupled Profile Architecture** — Add support for new websites using declarative YAML profiles under `profiles/` without modifying the crawl engine.
- **Powered by Scrapling** — Uses Scrapling fetchers, session management, browser impersonation, and adaptive selectors.
- **Two-Stage Crawl Pipeline**:
  - **Stage A (Index)** — Discovers listing pages and saves entries to SQLite immediately.
  - **Stage B (Enrich)** — Fetches full detail pages and downloads/deduplicates media.
- **Offline Library & Image Gallery** — Fast browsing, full-text search, size/resolution filters, content-addressable image storage with Pillow thumbnails, and lightbox preview.
- **Numerical Size Sorting** — Parses and normalizes sizes (`KB`, `MB`, `GB`, `TB`, Cyrillic `КБ`/`МБ`/`ГБ`, comma decimals) into exact byte counts.
- **Interactive Profile Builder** — Test CSS/XPath selectors live against any web page and export reusable YAML site profiles.
- **Secure Credentials** — Stores passwords in **Windows Credential Manager** (`keyring`), never committed or logged.
- **Polite & Resilient Crawling** — Configurable rate limits, exponential backoff, robots.txt awareness, loop guards, and durable resume.
- **GUI + Headless CLI** — Full desktop UI plus command-line commands for automation and exports (`csv`, `json`, `jsonl`).

---

## Prerequisites

- **Windows 10 or 11**
- **Python 3.10+** (Python 3.11 recommended)

---

## Installation & Setup

### 1. Clone the repository

```powershell
git clone https://github.com/moutaztaha/universal-scraper-desktop.git
cd universal-scraper-desktop
```

### 2. Create a virtual environment & install dependencies

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

---

## How to Use

### 1. Launch the Desktop GUI

```powershell
.venv\Scripts\python.exe -m app.main
```

Inside the desktop app:
1. **Settings** — Optionally store domain credentials securely in Windows Credential Manager (never stored in plain text) and tune request delays, retries, or proxy settings.
2. **Profile Builder** — Paste any listing or detail URL, test selectors live, and save a reusable YAML profile under `profiles/sites/`.
3. **Crawler View** — Select a profile (e.g., `Generic Forum`, `SampleForum`, or `Indeed`), enter the starting URL and page limit, run a dry-run test, and start the background crawl job.
4. **Library & Lightbox** — Search your offline SQLite archive, sort numerically by file size, filter by metadata, and inspect downloaded images.
5. **Export** — Export collected records to CSV, JSON, or JSONL.

### 2. Use the Headless CLI

```powershell
# Test a listing page extraction (Dry Run)
.venv\Scripts\python.exe -m app.main test "https://example-forum.org/forum/viewforum.php?f=508" --profile SampleForum

# Start a crawl job
.venv\Scripts\python.exe -m app.main crawl "https://example-forum.org/forum/viewforum.php?f=508" --profile SampleForum --pages 10

# List recent crawl jobs
.venv\Scripts\python.exe -m app.main list-jobs

# Export scraped records to CSV, JSON, or JSONL
.venv\Scripts\python.exe -m app.main export --format csv
```

### 3. Add a New Website Profile

See [docs/adding-a-site.md](docs/adding-a-site.md) and [docs/profile-system.md](docs/profile-system.md) for the YAML schema and selector examples (`profiles/generic/generic_forum.yaml` and `profiles/sites/indeed.yaml`).

---

## Automated Tests

```powershell
.venv\Scripts\pytest.exe -v
```

---

## Credits & License

- Built on top of the open-source **[Scrapling](https://github.com/D4Vinci/Scrapling)** framework and **PySide6**.
- Licensed under the [MIT License](LICENSE).

Please ensure you respect target websites' Terms of Service, `robots.txt`, and applicable laws when scraping.
