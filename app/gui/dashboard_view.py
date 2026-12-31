"""Dashboard view showing aggregate archive metrics, active jobs, and health indicators."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QFrame,
    QPushButton,
    QProgressBar,
)
from PySide6.QtCore import Qt, QTimer
from app.database.database import get_session_factory
from app.database.repository import Repository
from app.services.archive_service import ArchiveService


class MetricCard(QFrame):
    """Reusable visual metric card with title and prominent value."""

    def __init__(self, title: str, initial_value: str = "0", parent: QWidget | None = None):
        super().__init__(parent)
        self.setFrameShape(QFrame.StyledPanel)
        self.setStyleSheet("""
            MetricCard {
                background-color: #2b2b2b;
                border: 1px solid #3d3d3d;
                border-radius: 8px;
                padding: 12px;
            }
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)

        self.title_lbl = QLabel(title)
        self.title_lbl.setStyleSheet("color: #888888; font-size: 12px; font-weight: 500;")

        self.val_lbl = QLabel(initial_value)
        self.val_lbl.setStyleSheet("color: #ffffff; font-size: 24px; font-weight: bold;")

        layout.addWidget(self.title_lbl)
        layout.addWidget(self.val_lbl)

    def set_value(self, value: str) -> None:
        self.val_lbl.setText(value)


class DashboardView(QWidget):
    """Application dashboard overview."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.archive_service = ArchiveService()
        self._init_ui()

        # Refresh timer every 5 seconds
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh_metrics)
        self.timer.start(5000)
        self.refresh_metrics()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(20)

        # Header
        header = QLabel("Archive Overview & Health")
        header.setStyleSheet("font-size: 20px; font-weight: bold; color: #ffffff;")
        layout.addWidget(header)

        # Metrics Grid
        grid = QGridLayout()
        grid.setSpacing(15)

        self.card_topics = MetricCard("Indexed Topics")
        self.card_enriched = MetricCard("Enriched Topics")
        self.card_images = MetricCard("Downloaded Images")
        self.card_storage = MetricCard("Total Storage Used")
        self.card_sites = MetricCard("Managed Websites")
        self.card_errors = MetricCard("Total Errors")

        grid.addWidget(self.card_topics, 0, 0)
        grid.addWidget(self.card_enriched, 0, 1)
        grid.addWidget(self.card_images, 0, 2)
        grid.addWidget(self.card_storage, 1, 0)
        grid.addWidget(self.card_sites, 1, 1)
        grid.addWidget(self.card_errors, 1, 2)

        layout.addLayout(grid)

        # Storage details box
        storage_frame = QFrame()
        storage_frame.setStyleSheet("background-color: #242424; border: 1px solid #333; border-radius: 8px; padding: 15px;")
        storage_layout = QVBoxLayout(storage_frame)

        storage_title = QLabel("Storage Breakdown")
        storage_title.setStyleSheet("color: #ffffff; font-size: 14px; font-weight: bold;")
        storage_layout.addWidget(storage_title)

        self.lbl_storage_breakdown = QLabel("Database: 0 B | Images: 0 B | Thumbnails: 0 B | Snapshots: 0 B")
        self.lbl_storage_breakdown.setStyleSheet("color: #aaaaaa; font-size: 13px;")
        storage_layout.addWidget(self.lbl_storage_breakdown)

        layout.addWidget(storage_frame)

        # Active crawler status panel
        crawl_frame = QFrame()
        crawl_frame.setStyleSheet("background-color: #242424; border: 1px solid #333; border-radius: 8px; padding: 15px;")
        crawl_layout = QVBoxLayout(crawl_frame)

        crawl_title = QLabel("Live Crawler Activity")
        crawl_title.setStyleSheet("color: #ffffff; font-size: 14px; font-weight: bold;")
        crawl_layout.addWidget(crawl_title)

        self.lbl_crawl_status = QLabel("Status: Idle")
        self.lbl_crawl_status.setStyleSheet("color: #00bcd4; font-size: 13px;")
        crawl_layout.addWidget(self.lbl_crawl_status)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                background-color: #1a1a1a;
                border: 1px solid #444;
                border-radius: 4px;
                text-align: center;
                color: #ffffff;
                height: 18px;
            }
            QProgressBar::chunk {
                background-color: #00bcd4;
                border-radius: 4px;
            }
        """)
        crawl_layout.addWidget(self.progress_bar)

        layout.addWidget(crawl_frame)

        # Refresh button
        btn_refresh = QPushButton("Refresh Metrics")
        btn_refresh.setStyleSheet("background-color: #333333; color: #ffffff; padding: 8px 16px; border-radius: 4px;")
        btn_refresh.clicked.connect(self.refresh_metrics)
        layout.addWidget(btn_refresh, alignment=Qt.AlignRight)

        layout.addStretch()

    def refresh_metrics(self) -> None:
        """Fetch updated database counts and storage usage."""
        try:
            session_factory = get_session_factory()
            with session_factory() as session:
                repo = Repository(session)
                stats = repo.get_stats()

            storage = self.archive_service.get_storage_stats()

            self.card_topics.set_value(f"{stats['total_topics']:,}")
            self.card_enriched.set_value(f"{stats['enriched_topics']:,}")
            self.card_images.set_value(f"{stats['total_images']:,}")
            self.card_storage.set_value(storage["total_text"])
            self.card_sites.set_value(str(stats["total_websites"]))
            self.card_errors.set_value(str(stats["total_errors"]))

            self.lbl_storage_breakdown.setText(
                f"Database: {storage['database_text']} | Images: {storage['images_text']} | "
                f"Thumbnails: {storage['thumbnails_text']} | Snapshots: {storage['snapshots_text']} | Logs: {storage['logs_text']}"
            )
        except Exception:
            pass
