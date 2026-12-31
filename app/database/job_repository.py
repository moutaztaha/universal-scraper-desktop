"""Repository for JobListing database CRUD and queries."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy import select, func, or_, and_, desc, delete
from app.database.database import get_session
from app.database.models import JobListing


class JobRepository:
    """Provides high-level database operations for JobListing entities."""

    def upsert_job(self, data: Dict[str, Any]) -> Tuple[JobListing, bool]:
        """Insert or update a job by unique job_key. Returns (job, created_bool)."""
        job_key = data.get("job_key")
        if not job_key:
            raise ValueError("job_key is required for upserting a JobListing.")

        with get_session() as session:
            stmt = select(JobListing).where(JobListing.job_key == job_key)
            existing = session.execute(stmt).scalars().first()

            if existing:
                # Update non-destructive fields
                for key, val in data.items():
                    if key in ("id", "created_at", "status", "notes"):
                        continue
                    if val is not None:
                        setattr(existing, key, val)
                session.commit()
                session.refresh(existing)
                return existing, False
            else:
                new_job = JobListing(**data)
                session.add(new_job)
                session.commit()
                session.refresh(new_job)
                return new_job, True

    def get_by_id(self, job_id: int) -> Optional[JobListing]:
        with get_session() as session:
            stmt = select(JobListing).where(JobListing.id == job_id)
            return session.execute(stmt).scalars().first()

    def update_status(self, job_id: int, status: str) -> None:
        with get_session() as session:
            stmt = select(JobListing).where(JobListing.id == job_id)
            job = session.execute(stmt).scalars().first()
            if job:
                job.status = status
                session.commit()

    def update_notes(self, job_id: int, notes: str) -> None:
        with get_session() as session:
            stmt = select(JobListing).where(JobListing.id == job_id)
            job = session.execute(stmt).scalars().first()
            if job:
                job.notes = notes
                session.commit()

    def delete_job(self, job_id: int) -> None:
        with get_session() as session:
            stmt = select(JobListing).where(JobListing.id == job_id)
            job = session.execute(stmt).scalars().first()
            if job:
                session.delete(job)
                session.commit()

    def delete_jobs(self, job_ids: List[int]) -> int:
        """Delete multiple jobs by their IDs. Returns count of deleted jobs."""
        if not job_ids:
            return 0
        with get_session() as session:
            stmt = delete(JobListing).where(JobListing.id.in_(job_ids))
            res = session.execute(stmt)
            session.commit()
            return res.rowcount

    def clear_all_jobs(self) -> int:
        """Delete all jobs from the database. Returns count of deleted jobs."""
        with get_session() as session:
            stmt = delete(JobListing)
            res = session.execute(stmt)
            session.commit()
            return res.rowcount

    def query_jobs(
        self,
        continent: Optional[str] = None,
        country: Optional[str] = None,
        role: Optional[str] = None,
        industry: Optional[str] = None,
        software: Optional[str] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
        date_range: Optional[str] = None,
        visa_only: bool = False,
        portal: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> List[JobListing]:
        with get_session() as session:
            stmt = select(JobListing)

            conditions = []
            if continent and continent != "All Continents":
                conditions.append(JobListing.continent == continent)
            if country and country != "All Countries":
                conditions.append(JobListing.country == country)
            if role and role != "All Roles":
                conditions.append(JobListing.role_category == role)
            if industry and industry != "All Industries":
                conditions.append(JobListing.industry_tags.like(f"%{industry}%"))
            if software and software != "All Software":
                if software in ("Polyboard", "Polyboard 3D", "Polyboard 3D ⭐"):
                    conditions.append(JobListing.software_tags.ilike("%Polyboard%"))
                elif software in ("Vectric Aspire", "Aspire", "Vectric Aspire ⭐"):
                    conditions.append(
                        or_(
                            JobListing.software_tags.ilike("%Aspire%"),
                            JobListing.software_tags.ilike("%Vectric%"),
                        )
                    )
                elif software in ("Polyboard or Aspire", "Polyboard or Aspire ⭐"):
                    conditions.append(
                        or_(
                            JobListing.software_tags.ilike("%Polyboard%"),
                            JobListing.software_tags.ilike("%Aspire%"),
                            JobListing.software_tags.ilike("%Vectric%"),
                        )
                    )
                elif software == "Any CAD/CAM Software":
                    conditions.append(JobListing.software_tags.isnot(None))
                else:
                    conditions.append(JobListing.software_tags.ilike(f"%{software}%"))
            if status and status != "All Statuses":
                conditions.append(JobListing.status == status)
            if visa_only:
                conditions.append(JobListing.visa_sponsorship.is_(True))
            if portal and portal not in ("All Portals", "Any Portal", "All Sites"):
                if "jobleads" in portal.lower():
                    conditions.append(JobListing.source_domain.ilike("%jobleads%"))
                elif "indeed" in portal.lower():
                    conditions.append(JobListing.source_domain.ilike("%indeed%"))
                else:
                    conditions.append(JobListing.source_domain.ilike(f"%{portal}%"))

            if date_range and date_range != "All Dates" and date_range != "Anytime":
                now = datetime.utcnow()
                cutoff = None
                dr = date_range.strip().lower()
                if "today" in dr or dr in ("1d", "1", "24h"):
                    cutoff = now - timedelta(days=1)
                elif "7" in dr or "week" in dr:
                    cutoff = now - timedelta(days=7)
                elif "14" in dr:
                    cutoff = now - timedelta(days=14)
                elif "30" in dr or "month" in dr:
                    cutoff = now - timedelta(days=30)

                if cutoff is not None:
                    conditions.append(
                        or_(
                            JobListing.posted_date >= cutoff,
                            and_(JobListing.posted_date.is_(None), JobListing.created_at >= cutoff),
                        )
                    )

            if search:
                pattern = f"%{search.strip()}%"
                conditions.append(
                    or_(
                        JobListing.title.ilike(pattern),
                        JobListing.company.ilike(pattern),
                        JobListing.location.ilike(pattern),
                        JobListing.description.ilike(pattern),
                    )
                )

            if conditions:
                stmt = stmt.where(and_(*conditions))

            stmt = (
                stmt.order_by(
                    desc(func.coalesce(JobListing.posted_date, JobListing.created_at)),
                    desc(JobListing.id),
                )
                .limit(limit)
                .offset(offset)
            )
            return list(session.execute(stmt).scalars().all())

    def count_jobs(
        self,
        continent: Optional[str] = None,
        country: Optional[str] = None,
        role: Optional[str] = None,
        industry: Optional[str] = None,
        software: Optional[str] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
        date_range: Optional[str] = None,
        visa_only: bool = False,
        portal: Optional[str] = None,
    ) -> int:
        with get_session() as session:
            stmt = select(func.count(JobListing.id))

            conditions = []
            if continent and continent != "All Continents":
                conditions.append(JobListing.continent == continent)
            if country and country != "All Countries":
                conditions.append(JobListing.country == country)
            if role and role != "All Roles":
                conditions.append(JobListing.role_category == role)
            if industry and industry != "All Industries":
                conditions.append(JobListing.industry_tags.like(f"%{industry}%"))
            if software and software != "All Software":
                if software in ("Polyboard", "Polyboard 3D", "Polyboard 3D ⭐"):
                    conditions.append(JobListing.software_tags.ilike("%Polyboard%"))
                elif software in ("Vectric Aspire", "Aspire", "Vectric Aspire ⭐"):
                    conditions.append(
                        or_(
                            JobListing.software_tags.ilike("%Aspire%"),
                            JobListing.software_tags.ilike("%Vectric%"),
                        )
                    )
                elif software in ("Polyboard or Aspire", "Polyboard or Aspire ⭐"):
                    conditions.append(
                        or_(
                            JobListing.software_tags.ilike("%Polyboard%"),
                            JobListing.software_tags.ilike("%Aspire%"),
                            JobListing.software_tags.ilike("%Vectric%"),
                        )
                    )
                elif software == "Any CAD/CAM Software":
                    conditions.append(JobListing.software_tags.isnot(None))
                else:
                    conditions.append(JobListing.software_tags.ilike(f"%{software}%"))
            if status and status != "All Statuses":
                conditions.append(JobListing.status == status)
            if visa_only:
                conditions.append(JobListing.visa_sponsorship.is_(True))
            if portal and portal not in ("All Portals", "Any Portal", "All Sites"):
                if "jobleads" in portal.lower():
                    conditions.append(JobListing.source_domain.ilike("%jobleads%"))
                elif "indeed" in portal.lower():
                    conditions.append(JobListing.source_domain.ilike("%indeed%"))
                else:
                    conditions.append(JobListing.source_domain.ilike(f"%{portal}%"))

            if date_range and date_range != "All Dates" and date_range != "Anytime":
                now = datetime.utcnow()
                cutoff = None
                dr = date_range.strip().lower()
                if "today" in dr or dr in ("1d", "1", "24h"):
                    cutoff = now - timedelta(days=1)
                elif "7" in dr or "week" in dr:
                    cutoff = now - timedelta(days=7)
                elif "14" in dr:
                    cutoff = now - timedelta(days=14)
                elif "30" in dr or "month" in dr:
                    cutoff = now - timedelta(days=30)

                if cutoff is not None:
                    conditions.append(
                        or_(
                            JobListing.posted_date >= cutoff,
                            and_(JobListing.posted_date.is_(None), JobListing.created_at >= cutoff),
                        )
                    )

            if search:
                pattern = f"%{search.strip()}%"
                conditions.append(
                    or_(
                        JobListing.title.ilike(pattern),
                        JobListing.company.ilike(pattern),
                        JobListing.location.ilike(pattern),
                        JobListing.description.ilike(pattern),
                    )
                )

            if conditions:
                stmt = stmt.where(and_(*conditions))

            return session.execute(stmt).scalar() or 0

    def get_stats(self) -> Dict[str, int]:
        with get_session() as session:
            total = session.execute(select(func.count(JobListing.id))).scalar() or 0
            saved = session.execute(select(func.count(JobListing.id)).where(JobListing.status == "SAVED")).scalar() or 0
            applied = session.execute(select(func.count(JobListing.id)).where(JobListing.status == "APPLIED")).scalar() or 0
            interview = session.execute(select(func.count(JobListing.id)).where(JobListing.status == "INTERVIEWING")).scalar() or 0
            offered = session.execute(select(func.count(JobListing.id)).where(JobListing.status == "OFFERED")).scalar() or 0

            return {
                "total": total,
                "saved": saved,
                "applied": applied,
                "interview": interview,
                "offered": offered,
            }
