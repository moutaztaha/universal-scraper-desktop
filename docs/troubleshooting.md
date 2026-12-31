# Troubleshooting & FAQ

## Common Issues & Solutions

### 1. Target Website Connection Reset or Timeout
**Symptom**: `curl: (35) Recv failure: Connection was reset` or `curl: (28) Connection timed out`.
**Cause**: The target domain (such as `example-forum.org`) may be restricted by your local ISP or country-level DNS/SNI blocking.
**Solution**:
1. In the **Settings** view, configure an HTTP or SOCKS5 proxy in the **Proxy** field (e.g. `http://127.0.0.1:7890` or `socks5://127.0.0.1:1080`).
2. Alternatively, set `HTTP_PROXY` and `HTTPS_PROXY` in your `.env` file.
3. Increase the request timeout in Settings if the connection is slow.

### 2. "Extraction anomaly detected: 0 topics extracted"
**Symptom**: The crawler stops with an anomaly warning.
**Cause**: The site may have updated its HTML structure, or a Cloudflare / CAPTCHA challenge is currently being served instead of the normal forum listing.
**Solution**:
1. Check `data/logs/crawler.log` and `data/logs/errors.log` to inspect the response status.
2. Use the **Profile Builder** to fetch the live HTML and inspect the actual selectors.
3. If human verification / CAPTCHA is required, complete login manually or configure session cookies in Settings.

### 3. Database Locked Error
**Symptom**: `sqlite3.OperationalError: database is locked`.
**Solution**: SQLite WAL mode is enabled automatically on startup. Ensure multiple instances of the application are not writing to the same SQLite database file simultaneously across network shares.
