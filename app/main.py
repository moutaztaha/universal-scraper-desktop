"""Application entry point supporting desktop GUI (PySide6) and CLI automation."""

from __future__ import annotations

import argparse
import sys
import logging
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPalette, QColor
from PySide6.QtCore import Qt

from app.config import config
from app.logging_conf import setup_logging
from app.database.database import init_db, get_session_factory
from app.database.repository import Repository
from app.profiles.loader import ProfileLoader
from app.crawler.job_manager import job_manager
from app.services.export_service import ExportService
from app.gui.main_window import MainWindow

logger = logging.getLogger(__name__)


def apply_dark_theme(app: QApplication) -> None:
    """Apply modern dark theme palette to Qt application."""
    app.setStyle("Fusion")
    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(26, 26, 26))
    palette.setColor(QPalette.WindowText, QColor(240, 240, 240))
    palette.setColor(QPalette.Base, QColor(18, 18, 18))
    palette.setColor(QPalette.AlternateBase, QColor(26, 26, 26))
    palette.setColor(QPalette.ToolTipBase, QColor(240, 240, 240))
    palette.setColor(QPalette.ToolTipText, QColor(240, 240, 240))
    palette.setColor(QPalette.Text, QColor(240, 240, 240))
    palette.setColor(QPalette.Button, QColor(36, 36, 36))
    palette.setColor(QPalette.ButtonText, QColor(240, 240, 240))
    palette.setColor(QPalette.BrightText, Qt.red)
    palette.setColor(QPalette.Link, QColor(0, 188, 212))
    palette.setColor(QPalette.Highlight, QColor(0, 188, 212))
    palette.setColor(QPalette.HighlightedText, Qt.black)
    app.setPalette(palette)


def run_cli(args: argparse.Namespace) -> None:
    """Execute command-line automation requests."""
    setup_logging(level="INFO")
    init_db()
    loader = ProfileLoader()
    loader.load_all_profiles()

    if args.command == "list-jobs":
        session_factory = get_session_factory()
        with session_factory() as session:
            repo = Repository(session)
            jobs = repo.list_jobs(limit=20)
            print("\n=== Recent Crawl Jobs ===")
            print(f"{'ID':<6} {'Status':<12} {'Stage':<10} {'Pages':<8} {'Topics':<10} {'Errors':<6} {'Start URL'}")
            print("-" * 80)
            for j in jobs:
                print(f"{j.id:<6} {j.status:<12} {j.stage:<10} {j.pages_processed:<8} {j.topics_processed:<10} {j.errors_count:<6} {j.start_url[:40]}")
        return

    if args.command == "test":
        url = args.url
        profile_name = args.profile or "SampleForum"
        profile = loader.get_profile(profile_name)
        if not profile:
            print(f"Error: Profile '{profile_name}' not found.")
            return

        from app.adapters.generic import GenericProfileAdapter
        from app.crawler.engine import CrawlerEngine
        adapter = GenericProfileAdapter(profile)
        engine = CrawlerEngine(adapter=adapter, profile=profile, job_id=0, log_cb=print)
        print(f"\nTesting listing extraction on {url} using profile '{profile.name}'...")
        res = engine.test_listing_sample(url)
        print(f"\nResults:")
        print(f"Topics found: {res.get('topics_count', 0)}")
        print(f"Next page: {res.get('next_page_url')}")
        for i, t in enumerate(res.get("sample_topics", []), 1):
            print(f"  {i}. {t.get('title')} | Size: {t.get('torrent_size_text')} | ID: {t.get('external_id')}")
        return

    if args.command == "resume":
        job_id = args.job_id
        print(f"Attempting to resume job #{job_id} from saved checkpoint...")
        started = job_manager.resume_job_from_disk(
            job_id=job_id,
            progress_cb=lambda e: print(f"[{e.status}] Stage: {e.stage} | Pages: {e.pages_processed} | Topics: {e.topics_processed}/{e.topics_discovered}"),
            log_cb=print,
        )
        if not started:
            print(f"Error: Could not resume job #{job_id}. Verify that checkpoint file and job record exist.")
            return

        print(f"Job #{job_id} resumed. Waiting for completion...")
        import time
        while job_manager.is_job_running(job_id):
            time.sleep(1.0)
        print(f"Resumed job #{job_id} completed.")
        return

    if args.command == "crawl":
        url = args.url
        profile_name = args.profile or "SampleForum"
        profile = loader.get_profile(profile_name)
        if not profile:
            print(f"Error: Profile '{profile_name}' not found.")
            return

        pages_limit = None if args.pages <= 0 else args.pages
        print(f"Starting crawl for {url} (Profile: {profile.name}, Mode: {args.mode}, Max Pages: {pages_limit or 'Unlimited'})...")
        job_id = job_manager.start_crawl(
            start_url=url,
            profile=profile,
            max_pages=pages_limit,
            update_existing=args.update_existing,
            mode=args.mode,
            progress_cb=lambda e: print(f"[{e.status}] Stage: {e.stage} | Pages: {e.pages_processed} | Topics: {e.topics_discovered} (Enriched: {e.topics_processed})"),
            log_cb=print,
        )
        print(f"Job launched as ID #{job_id}. Running in background thread.")
        # Wait for completion in CLI mode
        import time
        while job_manager.is_job_running(job_id):
            time.sleep(1.0)
        print(f"Crawl job #{job_id} finished.")
        return

    if args.command == "export":
        exporter = ExportService()
        path = exporter.export_topics(output_format=args.format or "csv")
        print(f"Exported topics successfully to:\n{path}")
        return


def main() -> None:
    """Main execution function."""
    parser = argparse.ArgumentParser(description="UniversalScraper — Extensible Web Archiver")
    subparsers = parser.add_subparsers(dest="command", help="CLI commands")

    # test
    cmd_test = subparsers.add_parser("test", help="Test listing page extraction")
    cmd_test.add_argument("url", help="Target listing URL")
    cmd_test.add_argument("--profile", default="SampleForum", help="Profile name")

    # crawl
    cmd_crawl = subparsers.add_parser("crawl", help="Start crawl job")
    cmd_crawl.add_argument("url", help="Target URL")
    cmd_crawl.add_argument("--profile", default="SampleForum", help="Profile name")
    cmd_crawl.add_argument("--pages", type=int, default=0, help="Max pages limit (0 for unlimited)")
    cmd_crawl.add_argument("--mode", choices=["all", "index", "enrich", "retry", "update"], default="all", help="Crawl mode")
    cmd_crawl.add_argument("--update-existing", action="store_true", help="Re-enrich existing topics")

    # resume
    cmd_resume = subparsers.add_parser("resume", help="Resume interrupted crawl job from checkpoint")
    cmd_resume.add_argument("job_id", type=int, help="Crawl Job ID to resume")

    # export
    cmd_export = subparsers.add_parser("export", help="Export stored topics")
    cmd_export.add_argument("--format", choices=["csv", "json", "jsonl"], default="csv")

    # list-jobs
    subparsers.add_parser("list-jobs", help="List recent crawl jobs")

    # Parse arguments
    args, unknown = parser.parse_known_args()

    if args.command:
        run_cli(args)
    else:
        # GUI mode
        setup_logging(level=config.log_level)
        init_db()

        app = QApplication(sys.argv)
        app.setApplicationName("UniversalScraper")
        apply_dark_theme(app)

        window = MainWindow()
        window.show()

        sys.exit(app.exec())


if __name__ == "__main__":
    main()
