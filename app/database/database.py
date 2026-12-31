"""Database engine, session management, and SQLite optimizations."""

from __future__ import annotations

from datetime import datetime
import logging
from typing import Generator
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker, Session
from app.config import config
from app.database.models import Base

logger = logging.getLogger(__name__)

_engine: Engine | None = None
_SessionFactory: sessionmaker[Session] | None = None


@event.listens_for(Engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    """Enable WAL mode, autocheckpoint, and performance optimizations for SQLite connections."""
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA cache_size=-64000")  # 64MB cache
        cursor.execute("PRAGMA wal_autocheckpoint=1000")  # Checkpoint WAL after 1000 pages (~4MB)
        cursor.execute("PRAGMA temp_store=MEMORY")  # Keep temporary tables and sorts in RAM
        cursor.execute("PRAGMA mmap_size=268435456")  # 256MB memory-mapped I/O
    finally:
        cursor.close()


def checkpoint_db() -> None:
    """Run an explicit WAL checkpoint to keep SQLite write-ahead log compact."""
    eng = get_engine()
    if "sqlite" in str(eng.url):
        try:
            from sqlalchemy import text
            with eng.connect() as conn:
                conn.execute(text("PRAGMA wal_checkpoint(TRUNCATE)"))
                conn.execute(text("PRAGMA optimize"))
        except Exception as e:
            logger.debug("Database checkpoint skipped: %s", e)


def get_engine(db_url: str | None = None) -> Engine:
    """Get or create the SQLAlchemy engine."""
    global _engine
    if _engine is None or db_url is not None:
        url = db_url or config.database_url
        logger.info("Initializing database connection: %s", url)
        _engine = create_engine(
            url,
            echo=False,
            future=True,
            connect_args={"check_same_thread": False} if "sqlite" in url else {},
        )
    return _engine


def get_session_factory(engine: Engine | None = None) -> sessionmaker[Session]:
    """Get or create sessionmaker."""
    global _SessionFactory
    eng = engine or get_engine()
    if _SessionFactory is None or engine is not None:
        _SessionFactory = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)
    return _SessionFactory


from contextlib import contextmanager

@contextmanager
def get_session(engine: Engine | None = None) -> Generator[Session, None, None]:
    """Context manager providing a transactional database session."""
    factory = get_session_factory(engine)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_db() -> Generator[Session, None, None]:
    """Contextual session generator."""
    factory = get_session_factory()
    session = factory()
    try:
        yield session
    finally:
        session.close()


def init_db(engine: Engine | None = None) -> None:
    """Initialize tables, indexes, and FTS5 full-text virtual table."""
    eng = engine or get_engine()
    logger.info("Creating database tables if not exist...")
    Base.metadata.create_all(bind=eng)

    # Initialize FTS5 table and triggers for SQLite
    if "sqlite" in str(eng.url):
        try:
            with eng.connect() as conn:
                # Ensure new topic columns exist on topics table
                pragma = conn.exec_driver_sql("PRAGMA table_info(topics);").fetchall()
                existing_cols = [row[1] for row in pragma]
                for col_name, col_type in [
                    ("content_text", "TEXT"),
                    ("video_quality", "VARCHAR(255)"),
                    ("video_specs", "VARCHAR(512)"),
                    ("resolution_width", "INTEGER"),
                    ("resolution_height", "INTEGER"),
                    ("cover_image_url", "VARCHAR(2048)"),
                ]:
                    if col_name not in existing_cols:
                        try:
                            conn.exec_driver_sql(f"ALTER TABLE topics ADD COLUMN {col_name} {col_type};")
                            conn.commit()
                        except Exception as alter_err:
                            logger.debug("Could not alter table topics (%s): %s", col_name, alter_err)

                try:
                    conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS idx_topics_resolution_height ON topics(resolution_height);")
                    conn.commit()
                except Exception:
                    pass

                # Ensure job_listings columns exist
                try:
                    pragma_jobs = conn.exec_driver_sql("PRAGMA table_info(job_listings);").fetchall()
                    existing_job_cols = [row[1] for row in pragma_jobs]
                    if "software_tags" not in existing_job_cols and existing_job_cols:
                        conn.exec_driver_sql("ALTER TABLE job_listings ADD COLUMN software_tags VARCHAR(255);")
                        conn.commit()
                    if "posted_date" not in existing_job_cols and existing_job_cols:
                        conn.exec_driver_sql("ALTER TABLE job_listings ADD COLUMN posted_date DATETIME;")
                        conn.commit()
                        try:
                            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS idx_jobs_posted_date ON job_listings(posted_date);")
                            conn.commit()
                        except Exception:
                            pass
                    if "visa_sponsorship" not in existing_job_cols and existing_job_cols:
                        conn.exec_driver_sql("ALTER TABLE job_listings ADD COLUMN visa_sponsorship BOOLEAN DEFAULT 0;")
                        conn.commit()
                        try:
                            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS idx_jobs_visa_sponsorship ON job_listings(visa_sponsorship);")
                            conn.commit()
                        except Exception:
                            pass
                    if "visa_tags" not in existing_job_cols and existing_job_cols:
                        conn.exec_driver_sql("ALTER TABLE job_listings ADD COLUMN visa_tags VARCHAR(255);")
                        conn.commit()
                except Exception as je:
                    logger.debug("Could not alter table job_listings: %s", je)

                # Backfill posted_date for job_listings
                try:
                    from app.jobs.query_builder import parse_relative_posted_date
                    job_rows = conn.exec_driver_sql(
                        "SELECT id, posted_date_text, created_at FROM job_listings WHERE posted_date IS NULL"
                    ).fetchall()
                    if job_rows:
                        job_updates = []
                        for jid, p_text, c_at in job_rows:
                            dt = parse_relative_posted_date(p_text) if p_text else None
                            if not dt and c_at:
                                if isinstance(c_at, str):
                                    try:
                                        dt = datetime.fromisoformat(c_at.replace("Z", "+00:00"))
                                    except Exception:
                                        dt = None
                                elif isinstance(c_at, datetime):
                                    dt = c_at
                            if dt:
                                dt_str = dt.strftime("%Y-%m-%d %H:%M:%S")
                                job_updates.append((dt_str, jid))
                        if job_updates:
                            conn.exec_driver_sql(
                                "UPDATE job_listings SET posted_date = ? WHERE id = ?",
                                job_updates,
                            )
                            conn.commit()
                            logger.info("Backfilled posted_date for %d job listings.", len(job_updates))
                except Exception as j_backfill_err:
                    logger.debug("Could not backfill job posted_date: %s", j_backfill_err)

                # Backfill resolution columns if topics exist with NULL resolution_height
                try:
                    from app.extractors.resolution import parse_resolution
                    rows = conn.exec_driver_sql(
                        "SELECT id, title, video_quality, video_specs FROM topics WHERE resolution_height IS NULL AND (video_specs IS NOT NULL OR title IS NOT NULL)"
                    ).fetchall()
                    if rows:
                        updates = []
                        for tid, title, vq, vs in rows:
                            _, w, h = parse_resolution(vs, vq, title)
                            if h is not None:
                                updates.append((w, h, tid))
                        if updates:
                            conn.exec_driver_sql(
                                "UPDATE topics SET resolution_width = ?, resolution_height = ? WHERE id = ?",
                                updates,
                            )
                            conn.commit()
                            logger.info("Backfilled video resolution for %d topics.", len(updates))
                except Exception as backfill_err:
                    logger.debug("Could not backfill resolutions: %s", backfill_err)

                # Ensure byte_size column exists on pages table
                pragma_pages = conn.exec_driver_sql("PRAGMA table_info(pages);").fetchall()
                pages_cols = [row[1] for row in pragma_pages]
                if "byte_size" not in pages_cols:
                    try:
                        conn.exec_driver_sql("ALTER TABLE pages ADD COLUMN byte_size INTEGER;")
                        conn.commit()
                    except Exception as alter_pages_err:
                        logger.debug("Could not alter table pages: %s", alter_pages_err)

                # Check if topics_fts needs upgrading for content_text
                fts_info = conn.exec_driver_sql("PRAGMA table_info(topics_fts);").fetchall()
                fts_cols = [row[1] for row in fts_info]
                if fts_cols and "content_text" not in fts_cols:
                    conn.exec_driver_sql("DROP TRIGGER IF EXISTS topics_ai;")
                    conn.exec_driver_sql("DROP TRIGGER IF EXISTS topics_ad;")
                    conn.exec_driver_sql("DROP TRIGGER IF EXISTS topics_au;")
                    conn.exec_driver_sql("DROP TABLE IF EXISTS topics_fts;")
                    conn.commit()

                conn.exec_driver_sql("""
                    CREATE VIRTUAL TABLE IF NOT EXISTS topics_fts USING fts5(
                        title,
                        author,
                        category,
                        content_text,
                        content='topics',
                        content_rowid='id'
                    );
                """)
                conn.exec_driver_sql("""
                    CREATE TRIGGER IF NOT EXISTS topics_ai AFTER INSERT ON topics BEGIN
                        INSERT INTO topics_fts(rowid, title, author, category, content_text)
                        VALUES (new.id, new.title, coalesce(new.author, ''), coalesce(new.category, ''), coalesce(new.content_text, ''));
                    END;
                """)
                conn.exec_driver_sql("""
                    CREATE TRIGGER IF NOT EXISTS topics_ad AFTER DELETE ON topics BEGIN
                        INSERT INTO topics_fts(topics_fts, rowid, title, author, category, content_text)
                        VALUES ('delete', old.id, old.title, coalesce(old.author, ''), coalesce(old.category, ''), coalesce(old.content_text, ''));
                    END;
                """)
                conn.exec_driver_sql("""
                    CREATE TRIGGER IF NOT EXISTS topics_au AFTER UPDATE ON topics BEGIN
                        INSERT INTO topics_fts(topics_fts, rowid, title, author, category, content_text)
                        VALUES ('delete', old.id, old.title, coalesce(old.author, ''), coalesce(old.category, ''), coalesce(old.content_text, ''));
                        INSERT INTO topics_fts(rowid, title, author, category, content_text)
                        VALUES (new.id, new.title, coalesce(new.author, ''), coalesce(new.category, ''), coalesce(new.content_text, ''));
                    END;
                """)
                conn.commit()
            logger.info("SQLite FTS5 full-text search (including content_text) initialized.")
        except Exception as e:
            logger.warning("FTS5 full-text initialization skipped: %s", e)

    logger.info("Database schema initialized successfully.")
