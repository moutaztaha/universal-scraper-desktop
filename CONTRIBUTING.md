# Contributing to UniversalScraper Desktop

Contributions are welcome!

## Guidelines

1. Fork this repository and create a branch from `main`.
2. Never commit `.env` files, personal credentials, local SQLite databases (`*.db`), installers, or scraped data (`data/`).
3. When adding a new site profile under `profiles/sites/`, include clean documentation and unit tests using sanitized HTML fixtures.
4. Run `pytest -v` before opening a pull request.
