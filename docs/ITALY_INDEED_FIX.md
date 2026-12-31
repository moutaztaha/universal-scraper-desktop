# Indeed Italy search repair

The Italy view did not enable the existing Brave bridge and its crawler fell back to static HTTP, skipping Scrapling StealthyFetcher. Indeed returned 403 or a verification page.

The Italy search now enables Brave and falls back to StealthyFetcher with solve_cloudflare=True, headless=False and timeout=35000 when the bridge is unavailable or returns a blocked page (including HTTP 200 challenges). Failed browser loads remain reported as errors.

Reference: https://github.com/D4Vinci/Scrapling/blob/main/docs/fetching/stealthy.md

Validation: 19 Italy tests passed. A live search for programmatore cnc legno nationwide cleared the managed challenge, extracted and saved 15 Indeed Italy listings in a separate validation database, with zero errors. Live availability remains subject to the portal's verification and network conditions.

The packaged build pins Windows ICU to the system library because the unrelated ICU bundled by another dependency lacks the unversioned exports Qt requires.
