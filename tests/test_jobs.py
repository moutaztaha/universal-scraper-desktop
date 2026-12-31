"""Unit tests for Jobs Suite, Country Registry, Query Builder, and JobRepository."""

import pytest
from app.database.database import init_db
from app.database.job_repository import JobRepository
from app.jobs.country_registry import (
    get_continents,
    get_countries_for_continent,
    get_country_by_name,
    get_country_by_code,
)
from app.jobs.query_builder import (
    classify_role,
    extract_industry_tags,
    build_indeed_url,
)
from app.jobs.crawler import JobsCrawler
from scrapling import Selector


@pytest.fixture(autouse=True)
def setup_db():
    init_db()


def test_country_registry():
    continents = get_continents()
    assert "Middle East & Gulf" in continents
    assert "Europe" in continents
    assert "North America" in continents

    uae = get_country_by_name("United Arab Emirates")
    assert uae is not None
    assert uae.code == "AE"
    assert uae.flag == "🇦🇪"
    assert uae.indeed_domain == "ae.indeed.com"

    sa = get_country_by_code("SA")
    assert sa is not None
    assert sa.indeed_domain == "sa.indeed.com"

    me_countries = get_countries_for_continent("Middle East & Gulf")
    codes = [c.code for c in me_countries]
    assert "AE" in codes
    assert "SA" in codes
    assert "QA" in codes


def test_query_builder():
    uae = get_country_by_name("United Arab Emirates")
    url = build_indeed_url(
        country=uae,
        role="Factory Manager",
        industry="Hotel Furniture",
        location="Dubai",
        start=10,
    )
    assert "ae.indeed.com/jobs" in url
    assert "Factory+Manager" in url or "Factory%20Manager" in url or "Factory" in url
    assert "start=10" in url
    assert "l=Dubai" in url

    # Test role classification
    assert classify_role("Factory Manager - Wooden Furniture") == "Factory Manager"
    assert classify_role("Senior Production Manager (Joinery & Fitout)") == "Production Manager"
    assert classify_role("Technical Director / Engineering Manager") == "Technical Manager"
    assert classify_role("Plant Manager - Kitchen Cabinets") == "Plant Manager"
    assert classify_role("QA / QC Quality Assurance Manager") == "Quality Manager"

    # Test industry tags
    tags1 = extract_industry_tags("Factory Manager - Luxury Hotel Furniture & FF&E")
    assert "Hotel Furniture" in tags1

    tags2 = extract_industry_tags("Production Manager - Custom Kitchens & Wardrobes")
    assert "Kitchens" in tags2

    tags3 = extract_industry_tags("Technical Manager - Architectural Millwork & Joinery")
    assert "Millwork & Joinery" in tags3

    tags4 = extract_industry_tags("Cabinet Maker / CNC Production Manager")
    assert "Cabinet" in tags4


def test_job_repository_crud():
    repo = JobRepository()

    job_data = {
        "job_key": "test_jk_12345",
        "title": "Factory Manager - Hospitality Furniture",
        "company": "Royal Interiors LLC",
        "location": "Dubai, UAE",
        "country": "United Arab Emirates",
        "continent": "Middle East & Gulf",
        "role_category": "Factory Manager",
        "industry_tags": "Hotel Furniture, Furniture",
        "salary_text": "AED 25,000 - 35,000 a month",
        "url": "https://ae.indeed.com/viewjob?jk=test_jk_12345",
        "source_domain": "ae.indeed.com",
        "description": "Leading wood and bespoke hotel furniture factory in Dubai.",
        "status": "DISCOVERED",
    }

    job, created = repo.upsert_job(job_data)
    assert created is True
    assert job.id is not None
    assert job.job_key == "test_jk_12345"

    # Update status & notes
    repo.update_status(job.id, "SAVED")
    repo.update_notes(job.id, "Applied via website on Sept 22")

    refreshed = repo.get_by_id(job.id)
    assert refreshed.status == "SAVED"
    assert "Applied via website" in refreshed.notes

    # Query with filters
    results = repo.query_jobs(continent="Middle East & Gulf", role="Factory Manager")
    assert len(results) >= 1
    assert results[0].job_key == "test_jk_12345"

    stats = repo.get_stats()
    assert stats["total"] >= 1
    assert stats["saved"] >= 1

    # Cleanup
    repo.delete_job(job.id)
    assert repo.get_by_id(job.id) is None


def test_jobs_crawler_card_parsing():
    mock_html = """
    <html>
      <body>
        <div class="job_seen_beacon" data-jk="mock_jk_999">
          <h2 class="jobTitle">
            <a class="jcs-JobTitle" href="/rc/clk?jk=mock_jk_999"><span>Technical Manager - Kitchens & Cabinets</span></a>
          </h2>
          <span data-testid="company-name">Prestige Joinery Ltd</span>
          <div data-testid="text-location">London, UK</div>
          <div class="salary-snippet-container">£60,000 - £70,000 a year</div>
          <div class="job-snippet">Manage technical design and cabinet manufacturing operations.</div>
          <span class="date">3 days ago</span>
        </div>
      </body>
    </html>
    """
    sel = Selector(mock_html)
    uk = get_country_by_name("United Kingdom")
    crawler = JobsCrawler()
    jobs = crawler.parse_job_cards(sel, uk)

    assert len(jobs) == 1
    job = jobs[0]
    assert job["job_key"] == "mock_jk_999"
    assert job["title"] == "Technical Manager - Kitchens & Cabinets"
    assert job["company"] == "Prestige Joinery Ltd"
    assert "London" in job["location"]
    assert job["country"] == "United Kingdom"
    assert job["continent"] == "Europe"
    assert job["role_category"] == "Technical Manager"
    assert "Kitchens" in job["industry_tags"]
    assert "Cabinet" in job["industry_tags"]
    assert "£60,000" in job["salary_text"]


def test_cultural_role_normalization():
    from app.jobs.query_builder import get_cultural_role_query

    uk = get_country_by_name("United Kingdom")
    us = get_country_by_name("United States")
    de = get_country_by_name("Germany")
    uae = get_country_by_name("United Arab Emirates")

    # Outbound regional queries
    uk_query = get_cultural_role_query("Factory Manager", uk)
    assert "Works Manager" in uk_query

    uk_tech = get_cultural_role_query("Technical Manager", uk)
    assert "Setting Out Manager" in uk_tech

    us_query = get_cultural_role_query("Factory Manager", us)
    assert "Plant Manager" in us_query

    de_query = get_cultural_role_query("Factory Manager", de)
    assert "Werkleiter" in de_query

    uae_query = get_cultural_role_query("Factory Manager", uae)
    assert "Joinery Factory Manager" in uae_query

    # Inbound cultural title classification
    assert classify_role("Senior Works Manager - Architectural Joinery") == "Factory Manager"
    assert classify_role("Plant Manager - Commercial Cabinetry") == "Plant Manager"
    assert classify_role("Head of Setting Out - Bespoke Fitout") == "Technical Manager"
    assert classify_role("Responsable Bureau d'Etudes Agencement") == "Technical Manager"
    assert classify_role("Leiter Arbeitsvorbereitung Holzmöbel") == "Technical Manager"

    # CNC roles
    assert classify_role("CNC Supervisor - Luxury Furniture") == "CNC Supervisor"
    assert classify_role("CNC-Meister Holzbearbeitung") == "CNC Supervisor"
    assert classify_role("Wood CNC Programmer & Router Specialist") == "CNC Programmer"
    assert classify_role("CNC Router Operator - Kitchen Cabinets") == "CNC Operator"


def test_cad_cam_software_detection_and_filter():
    from app.jobs.query_builder import extract_software_tags

    text1 = "We are seeking a Technical Manager / CNC Programmer proficient in Polyboard 3D and Vectric Aspire for custom cabinetry."
    tags1 = extract_software_tags(text1)
    assert "Polyboard 3D" in tags1
    assert "Vectric Aspire" in tags1

    text2 = "CNC Operator / Setter with AlphaCAM and WoodWOP experience on 5-axis routers."
    tags2 = extract_software_tags(text2)
    assert "AlphaCAM" in tags2
    assert "WoodWOP" in tags2

    # Test repository software filtering
    repo = JobRepository()
    j_poly, _ = repo.upsert_job({
        "job_key": "jk_poly_test",
        "title": "CNC Designer - Polyboard 3D & Vectric Aspire",
        "company": "Bespoke Cabinets UK",
        "location": "Birmingham, UK",
        "country": "United Kingdom",
        "continent": "Europe",
        "role_category": "CNC Programmer",
        "industry_tags": "Cabinet, Furniture",
        "software_tags": "Polyboard 3D, Vectric Aspire",
        "url": "https://uk.indeed.com/viewjob?jk=jk_poly_test",
        "status": "DISCOVERED",
    })

    results_poly = repo.query_jobs(software="Polyboard 3D")
    assert any(j.job_key == "jk_poly_test" for j in results_poly)

    results_aspire = repo.query_jobs(software="Vectric Aspire")
    assert any(j.job_key == "jk_poly_test" for j in results_aspire)

    repo.delete_job(j_poly.id)


def test_job_post_date_parsing_and_ranges():
    from datetime import datetime, timedelta
    from app.jobs.query_builder import parse_relative_posted_date, build_indeed_url
    from app.jobs.country_registry import get_country_by_code

    ref = datetime(2026, 9, 22, 12, 0, 0)

    # 1. Parsing tests across multilingual formats
    d_today = parse_relative_posted_date("Just posted", reference_time=ref)
    assert d_today == ref

    d_active = parse_relative_posted_date("Active today", reference_time=ref)
    assert d_active == ref

    d_1d = parse_relative_posted_date("Posted 1 day ago", reference_time=ref)
    assert d_1d == ref - timedelta(days=1)

    d_7d = parse_relative_posted_date("Posted 7 days ago", reference_time=ref)
    assert d_7d == ref - timedelta(days=7)

    d_14d = parse_relative_posted_date("14 days ago", reference_time=ref)
    assert d_14d == ref - timedelta(days=14)

    d_30plus = parse_relative_posted_date("Posted 30+ days ago", reference_time=ref)
    assert d_30plus == ref - timedelta(days=30)

    d_fr = parse_relative_posted_date("Aujourd'hui", reference_time=ref)
    assert d_fr == ref

    d_de = parse_relative_posted_date("Vor 5 Tagen veröffentlicht", reference_time=ref)
    assert d_de == ref - timedelta(days=5)

    d_es = parse_relative_posted_date("Hace 2 días", reference_time=ref)
    assert d_es == ref - timedelta(days=2)

    d_ar = parse_relative_posted_date("منذ 4 أيام", reference_time=ref)
    assert d_ar == ref - timedelta(days=4)

    # 2. URL building with fromage parameter
    uk = get_country_by_code("GB")
    url_today = build_indeed_url(uk, role="CNC Programmer", fromage="today")
    assert "fromage=1" in url_today

    url_7d = build_indeed_url(uk, role="CNC Programmer", fromage="7d")
    assert "fromage=7" in url_7d

    url_14d = build_indeed_url(uk, role="CNC Programmer", fromage="14d")
    assert "fromage=14" in url_14d

    url_30d = build_indeed_url(uk, role="CNC Programmer", fromage="within 1 month")
    assert "fromage=30" in url_30d

    # 3. Database repository range queries
    repo = JobRepository()
    now = datetime.utcnow()

    j_today, _ = repo.upsert_job({
        "job_key": "jk_date_today",
        "title": "Kitchen Production Manager",
        "company": "Test Cabinets A",
        "location": "London, UK",
        "country": "United Kingdom",
        "continent": "Europe",
        "posted_date_text": "Today",
        "posted_date": now,
        "url": "https://uk.indeed.com/viewjob?jk=jk_date_today",
    })

    j_5d, _ = repo.upsert_job({
        "job_key": "jk_date_5d",
        "title": "Joinery Works Manager",
        "company": "Test Cabinets B",
        "location": "Manchester, UK",
        "country": "United Kingdom",
        "continent": "Europe",
        "posted_date_text": "5 days ago",
        "posted_date": now - timedelta(days=5),
        "url": "https://uk.indeed.com/viewjob?jk=jk_date_5d",
    })

    j_12d, _ = repo.upsert_job({
        "job_key": "jk_date_12d",
        "title": "Setting Out Manager",
        "company": "Test Cabinets C",
        "location": "Leeds, UK",
        "country": "United Kingdom",
        "continent": "Europe",
        "posted_date_text": "12 days ago",
        "posted_date": now - timedelta(days=12),
        "url": "https://uk.indeed.com/viewjob?jk=jk_date_12d",
    })

    j_45d, _ = repo.upsert_job({
        "job_key": "jk_date_45d",
        "title": "Senior CNC Programmer",
        "company": "Test Cabinets D",
        "location": "Bristol, UK",
        "country": "United Kingdom",
        "continent": "Europe",
        "posted_date_text": "Posted 30+ days ago",
        "posted_date": now - timedelta(days=45),
        "url": "https://uk.indeed.com/viewjob?jk=jk_date_45d",
    })

    try:
        # Today filter: only today job
        jobs_today = repo.query_jobs(date_range="Today (24h)", search="Test Cabinets")
        keys_today = [j.job_key for j in jobs_today]
        assert "jk_date_today" in keys_today
        assert "jk_date_5d" not in keys_today
        assert "jk_date_12d" not in keys_today

        # 7 Days filter: today and 5d
        jobs_7d = repo.query_jobs(date_range="Within 7 Days", search="Test Cabinets")
        keys_7d = [j.job_key for j in jobs_7d]
        assert "jk_date_today" in keys_7d
        assert "jk_date_5d" in keys_7d
        assert "jk_date_12d" not in keys_7d

        # 14 Days filter: today, 5d, 12d
        jobs_14d = repo.query_jobs(date_range="Within 14 Days", search="Test Cabinets")
        keys_14d = [j.job_key for j in jobs_14d]
        assert "jk_date_today" in keys_14d
        assert "jk_date_5d" in keys_14d
        assert "jk_date_12d" in keys_14d
        assert "jk_date_45d" not in keys_14d

        # 1 Month filter: today, 5d, 12d (not 45d)
        jobs_30d = repo.query_jobs(date_range="Within 1 Month (30 Days)", search="Test Cabinets")
        keys_30d = [j.job_key for j in jobs_30d]
        assert "jk_date_today" in keys_30d
        assert "jk_date_5d" in keys_30d
        assert "jk_date_12d" in keys_30d
        assert "jk_date_45d" not in keys_30d

    finally:
        for test_j in (j_today, j_5d, j_12d, j_45d):
            repo.delete_job(test_j.id)


def test_visa_sponsorship_detection():
    from app.jobs.query_builder import extract_visa_tags

    # Positive matches
    is_v, tags = extract_visa_tags("Joinery Production Manager", "We offer full visa sponsorship and relocation support.")
    assert is_v is True
    assert "Visa Sponsorship" in tags
    assert "Relocation Support" in tags

    is_v2, tags2 = extract_visa_tags("CNC Programmer", "Canada LMIA approved position for cabinet shop.")
    assert is_v2 is True
    assert "LMIA (Canada)" in tags2

    is_v3, tags3 = extract_visa_tags("Factory Manager", "Eligible for Subclass 482 TSS visa in Australia.")
    assert is_v3 is True
    assert "TSS / 482 Visa (AU)" in tags3

    is_v4, tags4 = extract_visa_tags("Technical Director", "Skilled worker visa sponsorship provided for UK factory.")
    assert is_v4 is True
    assert "Skilled Worker Visa (UK)" in tags4

    is_v5, tags5 = extract_visa_tags("مدير مصنع أثاث", "توفر الشركة تأشيرة عمل وإقامة وسكن.")
    assert is_v5 is True
    assert "Visa Provided (Gulf)" in tags5

    # Negative matches (should NOT be tagged as sponsored)
    is_v_neg1, tags_neg1 = extract_visa_tags("Production Manager", "No visa sponsorship available. Must have right to work.")
    assert is_v_neg1 is False
    assert tags_neg1 is None

    is_v_neg2, tags_neg2 = extract_visa_tags("Cabinet Maker", "Applicants must be currently authorized to work; cannot sponsor.")
    assert is_v_neg2 is False
    assert tags_neg2 is None


def test_mosaic_json_and_visa_crawler_parsing():
    import json
    from app.jobs.crawler import JobsCrawler
    from app.jobs.country_registry import get_country_by_name

    mosaic_payload = {
        "metaData": {
            "mosaicProviderJobCardsModel": {
                "results": [
                    {
                        "jobkey": "mosaic_test_jk_101",
                        "title": "Factory Production Manager - Custom Cabinetry",
                        "company": "Heritage Kitchens Inc",
                        "formattedLocation": "Toronto, ON",
                        "formattedRelativeTime": "Today",
                        "pubDate": 1788411600000,
                        "snippet": "We provide <b>visa sponsorship</b> and relocation assistance for experienced furniture leaders.",
                        "extractedSalary": {"min": 90000, "max": 120000, "type": "yearly"}
                    }
                ]
            }
        }
    }

    mock_html = f"""
    <html>
      <head>
        <script type="text/javascript">
          window.mosaic = window.mosaic || {{}};
          window.mosaic.providerData = window.mosaic.providerData || {{}};
          window.mosaic.providerData["mosaic-provider-jobcards"] = {json.dumps(mosaic_payload)};
        </script>
      </head>
      <body>
        <div>Results</div>
      </body>
    </html>
    """

    sel = Selector(mock_html)
    ca = get_country_by_name("Canada")
    crawler = JobsCrawler()
    jobs = crawler.parse_job_cards(sel, ca)

    assert len(jobs) == 1
    job = jobs[0]
    assert job["job_key"] == "mosaic_test_jk_101"
    assert job["title"] == "Factory Production Manager - Custom Cabinetry"
    assert job["company"] == "Heritage Kitchens Inc"
    assert job["location"] == "Toronto, ON"
    assert job["posted_date_text"] == "Today"
    assert job["posted_date"] is not None
    assert job["visa_sponsorship"] is True
    assert "Visa Sponsorship" in job["visa_tags"]
    assert "Relocation Support" in job["visa_tags"]
    assert "$90,000 - $120,000 yearly" in job["salary_text"]


def test_visa_only_query_and_repo_filtering():
    from app.jobs.query_builder import build_indeed_url
    from app.jobs.country_registry import get_country_by_name
    from app.database.job_repository import JobRepository

    ca = get_country_by_name("Canada")
    au = get_country_by_name("Australia")
    gb = get_country_by_name("United Kingdom")

    url_ca = build_indeed_url(ca, role="Factory Manager", visa_only=True)
    assert "LMIA" in url_ca or "visa" in url_ca

    url_au = build_indeed_url(au, role="CNC Programmer", visa_only=True)
    assert "482" in url_au or "visa" in url_au

    url_gb = build_indeed_url(gb, role="Production Manager", visa_only=True)
    assert "skilled" in url_gb or "visa" in url_gb

    # Repository filtering test
    repo = JobRepository()
    j_visa, _ = repo.upsert_job({
        "job_key": "jk_visa_yes",
        "title": "Operations Manager",
        "company": "Global Woodcraft",
        "location": "Vancouver, BC",
        "country": "Canada",
        "continent": "North America",
        "visa_sponsorship": True,
        "visa_tags": "LMIA (Canada)",
        "url": "https://ca.indeed.com/viewjob?jk=jk_visa_yes",
    })

    j_novisa, _ = repo.upsert_job({
        "job_key": "jk_visa_no",
        "title": "Operations Manager",
        "company": "Local Woodcraft",
        "location": "Toronto, ON",
        "country": "Canada",
        "continent": "North America",
        "visa_sponsorship": False,
        "visa_tags": None,
        "url": "https://ca.indeed.com/viewjob?jk=jk_visa_no",
    })

    try:
        visa_jobs = repo.query_jobs(visa_only=True, search="Global Woodcraft")
        assert any(j.job_key == "jk_visa_yes" for j in visa_jobs)

        no_visa_jobs = repo.query_jobs(visa_only=True, search="Local Woodcraft")
        assert not any(j.job_key == "jk_visa_no" for j in no_visa_jobs)
    finally:
        repo.delete_job(j_visa.id)
        repo.delete_job(j_novisa.id)


def test_jobleads_url_builder():
    from app.jobs.jobleads_crawler import build_jobleads_url
    from app.jobs.country_registry import get_country_by_name

    uk = get_country_by_name("United Kingdom")
    de = get_country_by_name("Germany")
    ca = get_country_by_name("Canada")

    url_uk = build_jobleads_url(uk, role="Factory Manager", location="London")
    assert "https://www.jobleads.com/gb/jobs/q/" in url_uk
    assert "/l/London" in url_uk

    url_de = build_jobleads_url(de, role="Production Manager")
    assert "https://www.jobleads.com/de/jobs/q/" in url_de
    assert "Produktionsleiter" in url_de or "Fertigung" in url_de

    url_ca_visa = build_jobleads_url(ca, visa_only=True)
    assert "https://www.jobleads.com/ca/jobs/q/" in url_ca_visa
    assert "visa" in url_ca_visa or "LMIA" in url_ca_visa


def test_jobleads_card_parsing():
    from app.jobs.jobleads_crawler import parse_jobleads_cards
    from app.jobs.country_registry import get_country_by_name

    mock_html = """
    <html>
      <body>
        <div data-testid="search-job-card">
          <a data-testid="search-job-card-link" href="/gb/job/works-manager--chelmsford--e86cba125b098d25a13bb45668cc2cf71">
            Works Manager - Joinery & Cabinets
          </a>
          <p data-testid="search-job-card-company">
            <span data-testid="search-job-card-company-name">Apex Interiors Group</span>
            Chelmsford
          </p>
          <div data-testid="job-card-chip-salary">GBP 65,000 - 80,000</div>
          <span data-testid="job-card-date">2 days ago</span>
        </div>
      </body>
    </html>
    """

    sel = Selector(mock_html)
    uk = get_country_by_name("United Kingdom")
    jobs = parse_jobleads_cards(sel, uk)

    assert len(jobs) == 1
    j = jobs[0]
    assert j["job_key"] == "jobleads_e86cba125b098d25a13bb45668cc2cf71"
    assert j["title"] == "Works Manager - Joinery & Cabinets"
    assert j["company"] == "Apex Interiors Group"
    assert "Chelmsford" in j["location"]
    assert j["salary_text"] == "GBP 65,000 - 80,000"
    assert j["source_domain"] == "jobleads.com"
    assert j["role_category"] == "Factory Manager"  # Normalized from Works Manager
    assert "Cabinet" in j["industry_tags"] or "Furniture" in j["industry_tags"]
    assert j["posted_date"] is not None


def test_multi_portal_repository_filtering():
    from app.database.job_repository import JobRepository

    repo = JobRepository()
    j_indeed, _ = repo.upsert_job({
        "job_key": "jk_portal_indeed_1",
        "title": "CNC Specialist",
        "company": "Indeed Woodcraft",
        "location": "Manchester",
        "country": "United Kingdom",
        "continent": "Europe",
        "source_domain": "indeed.co.uk",
        "url": "https://uk.indeed.com/viewjob?jk=indeed1",
    })

    j_jobleads, _ = repo.upsert_job({
        "job_key": "jk_portal_jobleads_1",
        "title": "CNC Specialist",
        "company": "Jobleads Woodcraft",
        "location": "Leeds",
        "country": "United Kingdom",
        "continent": "Europe",
        "source_domain": "jobleads.com",
        "url": "https://www.jobleads.com/gb/job/jobleads1",
    })

    try:
        # Filter Indeed only
        res_indeed = repo.query_jobs(portal="Indeed", search="Woodcraft")
        keys_indeed = [j.job_key for j in res_indeed]
        assert "jk_portal_indeed_1" in keys_indeed
        assert "jk_portal_jobleads_1" not in keys_indeed

        # Filter JobLeads only
        res_jl = repo.query_jobs(portal="JobLeads", search="Woodcraft")
        keys_jl = [j.job_key for j in res_jl]
        assert "jk_portal_jobleads_1" in keys_jl
        assert "jk_portal_indeed_1" not in keys_jl

        # All portals
        res_all = repo.query_jobs(portal="All Portals", search="Woodcraft")
        keys_all = [j.job_key for j in res_all]
        assert "jk_portal_indeed_1" in keys_all
        assert "jk_portal_jobleads_1" in keys_all
    finally:
        repo.delete_job(j_indeed.id)
        repo.delete_job(j_jobleads.id)


def test_job_repository_bulk_delete_and_clear_all():
    repo = JobRepository()

    # Insert 3 test jobs
    j1, _ = repo.upsert_job({
        "job_key": "jk_del_test_1",
        "title": "Del Test 1",
        "company": "Company 1",
        "country": "Germany",
        "continent": "Europe",
        "url": "https://test.com/1",
    })
    j2, _ = repo.upsert_job({
        "job_key": "jk_del_test_2",
        "title": "Del Test 2",
        "company": "Company 2",
        "country": "Germany",
        "continent": "Europe",
        "url": "https://test.com/2",
    })
    j3, _ = repo.upsert_job({
        "job_key": "jk_del_test_3",
        "title": "Del Test 3",
        "company": "Company 3",
        "country": "Germany",
        "continent": "Europe",
        "url": "https://test.com/3",
    })

    # Test bulk delete by IDs
    deleted_count = repo.delete_jobs([j1.id, j2.id])
    assert deleted_count == 2
    assert repo.get_by_id(j1.id) is None
    assert repo.get_by_id(j2.id) is None
    assert repo.get_by_id(j3.id) is not None

    # Clean up j3
    repo.delete_job(j3.id)
    assert repo.get_by_id(j3.id) is None


