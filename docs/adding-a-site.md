# Guide: Adding a New Website to UniversalScraper

There are two straightforward ways to add a new website to UniversalScraper:

---

## Method 1: Using the GUI Profile Builder (Recommended)

1. Launch UniversalScraper and open the **Profile Builder** tab (`🛠️ Profile Builder`).
2. Paste the starting listing or forum page URL in the **Test URL** field and click **Fetch Page HTML**.
3. Fill in the **Profile Name** and **Domain**.
4. Test candidate CSS or XPath selectors for:
   - **Topic Link Selector** (e.g. `a.topictitle`)
   - **Next Page Selector** (e.g. `a.next`)
   - **Title Selector** (e.g. `h1.title`)
   - **Torrent Size Selector** (e.g. `span.size`)
   - **Image Selector** (e.g. `.post-body img`)
5. Click **Test** beside each field to see live matches and sample outputs.
6. Click **Save Site Profile (YAML)**. The profile is saved to `profiles/sites/<name>.yaml` and immediately available in the Crawler dropdown.

---

## Method 2: Creating a YAML Profile File

1. Create a new file in `profiles/sites/<site_name>.yaml`.
2. Reference `profiles/sites/sample_forum.yaml` or `profiles/generic/generic_forum.yaml` as a template.
3. Specify the site domain, selectors, and options.
4. Run automated validation:
   ```bash
   pytest tests/test_profiles.py
   ```
5. Test a dry-run crawl from the CLI:
   ```bash
   python -m app.main test "https://example.com/forum" --profile "My Site"
   ```
