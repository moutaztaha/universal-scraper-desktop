"""Jobs & Opportunities Suite preview and development view."""

from __future__ import annotations

from typing import Callable, Optional
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QPushButton,
    QFrame,
    QScrollArea,
)
from PySide6.QtCore import Qt


class JobsPreviewView(QWidget):
    """View showing the Jobs module roadmap and quick testing tools."""

    def __init__(
        self,
        on_back: Optional[Callable[[], None]] = None,
        on_open_profile_builder: Optional[Callable[[], None]] = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.on_back = on_back
        self.on_open_profile_builder = on_open_profile_builder
        self._init_ui()

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background-color: #121212; }")

        container = QWidget()
        container.setStyleSheet("background-color: #121212;")
        layout = QVBoxLayout(container)
        layout.setContentsMargins(35, 30, 35, 30)
        layout.setSpacing(25)

        # ---------------- Top Navigation Bar ----------------
        top_bar = QHBoxLayout()
        btn_back = QPushButton("⮌  Back to Main Hub")
        btn_back.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_back.setStyleSheet("""
            QPushButton {
                background-color: #263238;
                color: #80cbc4;
                border: 1px solid #37474f;
                border-radius: 6px;
                padding: 8px 16px;
                font-size: 13px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #37474f;
                color: #ffffff;
            }
        """)
        if self.on_back:
            btn_back.clicked.connect(self.on_back)
        top_bar.addWidget(btn_back)
        top_bar.addStretch()

        badge = QLabel("🟡 MODULE UNDER ACTIVE DEVELOPMENT")
        badge.setStyleSheet("""
            background-color: #f57c0022;
            color: #ff9800;
            border: 1px solid #ff980066;
            border-radius: 6px;
            padding: 6px 14px;
            font-weight: bold;
            font-size: 12px;
        """)
        top_bar.addWidget(badge)
        layout.addLayout(top_bar)

        # ---------------- Title & Banner ----------------
        title_box = QVBoxLayout()
        title_box.setSpacing(6)
        lbl_title = QLabel("💼 Jobs & Career Opportunities Suite")
        lbl_title.setStyleSheet("font-size: 26px; font-weight: bold; color: #ffffff;")
        lbl_sub = QLabel(
            "Automated job board scraping, salary intelligence, and application tracking designed for career seekers."
        )
        lbl_sub.setStyleSheet("font-size: 14px; color: #9e9e9e;")
        title_box.addWidget(lbl_title)
        title_box.addWidget(lbl_sub)
        layout.addLayout(title_box)

        # Info Box: What you can do without coding right now
        info_box = QFrame()
        info_box.setStyleSheet("""
            QFrame {
                background-color: #1a2327;
                border: 1px solid #006064;
                border-radius: 8px;
                padding: 16px;
            }
        """)
        info_layout = QVBoxLayout(info_box)
        info_layout.setSpacing(10)
        
        info_title = QLabel("💡 What You Can Test Right Now Without Coding")
        info_title.setStyleSheet("color: #00e5ff; font-weight: bold; font-size: 15px; border: none; background: transparent;")
        info_layout.addWidget(info_title)

        info_desc = QLabel(
            "UniversalScraper's profile architecture allows scraping any job board (including Indeed) today without modifying Python code:\n"
            "• Brave Browser CDP Session: Bypasses Indeed's Cloudflare checks by routing fetches through your active browser window.\n"
            "• Profile Builder: Use the built-in Profile Builder to test and generate CSS selectors for job listings.\n"
            "• Dedicated Jobs Database: In the upcoming development phase, a specialized table with Salary Range, Location, and Application Status columns will be added."
        )
        info_desc.setStyleSheet("color: #b0bec5; font-size: 13px; line-height: 1.5; border: none; background: transparent;")
        info_desc.setWordWrap(True)
        info_layout.addWidget(info_desc)

        btn_launch_builder = QPushButton("🛠️  Launch Site Profile Builder for Indeed / Jobs")
        btn_launch_builder.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_launch_builder.setStyleSheet("""
            QPushButton {
                background-color: #00acc1;
                color: #ffffff;
                font-weight: bold;
                font-size: 13px;
                padding: 10px 18px;
                border: none;
                border-radius: 6px;
                max-width: 380px;
            }
            QPushButton:hover {
                background-color: #26c6da;
            }
        """)
        if self.on_open_profile_builder:
            btn_launch_builder.clicked.connect(self.on_open_profile_builder)
        info_layout.addWidget(btn_launch_builder)

        layout.addWidget(info_box)

        # ---------------- Roadmap Grid ----------------
        lbl_roadmap = QLabel("Upcoming Feature Milestones")
        lbl_roadmap.setStyleSheet("font-size: 18px; font-weight: bold; color: #ffffff; margin-top: 10px;")
        layout.addWidget(lbl_roadmap)

        grid = QGridLayout()
        grid.setSpacing(16)

        features = [
            (
                "🌐 Multi-Board Scraper",
                "Dedicated crawlers for Indeed, LinkedIn, Glassdoor, and remote job boards with automatic pagination and search query management.",
            ),
            (
                "💰 Smart Salary Analytics",
                "Intelligent parsing of hourly wages, annual salaries, and benefits packages, with range-based filters (e.g. $80k - $120k+).",
            ),
            (
                "📍 Location & Remote Filters",
                "Filter jobs instantly by Remote, Hybrid, On-site, or specific cities and states.",
            ),
            (
                "📋 Application Tracker",
                "Organize jobs into stages: Discovered, Saved, Applied, Interviewing, Offered, or Rejected.",
            ),
            (
                "🔍 Resume Keyword Matcher",
                "Scan job descriptions against your resume keywords to calculate a match score before applying.",
            ),
            (
                "📤 CSV & Excel Exporter",
                "Export filtered job leads with application URLs, salaries, and contacts with one click.",
            ),
        ]

        for idx, (f_title, f_desc) in enumerate(features):
            card = QFrame()
            card.setStyleSheet("""
                QFrame {
                    background-color: #1a1a1a;
                    border: 1px solid #2d2d2d;
                    border-radius: 8px;
                    padding: 14px;
                }
            """)
            c_layout = QVBoxLayout(card)
            c_layout.setSpacing(8)
            ct = QLabel(f_title)
            ct.setStyleSheet("color: #ffb74d; font-weight: bold; font-size: 14px; border: none; background: transparent;")
            cd = QLabel(f_desc)
            cd.setStyleSheet("color: #aaaaaa; font-size: 12px; line-height: 1.4; border: none; background: transparent;")
            cd.setWordWrap(True)
            c_layout.addWidget(ct)
            c_layout.addWidget(cd)
            c_layout.addStretch()

            row = idx // 2
            col = idx % 2
            grid.addWidget(card, row, col)

        layout.addLayout(grid)
        layout.addStretch()

        scroll.setWidget(container)
        main_layout.addWidget(scroll)
