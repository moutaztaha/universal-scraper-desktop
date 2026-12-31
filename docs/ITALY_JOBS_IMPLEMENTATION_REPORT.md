# Scrapling Italy Jobs & Work Visa Intelligence — Implementation Report

## Overview
This document details the architecture, implemented components, verified sources, and operational guide for the **Italy Jobs & Work Visa Sponsorship Intelligence Suite (Suite 3)** integrated into UniversalScraper.

---

## 1. Candidate Profile Configuration
- **Location**: Saudi Arabia
- **Target Country**: Italy
- **Nationality**: Egyptian
- **Experience**: 12+ years in furniture manufacturing, joinery, CNC programming, and production management.
- **Specializations**:
  - PolyBoard 3D, Vectric Aspire, AutoCAD, CAD/CAM.
  - 3/4/5-Axis Woodworking CNC Routers (Biesse Rover, SCM Morbidelli/Accord, Homag).
  - Production planning, scheduling, cutting-list optimization, material waste reduction.
  - Factory floor operations, manpower leadership, and quality control.
- **Editable in UI**: Tab 8 ("Profile & Settings") allows editing, pasting CV text for automatic keyword synchronization, and configuring matching weights.

---

## 2. Italian Job Categories (A, B, C, D)
- **Category A: Production Management (`CAT_A`)**:
  - `Responsabile Produzione Arredamento`, `Responsabile Produzione Falegnameria`, `Responsabile Produzione Industria del Legno`, `Responsabile di Produzione Mobili`, `Responsabile Reparto Produzione Legno`, `Capo Reparto Produzione Arredamento`, `Responsabile Stabilimento Produzione Mobili`, `Direttore di Produzione Arredamento`.
- **Category B: CNC Programming and Operations (`CAT_B`)**:
  - `Programmatore CNC Legno`, `Operatore CNC Settore Legno`, `Programmatore Macchine CNC Legno`, `Operatore Macchine CNC Arredamento`, `Fresatore CNC Legno`, `Tecnico CNC Lavorazione Legno`, `Operatore Pantografo CNC`, `Programmatore CNC Mobili`.
- **Category C: CAD/CAM and Technical Design (`CAT_C`)**:
  - `Tecnico CAD/CAM Arredamento`, `Progettista CAD CAM Legno`, `Disegnatore Tecnico Arredamento`, `Progettista Mobili`, `Tecnico Ufficio Tecnico Arredamento`, `Programmatore CAD/CAM Legno`, `Disegnatore Esecutivo Arredamento`, `Tecnico Industrializzazione Prodotto Legno`.
- **Category D: Related Opportunities (`CAT_D`)**:
  - `Responsabile Officina Falegnameria`, `Tecnico Produzione Mobili`, `Responsabile Lavorazioni CNC`, `Tecnico Macchine per la Lavorazione del Legno`, `Production Manager Furniture Italy`, `Woodworking CNC Programmer Italy`, `Furniture Manufacturing Manager Italy`, `CAD CAM Technician Furniture Italy`.

---

## 3. Geographic Prioritization (Italian Manufacturing Districts)
1. **Veneto**: Distretto del Mobile del Veneto (Quartier del Piave, Bovolone, Cerea, Bassano).
2. **Lombardia**: Distretto del Mobile della Brianza (Cantù, Meda, Lissone, Monza).
3. **Friuli-Venezia Giulia**: Distretto della Sedia (Manzano) e Mobile di Pordenone (Brugnera).
4. **Marche**: Polo del Mobile e Cucine di Pesaro (Scavolini, Lube, Febal, Biesse).
5. **Emilia-Romagna**: Distretto Forlì-Cesena & Macchine per Legno (SCM Group Rimini).
6. **Piemonte**: Arredo & Falegnameria Industriale Torinese e Cuneese.
7. **Toscana**: Distretto del Mobile di Ponsacco, Pistoia e Valdelsa.
8. **Trentino-Alto Adige**: Falegnameria alpina e bioedilizia in legno.

---

## 4. Sponsorship Evidence Engine (6 Distinct Statuses)
- **Status A: Explicit Sponsorship** (Green, Confidence ≥ 90%): Employer explicitly offers visa sponsorship or Nulla Osta assistance.
- **Status B: Willingness Confirmed** (Light Green, Confidence ≥ 80%): Employer states willingness to evaluate non-EU candidates or hire from abroad.
- **Status C: Potential Decreto Flussi Route** (Blue, Confidence ~65%): Relevant manufacturing sector mentioning cross-border criteria. Direct employer inquiry required.
- **Status D: Unknown (Inquire)** (Muted Grey, Confidence ~50%): Standard vacancy without immigration statements. Employer inquiry needed.
- **Status E: Existing Auth Required** (Orange, Confidence ≥ 90%): Employer strictly requires existing Italian/EU work authorization or residence.
- **Status F: No Sponsorship** (Red, Confidence ≥ 95%): Employer explicitly states it cannot or will not sponsor work permits.

---

## 5. Candidate Match Scoring (0 to 100) & Priority Classification
- **Weighting**:
  - Job Title: 25 pts
  - Industry Match (Furniture/Joinery): 20 pts
  - CNC & CAD/CAM Skills: 15 pts
  - Production Management: 15 pts
  - Senior Experience (12+ yrs): 10 pts
  - Location/Relocation: 5 pts
  - Language: 5 pts
  - Visa Feasibility: 5 pts
- **Priorities**:
  - **Priority 1 (Apply First)**: High Match (≥70%) + Status A/B Sponsorship.
  - **Priority 2 (Contact Employer)**: Strong Match (≥60%) + Status C/D Sponsorship.
  - **Priority 3 (Monitor)**: Relevant vacancy (≥40%) to keep on radar.
  - **Priority 4 (Low Priority)**: Weak match or Status E/F disqualifications.

---

## 6. Official Decreto Flussi Legal Workflow
The platform explicitly enforces the legal distinction:
1. **Job Vacancy** ≠
2. **Employer Willingness** ≠
3. **CPi Verification (Centro per l'Impiego)** ≠
4. **Electronic Nulla Osta Filing (Portale ALI SUI)** ≠
5. **Nulla Osta Issued** ≠
6. **Visa Application at Embassy** ≠
7. **Entry Visa Granted**

Includes direct live links to:
- Ministero dell'Interno (Portale Servizi ALI): https://portaleservizi.dlci.interno.it/
- Ministero del Lavoro e delle Politiche Sociali: https://www.lavoro.gov.it/
- Portale Integrazione Migranti: https://integrazionemigranti.gov.it/

---

## 7. Bilingual Outreach Email Assistant
Generates 4 personalized templates in Italian (`IT`) and English (`EN`):
1. **Sponsorship Inquiry**: Respectfully presents the candidate's 12+ years of furniture & CNC leadership, mentions current residence in Saudi Arabia (Egyptian citizenship), and inquires if the employer is open to international hiring and Nulla Osta processing.
2. **Decreto Flussi Legal Alignment**: Formally references bilateral cooperation accords and the Portale Servizi ALI procedure.
3. **Formal Application**: Comprehensive cover letter emphasizing PolyBoard 3D, Vectric Aspire, AutoCAD, and shop-floor management.
4. **Follow-up Reminder**: Polite status check.

---

## 8. Verified Sources
- **Indeed Italy (`it.indeed.com`)**: Verified live with HTML/JSON extraction.
- **JobLeads Italy (`jobleads.com/it/`)**: Verified live with executive salary extraction.
- **Careerjet Italy (`careerjet.it`)**: Verified live for regional Italian postings.
- **Brave CDP Bridge**: Available on port 9222 for automated Cloudflare bypass.

---

## 9. Test Suite Verification
- **Total Tests Passing**: 74 / 74 (100% pass rate).
- **New Tests Added**:
  - `tests/test_italy_jobs.py` (10 dedicated tests).
  - `tests/test_gui.py` (updated for 4-suite multi-module lifecycle).
