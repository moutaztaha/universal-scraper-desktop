"""Main application window with navigation sidebar and stacked views."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QPushButton,
    QStackedWidget,
    QLabel,
    QFrame,
    QStatusBar,
)
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont

from app.gui.dashboard_view import DashboardView
from app.gui.crawler_view import CrawlerView
from app.gui.library_view import LibraryView
from app.gui.topic_view import TopicDetailView
from app.gui.profile_builder_view import ProfileBuilderView
from app.gui.settings_view import SettingsView
from app.gui.hub_view import HubView
from app.gui.jobs_suite_view import JobsSuiteView
from app.gui.italy_jobs_view import ItalyJobsSuiteView
from app.database.database import checkpoint_db


class NavButton(QPushButton):
    """Sidebar navigation button with clean modern styling."""

    def __init__(self, text: str, parent: QWidget | None = None):
        super().__init__(text, parent)
        self.setCheckable(True)
        self.setAutoExclusive(True)
        self.setStyleSheet("""
            NavButton {
                background-color: transparent;
                color: #bbbbbb;
                font-size: 14px;
                font-weight: 500;
                text-align: left;
                padding: 12px 18px;
                border: none;
                border-radius: 6px;
            }
            NavButton:hover {
                background-color: #2a2a2a;
                color: #ffffff;
            }
            NavButton:checked {
                background-color: #00bcd4;
                color: #ffffff;
                font-weight: bold;
            }
        """)


class MainWindow(QMainWindow):
    """UniversalScraper primary desktop window."""

    def __init__(self):
        super().__init__()
        checkpoint_db()
        self.setWindowTitle("UniversalScraper — Multi-Suite Platform")
        self.resize(1200, 800)
        self.setMinimumSize(950, 650)
        self._init_ui()

    def _init_ui(self) -> None:
        # Top-level root stacked widget for multi-suite routing
        self.root_stack = QStackedWidget(self)
        self.setCentralWidget(self.root_stack)

        # ----------------- View 0: Main Hub Launcher -----------------
        self.view_hub = HubView(
            on_launch_torrents=self.show_torrents_suite,
            on_launch_jobs=self.show_jobs_suite,
            on_launch_italy_jobs=self.show_italy_suite,
        )
        self.root_stack.addWidget(self.view_hub)  # Index 0

        # ----------------- View 1: Torrents Suite Container -----------------
        self.torrents_container = QWidget()
        torrents_layout = QHBoxLayout(self.torrents_container)
        torrents_layout.setContentsMargins(0, 0, 0, 0)
        torrents_layout.setSpacing(0)

        # Left Sidebar for Torrents Suite
        sidebar = QFrame()
        sidebar.setFixedWidth(220)
        sidebar.setStyleSheet("background-color: #1a1a1a; border-right: 1px solid #2d2d2d;")
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(12, 16, 12, 16)
        sidebar_layout.setSpacing(8)

        # Brand / App Title
        app_title = QLabel("UniversalScraper")
        app_title.setStyleSheet("color: #ffffff; font-size: 16px; font-weight: bold; padding-left: 10px; margin-bottom: 2px;")
        sub_title = QLabel("🧲 Torrents & Media Suite")
        sub_title.setStyleSheet("color: #00bcd4; font-size: 11px; padding-left: 10px; margin-bottom: 8px;")
        sidebar_layout.addWidget(app_title)
        sidebar_layout.addWidget(sub_title)

        # Switch Mode / Back to Hub button
        self.btn_back_hub = QPushButton("⮌  Switch Hub / Mode")
        self.btn_back_hub.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_back_hub.setStyleSheet("""
            QPushButton {
                background-color: #212121;
                color: #80cbc4;
                font-size: 12px;
                font-weight: bold;
                text-align: left;
                padding: 8px 12px;
                border: 1px solid #37474f;
                border-radius: 6px;
                margin-bottom: 10px;
            }
            QPushButton:hover {
                background-color: #263238;
                color: #ffffff;
                border: 1px solid #00bcd4;
            }
        """)
        self.btn_back_hub.clicked.connect(self.show_hub)
        sidebar_layout.addWidget(self.btn_back_hub)

        # Navigation Buttons
        self.btn_nav_dash = NavButton("📊  Dashboard")
        self.btn_nav_crawl = NavButton("🕷️  Crawler")
        self.btn_nav_library = NavButton("📚  Library")
        self.btn_nav_builder = NavButton("🛠️  Profile Builder")
        self.btn_nav_settings = NavButton("⚙️  Settings")

        self.btn_nav_dash.setChecked(True)

        sidebar_layout.addWidget(self.btn_nav_dash)
        sidebar_layout.addWidget(self.btn_nav_crawl)
        sidebar_layout.addWidget(self.btn_nav_library)
        sidebar_layout.addWidget(self.btn_nav_builder)
        sidebar_layout.addWidget(self.btn_nav_settings)
        sidebar_layout.addStretch()

        version_lbl = QLabel("v1.0.0 (Scrapling)")
        version_lbl.setStyleSheet("color: #555555; font-size: 11px; padding-left: 10px;")
        sidebar_layout.addWidget(version_lbl)

        torrents_layout.addWidget(sidebar)

        # Sub-stack for Torrents views
        self.stack = QStackedWidget()
        self.stack.setStyleSheet("background-color: #121212;")

        self.view_dashboard = DashboardView()
        self.view_crawler = CrawlerView()
        self.view_library = LibraryView(on_topic_selected=self.show_topic_detail)
        self.view_topic = TopicDetailView(on_back=self.show_library)
        self.view_builder = ProfileBuilderView()
        self.view_settings = SettingsView()

        self.stack.addWidget(self.view_dashboard)    # Index 0
        self.stack.addWidget(self.view_crawler)      # Index 1
        self.stack.addWidget(self.view_library)      # Index 2
        self.stack.addWidget(self.view_topic)        # Index 3
        self.stack.addWidget(self.view_builder)      # Index 4
        self.stack.addWidget(self.view_settings)     # Index 5

        torrents_layout.addWidget(self.stack, 1)
        self.root_stack.addWidget(self.torrents_container)  # Index 1

        # ----------------- View 2: Jobs Suite (Furniture & Interiors) -----------------
        self.view_jobs = JobsSuiteView(
            on_back_to_hub=self.show_hub,
        )
        self.root_stack.addWidget(self.view_jobs)  # Index 2

        # ----------------- View 3: Italy Jobs & Work Visa Intelligence Suite -----------------
        self.view_italy = ItalyJobsSuiteView(
            on_back_to_hub=self.show_hub,
        )
        self.root_stack.addWidget(self.view_italy)  # Index 3

        # Connect navigation clicks
        self.btn_nav_dash.clicked.connect(lambda: self.switch_view(0))
        self.btn_nav_crawl.clicked.connect(lambda: self.switch_view(1))
        self.btn_nav_library.clicked.connect(lambda: self.switch_view(2))
        self.btn_nav_builder.clicked.connect(lambda: self.switch_view(4))
        self.btn_nav_settings.clicked.connect(lambda: self.switch_view(5))

        # Status Bar
        self.status_bar = QStatusBar()
        self.status_bar.setStyleSheet("background-color: #181818; color: #888888; border-top: 1px solid #282828;")
        self.setStatusBar(self.status_bar)
        self.status_bar.showMessage("UniversalScraper Hub Ready.")

    def show_hub(self) -> None:
        """Switch back to top-level launcher Hub."""
        self.root_stack.setCurrentIndex(0)
        self.status_bar.showMessage("UniversalScraper Hub — Choose a module to begin")

    def show_torrents_suite(self) -> None:
        """Launch the full Torrents Suite."""
        self.root_stack.setCurrentIndex(1)
        self.switch_view(0)
        self.btn_nav_dash.setChecked(True)
        self.status_bar.showMessage("Torrents & Media Archive Suite active")

    def show_jobs_suite(self) -> None:
        """Launch the Jobs Suite."""
        self.root_stack.setCurrentIndex(2)
        if hasattr(self.view_jobs, "load_data"):
            self.view_jobs.load_data()
        self.status_bar.showMessage("Jobs Suite active — Furniture, Cabinet, Kitchen & Hotel Interiors")

    def show_italy_suite(self) -> None:
        """Launch the Italy Jobs & Work Visa Intelligence Suite (Suite 3)."""
        self.root_stack.setCurrentIndex(3)
        if hasattr(self.view_italy, "load_data"):
            self.view_italy.load_data()
        self.status_bar.showMessage("Italy Intelligence Suite active — Furniture, CNC & Decreto Flussi Sponsorship")

    def open_profile_builder_for_jobs(self) -> None:
        """Pre-fill and switch to Profile Builder from Jobs preview."""
        self.show_torrents_suite()
        self.btn_nav_builder.setChecked(True)
        self.switch_view(4)
        if hasattr(self.view_builder, "txt_url"):
            self.view_builder.txt_url.setText("https://www.indeed.com/jobs?q=developer&l=remote")
        if hasattr(self.view_builder, "txt_name"):
            self.view_builder.txt_name.setText("Indeed")
        if hasattr(self.view_builder, "txt_domain"):
            self.view_builder.txt_domain.setText("indeed.com")

    def switch_view(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        if index == 0:
            self.view_dashboard.refresh_metrics()
        elif index == 2:
            self.view_library.load_data()

    def show_topic_detail(self, topic_id: int) -> None:
        self.view_topic.load_topic(topic_id)
        self.view_topic.all_topics_list = getattr(self.view_library, "current_topics", [])
        self.stack.setCurrentIndex(3)

    def show_library(self) -> None:
        self.btn_nav_library.setChecked(True)
        self.stack.setCurrentIndex(2)
        self.view_library.load_data()

