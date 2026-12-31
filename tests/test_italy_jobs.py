"""Comprehensive unit tests for Scrapling Italy Jobs & Work Visa Intelligence."""

from __future__ import annotations

import pytest
from app.jobs.italy_query_builder import (
    ITALY_JOB_CATEGORIES,
    ALL_REGIONS_LIST,
    classify_italian_role,
    extract_software_tags,
    extract_machinery_tags,
    generate_search_query_matrix,
    build_indeed_italy_url,
    build_jobleads_italy_url,
)
from app.jobs.italy_sponsorship_engine import (
    assess_sponsorship_evidence,
    compute_candidate_match_score,
    classify_priority_level,
)
from app.jobs.italy_email_assistant import generate_sponsorship_outreach_email
from app.database.italy_repository import ItalyRepository


@pytest.fixture(autouse=True)
def isolated_italy_database(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from app.database import database
    from app.database.models import Base
    engine = create_engine(f"sqlite:///{(tmp_path / 'italy.db').as_posix()}")
    Base.metadata.create_all(engine)
    monkeypatch.setattr(database, "_engine", engine)
    monkeypatch.setattr(database, "_SessionFactory", sessionmaker(bind=engine, expire_on_commit=False))
    yield
    engine.dispose()


def test_italy_categories_and_titles():
    """Verify all 4 target job categories and their required Italian titles exist."""
    assert "CAT_A" in ITALY_JOB_CATEGORIES
    assert "CAT_B" in ITALY_JOB_CATEGORIES
    assert "CAT_C" in ITALY_JOB_CATEGORIES
    assert "CAT_D" in ITALY_JOB_CATEGORIES

    cat_a_titles = ITALY_JOB_CATEGORIES["CAT_A"]["titles"]
    assert "Responsabile Produzione Arredamento" in cat_a_titles
    assert "Responsabile Produzione Falegnameria" in cat_a_titles
    assert "Direttore di Produzione Arredamento" in cat_a_titles

    cat_b_titles = ITALY_JOB_CATEGORIES["CAT_B"]["titles"]
    assert "Programmatore CNC Legno" in cat_b_titles
    assert "Operatore Pantografo CNC" in cat_b_titles

    cat_c_titles = ITALY_JOB_CATEGORIES["CAT_C"]["titles"]
    assert "Tecnico CAD/CAM Arredamento" in cat_c_titles
    assert "Progettista CAD CAM Legno" in cat_c_titles


def test_italian_role_classification():
    """Verify classification of arbitrary Italian job titles into categories and roles."""
    code, norm = classify_italian_role("Senior Responsabile di Produzione Mobili Brianza")
    assert code == "CAT_A"
    assert "Produzione" in norm

    code, norm = classify_italian_role("Programmatore Centri di Lavoro CNC Legno 5 Assi")
    assert code == "CAT_B"
    assert "CNC" in norm

    code, norm = classify_italian_role("Disegnatore Tecnico e Progettista CAD/CAM Mobili su Misura")
    assert code == "CAT_C"
    assert "CAD/CAM" in norm

    code, norm = classify_italian_role("Capo Officina Falegnameria e Carpenteria in Legno")
    assert code == "CAT_D"
    assert "Falegnameria" in norm


def test_cad_cam_software_and_machinery_extraction():
    """Verify specialized detection for PolyBoard 3D, Vectric Aspire, Biesse, and SCM."""
    text1 = "Cerchiamo un responsabile tecnico con ottima padronanza di Polyboard 3D e Vectric Aspire per arredo contract."
    sw1 = extract_software_tags(text1)
    assert "PolyBoard 3D ⭐" in sw1
    assert "Vectric Aspire ⭐" in sw1

    text2 = "Operatore CNC su centro di lavoro Biesse Rover e sezionatrice automatica, software bSolid e AutoCAD."
    sw2 = extract_software_tags(text2)
    mach2 = extract_machinery_tags(text2)
    assert "AutoCAD" in sw2
    assert "bSolid" in sw2
    assert "Biesse (Rover)" in mach2
    assert "Sezionatrice" in mach2


def test_search_query_generation_matrix():
    """Verify prioritized matrix generation combining titles, regions, and sponsorship terms."""
    matrix = generate_search_query_matrix(
        category_codes=["CAT_A", "CAT_B"],
        regions=["Veneto", "Lombardia"],
        include_sponsorship_variants=True,
        max_queries=20,
    )
    assert len(matrix) > 0
    # Must have both direct searches and sponsorship-augmented searches
    direct = [q for q in matrix if q.is_direct]
    spons = [q for q in matrix if not q.is_direct]
    assert len(direct) > 0
    assert len(spons) > 0
    assert any("Decreto Flussi" in q.query_string or "extra UE" in q.query_string for q in spons)


def test_portal_url_builders():
    """Verify Indeed and JobLeads Italy search URLs."""
    url_indeed = build_indeed_italy_url("Programmatore CNC Legno", "Veneto", start=10)
    assert "it.indeed.com/jobs" in url_indeed
    assert "Programmatore+CNC+Legno" in url_indeed
    assert "Veneto" in url_indeed
    assert "start=10" in url_indeed

    url_jl = build_jobleads_italy_url("Responsabile Produzione Mobili", "Lombardia")
    assert "jobleads.com/it/jobs/q/" in url_jl
    assert "Responsabile%20Produzione%20Mobili" in url_jl
    assert "Lombardia" in url_jl


def test_sponsorship_evidence_classification_all_statuses():
    """Verify all 6 sponsorship statuses (A through F)."""
    # Status A: Explicit Sponsorship
    t_a = "Offriamo supporto per il rilascio del nulla osta e sponsorizzazione visto lavoro per candidati selezionati."
    res_a = assess_sponsorship_evidence(t_a)
    assert res_a.status == "STATUS_A"
    assert res_a.confidence >= 0.90

    # Status B: Willingness Confirmed
    t_b = "Valutiamo candidature non-UE residenti all'estero con documentata esperienza nel mobile."
    res_b = assess_sponsorship_evidence(t_b)
    assert res_b.status == "STATUS_B"
    assert res_b.confidence >= 0.80

    # Status C: Potential Decreto Flussi Route
    t_c = "Falegnameria industriale cerca operatore per lavorazione legno in Italia, aperto a personale extra UE."
    res_c = assess_sponsorship_evidence(t_c)
    assert res_c.status == "STATUS_C"

    # Status D: Unknown (Standard vacancy)
    t_d = "Azienda di arredamento su misura cerca disegnatore CAD con esperienza decennale."
    res_d = assess_sponsorship_evidence(t_d)
    assert res_d.status == "STATUS_D"

    # Status E: Existing Auth Required
    t_e = "Requisito fondamentale: permesso di soggiorno valido per motivi di lavoro e residenza in Italia."
    res_e = assess_sponsorship_evidence(t_e)
    assert res_e.status == "STATUS_E"

    # Status F: No Sponsorship
    t_f = "Non si offre sponsorizzazione visto né supporto pratiche immigrazione."
    res_f = assess_sponsorship_evidence(t_f)
    assert res_f.status == "STATUS_F"


def test_candidate_match_score_and_priorities():
    """Verify match score computation (0-100) and Priority 1-4 classification."""
    repo = ItalyRepository()
    prof = repo.get_or_create_candidate_profile()

    # Highly relevant vacancy with PolyBoard 3D + CNC
    desc_strong = (
        "Storica azienda di arredamento e falegnameria cerca Responsabile di Produzione Mobili. "
        "Gestione officina, pianificazione della produzione, ottimizzazione distinte di taglio. "
        "Richiesta esperienza su macchine CNC Biesse e software PolyBoard 3D o Vectric Aspire. "
        "Supportiamo il rilascio del nulla osta per profili altamente qualificati."
    )
    score, breakdown, pri = compute_candidate_match_score(
        job_title="Responsabile Produzione Mobili",
        job_description=desc_strong,
        company="Mobilificio Veneto S.p.A.",
        region="Veneto",
        profile=prof,
    )
    assert score >= 75.0
    assert pri == "PRIORITY_1"  # High score + Status A sponsorship

    # Irrelevant or disqualifying vacancy
    desc_disqualified = "Cercasi magazziniere con permesso di soggiorno valido. No sponsor."
    score_low, _, pri_low = compute_candidate_match_score(
        job_title="Magazziniere",
        job_description=desc_disqualified,
        profile=prof,
    )
    assert pri_low == "PRIORITY_4"


def test_bilingual_email_assistant():
    """Verify generation of Italian and English outreach drafts for Saudi-based candidate."""
    repo = ItalyRepository()
    prof = repo.get_or_create_candidate_profile()

    # Italian inquiry draft
    it_draft = generate_sponsorship_outreach_email(
        job_title="Responsabile Produzione Arredamento",
        company_name="Scavolini S.p.A.",
        location="Pesaro",
        language="IT",
        template_type="inquiry",
        candidate_profile=prof,
    )
    assert "Arabia Saudita" in it_draft["body"]
    assert "egiziana" in it_draft["body"].lower()
    assert "Nulla Osta" in it_draft["body"]
    assert "PolyBoard 3D" in it_draft["body"]
    assert "Responsabile Produzione" in it_draft["subject"]

    # English inquiry draft
    en_draft = generate_sponsorship_outreach_email(
        job_title="CNC Woodworking Manager",
        company_name="Biesse Group",
        location="Italy",
        language="EN",
        template_type="inquiry",
        candidate_profile=prof,
    )
    assert "Saudi Arabia" in en_draft["body"]
    assert "Egyptian" in en_draft["body"]
    assert "Decreto Flussi" in en_draft["body"]


def test_italy_repository_crud():
    """Verify repository operations for Italy jobs, employers, and applications."""
    repo = ItalyRepository()

    # 1. Candidate profile
    p = repo.get_or_create_candidate_profile()
    assert p.current_location == "Saudi Arabia"
    assert p.nationality == "Egyptian"
    assert p.years_experience >= 12

    # 2. Jobs upsert & query
    test_key = "test_italy_job_123"
    job, created = repo.upsert_job({
        "job_key": test_key,
        "title": "Programmatore CNC Legno",
        "company": "Test Woodcraft SRL",
        "region": "Veneto",
        "category_code": "CAT_B",
        "source": "Indeed Italy",
        "source_url": "https://it.indeed.com/viewjob?jk=test123",
        "candidate_match_score": 88.5,
        "priority_level": "PRIORITY_1",
        "sponsorship_status": "STATUS_A",
    })
    assert job.id is not None

    found = repo.get_job_by_id(job.id)
    assert found is not None
    assert found.company == "Test Woodcraft SRL"

    results = repo.query_jobs(category_code="CAT_B", region="Veneto")
    assert any(j.job_key == test_key for j in results)

    # 3. Application Pipeline
    app_rec = repo.upsert_application({
        "job_id": job.id,
        "application_status": "SPONSORSHIP_INQUIRY",
        "notes": "Sent formal inquiry regarding Decreto Flussi Nulla Osta",
    })
    assert app_rec.id is not None
    apps = repo.get_applications()
    assert any(a.job_id == job.id for a in apps)

    # 4. Cleanup
    repo.delete_application(app_rec.id)
    repo.delete_job(job.id)
    assert repo.get_job_by_id(job.id) is None


def test_decreto_flussi_official_seed():
    """Verify official Decreto Flussi program parameters and legal distinctions."""
    repo = ItalyRepository()
    programs = repo.get_all_programs()
    assert len(programs) >= 1
    p2025 = next((p for p in programs if p.program_year == 2025), None)
    assert p2025 is not None
    assert "Egitto" in p2025.eligible_nationalities
    assert "Nulla Osta" in p2025.required_authorizations
    assert "interno.gov.it" in p2025.source_url


def test_current_jobleads_markup_is_saved(monkeypatch):
    from scrapling import Selector
    from unittest.mock import Mock
    from app.jobs.italy_crawler import ItalyJobsCrawler, Fetcher
    from app.jobs.italy_query_builder import SearchQueryPlan
    page = Selector("""<div data-testid="search-job-card">
      <a data-testid="search-job-card-link" href="/it/job/cnc--123">Programmatore <span>CNC Legno</span></a>
      <h2><span>Programmatore CNC Legno</span></h2>
      <span data-testid="search-job-card-company-name">Wood SRL</span>
    </div>""")
    response = Mock(status=200)
    response.css.side_effect = page.css
    response.get_all_text.side_effect = page.get_all_text
    monkeypatch.setattr(Fetcher, "get", Mock(return_value=response))
    repo = Mock()
    repo.get_or_create_candidate_profile.return_value = None
    repo.upsert_job.return_value = (None, True)
    crawler = ItalyJobsCrawler(repo)
    plan = SearchQueryPlan("Programmatore CNC Legno", "CAT_B", "Veneto")
    stats = crawler.crawl_plan(plan, portals=["jobleads"])
    assert stats["new"] == 1
    assert stats["errors"] == 0
    job = repo.upsert_job.call_args.args[0]
    assert job["title"] == "Programmatore CNC Legno"
    assert job["company"] == "Wood SRL"
    assert job["source_url"] == "https://www.jobleads.com/it/job/cnc--123"
    key = job["job_key"]
    crawler.crawl_plan(plan, portals=["jobleads"])
    assert repo.upsert_job.call_args.args[0]["job_key"] == key


def test_verification_page_is_reported_as_failure(monkeypatch):
    from unittest.mock import Mock
    from app.jobs.italy_crawler import ItalyJobsCrawler, Fetcher
    from app.jobs.italy_query_builder import SearchQueryPlan
    response = Mock(status=200)
    response.get_all_text.return_value = "Careerjet Verifica richiesta traffico insolito"
    monkeypatch.setattr(Fetcher, "get", Mock(return_value=response))
    repo = Mock()
    stats = ItalyJobsCrawler(repo).crawl_plan(
        SearchQueryPlan("CNC Legno", "CAT_B", "Veneto"), portals=["careerjet"]
    )
    assert stats["errors"] == 1
    assert stats["discovered"] == 0
    repo.upsert_job.assert_not_called()
    assert repo.log_search_run.call_args.args[0]["status"] == "FAILED"


def test_indeed_nested_title_fallback():
    from scrapling import Selector
    from unittest.mock import Mock
    from app.jobs.italy_crawler import ItalyJobsCrawler
    from app.jobs.italy_query_builder import SearchQueryPlan
    page = Selector("""<div class="job_seen_beacon"><h2 class="jobTitle">
    <a data-jk="123" href="/viewjob?jk=123"><span>Operatore CNC Legno</span></a>
    </h2><span data-testid="company-name">Wood SRL</span></div>""")
    jobs = ItalyJobsCrawler(Mock())._parse_indeed_cards(
        page, SearchQueryPlan("CNC Legno", "CAT_B", "Veneto"), None
    )
    assert jobs[0]["title"] == "Operatore CNC Legno"


def test_direct_queries_do_not_require_exact_phrase():
    from app.jobs.italy_query_builder import SearchQueryPlan
    assert SearchQueryPlan("Programmatore CNC Legno", "CAT_B", "Veneto").query_string == "Programmatore CNC Legno"


@pytest.mark.parametrize("fail", [False, True])
def test_search_controls_and_worker_completion(monkeypatch, fail):
    from types import SimpleNamespace
    from unittest.mock import Mock
    import app.gui.italy_jobs_view as module
    view = SimpleNamespace(
        cb_cat_crawl=Mock(), cb_reg_crawl=Mock(), cb_portal_crawl=Mock(),
        chk_spons_crawl=Mock(), btn_crawl_now=Mock(), btn_stop_crawl=Mock(),
        lbl_status_banner=Mock(), crawler=Mock(), signals=Mock(),
    )
    view.cb_cat_crawl.currentData.return_value = ""
    view.cb_reg_crawl.currentText.return_value = "All Italy (Nationwide)"
    view.cb_portal_crawl.currentText.return_value = "All Portals (Combined)"
    view.chk_spons_crawl.isChecked.return_value = False
    view.crawler.crawl_plan.return_value = {"new": 1}
    if fail:
        view.crawler.crawl_plan.side_effect = RuntimeError("portal unavailable")
    monkeypatch.setattr(module.threading, "Thread", lambda target, **kw: SimpleNamespace(start=target))
    module.ItalyJobsSuiteView.on_start_scraping(view)
    calls = view.crawler.crawl_plan.call_args_list
    assert calls[0].kwargs["portals"] == ["indeed", "jobleads", "careerjet"]
    if not fail:
        assert {c.args[0].category_code for c in calls} == {"CAT_A", "CAT_B", "CAT_C", "CAT_D"}
        assert all(c.args[0].region == "All Italy (Nationwide)" for c in calls)
    result = view.signals.finished.emit.call_args.args[0]
    assert result["errors"] == int(fail)
    if fail:
        assert result["error_message"] == "portal unavailable"


@pytest.mark.parametrize("challenge_status", [200, 403])
def test_indeed_uses_stealth_when_bridge_is_blocked(monkeypatch, challenge_status):
    from unittest.mock import Mock
    from app.jobs import italy_crawler as module
    from app.crawler.brave_bridge import BraveBridge
    from app.jobs.italy_query_builder import SearchQueryPlan
    monkeypatch.setattr(BraveBridge, "is_port_listening", lambda **kw: True)
    blocked = Mock(status=challenge_status)
    blocked.get_all_text.return_value = "Additional verification required"
    monkeypatch.setattr(BraveBridge, "fetch_response", Mock(return_value=blocked))
    success = Mock(status=200)
    success.get_all_text.return_value = "Search jobs"
    fetch = Mock(return_value=success)
    monkeypatch.setattr(module.StealthyFetcher, "fetch", fetch)
    direct = Mock()
    monkeypatch.setattr(module.Fetcher, "get", direct)
    monkeypatch.setattr(module.time, "sleep", lambda _: None)
    repo = Mock()
    repo.get_or_create_candidate_profile.return_value = None
    repo.upsert_job.return_value = (None, True)
    crawler = module.ItalyJobsCrawler(repo)
    monkeypatch.setattr(crawler, "_parse_indeed_cards", Mock(return_value=[{"job_key": "indeed123"}]))
    stats = crawler.crawl_plan(SearchQueryPlan("CNC legno", "CAT_B", "Veneto"), portals=["indeed"], max_pages=1)
    assert stats["new"] == 1
    assert stats["errors"] == 0
    assert fetch.call_args.kwargs["solve_cloudflare"] is True
    assert fetch.call_args.kwargs["headless"] is False
    direct.assert_not_called()


def test_indeed_stealth_without_bridge(monkeypatch):
    from unittest.mock import Mock
    from app.jobs import italy_crawler as module
    from app.crawler.brave_bridge import BraveBridge
    from app.jobs.italy_query_builder import SearchQueryPlan
    monkeypatch.setattr(BraveBridge, "is_port_listening", lambda **kw: False)
    response = Mock(status=200)
    response.get_all_text.return_value = "Job search"
    fetch = Mock(return_value=response)
    monkeypatch.setattr(module.StealthyFetcher, "fetch", fetch)
    crawler = module.ItalyJobsCrawler(Mock())
    monkeypatch.setattr(crawler, "_parse_indeed_cards", Mock(return_value=[]))
    stats = crawler.crawl_plan(SearchQueryPlan("CNC", "CAT_B", "Veneto"), portals=["indeed"], max_pages=1)
    assert stats["errors"] == 0
    fetch.assert_called_once()
