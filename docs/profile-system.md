# Website Profile System

UniversalScraper uses declarative YAML profiles validated with Pydantic (`app/profiles/schema.py`). This allows adding support for new websites without modifying Python source code.

## Profile Structure Example

```yaml
name: Example Forum
version: 1.0.0
domains:
  - example.com
site_type: forum
description: Profile for Example Forum listings and topics

authentication:
  required: true
  method: form # none, form, cookie
  login_url: https://example.com/login
  username_field: username
  password_field: password
  success_indicator: "a.logout"

listing:
  topic_row_selector: "table.topics tr.row"
  topic_link_selector:
    css:
      - "a.topictitle"
      - "a.topic-link"
    attribute: "href"
  listing_size_selector:
    css:
      - "span.size"
    regex: '(\d+(?:[\.,]\d+)?\s*(?:[KMGTP]?B|[КМГТП]?Б))'
  next_page_selector:
    css:
      - "a.next"
    xpath:
      - "//a[contains(text(), 'Next') or contains(text(), '»')]"
    attribute: "href"

topic:
  title_selector:
    css:
      - "h1.title"
      - "title"
  torrent_size_selector:
    css:
      - ".torrent-info span.size"
    regex: '(\d+(?:[\.,]\d+)?\s*(?:[KMGTP]?B|[КМГТП]?Б))'
  image_selector:
    css:
      - ".post-content img"
      - ".post-content var.postImg"
    attribute: "src"
  author_selector:
    css: ".post-author"
  date_selector:
    css: ".post-date"

options:
  download_images: true
  save_html_snapshot: false
  request_delay: 1.0
  browser_mode: http # http, dynamic, stealth
  respect_robots_txt: true
```

## Selector Fallback Mechanism

When a list of selectors is provided under `css` or `xpath`:
1. Selector 1 is evaluated.
2. If matches are found, extraction proceeds.
3. If no matches, Selector 2 is evaluated.
4. For attributes, common fallbacks (`src`, `data-src`, `title`, `href`) are automatically probed.
