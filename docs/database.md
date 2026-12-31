# Database Schema & Indexing

UniversalScraper uses SQLite via SQLAlchemy 2.0 with WAL (Write-Ahead Logging) enabled.

## Tables & Relationships

```
websites (1) ──────────< crawl_jobs (N) ──────────< crawl_errors (N)
   │
   ├───────────────────< pages (N)
   │
   └───────────────────< topics (N) ───────────────< images (N)
```

### Table: `topics`

| Column | Type | Description |
|---|---|---|
| `id` | Integer PK | Internal auto-increment topic identifier |
| `website_id` | Integer FK | Foreign key to `websites.id` |
| `external_id` | String(255) | Topic ID extracted from site (e.g. `1001`) |
| `url` | String(2048) | Full original topic URL |
| `canonical_url` | String(2048) | Stripped, normalized URL for deduplication |
| `title` | String(1024) | Topic title |
| `torrent_size_text`| String(100) | Formatted display size (e.g. `18.42 GB`) |
| `torrent_size_bytes`| BigInteger | Exact size in bytes (indexed for fast sorting) |
| `author` | String(255) | Author / uploader username |
| `category` | String(255) | Forum category / section name |
| `status` | String(50) | `INDEXED` or `ENRICHED` |
| `scraped_at` | DateTime | Timestamp of enrichment scrape |

### Key Indexes

- `idx_topics_size_bytes`: Dedicated index on `torrent_size_bytes` allowing instantaneous sort across millions of rows.
- `idx_topics_website_canonical`: Composite index on `(website_id, canonical_url)` for rapid duplicate detection and idempotent upserts.
- `idx_topics_website_external`: Composite index on `(website_id, external_id)`.
