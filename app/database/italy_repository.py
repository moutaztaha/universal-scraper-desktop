"""Repository for Italy Jobs & Work Visa Intelligence database operations."""

from __future__ import annotations

from datetime import datetime
import json
import logging
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import select, func, or_, and_, desc, delete
from app.database.database import get_session
from app.database.models import (
    ItalyCandidateProfile,
    ItalyJob,
    ItalyEmployer,
    ItalyDecretoFlussiProgram,
    ItalyJobApplication,
    ItalySearchRun,
)

logger = logging.getLogger(__name__)


class ItalyRepository:
    """Provides high-level database operations for Italy intelligence entities."""

    # --------------------------------------------------------------------------
    # Candidate Profile
    # --------------------------------------------------------------------------
    def get_or_create_candidate_profile(self) -> ItalyCandidateProfile:
        """Fetch the primary candidate profile or initialize defaults."""
        with get_session() as session:
            stmt = select(ItalyCandidateProfile).order_by(ItalyCandidateProfile.id.asc())
            profile = session.execute(stmt).scalars().first()
            if not profile:
                profile = ItalyCandidateProfile(
                    full_name="Senior Furniture & Joinery Production Manager",
                    nationality="Egyptian",
                    current_location="Saudi Arabia",
                    target_country="Italy",
                    years_experience=12,
                    current_role="Production Manager – Joinery & Furniture",
                    skills_tags=(
                        "PolyBoard 3D, Vectric Aspire, AutoCAD, CAD/CAM, CNC Programming, "
                        "3/4/5-Axis CNC Routers, Cutting-List Optimization, Production Planning & Scheduling, "
                        "Furniture Factory Operations, Industrial Woodworking, Quality Control, "
                        "Manpower Management, Material Consumption & Waste Reduction, Machine Utilization"
                    ),
                    languages="Arabic (Native), English (Professional), Italian (Basic/Learning)",
                    bio_summary=(
                        "Over 12 years of hands-on industrial leadership in high-end bespoke furniture, "
                        "cabinetry, and architectural joinery. Expert in CNC workflow integration, "
                        "PolyBoard 3D parametric engineering, Vectric Aspire nesting, and factory floor management."
                    ),
                )
                session.add(profile)
                session.commit()
                session.refresh(profile)
            return profile

    def update_candidate_profile(self, data: Dict[str, Any]) -> ItalyCandidateProfile:
        with get_session() as session:
            stmt = select(ItalyCandidateProfile).order_by(ItalyCandidateProfile.id.asc())
            profile = session.execute(stmt).scalars().first()
            if not profile:
                profile = ItalyCandidateProfile()
                session.add(profile)

            for key, val in data.items():
                if hasattr(profile, key) and key not in ("id", "created_at"):
                    setattr(profile, key, val)

            session.commit()
            session.refresh(profile)
            return profile

    # --------------------------------------------------------------------------
    # Jobs Operations
    # --------------------------------------------------------------------------
    def upsert_job(self, data: Dict[str, Any]) -> Tuple[ItalyJob, bool]:
        """Insert or update an Italian job listing by unique job_key.

        Returns (job, created_bool).
        """
        job_key = data.get("job_key")
        if not job_key:
            raise ValueError("job_key is required for upserting an ItalyJob.")

        with get_session() as session:
            stmt = select(ItalyJob).where(ItalyJob.job_key == job_key)
            existing = session.execute(stmt).scalars().first()

            if existing:
                # Merge provenance sources
                incoming_src = data.get("source", "Indeed Italy")
                curr_prov = existing.provenance_sources or existing.source
                if incoming_src not in curr_prov:
                    existing.provenance_sources = f"{curr_prov} + {incoming_src}"

                # Update fields without overwriting user customizations
                for key, val in data.items():
                    if key in ("id", "created_at", "priority_manual_override"):
                        continue
                    if val is not None:
                        setattr(existing, key, val)

                existing.last_checked_date = datetime.utcnow()
                session.commit()
                session.refresh(existing)
                return existing, False
            else:
                if not data.get("provenance_sources"):
                    data["provenance_sources"] = data.get("source", "Indeed Italy")
                new_job = ItalyJob(**data)
                session.add(new_job)
                session.commit()
                session.refresh(new_job)
                return new_job, True

    def get_job_by_id(self, job_id: int) -> Optional[ItalyJob]:
        with get_session() as session:
            stmt = select(ItalyJob).where(ItalyJob.id == job_id)
            return session.execute(stmt).scalars().first()

    def delete_job(self, job_id: int) -> None:
        with get_session() as session:
            stmt = select(ItalyJob).where(ItalyJob.id == job_id)
            job = session.execute(stmt).scalars().first()
            if job:
                session.delete(job)
                session.commit()

    def delete_jobs(self, job_ids: List[int]) -> int:
        if not job_ids:
            return 0
        with get_session() as session:
            stmt = delete(ItalyJob).where(ItalyJob.id.in_(job_ids))
            res = session.execute(stmt)
            session.commit()
            return res.rowcount

    def clear_all_jobs(self) -> int:
        with get_session() as session:
            stmt = delete(ItalyJob)
            res = session.execute(stmt)
            session.commit()
            return res.rowcount

    def query_jobs(
        self,
        category_code: Optional[str] = None,
        region: Optional[str] = None,
        sponsorship_status: Optional[str] = None,
        priority_level: Optional[str] = None,
        software: Optional[str] = None,
        search: Optional[str] = None,
        source: Optional[str] = None,
        min_match_score: Optional[float] = None,
        status: Optional[str] = None,
        limit: int = 200,
        offset: int = 0,
    ) -> List[ItalyJob]:
        with get_session() as session:
            stmt = select(ItalyJob)
            conditions = []

            if category_code and category_code not in ("All Categories", "All", ""):
                conditions.append(ItalyJob.category_code == category_code)

            if region and region not in ("All Regions", "All Italy (Nationwide)", "All", ""):
                conditions.append(ItalyJob.region == region)

            if sponsorship_status and sponsorship_status not in ("All Sponsorship Statuses", "All", ""):
                conditions.append(ItalyJob.sponsorship_status == sponsorship_status)

            if priority_level and priority_level not in ("All Priorities", "All", ""):
                conditions.append(ItalyJob.priority_level == priority_level)

            if source and source not in ("All Sources", "All Portals", "All", ""):
                conditions.append(ItalyJob.source.ilike(f"%{source}%"))

            if status and status not in ("All Statuses", "All", ""):
                conditions.append(ItalyJob.status == status)

            if min_match_score is not None and min_match_score > 0:
                conditions.append(ItalyJob.candidate_match_score >= min_match_score)

            if software and software not in ("All Software", "Any Software", "All", ""):
                if "polyboard" in software.lower():
                    conditions.append(ItalyJob.software_tags.ilike("%Polyboard%"))
                elif "aspire" in software.lower() or "vectric" in software.lower():
                    conditions.append(
                        or_(
                            ItalyJob.software_tags.ilike("%Aspire%"),
                            ItalyJob.software_tags.ilike("%Vectric%"),
                        )
                    )
                else:
                    conditions.append(ItalyJob.software_tags.ilike(f"%{software}%"))

            if search:
                pattern = f"%{search.strip()}%"
                conditions.append(
                    or_(
                        ItalyJob.title.ilike(pattern),
                        ItalyJob.company.ilike(pattern),
                        ItalyJob.location_text.ilike(pattern),
                        ItalyJob.description_it.ilike(pattern),
                        ItalyJob.description_en.ilike(pattern),
                        ItalyJob.requirements.ilike(pattern),
                        ItalyJob.software_tags.ilike(pattern),
                    )
                )

            if conditions:
                stmt = stmt.where(and_(*conditions))

            stmt = (
                stmt.order_by(
                    desc(ItalyJob.candidate_match_score),
                    desc(ItalyJob.posted_date),
                    desc(ItalyJob.id),
                )
                .limit(limit)
                .offset(offset)
            )
            return list(session.execute(stmt).scalars().all())

    def count_jobs(
        self,
        category_code: Optional[str] = None,
        region: Optional[str] = None,
        sponsorship_status: Optional[str] = None,
        priority_level: Optional[str] = None,
        software: Optional[str] = None,
        search: Optional[str] = None,
        source: Optional[str] = None,
        status: Optional[str] = None,
    ) -> int:
        with get_session() as session:
            stmt = select(func.count(ItalyJob.id))
            conditions = []

            if category_code and category_code not in ("All Categories", "All", ""):
                conditions.append(ItalyJob.category_code == category_code)

            if region and region not in ("All Regions", "All Italy (Nationwide)", "All", ""):
                conditions.append(ItalyJob.region == region)

            if sponsorship_status and sponsorship_status not in ("All Sponsorship Statuses", "All", ""):
                conditions.append(ItalyJob.sponsorship_status == sponsorship_status)

            if priority_level and priority_level not in ("All Priorities", "All", ""):
                conditions.append(ItalyJob.priority_level == priority_level)

            if source and source not in ("All Sources", "All Portals", "All", ""):
                conditions.append(ItalyJob.source.ilike(f"%{source}%"))

            if status and status not in ("All Statuses", "All", ""):
                conditions.append(ItalyJob.status == status)

            if software and software not in ("All Software", "Any Software", "All", ""):
                if "polyboard" in software.lower():
                    conditions.append(ItalyJob.software_tags.ilike("%Polyboard%"))
                elif "aspire" in software.lower() or "vectric" in software.lower():
                    conditions.append(
                        or_(
                            ItalyJob.software_tags.ilike("%Aspire%"),
                            ItalyJob.software_tags.ilike("%Vectric%"),
                        )
                    )
                else:
                    conditions.append(ItalyJob.software_tags.ilike(f"%{software}%"))

            if search:
                pattern = f"%{search.strip()}%"
                conditions.append(
                    or_(
                        ItalyJob.title.ilike(pattern),
                        ItalyJob.company.ilike(pattern),
                        ItalyJob.location_text.ilike(pattern),
                        ItalyJob.description_it.ilike(pattern),
                        ItalyJob.description_en.ilike(pattern),
                        ItalyJob.requirements.ilike(pattern),
                    )
                )

            if conditions:
                stmt = stmt.where(and_(*conditions))

            return session.execute(stmt).scalar() or 0

    def get_dashboard_stats(self) -> Dict[str, Any]:
        """Aggregate statistical metrics for the Italy Intelligence dashboard."""
        with get_session() as session:
            total = session.execute(select(func.count(ItalyJob.id))).scalar() or 0
            p1 = session.execute(select(func.count(ItalyJob.id)).where(ItalyJob.priority_level == "PRIORITY_1")).scalar() or 0
            p2 = session.execute(select(func.count(ItalyJob.id)).where(ItalyJob.priority_level == "PRIORITY_2")).scalar() or 0
            p3 = session.execute(select(func.count(ItalyJob.id)).where(ItalyJob.priority_level == "PRIORITY_3")).scalar() or 0
            p4 = session.execute(select(func.count(ItalyJob.id)).where(ItalyJob.priority_level == "PRIORITY_4")).scalar() or 0

            status_a = session.execute(select(func.count(ItalyJob.id)).where(ItalyJob.sponsorship_status == "STATUS_A")).scalar() or 0
            status_b = session.execute(select(func.count(ItalyJob.id)).where(ItalyJob.sponsorship_status == "STATUS_B")).scalar() or 0
            status_c = session.execute(select(func.count(ItalyJob.id)).where(ItalyJob.sponsorship_status == "STATUS_C")).scalar() or 0
            status_d = session.execute(select(func.count(ItalyJob.id)).where(ItalyJob.sponsorship_status == "STATUS_D")).scalar() or 0
            status_e = session.execute(select(func.count(ItalyJob.id)).where(ItalyJob.sponsorship_status == "STATUS_E")).scalar() or 0
            status_f = session.execute(select(func.count(ItalyJob.id)).where(ItalyJob.sponsorship_status == "STATUS_F")).scalar() or 0

            employers = session.execute(select(func.count(ItalyEmployer.id))).scalar() or 0
            applications = session.execute(select(func.count(ItalyJobApplication.id))).scalar() or 0

            return {
                "total_jobs": total,
                "priority_1_apply_first": p1,
                "priority_2_contact_employer": p2,
                "priority_3_monitor": p3,
                "priority_4_low": p4,
                "status_a_explicit": status_a,
                "status_b_willing": status_b,
                "status_c_flussi": status_c,
                "status_d_unknown": status_d,
                "status_e_auth_required": status_e,
                "status_f_no_sponsor": status_f,
                "employers_count": employers,
                "applications_count": applications,
            }

    # --------------------------------------------------------------------------
    # Employers Operations
    # --------------------------------------------------------------------------
    def upsert_employer(self, data: Dict[str, Any]) -> ItalyEmployer:
        name = data.get("name", "").strip()
        if not name:
            raise ValueError("Employer name is required.")

        with get_session() as session:
            stmt = select(ItalyEmployer).where(ItalyEmployer.name.ilike(name))
            existing = session.execute(stmt).scalars().first()
            if existing:
                for key, val in data.items():
                    if key not in ("id", "created_at") and val is not None:
                        setattr(existing, key, val)
                session.commit()
                session.refresh(existing)
                return existing
            else:
                emp = ItalyEmployer(**data)
                session.add(emp)
                session.commit()
                session.refresh(emp)
                return emp

    def get_all_employers(self) -> List[ItalyEmployer]:
        with get_session() as session:
            stmt = select(ItalyEmployer).order_by(ItalyEmployer.name.asc())
            return list(session.execute(stmt).scalars().all())

    # --------------------------------------------------------------------------
    # Decreto Flussi Programs
    # --------------------------------------------------------------------------
    def get_all_programs(self) -> List[ItalyDecretoFlussiProgram]:
        with get_session() as session:
            stmt = select(ItalyDecretoFlussiProgram).order_by(desc(ItalyDecretoFlussiProgram.program_year))
            programs = list(session.execute(stmt).scalars().all())
            if not programs:
                self.seed_default_decreto_flussi()
                return list(session.execute(stmt).scalars().all())
            return programs

    def upsert_program(self, data: Dict[str, Any]) -> ItalyDecretoFlussiProgram:
        year = data.get("program_year")
        with get_session() as session:
            stmt = select(ItalyDecretoFlussiProgram).where(ItalyDecretoFlussiProgram.program_year == year)
            existing = session.execute(stmt).scalars().first()
            if existing:
                for key, val in data.items():
                    if key not in ("id", "created_at") and val is not None:
                        setattr(existing, key, val)
                session.commit()
                session.refresh(existing)
                return existing
            else:
                prog = ItalyDecretoFlussiProgram(**data)
                session.add(prog)
                session.commit()
                session.refresh(prog)
                return prog

    def seed_default_decreto_flussi(self) -> None:
        """Seed official multi-year programming decree parameters (D.P.C.M. Triennio 2023-2025)."""
        programs = [
            {
                "program_year": 2025,
                "legal_basis": "D.P.C.M. 27 settembre 2023 (Programmazione triennale flussi 2023-2025)",
                "precompilation_dates": "Febbraio 2025 (Portale Servizi ALI Ministero Interno)",
                "click_days": "7 Febbraio 2025 (Subordinato non stagionale per paesi con accordi bilaterali tra cui Egitto)",
                "quotas_total": 165000,
                "quotas_subordinate_non_seasonal": 70000,
                "quotas_seasonal": 89500,
                "eligible_nationalities": "Egitto, Tunisia, Marocco, Albania, Algeria, India, Bangladesh, Filippine, etc. (Accordi di cooperazione migratoria)",
                "occupational_sectors": "Manifatturiero, industria del legno e arredo, edilizia, cantieristica, autotrasporto, telecomunicazioni, turismo-alberghiero",
                "employer_requirements": "Asseverazione rilasciata da Consulente del Lavoro o commercialista; verifica preliminare assenza lavoratori residenti presso CPi (Centro per l'Impiego); congruità economica e rispetto CCNL Legno/Arredamento",
                "required_authorizations": "Nulla Osta al lavoro subordinato (rilasciato dallo Sportello Unico per l'Immigrazione - SUI della Prefettura)",
                "source_url": "https://www.interno.gov.it/it/temi/immigrazione-e-asilo/modalita-dingresso/decreto-flussi",
                "source_name": "Ministero dell'Interno & Ministero del Lavoro e delle Politiche Sociali",
                "notes": (
                    "CRITICAL LEGAL NOTICE: Finding a vacancy is NOT a guarantee of a work visa. "
                    "The Italian employer must initiate the Nulla Osta application on the official Portale Servizi ALI, "
                    "pass labor-market verification at the local Centro per l'Impiego, and obtain quota allocation before a visa can be issued by the Italian Embassy."
                ),
            },
            {
                "program_year": 2024,
                "legal_basis": "D.P.C.M. 27 settembre 2023 - Quote annuali 2024",
                "precompilation_dates": "Gennaio 2024",
                "click_days": "18 e 21 Marzo 2024",
                "quotas_total": 151000,
                "quotas_subordinate_non_seasonal": 61250,
                "quotas_seasonal": 89050,
                "eligible_nationalities": "Paesi con intese di cooperazione (Egitto incluso)",
                "occupational_sectors": "Industria manifatturiera, lavorazione legno/mobili, edilizia, autotrasporto",
                "employer_requirements": "Verifica centro per l'impiego e asseverazione fiscale e contributiva",
                "required_authorizations": "Nulla Osta SUI Prefettura",
                "source_url": "https://www.lavoro.gov.it/",
                "source_name": "Ministero del Lavoro",
                "notes": "Quota window closed. Historical reference preserved.",
            },
        ]
        for p in programs:
            self.upsert_program(p)

    # --------------------------------------------------------------------------
    # Application Tracker Operations
    # --------------------------------------------------------------------------
    def get_applications(self, status: Optional[str] = None) -> List[ItalyJobApplication]:
        with get_session() as session:
            stmt = select(ItalyJobApplication)
            if status and status != "All":
                stmt = stmt.where(ItalyJobApplication.application_status == status)
            stmt = stmt.order_by(desc(ItalyJobApplication.updated_at))
            return list(session.execute(stmt).scalars().all())

    def upsert_application(self, data: Dict[str, Any]) -> ItalyJobApplication:
        app_id = data.get("id")
        job_id = data.get("job_id")
        with get_session() as session:
            existing = None
            if app_id:
                existing = session.execute(select(ItalyJobApplication).where(ItalyJobApplication.id == app_id)).scalars().first()
            elif job_id:
                existing = session.execute(select(ItalyJobApplication).where(ItalyJobApplication.job_id == job_id)).scalars().first()

            if existing:
                for key, val in data.items():
                    if key not in ("id", "created_at") and val is not None:
                        setattr(existing, key, val)
                session.commit()
                session.refresh(existing)
                return existing
            else:
                app_rec = ItalyJobApplication(**data)
                session.add(app_rec)
                session.commit()
                session.refresh(app_rec)
                return app_rec

    def delete_application(self, app_id: int) -> None:
        with get_session() as session:
            stmt = select(ItalyJobApplication).where(ItalyJobApplication.id == app_id)
            app_rec = session.execute(stmt).scalars().first()
            if app_rec:
                session.delete(app_rec)
                session.commit()

    # --------------------------------------------------------------------------
    # Search Runs Audit Log
    # --------------------------------------------------------------------------
    def log_search_run(self, data: Dict[str, Any]) -> ItalySearchRun:
        with get_session() as session:
            run = ItalySearchRun(**data)
            session.add(run)
            session.commit()
            session.refresh(run)
            return run

    def get_recent_search_runs(self, limit: int = 30) -> List[ItalySearchRun]:
        with get_session() as session:
            stmt = select(ItalySearchRun).order_by(desc(ItalySearchRun.created_at)).limit(limit)
            return list(session.execute(stmt).scalars().all())
