"""SQLAlchemy database models for UniversalScraper."""

from __future__ import annotations

from datetime import datetime
from typing import List, Optional
from sqlalchemy import (
    Column,
    Integer,
    BigInteger,
    String,
    Text,
    DateTime,
    ForeignKey,
    Index,
    Boolean,
    Float,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Website(Base):
    __tablename__ = "websites"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    domain: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    base_url: Mapped[str] = mapped_column(String(1024), nullable=False)
    profile_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    jobs: Mapped[List["CrawlJob"]] = relationship("CrawlJob", back_populates="website", cascade="all, delete-orphan")
    pages: Mapped[List["Page"]] = relationship("Page", back_populates="website", cascade="all, delete-orphan")
    topics: Mapped[List["Topic"]] = relationship("Topic", back_populates="website", cascade="all, delete-orphan")


class CrawlJob(Base):
    __tablename__ = "crawl_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    website_id: Mapped[int] = mapped_column(Integer, ForeignKey("websites.id"), nullable=False, index=True)
    start_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    status: Mapped[str] = mapped_column(String(50), default="QUEUED", index=True)  # QUEUED, RUNNING, PAUSED, COMPLETED, FAILED, CANCELLED, PARTIAL
    stage: Mapped[str] = mapped_column(String(50), default="INIT")  # INDEX, ENRICH, IMAGES, COMPLETED
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    
    pages_discovered: Mapped[int] = mapped_column(Integer, default=0)
    pages_processed: Mapped[int] = mapped_column(Integer, default=0)
    topics_discovered: Mapped[int] = mapped_column(Integer, default=0)
    topics_processed: Mapped[int] = mapped_column(Integer, default=0)
    images_downloaded: Mapped[int] = mapped_column(Integer, default=0)
    errors_count: Mapped[int] = mapped_column(Integer, default=0)
    checkpoint_location: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)

    website: Mapped["Website"] = relationship("Website", back_populates="jobs")
    errors: Mapped[List["CrawlError"]] = relationship("CrawlError", back_populates="job", cascade="all, delete-orphan")


class Page(Base):
    __tablename__ = "pages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    website_id: Mapped[int] = mapped_column(Integer, ForeignKey("websites.id"), nullable=False, index=True)
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    canonical_url: Mapped[str] = mapped_column(String(2048), nullable=False, index=True)
    page_type: Mapped[str] = mapped_column(String(50), default="listing")  # listing, topic, other
    http_status: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    content_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    byte_size: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    scraped_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    status: Mapped[str] = mapped_column(String(50), default="SUCCESS")
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    website: Mapped["Website"] = relationship("Website", back_populates="pages")

    __table_args__ = (
        Index("idx_pages_website_canonical", "website_id", "canonical_url"),
    )


class Topic(Base):
    __tablename__ = "topics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    website_id: Mapped[int] = mapped_column(Integer, ForeignKey("websites.id"), nullable=False, index=True)
    external_id: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    canonical_url: Mapped[str] = mapped_column(String(2048), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(1024), nullable=False, index=True)
    category: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    author: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    
    created_at_site: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    updated_at_site: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    
    torrent_size_text: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    torrent_size_bytes: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True, index=True)
    
    content_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    content_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    video_quality: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    video_specs: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    resolution_width: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    resolution_height: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    cover_image_url: Mapped[Optional[str]] = mapped_column(String(2048), nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="INDEXED", index=True)  # INDEXED, ENRICHED, FAILED
    
    first_seen: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    scraped_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True, index=True)
    snapshot_path: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)

    website: Mapped["Website"] = relationship("Website", back_populates="topics")
    images: Mapped[List["Image"]] = relationship("Image", back_populates="topic", cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_topics_size_bytes", "torrent_size_bytes"),
        Index("idx_topics_website_external", "website_id", "external_id"),
        Index("idx_topics_website_canonical", "website_id", "canonical_url"),
    )


class Image(Base):
    __tablename__ = "images"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    topic_id: Mapped[int] = mapped_column(Integer, ForeignKey("topics.id"), nullable=False, index=True)
    source_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    local_path: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    thumbnail_path: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    mime_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    width: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    height: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    file_size: Mapped[Optional[int]] = mapped_column(BigInteger, nullable=True)
    sha256: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    download_status: Mapped[str] = mapped_column(String(50), default="PENDING")  # PENDING, DOWNLOADED, FAILED
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    topic: Mapped["Topic"] = relationship("Topic", back_populates="images")


class CrawlError(Base):
    __tablename__ = "crawl_errors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    crawl_job_id: Mapped[int] = mapped_column(Integer, ForeignKey("crawl_jobs.id"), nullable=False, index=True)
    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    stage: Mapped[str] = mapped_column(String(50), default="INDEX")
    error_type: Mapped[str] = mapped_column(String(255), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    resolved_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    job: Mapped["CrawlJob"] = relationship("CrawlJob", back_populates="errors")


class JobListing(Base):
    __tablename__ = "job_listings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_key: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False, index=True)
    company: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    location: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    country: Mapped[str] = mapped_column(String(100), default="United States", index=True)
    continent: Mapped[str] = mapped_column(String(100), default="North America", index=True)

    # Industry categorization
    role_category: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    industry_tags: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    software_tags: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    visa_sponsorship: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    visa_tags: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    salary_text: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    salary_min: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    salary_max: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    job_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    url: Mapped[str] = mapped_column(String(2048), nullable=False)
    source_domain: Mapped[str] = mapped_column(String(255), default="indeed.com", index=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Application pipeline: DISCOVERED, SAVED, APPLIED, INTERVIEWING, OFFERED, ARCHIVED
    status: Mapped[str] = mapped_column(String(50), default="DISCOVERED", index=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    posted_date_text: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    posted_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    __table_args__ = (
        Index("idx_jobs_continent_country", "continent", "country"),
        Index("idx_jobs_role_industry", "role_category", "status"),
    )


# ==============================================================================
# 🇮🇹 Scrapling Italy Jobs & Work Visa Sponsorship Intelligence Models
# ==============================================================================

class ItalyCandidateProfile(Base):
    __tablename__ = "italy_candidate_profiles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    full_name: Mapped[str] = mapped_column(String(255), default="Senior Furniture & Joinery Production Manager")
    nationality: Mapped[str] = mapped_column(String(100), default="Egyptian")
    current_location: Mapped[str] = mapped_column(String(255), default="Saudi Arabia")
    target_country: Mapped[str] = mapped_column(String(100), default="Italy")
    years_experience: Mapped[int] = mapped_column(Integer, default=12)
    current_role: Mapped[str] = mapped_column(String(255), default="Production Manager – Joinery & Furniture")
    skills_tags: Mapped[str] = mapped_column(
        Text,
        default="PolyBoard 3D, Vectric Aspire, AutoCAD, CAD/CAM, CNC Programming, 3/4/5-Axis CNC Routers, Cutting-List Optimization, Production Planning & Scheduling, Furniture Factory Operations, Industrial Woodworking, Quality Control, Manpower Management, Material Consumption & Waste Reduction, Machine Utilization",
    )
    languages: Mapped[str] = mapped_column(String(255), default="Arabic (Native), English (Professional), Italian (Basic/Learning)")
    bio_summary: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cv_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cv_filename: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Configurable matching weights (Total = 100)
    weight_title: Mapped[int] = mapped_column(Integer, default=25)
    weight_industry: Mapped[int] = mapped_column(Integer, default=20)
    weight_skills: Mapped[int] = mapped_column(Integer, default=15)
    weight_management: Mapped[int] = mapped_column(Integer, default=15)
    weight_experience: Mapped[int] = mapped_column(Integer, default=10)
    weight_location: Mapped[int] = mapped_column(Integer, default=5)
    weight_language: Mapped[int] = mapped_column(Integer, default=5)
    weight_visa: Mapped[int] = mapped_column(Integer, default=5)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ItalyEmployer(Base):
    __tablename__ = "italy_employers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    legal_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    website: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    career_page: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    industry: Mapped[str] = mapped_column(String(255), default="Arredamento & Falegnameria Industriale")
    main_products: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    region: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    province: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    city: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    location_text: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    facilities: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    company_size: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    recruitment_contact: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    recruitment_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    phone: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    linkedin_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    sponsorship_history_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    verified_identity: Mapped[bool] = mapped_column(Boolean, default=False)
    last_verification_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    jobs: Mapped[List["ItalyJob"]] = relationship("ItalyJob", back_populates="employer_rel")


class ItalyJob(Base):
    __tablename__ = "italy_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_key: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(512), nullable=False, index=True)
    original_title: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    company: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    employer_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("italy_employers.id"), nullable=True, index=True)
    company_website: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)
    company_career_url: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)

    # Geography (Italian priority districts)
    city: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    province: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    region: Mapped[str] = mapped_column(String(100), default="Veneto", index=True)
    location_text: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    country: Mapped[str] = mapped_column(String(50), default="Italy")

    # Source & Provenance
    source: Mapped[str] = mapped_column(String(100), default="Indeed Italy", index=True)
    source_url: Mapped[str] = mapped_column(String(2048), nullable=False)
    provenance_sources: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)  # e.g. "Indeed Italy + Company Site"

    # Category & Role
    category_code: Mapped[str] = mapped_column(String(20), default="CAT_A", index=True)  # CAT_A, CAT_B, CAT_C, CAT_D
    role_normalized: Mapped[str] = mapped_column(String(150), default="Responsabile Produzione Arredamento", index=True)
    industry_tags: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    software_tags: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    machinery_tags: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Compensation & Contract
    contract_type: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)  # Tempo Indeterminato, Determinato, etc.
    working_hours: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)  # Full-time, etc.
    salary_text: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    salary_min: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    salary_max: Mapped[Optional[float]] = mapped_column(Float, nullable=True)

    # Description & Requirements
    description_it: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    description_en: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    requirements: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    experience_years: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    languages_required: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    # Sponsorship Intelligence
    # Statuses: STATUS_A (Explicit), STATUS_B (Willingness Confirmed), STATUS_C (Potential Decreto Flussi),
    # STATUS_D (Unknown), STATUS_E (Existing Auth Required), STATUS_F (No Sponsorship)
    sponsorship_status: Mapped[str] = mapped_column(String(50), default="STATUS_D", index=True)
    sponsorship_confidence: Mapped[float] = mapped_column(Float, default=0.5)
    sponsorship_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sponsorship_evidence_excerpt: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    sponsorship_evidence_url: Mapped[Optional[str]] = mapped_column(String(2048), nullable=True)
    sponsorship_date_checked: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    # Candidate Match Score (0 - 100)
    candidate_match_score: Mapped[float] = mapped_column(Float, default=0.0, index=True)
    match_score_breakdown: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Priority Classification: PRIORITY_1 (Apply First), PRIORITY_2 (Contact Employer), PRIORITY_3 (Monitor), PRIORITY_4 (Low Priority)
    priority_level: Mapped[str] = mapped_column(String(50), default="PRIORITY_2", index=True)
    priority_manual_override: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)

    # Job Freshness & Lifecycle
    # NEW, ACTIVE, POSSIBLY_EXPIRED, EXPIRED, REMOVED, APPLIED, ARCHIVED
    status: Mapped[str] = mapped_column(String(50), default="NEW", index=True)
    posted_date_text: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    posted_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True, index=True)
    discovery_date: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    last_checked_date: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    employer_rel: Mapped[Optional["ItalyEmployer"]] = relationship("ItalyEmployer", back_populates="jobs")
    applications: Mapped[List["ItalyJobApplication"]] = relationship("ItalyJobApplication", back_populates="job", cascade="all, delete-orphan")

    __table_args__ = (
        Index("idx_italy_jobs_region_cat", "region", "category_code"),
        Index("idx_italy_jobs_priority_match", "priority_level", "candidate_match_score"),
        Index("idx_italy_jobs_sponsorship", "sponsorship_status"),
    )


class ItalyDecretoFlussiProgram(Base):
    __tablename__ = "italy_decreto_flussi_programs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    program_year: Mapped[int] = mapped_column(Integer, unique=True, index=True, nullable=False)
    legal_basis: Mapped[str] = mapped_column(String(255), default="D.P.C.M. Programmazione Flussi")
    precompilation_dates: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    click_days: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    quotas_total: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    quotas_subordinate_non_seasonal: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    quotas_seasonal: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    eligible_nationalities: Mapped[str] = mapped_column(Text, default="Includes countries with migration cooperation accords (Egypt, Tunisia, Morocco, etc.)")
    occupational_sectors: Mapped[str] = mapped_column(String(512), default="Industria manifatturiera, falegnameria, edilizia, turismo, autotrasporto merci")
    employer_requirements: Mapped[Text] = mapped_column(
        Text,
        default="Asseverazione professionisti / CAF, Verifica preventiva Centro per l'Impiego (CPi), Requisiti di fatturato e capacità reddituale",
    )
    required_authorizations: Mapped[str] = mapped_column(String(255), default="Nulla Osta al lavoro subordinato rilasciato dallo Sportello Unico per l'Immigrazione (SUI)")
    source_url: Mapped[str] = mapped_column(String(1024), default="https://www.interno.gov.it/")
    source_name: Mapped[str] = mapped_column(String(255), default="Ministero dell'Interno & Ministero del Lavoro")
    publication_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_verified_date: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    effective_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    notes: Mapped[Optional[Text]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ItalyJobApplication(Base):
    __tablename__ = "italy_job_applications"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(Integer, ForeignKey("italy_jobs.id"), nullable=False, index=True)
    employer_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("italy_employers.id"), nullable=True, index=True)

    # Statuses: SAVED, RESEARCHING_EMPLOYER, SPONSORSHIP_INQUIRY, READY_TO_APPLY, APPLIED,
    # FOLLOW_UP_REQUIRED, INTERVIEW, OFFER, REJECTED, WITHDRAWN, ARCHIVED
    application_status: Mapped[str] = mapped_column(String(50), default="SAVED", index=True)

    inquiry_subject: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    inquiry_language: Mapped[str] = mapped_column(String(10), default="IT")  # IT or EN
    inquiry_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    cv_version_used: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    applied_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    follow_up_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_contact_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    contact_name: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    contact_email: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    contact_phone: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)

    interview_date: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    interview_notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    offer_details: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    rejection_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    job: Mapped["ItalyJob"] = relationship("ItalyJob", back_populates="applications")


class ItalySearchRun(Base):
    __tablename__ = "italy_search_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    query_text: Mapped[str] = mapped_column(String(512), nullable=False)
    category_code: Mapped[Optional[str]] = mapped_column(String(50), nullable=True)
    region: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    source_name: Mapped[str] = mapped_column(String(100), default="Indeed Italy")
    start_time: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    end_time: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    results_found: Mapped[int] = mapped_column(Integer, default=0)
    new_jobs: Mapped[int] = mapped_column(Integer, default=0)
    duplicate_jobs: Mapped[int] = mapped_column(Integer, default=0)
    failed_requests: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="SUCCESS")  # SUCCESS, FAILED, PARTIAL
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

