"""Hub / Launchpad view for choosing between Torrents and Jobs modules."""

from __future__ import annotations

from typing import Callable, Optional
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QFrame,
    QScrollArea,
)
from PySide6.QtCore import Qt


class HubView(QWidget):
    """Launcher screen displayed when the application opens."""

    def __init__(
        self,
        on_launch_torrents: Optional[Callable[[], None]] = None,
        on_launch_jobs: Optional[Callable[[], None]] = None,
        on_launch_italy_jobs: Optional[Callable[[], None]] = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.on_launch_torrents = on_launch_torrents
        self.on_launch_jobs = on_launch_jobs
        self.on_launch_italy_jobs = on_launch_italy_jobs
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
        layout.setContentsMargins(40, 40, 40, 40)
        layout.setSpacing(30)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # ---------------- Header ----------------
        header_box = QVBoxLayout()
        header_box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header_box.setSpacing(8)

        lbl_app = QLabel("UniversalScraper")
        lbl_app.setStyleSheet("font-size: 32px; font-weight: 800; color: #ffffff;")
        lbl_app.setAlignment(Qt.AlignmentFlag.AlignCenter)

        lbl_subtitle = QLabel("Choose a specialized workspace to launch")
        lbl_subtitle.setStyleSheet("font-size: 15px; color: #888888; margin-bottom: 10px;")
        lbl_subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)

        header_box.addWidget(lbl_app)
        header_box.addWidget(lbl_subtitle)
        layout.addLayout(header_box)

        # ---------------- Module Cards ----------------
        cards_layout = QHBoxLayout()
        cards_layout.setSpacing(30)
        cards_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Card 1: Torrents
        card_torrents = self._create_card(
            badge_text="🟢 PRODUCTION READY",
            badge_color="#2e7d32",
            icon="🧲",
            title="Torrents & Media Archive",
            description="High-speed forum & tracker scraper with parallel cover art downloads, resolution analytics, and live Lightbox viewing.",
            features=[
                "Automated Multi-Threaded Forum & Tracker Crawler",
                "One-Click Parallel Cover Image Downloader",
                "Resolution Sorting & Quality Tiers (4K, 1080p, 720p)",
                "Brave Browser CDP & uVPN Proxy Bypass",
                "Interactive Visual Site Profile Builder",
            ],
            btn_text="🚀  Launch Torrents Suite",
            btn_color="#00bcd4",
            on_click=self.on_launch_torrents,
        )
        cards_layout.addWidget(card_torrents)

        # Card 2: Jobs
        card_jobs = self._create_card(
            badge_text="🟢 ACTIVE SUITE",
            badge_color="#2e7d32",
            icon="💼",
            title="Jobs & Career Hub",
            description="Specialized executive & management job crawler for furniture, cabinet, kitchen, and hotel interior manufacturing.",
            features=[
                "Factory, Production & Technical Manager Roles",
                "Furniture, Cabinet, Kitchen & Hotel Interior Sectors",
                "Worldwide & Continental Filtering (ME, Europe, NA, Asia)",
                "Saved Job Pipeline, Application Notes & Detail Viewer",
                "Indeed Cloudflare Bypass via Brave Browser CDP",
            ],
            btn_text="🚀  Launch Jobs Suite",
            btn_color="#ff9800",
            on_click=self.on_launch_jobs,
        )
        cards_layout.addWidget(card_jobs)

        # Card 3: Italy Intelligence Suite
        card_italy = self._create_card(
            badge_text="🟢 ACTIVE SUITE",
            badge_color="#00838f",
            icon="🇮🇹",
            title="Italy Jobs & Visa Intelligence",
            description="Specialized intelligence system for Italian furniture manufacturing, CNC machining, and Decreto Flussi sponsorship feasibility.",
            features=[
                "Categories A-D: Production, CNC & CAD/CAM Roles",
                "Regional Focus: Veneto, Brianza, Friuli, Marche",
                "Decreto Flussi Quota & Click-Day Official Tracker",
                "Sponsorship Evidence Engine (Status A to F)",
                "Bilingual IT/EN Sponsorship Outreach Generator",
            ],
            btn_text="🚀  Launch Italy Suite",
            btn_color="#00838f",
            on_click=self.on_launch_italy_jobs,
        )
        cards_layout.addWidget(card_italy)

        layout.addLayout(cards_layout)

        # ---------------- Footer Info ----------------
        footer_lbl = QLabel("System: SQLite WAL Engine Active • Local Storage • Scrapling Core v1.0.0")
        footer_lbl.setStyleSheet("color: #444444; font-size: 12px; margin-top: 20px;")
        footer_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(footer_lbl)

        scroll.setWidget(container)
        main_layout.addWidget(scroll)

    def _create_card(
        self,
        badge_text: str,
        badge_color: str,
        icon: str,
        title: str,
        description: str,
        features: list[str],
        btn_text: str,
        btn_color: str,
        on_click: Optional[Callable[[], None]],
    ) -> QFrame:
        card = QFrame()
        card.setFixedWidth(420)
        card.setStyleSheet("""
            QFrame {
                background-color: #1a1a1a;
                border: 1px solid #2d2d2d;
                border-radius: 12px;
            }
            QFrame:hover {
                border: 1px solid #444444;
                background-color: #1e1e1e;
            }
        """)

        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(28, 28, 28, 28)
        card_layout.setSpacing(16)

        # Badge
        lbl_badge = QLabel(badge_text)
        lbl_badge.setStyleSheet(f"""
            background-color: {badge_color}22;
            color: {badge_color};
            border: 1px solid {badge_color}66;
            border-radius: 4px;
            font-size: 11px;
            font-weight: bold;
            padding: 4px 8px;
        """)
        lbl_badge.setFixedWidth(lbl_badge.sizeHint().width() + 16)
        card_layout.addWidget(lbl_badge)

        # Icon & Title
        title_box = QHBoxLayout()
        title_box.setSpacing(10)
        lbl_icon = QLabel(icon)
        lbl_icon.setStyleSheet("font-size: 28px; background: transparent; border: none;")
        lbl_title = QLabel(title)
        lbl_title.setStyleSheet("font-size: 18px; font-weight: bold; color: #ffffff; background: transparent; border: none;")
        title_box.addWidget(lbl_icon)
        title_box.addWidget(lbl_title)
        title_box.addStretch()
        card_layout.addLayout(title_box)

        # Description
        lbl_desc = QLabel(description)
        lbl_desc.setStyleSheet("color: #aaaaaa; font-size: 13px; line-height: 1.4; background: transparent; border: none;")
        lbl_desc.setWordWrap(True)
        card_layout.addWidget(lbl_desc)

        # Divider
        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setStyleSheet("background-color: #282828; border: none; max-height: 1px;")
        card_layout.addWidget(divider)

        # Features list
        feat_box = QVBoxLayout()
        feat_box.setSpacing(8)
        for f in features:
            f_lbl = QLabel(f"•  {f}")
            f_lbl.setStyleSheet("color: #cccccc; font-size: 12px; background: transparent; border: none;")
            f_lbl.setWordWrap(True)
            feat_box.addWidget(f_lbl)
        card_layout.addLayout(feat_box)

        card_layout.addStretch()

        # Action Button
        btn = QPushButton(btn_text)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {btn_color};
                color: #ffffff;
                font-size: 14px;
                font-weight: bold;
                padding: 12px 20px;
                border: none;
                border-radius: 8px;
            }}
            QPushButton:hover {{
                background-color: {btn_color}dd;
            }}
            QPushButton:pressed {{
                background-color: {btn_color}bb;
            }}
        """)
        if on_click:
            btn.clicked.connect(on_click)
        card_layout.addWidget(btn)

        return card
