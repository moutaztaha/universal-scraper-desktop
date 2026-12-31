"""Repository layer for database operations, upserts, and search queries."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import List, Optional, Tuple
from sqlalchemy import select, update, func, desc, asc, or_, and_, text, distinct
from sqlalchemy.orm import Session, selectinload
from app.database.models import Website, CrawlJob, Page, Topic, Image, CrawlError

logger = logging.getLogger(__name__)


class Repository:
    """Encapsulates all database operations with transactional integrity."""

    def __init__(self, session: Session):
        self.session = session

    # ----------------- Website -----------------
    def get_or_create_website(self, domain: str, base_url: str, name: Optional[str] = None, profile_name: Optional[str] = None) -> Website:
        stmt = select(Website).where(Website.domain == domain)
        site = self.session.execute(stmt).scalar_one_or_none()
        if site is None:
            site = Website(
                domain=domain,
                base_url=base_url,
                name=name or domain,
                profile_name=profile_name,
                created_at=datetime.utcnow(),
                updated_at=datetime.utcnow(),
            )
            self.session.add(site)
            self.session.commit()
            self.session.refresh(site)
        else:
            if profile_name and site.profile_name != profile_name:
                site.profile_name = profile_name
                site.updated_at = datetime.utcnow()
                self.session.commit()
        return site

    def list_websites(self) -> List[Website]:
        return list(self.session.execute(select(Website).order_by(Website.name)).scalars().all())

    def list_categories(self, website_id: Optional[int] = None) -> List[str]:
        stmt = select(distinct(Topic.category)).where(Topic.category.isnot(None), Topic.category != "")
        if website_id:
            stmt = stmt.where(Topic.website_id == website_id)
        return [c for c in self.session.execute(stmt.order_by(Topic.category)).scalars().all() if c]

    # ----------------- Crawl Job -----------------
    def create_job(self, website_id: int, start_url: str) -> CrawlJob:
        job = CrawlJob(
            website_id=website_id,
            start_url=start_url,
            status="RUNNING",
            stage="INDEX",
            started_at=datetime.utcnow(),
        )
        self.session.add(job)
        self.session.commit()
        self.session.refresh(job)
        return job

    def update_job_status(self, job_id: int, status: str, stage: Optional[str] = None) -> None:
        job = self.session.get(CrawlJob, job_id)
        if job:
            job.status = status
            if stage:
                job.stage = stage
            if status in ("COMPLETED", "FAILED", "CANCELLED"):
                job.finished_at = datetime.utcnow()
            self.session.commit()

    def update_job_progress(
        self,
        job_id: int,
        pages_discovered: Optional[int] = None,
        pages_processed: Optional[int] = None,
        topics_discovered: Optional[int] = None,
        topics_processed: Optional[int] = None,
        images_downloaded: Optional[int] = None,
        errors_count: Optional[int] = None,
    ) -> None:
        job = self.session.get(CrawlJob, job_id)
        if job:
            if pages_discovered is not None:
                job.pages_discovered = pages_discovered
            if pages_processed is not None:
                job.pages_processed = pages_processed
            if topics_discovered is not None:
                job.topics_discovered = topics_discovered
            if topics_processed is not None:
                job.topics_processed = topics_processed
            if images_downloaded is not None:
                job.images_downloaded = images_downloaded
            if errors_count is not None:
                job.errors_count = errors_count
            self.session.commit()

    def update_job_checkpoint(self, job_id: int, checkpoint_path: str) -> None:
        job = self.session.get(CrawlJob, job_id)
        if job:
            job.checkpoint_location = checkpoint_path
            self.session.commit()

    def get_job(self, job_id: int) -> Optional[CrawlJob]:
        return self.session.get(CrawlJob, job_id)

    def list_jobs(self, limit: int = 50) -> List[CrawlJob]:
        return list(self.session.execute(select(CrawlJob).order_by(desc(CrawlJob.id)).limit(limit)).scalars().all())

    # ----------------- Pages Persistence -----------------
    def record_page(
        self,
        url: str,
        website_id: Optional[int] = None,
        job_id: Optional[int] = None,
        canonical_url: Optional[str] = None,
        page_type: str = "listing",
        http_status: Optional[int] = None,
        content_hash: Optional[str] = None,
        byte_size: Optional[int] = None,
        status: str = "SUCCESS",
        error_message: Optional[str] = None,
    ) -> Page:
        """Persist or update page crawl record with HTTP status, content hash, and byte size."""
        from app.extractors.links import canonicalize_url
        clean_canonical = canonical_url or canonicalize_url(url)

        if website_id is None and job_id is not None:
            job = self.get_job(job_id)
            if job:
                website_id = job.website_id

        if website_id is None:
            from urllib.parse import urlparse
            domain = urlparse(url).netloc or "unknown"
            site = self.get_or_create_website(domain, url)
            website_id = site.id

        # Accurate status resolution: 2xx/3xx is SUCCESS, 4xx/5xx or unreached is FAILED
        if http_status is not None:
            resolved_status = "SUCCESS" if 200 <= http_status < 400 else "FAILED"
        else:
            resolved_status = "FAILED" if error_message else status

        stmt = select(Page).where(Page.website_id == website_id, Page.canonical_url == clean_canonical)
        page = self.session.execute(stmt).scalar_one_or_none()
        now = datetime.utcnow()
        if page is None:
            page = Page(
                website_id=website_id,
                url=url,
                canonical_url=clean_canonical,
                page_type=page_type,
                http_status=http_status,
                content_hash=content_hash,
                byte_size=byte_size,
                scraped_at=now,
                status=resolved_status,
                error_message=error_message,
            )
            self.session.add(page)
        else:
            page.url = url
            page.page_type = page_type
            page.http_status = http_status
            if content_hash:
                page.content_hash = content_hash
            if byte_size is not None:
                page.byte_size = byte_size
            page.scraped_at = now
            page.status = resolved_status
            page.error_message = error_message

        self.session.commit()
        self.session.refresh(page)
        return page

    # ----------------- Topic Upsert & Query -----------------
    def upsert_topic(
        self,
        website_id: int,
        canonical_url: str,
        title: str,
        url: str,
        external_id: Optional[str] = None,
        category: Optional[str] = None,
        author: Optional[str] = None,
        torrent_size_text: Optional[str] = None,
        torrent_size_bytes: Optional[int] = None,
        content_hash: Optional[str] = None,
        content_text: Optional[str] = None,
        video_quality: Optional[str] = None,
        video_specs: Optional[str] = None,
        resolution_width: Optional[int] = None,
        resolution_height: Optional[int] = None,
        cover_image_url: Optional[str] = None,
        status: str = "INDEXED",
        created_at_site: Optional[datetime] = None,
        updated_at_site: Optional[datetime] = None,
    ) -> Topic:
        """Upsert topic ensuring idempotent crawls and preserving last-known-good metadata."""
        if resolution_height is None and (video_specs or video_quality or title):
            from app.extractors.resolution import parse_resolution
            _, r_w, r_h = parse_resolution(video_specs, video_quality, title)
            if r_h is not None:
                resolution_width = r_w
                resolution_height = r_h

        stmt = select(Topic).where(
            and_(
                Topic.website_id == website_id,
                or_(
                    Topic.canonical_url == canonical_url,
                    (Topic.external_id == external_id) if external_id else False,
                ),
            )
        )
        topic = self.session.execute(stmt).scalar_one_or_none()

        now = datetime.utcnow()
        if topic is None:
            topic = Topic(
                website_id=website_id,
                canonical_url=canonical_url,
                url=url,
                external_id=external_id,
                title=title,
                category=category,
                author=author,
                torrent_size_text=torrent_size_text,
                torrent_size_bytes=torrent_size_bytes,
                content_hash=content_hash,
                content_text=content_text,
                video_quality=video_quality,
                video_specs=video_specs,
                resolution_width=resolution_width,
                resolution_height=resolution_height,
                cover_image_url=cover_image_url,
                status=status,
                created_at_site=created_at_site,
                updated_at_site=updated_at_site,
                first_seen=now,
                last_seen=now,
                scraped_at=now if status == "ENRICHED" else None,
            )
            self.session.add(topic)
        else:
            topic.last_seen = now
            if url:
                topic.url = url
            if external_id:
                topic.external_id = external_id
            if title:
                topic.title = title
            if category:
                topic.category = category
            if author:
                topic.author = author
            if torrent_size_bytes is not None:
                topic.torrent_size_bytes = torrent_size_bytes
                topic.torrent_size_text = torrent_size_text
            if content_hash:
                topic.content_hash = content_hash
            if content_text:
                topic.content_text = content_text
            if video_quality:
                topic.video_quality = video_quality
            if video_specs:
                topic.video_specs = video_specs
            if resolution_width is not None:
                topic.resolution_width = resolution_width
            if resolution_height is not None:
                topic.resolution_height = resolution_height
            if cover_image_url:
                topic.cover_image_url = cover_image_url
            if status == "ENRICHED":
                topic.status = status
                topic.scraped_at = now
            elif status == "FAILED":
                topic.status = status
            if created_at_site:
                topic.created_at_site = created_at_site
            if updated_at_site:
                topic.updated_at_site = updated_at_site

        self.session.commit()
        self.session.refresh(topic)
        return topic

    def mark_topic_failed(self, topic_id: int, error_message: str) -> Optional[Topic]:
        """Transition topic status to FAILED and update last_seen timestamp."""
        topic = self.session.get(Topic, topic_id)
        if topic:
            topic.status = "FAILED"
            topic.last_seen = datetime.utcnow()
            self.session.commit()
            self.session.refresh(topic)
        return topic

    def get_topic(self, topic_id: int) -> Optional[Topic]:
        stmt = select(Topic).where(Topic.id == topic_id).options(selectinload(Topic.images))
        return self.session.execute(stmt).scalar_one_or_none()

    def get_topic_by_url(self, website_id: int, canonical_url: str) -> Optional[Topic]:
        stmt = select(Topic).where(Topic.website_id == website_id, Topic.canonical_url == canonical_url)
        return self.session.execute(stmt).scalar_one_or_none()

    def query_topics(
        self,
        website_id: Optional[int] = None,
        query: Optional[str] = None,
        category: Optional[str] = None,
        min_size_bytes: Optional[int] = None,
        max_size_bytes: Optional[int] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        min_images: Optional[int] = None,
        status: Optional[str | List[str]] = None,
        resolution_tier: Optional[str] = None,
        sort_by: str = "torrent_size_bytes",
        sort_asc: bool = False,
        offset: int = 0,
        limit: int = 50,
    ) -> Tuple[List[Topic], int]:
        """Search and filter topics with FTS5 full-text support and pagination."""
        filters = []
        if website_id:
            filters.append(Topic.website_id == website_id)

        if query:
            clean_q = query.strip()
            fts_matched_ids = None
            try:
                # Format FTS5 query: if not quoted exact phrase, support prefix searching e.g. "anim*"
                if not (clean_q.startswith('"') and clean_q.endswith('"')):
                    words = [w for w in clean_q.split() if w.isalnum()]
                    fts_query = " ".join(f"{w}*" for w in words) if words else clean_q
                else:
                    fts_query = clean_q

                fts_res = self.session.execute(
                    text("SELECT rowid FROM topics_fts WHERE topics_fts MATCH :match_term"),
                    {"match_term": fts_query},
                ).scalars().all()
                fts_matched_ids = list(fts_res)
            except Exception:
                fts_matched_ids = None

            if fts_matched_ids is not None:
                filters.append(Topic.id.in_(fts_matched_ids))
            else:
                q_clean = f"%{clean_q}%"
                filters.append(or_(
                    Topic.title.ilike(q_clean),
                    Topic.author.ilike(q_clean),
                    Topic.category.ilike(q_clean),
                    Topic.content_text.ilike(q_clean),
                ))

        if category:
            filters.append(Topic.category == category)
        if min_size_bytes is not None:
            filters.append(Topic.torrent_size_bytes >= min_size_bytes)
        if max_size_bytes is not None:
            filters.append(Topic.torrent_size_bytes <= max_size_bytes)
        if date_from:
            filters.append(Topic.created_at_site >= date_from)
        if date_to:
            filters.append(Topic.created_at_site <= date_to)
        if min_images is not None and min_images > 0:
            filters.append(Topic.images.any())
        if status:
            if isinstance(status, list):
                filters.append(Topic.status.in_(status))
            else:
                filters.append(Topic.status == status)

        if resolution_tier:
            tier_upper = resolution_tier.upper()
            if "HD" in tier_upper or "720" in tier_upper:
                filters.append(Topic.resolution_height >= 720)
            elif "576" in tier_upper or "540" in tier_upper:
                filters.append(and_(Topic.resolution_height >= 500, Topic.resolution_height < 720))
            elif "480" in tier_upper:
                filters.append(and_(Topic.resolution_height >= 400, Topic.resolution_height < 500))
            elif "LOW" in tier_upper:
                filters.append(and_(Topic.resolution_height > 0, Topic.resolution_height < 400))
            elif "UNKNOWN" in tier_upper:
                filters.append(or_(Topic.resolution_height.is_(None), Topic.resolution_height == 0))

        # Count total
        where_clause = and_(*filters) if filters else True
        count_stmt = select(func.count(Topic.id)).where(where_clause)
        total = self.session.execute(count_stmt).scalar() or 0

        # Sort order
        if sort_by in ("resolution", "resolution_height"):
            if sort_asc:
                order_clause = asc(Topic.resolution_height).nulls_last()
            else:
                order_clause = desc(Topic.resolution_height).nulls_last()
        elif sort_by == "torrent_size_bytes":
            order_clause = asc(Topic.torrent_size_bytes).nulls_last() if sort_asc else desc(Topic.torrent_size_bytes).nulls_last()
        else:
            sort_col = getattr(Topic, sort_by, Topic.torrent_size_bytes)
            order_clause = asc(sort_col).nulls_last() if sort_asc else desc(sort_col).nulls_last()

        # Fetch page with eager loaded images
        query_stmt = (
            select(Topic)
            .where(where_clause)
            .order_by(order_clause, desc(Topic.id))
            .offset(offset)
            .limit(limit)
            .options(selectinload(Topic.images))
        )
        topics = list(self.session.execute(query_stmt).scalars().all())
        return topics, total

    # ----------------- Images -----------------
    def find_image_by_hash(self, sha256: str) -> Optional[Image]:
        """Find an existing image record by its SHA-256 content hash across all topics."""
        if not sha256:
            return None
        stmt = select(Image).where(Image.sha256 == sha256).limit(1)
        return self.session.execute(stmt).scalar_one_or_none()

    def upsert_image(
        self,
        topic_id: int,
        source_url: str,
        local_path: Optional[str] = None,
        thumbnail_path: Optional[str] = None,
        filename: Optional[str] = None,
        mime_type: Optional[str] = None,
        width: Optional[int] = None,
        height: Optional[int] = None,
        file_size: Optional[int] = None,
        sha256: Optional[str] = None,
        download_status: str = "PENDING",
    ) -> Image:
        stmt = select(Image).where(Image.topic_id == topic_id, Image.source_url == source_url)
        img = self.session.execute(stmt).scalar_one_or_none()
        if img is None:
            img = Image(
                topic_id=topic_id,
                source_url=source_url,
                local_path=local_path,
                thumbnail_path=thumbnail_path,
                filename=filename,
                mime_type=mime_type,
                width=width,
                height=height,
                file_size=file_size,
                sha256=sha256,
                download_status=download_status,
            )
            self.session.add(img)
        else:
            if local_path:
                img.local_path = local_path
            if thumbnail_path:
                img.thumbnail_path = thumbnail_path
            if filename:
                img.filename = filename
            if mime_type:
                img.mime_type = mime_type
            if width:
                img.width = width
            if height:
                img.height = height
            if file_size:
                img.file_size = file_size
            if sha256:
                img.sha256 = sha256
            img.download_status = download_status

        self.session.commit()
        self.session.refresh(img)
        return img

    # ----------------- Errors -----------------
    def log_error(self, job_id: int, url: str, stage: str, error_type: str, message: str) -> CrawlError:
        err = CrawlError(
            crawl_job_id=job_id,
            url=url,
            stage=stage,
            error_type=error_type,
            message=message,
            created_at=datetime.utcnow(),
        )
        self.session.add(err)
        # also increment error count on job
        job = self.session.get(CrawlJob, job_id)
        if job:
            job.errors_count += 1
        self.session.commit()
        return err

    def list_errors(self, job_id: Optional[int] = None, limit: int = 100) -> List[CrawlError]:
        stmt = select(CrawlError)
        if job_id:
            stmt = stmt.where(CrawlError.crawl_job_id == job_id)
        stmt = stmt.order_by(desc(CrawlError.id)).limit(limit)
        return list(self.session.execute(stmt).scalars().all())

    # ----------------- Aggregates & Quality Metrics -----------------
    def get_data_quality_metrics(self, website_id: Optional[int] = None) -> dict:
        """Calculate detailed extraction data quality metrics and completeness percentages."""
        topic_filter = [Topic.website_id == website_id] if website_id else []
        total_topics = self.session.execute(select(func.count(Topic.id)).where(and_(*topic_filter) if topic_filter else True)).scalar() or 0

        if total_topics == 0:
            return {
                "total_topics": 0,
                "title_pct": 0.0,
                "size_pct": 0.0,
                "content_pct": 0.0,
                "image_pct": 0.0,
                "enriched_pct": 0.0,
                "failed_pct": 0.0,
                "failed_topics": 0,
                "enriched_topics": 0,
                "total_images": 0,
                "deduplicated_images": 0,
                "failed_images": 0,
            }

        with_title = self.session.execute(
            select(func.count(Topic.id)).where(
                and_(Topic.title.isnot(None), func.length(Topic.title) > 0, *topic_filter)
            )
        ).scalar() or 0

        with_size = self.session.execute(
            select(func.count(Topic.id)).where(
                and_(Topic.torrent_size_bytes.isnot(None), Topic.torrent_size_bytes > 0, *topic_filter)
            )
        ).scalar() or 0

        with_content = self.session.execute(
            select(func.count(Topic.id)).where(
                and_(Topic.content_text.isnot(None), func.length(Topic.content_text) > 0, *topic_filter)
            )
        ).scalar() or 0

        enriched_topics = self.session.execute(
            select(func.count(Topic.id)).where(
                and_(Topic.status == "ENRICHED", *topic_filter)
            )
        ).scalar() or 0

        failed_topics = self.session.execute(
            select(func.count(Topic.id)).where(
                and_(Topic.status == "FAILED", *topic_filter)
            )
        ).scalar() or 0

        with_images = self.session.execute(
            select(func.count(func.distinct(Image.topic_id)))
        ).scalar() or 0

        total_images = self.session.execute(select(func.count(Image.id))).scalar() or 0
        dedup_images = self.session.execute(select(func.count(Image.id)).where(Image.download_status == "DEDUPLICATED")).scalar() or 0
        failed_images = self.session.execute(select(func.count(Image.id)).where(Image.download_status == "FAILED")).scalar() or 0

        return {
            "total_topics": total_topics,
            "title_pct": round((with_title / total_topics) * 100, 1),
            "title_completeness_pct": round((with_title / total_topics) * 100, 1),
            "size_pct": round((with_size / total_topics) * 100, 1),
            "size_completeness_pct": round((with_size / total_topics) * 100, 1),
            "content_pct": round((with_content / total_topics) * 100, 1),
            "content_completeness_pct": round((with_content / total_topics) * 100, 1),
            "image_pct": round((with_images / total_topics) * 100, 1),
            "images_completeness_pct": round((with_images / total_topics) * 100, 1),
            "enriched_pct": round((enriched_topics / total_topics) * 100, 1),
            "failed_pct": round((failed_topics / total_topics) * 100, 1),
            "failed_topics": failed_topics,
            "failed_topics_count": failed_topics,
            "enriched_topics": enriched_topics,
            "total_images": total_images,
            "deduplicated_images": dedup_images,
            "failed_images": failed_images,
        }

    def get_stats(self) -> dict:
        total_websites = self.session.execute(select(func.count(Website.id))).scalar() or 0
        total_topics = self.session.execute(select(func.count(Topic.id))).scalar() or 0
        total_images = self.session.execute(select(func.count(Image.id))).scalar() or 0
        total_errors = self.session.execute(select(func.count(CrawlError.id))).scalar() or 0
        enriched_topics = self.session.execute(select(func.count(Topic.id)).where(Topic.status == "ENRICHED")).scalar() or 0

        return {
            "total_websites": total_websites,
            "total_topics": total_topics,
            "total_images": total_images,
            "total_errors": total_errors,
            "enriched_topics": enriched_topics,
        }
