# UniversalScraper Architecture

## System Overview

UniversalScraper is an extensible Windows desktop web scraping and local archiving platform. It is engineered with a strict decoupling between the generic crawling/archiving engine and site-specific extraction profiles/adapters.

```
┌─────────────────────────────────────────────────────────────┐
│                       PySide6 Desktop GUI                   │
│  [Dashboard]  [Crawler]  [Library]  [Builder]  [Settings]   │
└──────────────────────────────┬──────────────────────────────┘
                               │
┌──────────────────────────────▼──────────────────────────────┐
│                        Service Layer                        │
│  - JobManager          - ArchiveService                     │
│  - CrawlService        - ExportService                      │
│  - CredentialManager                                        │
└──────────────┬──────────────────────────────┬───────────────┘
               │                              │
┌──────────────▼──────────────┐ ┌─────────────▼───────────────┐
│     Generic Crawl Engine    │ │      Database & Storage     │
│  - Scrapling Fetcher/Engines│ │  - SQLite (WAL Mode)        │
│  - Rate Limiter / Throttler │ │  - SQLAlchemy 2.0 ORM       │
│  - Pagination Tracker       │ │  - Local Images & Thumbnails│
│  - Anomaly Detector         │ │  - Gzip HTML Snapshots      │
└──────────────┬──────────────┘ └─────────────────────────────┘
               │
┌──────────────▼──────────────┐
│   Site Adapters & Profiles  │
│  - YAML Pydantic Schemas    │
│  - GenericProfileAdapter    │
│  - SampleForum & Forums        │
└─────────────────────────────┘
```

## Key Components

1. **Crawler Engine (`app/crawler/engine.py`)**:
   - Executes two distinct crawl stages:
     - **Stage A (Index)**: Discovers listing pages, navigates pagination safely without loops, and immediately persists discovered topics to SQLite.
     - **Stage B (Enrich)**: Fetches topic details (title, size, author, dates, category) and downloads associated images.
   - Anomaly detection halts crawling if a listing page returns zero topics unexpectedly.
   - Error isolation: exceptions on individual topics never terminate the overall crawl.

2. **Scrapling Integration**:
   - Uses `scrapling.fetchers.requests.Fetcher` for HTTP requests with browser impersonation (`chrome`).
   - Supports `DynamicFetcher` and `StealthyFetcher` (Playwright/Patchright) for dynamic JavaScript pages.
   - Leverages Scrapling's `Selector` for CSS, XPath, regex extraction, and URL joining.

3. **Storage & Database**:
   - SQLite configured with `PRAGMA journal_mode=WAL` for non-blocking concurrent reads and writes between the GUI and background crawler threads.
   - Numerical index on `torrent_size_bytes` ensuring instant, correct sorting.
   - Content-addressable image storage with Pillow thumbnail generation.

4. **Security & Credentials**:
   - Integration with Windows Credential Manager (`keyring`) ensures passwords and tokens are never stored in plaintext or logged.
