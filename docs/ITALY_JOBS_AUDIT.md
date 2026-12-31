# Scrapling Italy Jobs & Work Visa Intelligence — Repository Audit (Phase 0)

## Executive Summary
This audit inspects the current UniversalScraper codebase to design and implement **Phase 0 through Phase 6** of the **Italy Jobs & Work Visa Sponsorship Intelligence Suite**. The suite extends the existing Scrapling desktop application by adding a third dedicated module focused on the Italian furniture, joinery, and woodworking manufacturing sectors, foreign hiring routes, and Decreto Flussi sponsorship tracking.

---

## 1. Environment & Installed Dependencies
- **Python**: 3.11.9 (Windows x64)
- **Scrapling Core**: `v0.4.15`
  - Modules available: `Fetcher`, `StealthyFetcher`, `DynamicFetcher`, `AsyncFetcher`, `Selector`.
  - Used for fast, anti-bot resilient HTTP fetches and CSS/XPath parsing.
- **GUI Framework**: `PySide6` (Qt 6.7+)
  - Dark-mode responsive desktop interface with QStackedWidget multi-suite routing.
- **Database Engine**: SQLAlchemy with SQLite (WAL mode, memory-mapped I/O, FTS5 virtual tables).
- **Network / Stealth**: Brave Browser CDP Bridge (`BraveBridge` on port 9222) for Cloudflare/Turnstile challenges, with automatic fallback to Scrapling `StealthyFetcher`.
- **Test Framework**: `pytest` (`tests/`), 63 existing tests passing.

---

## 2. Project Architecture & Component Mapping

| Subsystem | Existing Path | Reusability for Italy Suite |
|---|---|---|
| **Root GUI Routing** | `app/gui/main_window.py` & `hub_view.py` | Extensible `root_stack`. We can register `ItalyJobsSuiteView` as Suite Index 3 and add Card 3 to `HubView`. |
| **Existing Jobs Suite** | `app/gui/jobs_suite_view.py` | UI reference for tables, status filters, context menus, and direct links. |
| **Scraping Engine** | `app/jobs/crawler.py` & `jobleads_crawler.py` | Scrapling fetcher patterns, retry logic, anti-bot stealth mechanisms, and card parsers. |
| **Database Models** | `app/database/models.py` | Non-destructive table definitions inheriting from `Base`. Existing tables remain untouched; new Italy models added. |
| **Database Operations** | `app/database/job_repository.py` | Session context manager `get_session()`, safe transactions, deduplication, search and count helpers. |
| **Stealth Fetching** | `app/crawler/brave_bridge.py` | Headless/headed CDP bridge for sites with heavy bot protections. |
| **Test Suite** | `tests/` | Mocked response fixtures, pytest test runners. |

---

## 3. Candidate Profile Baseline
- **Location**: Saudi Arabia
- **Target Country**: Italy
- **Nationality**: Egyptian
- **Experience**: 12+ years in furniture manufacturing, joinery, CNC programming, and production management.
- **Core Skills & Software**:
  - PolyBoard 3D, Vectric Aspire, AutoCAD, CAD/CAM.
  - Wood CNC programming and machining (3-axis, 4-axis, 5-axis routers: Biesse Rover, SCM, Homag).
  - Production planning, scheduling, cutting-list optimization, material waste reduction.
  - Factory operations, quality control, manpower management.

---

## 4. Italian Job Titles & Categories (Dictionary)
1. **Category A: Production Management** (`Responsabile Produzione Arredamento`, `Responsabile Produzione Falegnameria`, `Responsabile Produzione Industria del Legno`, `Responsabile di Produzione Mobili`, `Responsabile Reparto Produzione Legno`, `Capo Reparto Produzione Arredamento`, `Responsabile Stabilimento Produzione Mobili`, `Direttore di Produzione Arredamento`).
2. **Category B: CNC Programming and Operations** (`Programmatore CNC Legno`, `Operatore CNC Settore Legno`, `Programmatore Macchine CNC Legno`, `Operatore Macchine CNC Arredamento`, `Fresatore CNC Legno`, `Tecnico CNC Lavorazione Legno`, `Operatore Pantografo CNC`, `Programmatore CNC Mobili`).
3. **Category C: CAD/CAM and Technical Design** (`Tecnico CAD/CAM Arredamento`, `Progettista CAD CAM Legno`, `Disegnatore Tecnico Arredamento`, `Progettista Mobili`, `Tecnico Ufficio Tecnico Arredamento`, `Programmatore CAD/CAM Legno`, `Disegnatore Esecutivo Arredamento`, `Tecnico Industrializzazione Prodotto Legno`).
4. **Category D: Related Opportunities** (`Responsabile Officina Falegnameria`, `Tecnico Produzione Mobili`, `Responsabile Lavorazioni CNC`, `Tecnico Macchine per la Lavorazione del Legno`, `Production Manager Furniture Italy`, `Woodworking CNC Programmer Italy`, `Furniture Manufacturing Manager Italy`, `CAD CAM Technician Furniture Italy`).

---

## 5. Visa & Sponsorship Strategy
- **Search Phrases**: `Decreto Flussi`, `assunzione lavoratori extracomunitari`, `lavoratori non UE`, `candidati extra UE`, `sponsorizzazione visto lavoro`, `visto lavoro Italia`, `permesso di lavoro`, `nulla osta lavoro`, `assunzione dall'estero`, `visa sponsorship Italy`, `relocation assistance Italy`.
- **Classification Engine**:
  - `Status A`: Explicit Sponsorship
  - `Status B`: Employer Willingness Confirmed
  - `Status C`: Potential Decreto Flussi Route
  - `Status D`: Unknown
  - `Status E`: Existing Work Authorization Required
  - `Status F`: No Sponsorship
- **Legal Safeguards**: Explicitly maintain clear distinctions between:
  1. Vacancy
  2. Employer willing to hire non-EU
  3. Employer eligible to file
  4. Filed authorization application (nulla osta)
  5. Approved authorization
  6. Visa application
  7. Granted visa

---

## 6. Execution Plan
- **Phase 1**: Configuration, Italian job categories, query builder, candidate profile model.
- **Phase 2**: Source adapters (Indeed Italy, JobLeads Italy, Careerjet Italy, Jooble Italy, Company Career pages).
- **Phase 3**: Sponsorship evidence engine & Decreto Flussi intelligence tracker.
- **Phase 4**: Candidate match scoring (0-100) & priority classification (Priority 1 to 4).
- **Phase 5**: Application pipeline tracker & bilingual Italian/English outreach email assistant.
- **Phase 6**: UI integration in `HubView`, `MainWindow`, and dedicated multi-tab view `ItalyJobsSuiteView`.
