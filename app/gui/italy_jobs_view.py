"""Italy Jobs & Work Visa Sponsorship Intelligence View (Suite 3)."""

from __future__ import annotations

import csv
from datetime import datetime
import json
import logging
import threading
from typing import Callable, Dict, List, Optional

from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QComboBox,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QFrame,
    QSpinBox,
    QCheckBox,
    QMessageBox,
    QFileDialog,
    QMenu,
    QAbstractItemView,
    QTabWidget,
    QTextEdit,
    QScrollArea,
    QProgressBar,
    QSplitter,
    QGroupBox,
)
from PySide6.QtCore import Qt, Signal, QObject, QUrl
from PySide6.QtGui import QDesktopServices, QAction, QColor, QBrush, QShortcut, QKeySequence

from app.database.italy_repository import ItalyRepository
from app.database.models import (
    ItalyJob,
    ItalyEmployer,
    ItalyDecretoFlussiProgram,
    ItalyJobApplication,
    ItalyCandidateProfile,
)
from app.jobs.italy_query_builder import (
    ITALY_JOB_CATEGORIES,
    ALL_REGIONS_LIST,
    ITALY_SPONSORSHIP_TERMS,
    SearchQueryPlan,
    generate_search_query_matrix,
)
from app.jobs.italy_sponsorship_engine import (
    compute_candidate_match_score,
    assess_sponsorship_evidence,
)
from app.jobs.italy_email_assistant import generate_sponsorship_outreach_email
from app.jobs.italy_crawler import ItalyJobsCrawler

logger = logging.getLogger(__name__)


class ItalyCrawlerSignals(QObject):
    status = Signal(str)
    finished = Signal(dict)


class ItalyJobsSuiteView(QWidget):
    """Complete, self-contained desktop suite for Italy Jobs and Visa Sponsorship Intelligence."""

    def __init__(
        self,
        on_back_to_hub: Optional[Callable[[], None]] = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.on_back_to_hub = on_back_to_hub
        self.repo = ItalyRepository()
        self.crawler = ItalyJobsCrawler(self.repo)
        self.crawl_thread: Optional[threading.Thread] = None
        self.signals = ItalyCrawlerSignals()
        self.signals.status.connect(self._on_crawl_status)
        self.signals.finished.connect(self._on_crawl_finished)

        self.current_jobs: List[ItalyJob] = []

        self._init_ui()
        self.load_data()

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(12, 10, 12, 10)
        main_layout.setSpacing(8)

        # ----------------- 1. Top Header Bar -----------------
        header_bar = QHBoxLayout()
        header_bar.setSpacing(12)

        btn_back = QPushButton("⮌  Main Hub")
        btn_back.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_back.setStyleSheet("""
            QPushButton {
                background-color: #212121;
                color: #80cbc4;
                font-size: 12px;
                font-weight: bold;
                padding: 6px 12px;
                border: 1px solid #37474f;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #263238;
                color: #ffffff;
                border: 1px solid #00bcd4;
            }
        """)
        if self.on_back_to_hub:
            btn_back.clicked.connect(self.on_back_to_hub)
        header_bar.addWidget(btn_back)

        title_box = QVBoxLayout()
        title_box.setSpacing(1)
        lbl_title = QLabel("🇮🇹  Scrapling Italy Jobs & Work Visa Sponsorship Intelligence")
        lbl_title.setStyleSheet("font-size: 17px; font-weight: 800; color: #ffffff;")
        lbl_sub = QLabel("Furniture Manufacturing • Joinery & Cabinetry • Woodworking CNC • Decreto Flussi Sponsorship Intelligence")
        lbl_sub.setStyleSheet("font-size: 11px; color: #80cbc4;")
        title_box.addWidget(lbl_title)
        title_box.addWidget(lbl_sub)
        header_bar.addLayout(title_box)

        header_bar.addStretch()

        btn_run_all = QPushButton("⚡  Run Italy Search Matrix")
        btn_run_all.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_run_all.setStyleSheet("""
            QPushButton {
                background-color: #e65100;
                color: #ffffff;
                font-weight: bold;
                padding: 6px 14px;
                border: none;
                border-radius: 4px;
                font-size: 12px;
            }
            QPushButton:hover {
                background-color: #f57c00;
            }
        """)
        btn_run_all.clicked.connect(self.on_run_matrix_search)
        header_bar.addWidget(btn_run_all)

        main_layout.addLayout(header_bar)

        # ----------------- 2. Tab Widget -----------------
        self.tabs = QTabWidget()
        self.tabs.setStyleSheet("""
            QTabWidget::pane {
                border: 1px solid #282828;
                background-color: #121212;
                border-radius: 6px;
            }
            QTabBar::tab {
                background-color: #1e1e1e;
                color: #b0bec5;
                font-weight: bold;
                font-size: 12px;
                padding: 8px 16px;
                border-top-left-radius: 4px;
                border-top-right-radius: 4px;
                margin-right: 2px;
            }
            QTabBar::tab:selected {
                background-color: #00838f;
                color: #ffffff;
            }
            QTabBar::tab:hover:!selected {
                background-color: #2a2a2a;
                color: #ffffff;
            }
        """)

        # Add Sub-tabs
        self.tab_dashboard = self._build_dashboard_tab()
        self.tab_explorer = self._build_explorer_tab()
        self.tab_sponsorship = self._build_sponsorship_tab()
        self.tab_employers = self._build_employers_tab()
        self.tab_flussi = self._build_decreto_flussi_tab()
        self.tab_applications = self._build_applications_tab()
        self.tab_email = self._build_email_assistant_tab()
        self.tab_settings = self._build_settings_tab()

        self.tabs.addTab(self.tab_dashboard, "📊 Dashboard")
        self.tabs.addTab(self.tab_explorer, "🔍 Jobs Explorer & Crawler")
        self.tabs.addTab(self.tab_sponsorship, "🛂 Sponsorship Intelligence")
        self.tabs.addTab(self.tab_employers, "🏢 Italian Employers")
        self.tabs.addTab(self.tab_flussi, "🏛️ Decreto Flussi Tracker")
        self.tabs.addTab(self.tab_applications, "📋 Applications Pipeline")
        self.tabs.addTab(self.tab_email, "✉️ Outreach & Email Assistant")
        self.tabs.addTab(self.tab_settings, "⚙️ Profile & Settings")

        main_layout.addWidget(self.tabs, 1)

    # ==========================================================================
    # TAB 1: DASHBOARD
    # ==========================================================================
    def _build_dashboard_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(16)

        # Metrics cards
        self.cards_grid = QGridLayout()
        self.cards_grid.setSpacing(12)

        self.card_total = self._create_metric_card("Total Italian Jobs", "0", "#00bcd4")
        self.card_p1 = self._create_metric_card("Priority 1: Apply First", "0", "#2e7d32")
        self.card_p2 = self._create_metric_card("Priority 2: Contact Employer", "0", "#ff9800")
        self.card_spons_a = self._create_metric_card("Status A/B: Explicit Sponsorship", "0", "#4caf50")
        self.card_spons_c = self._create_metric_card("Status C: Potential Flussi", "0", "#0288d1")
        self.card_employers = self._create_metric_card("Verified Italian Employers", "0", "#7e57c2")
        self.card_apps = self._create_metric_card("Applications in Progress", "0", "#e91e63")

        self.cards_grid.addWidget(self.card_total, 0, 0)
        self.cards_grid.addWidget(self.card_p1, 0, 1)
        self.cards_grid.addWidget(self.card_p2, 0, 2)
        self.cards_grid.addWidget(self.card_spons_a, 0, 3)
        self.cards_grid.addWidget(self.card_spons_c, 1, 0)
        self.cards_grid.addWidget(self.card_employers, 1, 1)
        self.cards_grid.addWidget(self.card_apps, 1, 2)

        layout.addLayout(self.cards_grid)

        # Quick Highlights & Legal Banner
        banner = QFrame()
        banner.setStyleSheet("background-color: #1a237e; border: 1px solid #303f9f; border-radius: 6px; padding: 10px;")
        b_layout = QVBoxLayout(banner)
        b_title = QLabel("⚖️ Legal Intelligence Reminder: Non-EU Employment in Italy")
        b_title.setStyleSheet("font-weight: bold; color: #ffd54f; font-size: 13px;")
        b_desc = QLabel(
            "Under Italian immigration law (D.P.C.M. Flussi), finding a vacancy does NOT grant an automatic visa. "
            "The hiring employer must register the request, obtain clearance from the local Centro per l'Impiego, "
            "and submit for a Nulla Osta at the Sportello Unico per l'Immigrazione (SUI). "
            "Egypt holds preferential bilateral quotas under non-seasonal manufacturing categories."
        )
        b_desc.setWordWrap(True)
        b_desc.setStyleSheet("color: #e8eaf6; font-size: 11px;")
        b_layout.addWidget(b_title)
        b_layout.addWidget(b_desc)
        layout.addWidget(banner)

        # Recent High-Priority Jobs Table
        lbl_p1_heading = QLabel("🎯 High-Priority Italian Opportunities (Ready for Application or Outreach)")
        lbl_p1_heading.setStyleSheet("font-size: 13px; font-weight: bold; color: #ffffff;")
        layout.addWidget(lbl_p1_heading)

        self.table_dash_p1 = QTableWidget()
        self.table_dash_p1.setColumnCount(7)
        self.table_dash_p1.setHorizontalHeaderLabels([
            "Priority", "Job Title", "Company", "Region", "Match Score", "Sponsorship", "Direct Link"
        ])
        self.table_dash_p1.setStyleSheet("""
            QTableWidget { background-color: #181818; color: white; border: 1px solid #282828; }
            QHeaderView::section { background-color: #212121; color: #80cbc4; font-weight: bold; padding: 4px; }
        """)
        self.table_dash_p1.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table_dash_p1.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table_dash_p1.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table_dash_p1, 1)

        return widget

    def _create_metric_card(self, title: str, value: str, color: str) -> QFrame:
        card = QFrame()
        card.setStyleSheet(f"""
            QFrame {{
                background-color: #1a1a1a;
                border-left: 4px solid {color};
                border-top: 1px solid #2d2d2d;
                border-right: 1px solid #2d2d2d;
                border-bottom: 1px solid #2d2d2d;
                border-radius: 6px;
                padding: 10px;
            }}
        """)
        c_layout = QVBoxLayout(card)
        c_layout.setContentsMargins(4, 4, 4, 4)
        c_layout.setSpacing(2)

        lbl_t = QLabel(title)
        lbl_t.setStyleSheet("color: #888888; font-size: 11px; font-weight: 500;")
        lbl_v = QLabel(value)
        lbl_v.setStyleSheet(f"color: {color}; font-size: 22px; font-weight: 800;")
        c_layout.addWidget(lbl_t)
        c_layout.addWidget(lbl_v)
        card.lbl_val = lbl_v
        return card

    # ==========================================================================
    # TAB 2: JOBS EXPLORER & LIVE CRAWLER
    # ==========================================================================
    def _build_explorer_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        # Crawler Panel
        crawl_box = QGroupBox("🚀 Scrapling Italian Crawler Panel")
        crawl_box.setStyleSheet("QGroupBox { color: #80cbc4; font-weight: bold; border: 1px solid #37474f; border-radius: 6px; margin-top: 6px; padding-top: 10px; }")
        c_layout = QVBoxLayout(crawl_box)
        c_layout.setSpacing(8)

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Category:"))
        self.cb_cat_crawl = QComboBox()
        self.cb_cat_crawl.addItem("All Categories", "")
        for k, v in ITALY_JOB_CATEGORIES.items():
            self.cb_cat_crawl.addItem(f"{k}: {v['name']} ({v['italian_name']})", k)
        self.cb_cat_crawl.setStyleSheet("background-color: #262626; color: white; padding: 4px;")
        row1.addWidget(self.cb_cat_crawl)

        row1.addWidget(QLabel("Region:"))
        self.cb_reg_crawl = QComboBox()
        self.cb_reg_crawl.addItems(ALL_REGIONS_LIST)
        self.cb_reg_crawl.setStyleSheet("background-color: #262626; color: white; padding: 4px;")
        row1.addWidget(self.cb_reg_crawl)

        row1.addWidget(QLabel("Portal:"))
        self.cb_portal_crawl = QComboBox()
        self.cb_portal_crawl.addItems(["All Portals (Combined)", "Indeed Italy", "JobLeads Italy", "Careerjet Italy"])
        self.cb_portal_crawl.setStyleSheet("background-color: #262626; color: #80deea; font-weight: bold; padding: 4px;")
        row1.addWidget(self.cb_portal_crawl)

        self.chk_spons_crawl = QCheckBox("🛂 Include Sponsorship Keywords (Decreto Flussi / Extra-UE)")
        self.chk_spons_crawl.setChecked(True)
        self.chk_spons_crawl.setStyleSheet("color: #ffd54f; font-weight: bold;")
        row1.addWidget(self.chk_spons_crawl)

        row1.addStretch()

        self.btn_crawl_now = QPushButton("🚀  Start Scraping")
        self.btn_crawl_now.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_crawl_now.setStyleSheet("background-color: #e65100; color: white; font-weight: bold; padding: 6px 16px; border-radius: 4px;")
        self.btn_crawl_now.clicked.connect(self.on_start_scraping)
        row1.addWidget(self.btn_crawl_now)

        self.btn_stop_crawl = QPushButton("⏹️  Stop")
        self.btn_stop_crawl.setEnabled(False)
        self.btn_stop_crawl.setStyleSheet("background-color: #b71c1c; color: white; font-weight: bold; padding: 6px 12px; border-radius: 4px;")
        self.btn_stop_crawl.clicked.connect(self.on_stop_scraping)
        row1.addWidget(self.btn_stop_crawl)

        c_layout.addLayout(row1)

        self.lbl_status_banner = QLabel("Ready to scrape Italian manufacturing vacancies.")
        self.lbl_status_banner.setStyleSheet("color: #888888; font-size: 11px;")
        c_layout.addWidget(self.lbl_status_banner)

        layout.addWidget(crawl_box)

        # Filter Bar for Explorer Table
        filter_bar = QHBoxLayout()
        filter_bar.setSpacing(8)

        filter_bar.addWidget(QLabel("Filter:"))

        self.f_cat = QComboBox()
        self.f_cat.addItem("All Categories", "")
        for k, v in ITALY_JOB_CATEGORIES.items():
            self.f_cat.addItem(k, k)
        self.f_cat.currentTextChanged.connect(self.apply_filters)
        filter_bar.addWidget(self.f_cat)

        self.f_reg = QComboBox()
        self.f_reg.addItem("All Regions", "")
        self.f_reg.addItems(ALL_REGIONS_LIST[1:])
        self.f_reg.currentTextChanged.connect(self.apply_filters)
        filter_bar.addWidget(self.f_reg)

        self.f_spons = QComboBox()
        self.f_spons.addItem("All Sponsorship Statuses", "")
        self.f_spons.addItem("Status A: Explicit Sponsorship", "STATUS_A")
        self.f_spons.addItem("Status B: Willingness Confirmed", "STATUS_B")
        self.f_spons.addItem("Status C: Potential Decreto Flussi", "STATUS_C")
        self.f_spons.addItem("Status D: Unknown (Inquire)", "STATUS_D")
        self.f_spons.addItem("Status E: Existing Auth Required", "STATUS_E")
        self.f_spons.currentTextChanged.connect(self.apply_filters)
        filter_bar.addWidget(self.f_spons)

        self.f_priority = QComboBox()
        self.f_priority.addItem("All Priorities", "")
        self.f_priority.addItem("Priority 1: Apply First", "PRIORITY_1")
        self.f_priority.addItem("Priority 2: Contact Employer", "PRIORITY_2")
        self.f_priority.addItem("Priority 3: Monitor", "PRIORITY_3")
        self.f_priority.addItem("Priority 4: Low Priority", "PRIORITY_4")
        self.f_priority.currentTextChanged.connect(self.apply_filters)
        filter_bar.addWidget(self.f_priority)

        self.f_software = QComboBox()
        self.f_software.addItems(["All Software", "PolyBoard 3D ⭐", "Vectric Aspire ⭐", "AutoCAD", "Cabinet Vision", "AlphaCAM", "Biesse (Rover)", "SCM"])
        self.f_software.currentTextChanged.connect(self.apply_filters)
        filter_bar.addWidget(self.f_software)

        self.f_search = QLineEdit()
        self.f_search.setPlaceholderText("🔍 Search title, company, description...")
        self.f_search.setClearButtonEnabled(True)
        self.f_search.textChanged.connect(self.apply_filters)
        filter_bar.addWidget(self.f_search)

        btn_clear_f = QPushButton("🧹 Clear Filters")
        btn_clear_f.setStyleSheet("background-color: #37474f; color: white; padding: 4px 8px; border-radius: 4px;")
        btn_clear_f.clicked.connect(self.on_clear_filters)
        filter_bar.addWidget(btn_clear_f)

        btn_export = QPushButton("📥 Export CSV")
        btn_export.setStyleSheet("background-color: #2e7d32; color: white; font-weight: bold; padding: 4px 10px; border-radius: 4px;")
        btn_export.clicked.connect(self.on_export_csv)
        filter_bar.addWidget(btn_export)

        btn_del_all = QPushButton("🗑️ Clear All")
        btn_del_all.setStyleSheet("background-color: #b71c1c; color: white; font-weight: bold; padding: 4px 10px; border-radius: 4px;")
        btn_del_all.clicked.connect(self.on_clear_all_jobs)
        filter_bar.addWidget(btn_del_all)

        layout.addLayout(filter_bar)

        # Explorer Jobs Table
        self.table_jobs = QTableWidget()
        self.table_jobs.setColumnCount(10)
        self.table_jobs.setHorizontalHeaderLabels([
            "Priority", "Category", "Job Title", "Company", "Region & Location",
            "⚡ Software / CNC", "🛂 Sponsorship Status", "Match Score", "Posted", "🔗 Direct Link"
        ])
        self.table_jobs.setStyleSheet("""
            QTableWidget {
                background-color: #141414;
                color: #ffffff;
                gridline-color: #262626;
                border: 1px solid #282828;
                border-radius: 6px;
                selection-background-color: #006064;
                selection-color: #ffffff;
            }
            QHeaderView::section {
                background-color: #1e1e1e;
                color: #b0bec5;
                padding: 6px;
                border: none;
                border-bottom: 1px solid #333333;
                font-weight: bold;
            }
        """)
        self.table_jobs.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table_jobs.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table_jobs.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table_jobs.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table_jobs.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table_jobs.customContextMenuRequested.connect(self._show_job_context_menu)
        self.table_jobs.doubleClicked.connect(self._on_job_double_clicked)

        # Keyboard Delete shortcut
        del_sc = QShortcut(QKeySequence(Qt.Key.Key_Delete), self.table_jobs)
        del_sc.activated.connect(self.delete_selected_jobs)

        layout.addWidget(self.table_jobs, 1)
        return widget

    # ==========================================================================
    # TAB 3: SPONSORSHIP EVIDENCE INTELLIGENCE
    # ==========================================================================
    def _build_sponsorship_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        # Header guidance
        h_box = QHBoxLayout()
        lbl_spons_title = QLabel("🛂 Sponsorship Evidence Classification & Visa Feasibility")
        lbl_spons_title.setStyleSheet("font-size: 15px; font-weight: bold; color: #80cbc4;")
        h_box.addWidget(lbl_spons_title)
        h_box.addStretch()

        self.cb_spons_filter = QComboBox()
        self.cb_spons_filter.addItems([
            "All Actionable Opportunities (Status A, B, C, D)",
            "Status A: Explicit Sponsorship Only",
            "Status B: Willingness Confirmed",
            "Status C: Potential Decreto Flussi Route",
            "Status D: Unknown (Requires Employer Contact)",
            "Status E: Existing Auth Required",
        ])
        self.cb_spons_filter.currentIndexChanged.connect(self._refresh_sponsorship_view)
        h_box.addWidget(self.cb_spons_filter)
        layout.addLayout(h_box)

        # Splitter: List on Left, Evidence Inspector on Right
        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Left: List Table
        self.table_spons = QTableWidget()
        self.table_spons.setColumnCount(4)
        self.table_spons.setHorizontalHeaderLabels(["Status", "Company", "Job Title", "Confidence"])
        self.table_spons.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table_spons.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table_spons.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table_spons.itemSelectionChanged.connect(self._on_spons_selection_changed)
        splitter.addWidget(self.table_spons)

        # Right: Detail Inspector
        insp_frame = QFrame()
        insp_frame.setStyleSheet("background-color: #1a1a1a; border-radius: 6px; padding: 12px;")
        insp_layout = QVBoxLayout(insp_frame)
        insp_layout.setSpacing(10)

        self.lbl_insp_title = QLabel("Select an opportunity to view evidence analysis")
        self.lbl_insp_title.setStyleSheet("font-size: 14px; font-weight: bold; color: #ffffff;")
        insp_layout.addWidget(self.lbl_insp_title)

        self.lbl_insp_status = QLabel("")
        insp_layout.addWidget(self.lbl_insp_status)

        self.txt_insp_excerpt = QTextEdit()
        self.txt_insp_excerpt.setReadOnly(True)
        self.txt_insp_excerpt.setStyleSheet("background-color: #242424; color: #ffd54f; font-family: Consolas, monospace; font-size: 11px; padding: 8px; border: 1px solid #444;")
        insp_layout.addWidget(QLabel("Evidence Excerpt from Listing / Employer Statement:"))
        insp_layout.addWidget(self.txt_insp_excerpt)

        self.txt_insp_reason = QTextEdit()
        self.txt_insp_reason.setReadOnly(True)
        self.txt_insp_reason.setStyleSheet("background-color: #242424; color: #e0e0e0; font-size: 12px; padding: 8px; border: 1px solid #444;")
        insp_layout.addWidget(QLabel("Analysis & Action Recommendation:"))
        insp_layout.addWidget(self.txt_insp_reason)

        insp_actions = QHBoxLayout()
        self.btn_insp_email = QPushButton("✉️ Draft Sponsorship Inquiry")
        self.btn_insp_email.setStyleSheet("background-color: #00838f; color: white; font-weight: bold; padding: 6px 12px; border-radius: 4px;")
        self.btn_insp_email.clicked.connect(self._draft_email_for_selected_spons)
        insp_actions.addWidget(self.btn_insp_email)

        self.btn_insp_open = QPushButton("🌐 View Direct Posting")
        self.btn_insp_open.setStyleSheet("background-color: #37474f; color: white; padding: 6px 12px; border-radius: 4px;")
        self.btn_insp_open.clicked.connect(self._open_selected_spons_url)
        insp_actions.addWidget(self.btn_insp_open)
        insp_layout.addLayout(insp_actions)

        splitter.addWidget(insp_frame)
        splitter.setSizes([450, 550])

        layout.addWidget(splitter, 1)
        return widget

    # ==========================================================================
    # TAB 4: ITALIAN EMPLOYERS DIRECTORY
    # ==========================================================================
    def _build_employers_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        top_bar = QHBoxLayout()
        lbl_emp = QLabel("🏢 Verified Italian Furniture & Woodworking Manufacturers")
        lbl_emp.setStyleSheet("font-size: 15px; font-weight: bold; color: #ffffff;")
        top_bar.addWidget(lbl_emp)
        top_bar.addStretch()

        btn_seed_emp = QPushButton("🔄 Populate Benchmark Italian Manufacturers")
        btn_seed_emp.setStyleSheet("background-color: #00838f; color: white; font-weight: bold; padding: 6px 12px; border-radius: 4px;")
        btn_seed_emp.clicked.connect(self._populate_benchmark_employers)
        top_bar.addWidget(btn_seed_emp)
        layout.addLayout(top_bar)

        self.table_employers = QTableWidget()
        self.table_employers.setColumnCount(7)
        self.table_employers.setHorizontalHeaderLabels([
            "Company Name", "Industry / Specialization", "Main Products", "Region", "Website", "Career Page", "Verified"
        ])
        self.table_employers.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table_employers.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table_employers.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table_employers.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table_employers.doubleClicked.connect(self._on_employer_double_clicked)
        layout.addWidget(self.table_employers, 1)

        return widget

    # ==========================================================================
    # TAB 5: DECRETO FLUSSI TRACKER
    # ==========================================================================
    def _build_decreto_flussi_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        # Official links bar
        links_box = QHBoxLayout()
        lbl_flussi_h = QLabel("🏛️ Official Italian Immigration & Decreto Flussi Intelligence Portal")
        lbl_flussi_h.setStyleSheet("font-size: 15px; font-weight: 800; color: #ffd54f;")
        links_box.addWidget(lbl_flussi_h)
        links_box.addStretch()

        btn_interno = QPushButton("🌐 Ministero dell'Interno (ALI)")
        btn_interno.setStyleSheet("background-color: #1a237e; color: white; padding: 5px 10px; border-radius: 4px;")
        btn_interno.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://portaleservizi.dlci.interno.it/")))
        links_box.addWidget(btn_interno)

        btn_lavoro = QPushButton("🌐 Ministero del Lavoro")
        btn_lavoro.setStyleSheet("background-color: #1a237e; color: white; padding: 5px 10px; border-radius: 4px;")
        btn_lavoro.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://www.lavoro.gov.it/")))
        links_box.addWidget(btn_lavoro)

        btn_integrazione = QPushButton("🌐 Portale Integrazione Migranti")
        btn_integrazione.setStyleSheet("background-color: #1a237e; color: white; padding: 5px 10px; border-radius: 4px;")
        btn_integrazione.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://integrazionemigranti.gov.it/")))
        links_box.addWidget(btn_integrazione)

        layout.addLayout(links_box)

        # Programs table
        self.table_flussi = QTableWidget()
        self.table_flussi.setColumnCount(7)
        self.table_flussi.setHorizontalHeaderLabels([
            "Year", "Legal Basis", "Total Quota", "Subordinate Non-Seasonal", "Eligible Accords", "Click Days", "Authorizations"
        ])
        self.table_flussi.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table_flussi.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table_flussi.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table_flussi)

        # Process Explainer Box
        explainer = QFrame()
        explainer.setStyleSheet("background-color: #1e1e1e; border: 1px solid #333; border-radius: 6px; padding: 12px;")
        exp_layout = QVBoxLayout(explainer)
        exp_layout.setSpacing(6)

        t_exp = QLabel("📌 7-Stage Non-EU Hiring Workflow (From Discovery to Entry Visa):")
        t_exp.setStyleSheet("font-weight: bold; color: #80cbc4; font-size: 13px;")
        exp_layout.addWidget(t_exp)

        steps = [
            "1. Job Vacancy Discovery: Match candidate's 12+ years furniture manufacturing & CNC leadership with Italian employer.",
            "2. Employer Outreach: Confirm employer's willingness to sponsor and verify CCNL Legno/Arredo compliance.",
            "3. Centro per l'Impiego (CPi) Verification: Employer verifies no resident workers are available for the role.",
            "4. Asseverazione: Labor consultant / accountant certifies financial revenue and contract legitimacy.",
            "5. Nulla Osta Submission: Employer files electronic application on Portale Servizi ALI (Sportello Unico Immigrazione).",
            "6. Nulla Osta Issuance: Prefettura issues clearance and transmits electronically to the Italian Embassy in Riyadh/Cairo.",
            "7. Entry Visa (Visto D per Lavoro Subordinato): Candidate submits passport at VFS/Embassy for visa stamp.",
        ]
        for s in steps:
            lbl_s = QLabel(s)
            lbl_s.setStyleSheet("color: #d1d5db; font-size: 11px;")
            exp_layout.addWidget(lbl_s)

        layout.addWidget(explainer)
        return widget

    # ==========================================================================
    # TAB 6: APPLICATIONS PIPELINE
    # ==========================================================================
    def _build_applications_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(10)

        app_bar = QHBoxLayout()
        lbl_app_title = QLabel("📋 Active Application & Sponsorship Outreach Pipeline")
        lbl_app_title.setStyleSheet("font-size: 15px; font-weight: bold; color: #ffffff;")
        app_bar.addWidget(lbl_app_title)
        app_bar.addStretch()

        self.cb_app_status_filter = QComboBox()
        self.cb_app_status_filter.addItems([
            "All Applications", "SAVED", "RESEARCHING_EMPLOYER", "SPONSORSHIP_INQUIRY",
            "READY_TO_APPLY", "APPLIED", "FOLLOW_UP_REQUIRED", "INTERVIEW", "OFFER"
        ])
        self.cb_app_status_filter.currentTextChanged.connect(self._load_applications_table)
        app_bar.addWidget(self.cb_app_status_filter)
        layout.addLayout(app_bar)

        self.table_apps = QTableWidget()
        self.table_apps.setColumnCount(7)
        self.table_apps.setHorizontalHeaderLabels([
            "Status", "Company", "Job Title", "Contact", "Applied Date", "Follow-up Due", "Notes"
        ])
        self.table_apps.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table_apps.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table_apps.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table_apps, 1)

        return widget

    # ==========================================================================
    # TAB 7: CONTACT & EMAIL ASSISTANT
    # ==========================================================================
    def _build_email_assistant_tab(self) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(12)

        lbl_head = QLabel("✉️ Sponsorship Outreach & Application Email Assistant")
        lbl_head.setStyleSheet("font-size: 15px; font-weight: bold; color: #80cbc4;")
        layout.addWidget(lbl_head)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Job Title:"))
        self.txt_email_title = QLineEdit("Responsabile Produzione Arredamento")
        controls.addWidget(self.txt_email_title)

        controls.addWidget(QLabel("Company:"))
        self.txt_email_company = QLineEdit("Bespoke Furniture Italia")
        controls.addWidget(self.txt_email_company)

        controls.addWidget(QLabel("Type:"))
        self.cb_email_type = QComboBox()
        self.cb_email_type.addItem("Sponsorship Inquiry", "inquiry")
        self.cb_email_type.addItem("Decreto Flussi Formal Alignment", "decreto_flussi")
        self.cb_email_type.addItem("Formal Job Application", "application")
        self.cb_email_type.addItem("Follow-up Reminder", "follow_up")
        controls.addWidget(self.cb_email_type)

        controls.addWidget(QLabel("Language:"))
        self.cb_email_lang = QComboBox()
        self.cb_email_lang.addItem("🇮🇹 Italiano", "IT")
        self.cb_email_lang.addItem("🇬🇧 English", "EN")
        controls.addWidget(self.cb_email_lang)

        btn_gen = QPushButton("⚡ Generate Email")
        btn_gen.setStyleSheet("background-color: #00838f; color: white; font-weight: bold; padding: 6px 14px; border-radius: 4px;")
        btn_gen.clicked.connect(self._generate_email_draft)
        controls.addWidget(btn_gen)
        layout.addLayout(controls)

        layout.addWidget(QLabel("Email Subject:"))
        self.txt_email_subject = QLineEdit()
        self.txt_email_subject.setStyleSheet("background-color: #1e1e1e; color: #80deea; font-weight: bold; padding: 6px;")
        layout.addWidget(self.txt_email_subject)

        layout.addWidget(QLabel("Email Body (Review and Copy before Sending):"))
        self.txt_email_body = QTextEdit()
        self.txt_email_body.setStyleSheet("background-color: #1e1e1e; color: white; font-size: 12px; line-height: 1.4; padding: 8px; border: 1px solid #333;")
        layout.addWidget(self.txt_email_body, 1)

        bottom_bar = QHBoxLayout()
        btn_copy = QPushButton("📋 Copy Email to Clipboard")
        btn_copy.setStyleSheet("background-color: #2e7d32; color: white; font-weight: bold; padding: 8px 16px; border-radius: 4px;")
        btn_copy.clicked.connect(self._copy_email_to_clipboard)
        bottom_bar.addWidget(btn_copy)
        bottom_bar.addStretch()
        layout.addLayout(bottom_bar)

        return widget

    # ==========================================================================
    # TAB 8: PROFILE & SETTINGS
    # ==========================================================================
    def _build_settings_tab(self) -> QWidget:
        widget = QWidget()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background-color: #121212; }")

        container = QWidget()
        c_layout = QVBoxLayout(container)
        c_layout.setContentsMargins(16, 16, 16, 16)
        c_layout.setSpacing(14)

        lbl_s_head = QLabel("⚙️ Candidate Profile, Skills & Match Weights")
        lbl_s_head.setStyleSheet("font-size: 16px; font-weight: bold; color: #ffffff;")
        c_layout.addWidget(lbl_s_head)

        grid = QGridLayout()
        grid.setSpacing(10)

        grid.addWidget(QLabel("Full Professional Title:"), 0, 0)
        self.cfg_name = QLineEdit()
        grid.addWidget(self.cfg_name, 0, 1)

        grid.addWidget(QLabel("Nationality:"), 1, 0)
        self.cfg_nationality = QLineEdit()
        grid.addWidget(self.cfg_nationality, 1, 1)

        grid.addWidget(QLabel("Current Location:"), 2, 0)
        self.cfg_location = QLineEdit()
        grid.addWidget(self.cfg_location, 2, 1)

        grid.addWidget(QLabel("Target Country:"), 3, 0)
        self.cfg_target = QLineEdit()
        grid.addWidget(self.cfg_target, 3, 1)

        grid.addWidget(QLabel("Years of Experience:"), 4, 0)
        self.cfg_exp = QSpinBox()
        self.cfg_exp.setRange(1, 40)
        grid.addWidget(self.cfg_exp, 4, 1)

        grid.addWidget(QLabel("Current Role:"), 5, 0)
        self.cfg_role = QLineEdit()
        grid.addWidget(self.cfg_role, 5, 1)

        grid.addWidget(QLabel("Languages:"), 6, 0)
        self.cfg_lang = QLineEdit()
        grid.addWidget(self.cfg_lang, 6, 1)

        c_layout.addLayout(grid)

        c_layout.addWidget(QLabel("Core Skills & Software Tags (Comma separated):"))
        self.cfg_skills = QTextEdit()
        self.cfg_skills.setMaximumHeight(80)
        c_layout.addWidget(self.cfg_skills)

        c_layout.addWidget(QLabel("Candidate Professional Bio Summary:"))
        self.cfg_bio = QTextEdit()
        self.cfg_bio.setMaximumHeight(100)
        c_layout.addWidget(self.cfg_bio)

        c_layout.addWidget(QLabel("📄 CV Text Import (Paste CV to auto-extract keywords and sync):"))
        self.cfg_cv = QTextEdit()
        self.cfg_cv.setMaximumHeight(120)
        self.cfg_cv.setPlaceholderText("Paste plain text from your CV / resume here...")
        c_layout.addWidget(self.cfg_cv)

        btn_save_p = QPushButton("💾 Save Candidate Profile & Recalculate Scores")
        btn_save_p.setStyleSheet("background-color: #00838f; color: white; font-weight: bold; padding: 10px; border-radius: 4px; font-size: 13px;")
        btn_save_p.clicked.connect(self._save_candidate_profile)
        c_layout.addWidget(btn_save_p)

        scroll.setWidget(container)
        v = QVBoxLayout(widget)
        v.setContentsMargins(0, 0, 0, 0)
        v.addWidget(scroll)
        return widget

    # ==========================================================================
    # DATA LOADING & FILTERING
    # ==========================================================================
    def load_data(self) -> None:
        """Load fresh data into all tabs."""
        self._load_dashboard()
        self._load_explorer_table()
        self._load_sponsorship_table()
        self._load_employers_table()
        self._load_decreto_flussi_table()
        self._load_applications_table()
        self._load_candidate_profile()

    def _load_dashboard(self) -> None:
        stats = self.repo.get_dashboard_stats()
        self.card_total.lbl_val.setText(str(stats["total_jobs"]))
        self.card_p1.lbl_val.setText(str(stats["priority_1_apply_first"]))
        self.card_p2.lbl_val.setText(str(stats["priority_2_contact_employer"]))
        self.card_spons_a.lbl_val.setText(str(stats["status_a_explicit"] + stats["status_b_willing"]))
        self.card_spons_c.lbl_val.setText(str(stats["status_c_flussi"]))
        self.card_employers.lbl_val.setText(str(stats["employers_count"]))
        self.card_apps.lbl_val.setText(str(stats["applications_count"]))

        # Populate top P1 jobs
        p1_jobs = self.repo.query_jobs(priority_level="PRIORITY_1", limit=10)
        if not p1_jobs:
            p1_jobs = self.repo.query_jobs(limit=10)

        self.table_dash_p1.setRowCount(len(p1_jobs))
        for row, job in enumerate(p1_jobs):
            self.table_dash_p1.setItem(row, 0, QTableWidgetItem(job.priority_level.replace("PRIORITY_", "P")))
            self.table_dash_p1.setItem(row, 1, QTableWidgetItem(job.title))
            self.table_dash_p1.setItem(row, 2, QTableWidgetItem(job.company))
            self.table_dash_p1.setItem(row, 3, QTableWidgetItem(job.region or "Italy"))
            self.table_dash_p1.setItem(row, 4, QTableWidgetItem(f"{job.candidate_match_score:.0f}%"))
            self.table_dash_p1.setItem(row, 5, QTableWidgetItem(job.sponsorship_status.replace("STATUS_", "Status ")))

            btn_open = QPushButton("🔗 Open")
            btn_open.setStyleSheet("background-color: #0277bd; color: white; padding: 2px 6px; border-radius: 3px;")
            btn_open.clicked.connect(lambda checked=False, u=job.source_url: QDesktopServices.openUrl(QUrl(u)))
            self.table_dash_p1.setCellWidget(row, 6, btn_open)

    def _load_explorer_table(self) -> None:
        cat = self.f_cat.currentData()
        reg = self.f_reg.currentText()
        spons = self.f_spons.currentData()
        pri = self.f_priority.currentData()
        sw = self.f_software.currentText()
        search = self.f_search.text().strip()

        jobs = self.repo.query_jobs(
            category_code=cat,
            region=reg,
            sponsorship_status=spons,
            priority_level=pri,
            software=sw,
            search=search,
            limit=300,
        )
        self.current_jobs = jobs
        self.table_jobs.setRowCount(len(jobs))

        for row, job in enumerate(jobs):
            # Priority
            p_text = job.priority_level.replace("PRIORITY_", "P")
            item_p = QTableWidgetItem(p_text)
            if job.priority_level == "PRIORITY_1":
                item_p.setForeground(QColor("#4caf50"))
            elif job.priority_level == "PRIORITY_2":
                item_p.setForeground(QColor("#ffb74d"))
            self.table_jobs.setItem(row, 0, item_p)

            # Category
            self.table_jobs.setItem(row, 1, QTableWidgetItem(job.category_code))

            # Title
            item_title = QTableWidgetItem(job.title)
            self.table_jobs.setItem(row, 2, item_title)

            # Company
            self.table_jobs.setItem(row, 3, QTableWidgetItem(job.company))

            # Region
            loc = f"{job.region} ({job.location_text or ''})".strip()
            self.table_jobs.setItem(row, 4, QTableWidgetItem(loc))

            # Software / CNC
            sw_text = job.software_tags or "—"
            item_sw = QTableWidgetItem(sw_text)
            if "Polyboard" in sw_text or "Aspire" in sw_text:
                item_sw.setForeground(QColor("#ffd54f"))
            self.table_jobs.setItem(row, 5, item_sw)

            # Sponsorship
            s_text = job.sponsorship_status.replace("STATUS_", "Status ")
            item_s = QTableWidgetItem(s_text)
            if job.sponsorship_status in ("STATUS_A", "STATUS_B"):
                item_s.setForeground(QColor("#4caf50"))
            elif job.sponsorship_status == "STATUS_C":
                item_s.setForeground(QColor("#0288d1"))
            self.table_jobs.setItem(row, 6, item_s)

            # Match Score
            item_score = QTableWidgetItem(f"{job.candidate_match_score:.0f}%")
            self.table_jobs.setItem(row, 7, item_score)

            # Posted
            p_date = job.posted_date.strftime("%d/%m") if job.posted_date else "Today"
            self.table_jobs.setItem(row, 8, QTableWidgetItem(p_date))

            # Link button
            btn_open = QPushButton("🔗 Direct Link")
            btn_open.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_open.setStyleSheet("background-color: #00838f; color: white; font-weight: bold; padding: 2px 8px; border-radius: 3px;")
            btn_open.clicked.connect(lambda checked=False, u=job.source_url: QDesktopServices.openUrl(QUrl(u)))
            self.table_jobs.setCellWidget(row, 9, btn_open)

    def apply_filters(self) -> None:
        self._load_explorer_table()

    def on_clear_filters(self) -> None:
        self.f_cat.setCurrentIndex(0)
        self.f_reg.setCurrentIndex(0)
        self.f_spons.setCurrentIndex(0)
        self.f_priority.setCurrentIndex(0)
        self.f_software.setCurrentIndex(0)
        self.f_search.clear()
        self._load_explorer_table()

    # ==========================================================================
    # CRAWLER EXECUTION
    # ==========================================================================
    def on_start_scraping(self) -> None:
        cat = self.cb_cat_crawl.currentData()
        reg = self.cb_reg_crawl.currentText()
        portal = self.cb_portal_crawl.currentText().lower()
        inc_spons = self.chk_spons_crawl.isChecked()

        plans = generate_search_query_matrix(
            category_codes=[cat] if cat else None,
            regions=[reg],
            include_sponsorship_variants=inc_spons,
            max_queries=20,
        )

        if not plans:
            QMessageBox.information(self, "Crawler", "No queries generated for current selection.")
            return

        self.btn_crawl_now.setEnabled(False)
        self.btn_stop_crawl.setEnabled(True)
        self.lbl_status_banner.setText("Executing Italian scraping tasks in background...")

        self.crawler.is_cancelled = False

        def _worker():
            total_stats = {"new": 0, "updated": 0, "discovered": 0, "errors": 0}
            try:
                for plan in plans:
                    if self.crawler.is_cancelled:
                        break
                    st = self.crawler.crawl_plan(
                        plan,
                        portals=["indeed", "jobleads", "careerjet"] if "all" in portal else [portal],
                        use_brave_browser=True,
                        status_callback=lambda m: self.signals.status.emit(m),
                    )
                    for key in ("new", "updated", "discovered", "errors"):
                        total_stats[key] += st.get(key, 0)
                    if st.get("last_error"):
                        total_stats["error_message"] = st["last_error"]
            except Exception as exc:
                logger.exception("Italy search failed")
                total_stats["errors"] += 1
                total_stats["error_message"] = str(exc)
            finally:
                total_stats["cancelled"] = self.crawler.is_cancelled
                self.signals.finished.emit(total_stats)

        self.crawl_thread = threading.Thread(target=_worker, daemon=True)
        self.crawl_thread.start()

    def on_run_matrix_search(self) -> None:
        self.tabs.setCurrentIndex(1)
        self.on_start_scraping()

    def on_stop_scraping(self) -> None:
        self.crawler.cancel()
        self.lbl_status_banner.setText("Scraping cancellation requested...")
        self.btn_stop_crawl.setEnabled(False)

    def _on_crawl_status(self, msg: str) -> None:
        self.lbl_status_banner.setText(msg)

    def _on_crawl_finished(self, stats: dict) -> None:
        self.btn_crawl_now.setEnabled(True)
        self.btn_stop_crawl.setEnabled(False)
        self.lbl_status_banner.setText(
            f"{'Search cancelled' if stats.get('cancelled') else 'Search finished with errors' if stats.get('errors') else 'Search completed'}. Discovered: {stats.get('discovered', 0)}, "
            f"New Jobs: {stats.get('new', 0)}, Refreshed: {stats.get('updated', 0)}, Errors: {stats.get('errors', 0)}. "
            f"{stats.get('error_message', '')}"
        )
        self.load_data()

    # ==========================================================================
    # SPONSORSHIP INTELLIGENCE SUB-VIEW
    # ==========================================================================
    def _load_sponsorship_table(self) -> None:
        jobs = self.repo.query_jobs(limit=100)
        self.table_spons.setRowCount(len(jobs))
        for row, job in enumerate(jobs):
            self.table_spons.setItem(row, 0, QTableWidgetItem(job.sponsorship_status.replace("STATUS_", "")))
            self.table_spons.setItem(row, 1, QTableWidgetItem(job.company))
            self.table_spons.setItem(row, 2, QTableWidgetItem(job.title))
            self.table_spons.setItem(row, 3, QTableWidgetItem(f"{job.sponsorship_confidence * 100:.0f}%"))

    def _refresh_sponsorship_view(self) -> None:
        self._load_sponsorship_table()

    def _on_spons_selection_changed(self) -> None:
        row = self.table_spons.currentRow()
        jobs = self.repo.query_jobs(limit=100)
        if 0 <= row < len(jobs):
            job = jobs[row]
            self.lbl_insp_title.setText(f"{job.title} — {job.company}")
            self.lbl_insp_status.setText(
                f"Status: {job.sponsorship_status.replace('STATUS_', 'Status ')} | "
                f"Confidence: {job.sponsorship_confidence * 100:.0f}% | "
                f"Candidate Match: {job.candidate_match_score:.0f}%"
            )
            self.txt_insp_excerpt.setText(job.sponsorship_evidence_excerpt or "No evidence excerpt available.")
            self.txt_insp_reason.setText(job.sponsorship_reason or "Direct inquiry required.")

    def _draft_email_for_selected_spons(self) -> None:
        row = self.table_spons.currentRow()
        jobs = self.repo.query_jobs(limit=100)
        if 0 <= row < len(jobs):
            job = jobs[row]
            self.txt_email_title.setText(job.title)
            self.txt_email_company.setText(job.company)
            self.tabs.setCurrentIndex(6)  # Switch to email assistant
            self._generate_email_draft()

    def _open_selected_spons_url(self) -> None:
        row = self.table_spons.currentRow()
        jobs = self.repo.query_jobs(limit=100)
        if 0 <= row < len(jobs):
            job = jobs[row]
            if job.source_url:
                QDesktopServices.openUrl(QUrl(job.source_url))

    # ==========================================================================
    # EMPLOYERS DIRECTORY
    # ==========================================================================
    def _load_employers_table(self) -> None:
        employers = self.repo.get_all_employers()
        if not employers:
            self._populate_benchmark_employers()
            employers = self.repo.get_all_employers()

        self.table_employers.setRowCount(len(employers))
        for row, emp in enumerate(employers):
            self.table_employers.setItem(row, 0, QTableWidgetItem(emp.name))
            self.table_employers.setItem(row, 1, QTableWidgetItem(emp.industry))
            self.table_employers.setItem(row, 2, QTableWidgetItem(emp.main_products or "—"))
            self.table_employers.setItem(row, 3, QTableWidgetItem(emp.region or "—"))
            self.table_employers.setItem(row, 4, QTableWidgetItem(emp.website or "—"))
            self.table_employers.setItem(row, 5, QTableWidgetItem(emp.career_page or "—"))
            self.table_employers.setItem(row, 6, QTableWidgetItem("✅ Verified" if emp.verified_identity else "Unverified"))

    def _populate_benchmark_employers(self) -> None:
        benchmarks = [
            {
                "name": "Scavolini S.p.A.",
                "legal_name": "Scavolini S.p.A.",
                "website": "https://www.scavolini.com/",
                "career_page": "https://www.scavolini.com/it/lavora-con-noi",
                "industry": "Cucine e Arredamento Living",
                "main_products": "Cucine componibili, bagni, arredo living di design",
                "region": "Marche",
                "province": "Pesaro e Urbino",
                "city": "Montelabbate",
                "verified_identity": True,
            },
            {
                "name": "Biesse Group",
                "legal_name": "Biesse S.p.A.",
                "website": "https://www.biesse.com/",
                "career_page": "https://careers.biessegroup.com/",
                "industry": "Tecnologie e Macchine Lavorazione Legno",
                "main_products": "Centri di lavoro CNC (Rover), sezionatrici, bordatrici industriali",
                "region": "Marche",
                "province": "Pesaro e Urbino",
                "city": "Pesaro",
                "verified_identity": True,
            },
            {
                "name": "SCM Group",
                "legal_name": "S.C.M. Industria S.p.A.",
                "website": "https://www.scmgroup.com/",
                "career_page": "https://www.scmgroup.com/it/corporate/careers",
                "industry": "Macchine Industriali per Arredamento",
                "main_products": "Macchine CNC legno (Morbidelli, Accord), linee di produzione arredo",
                "region": "Emilia-Romagna",
                "province": "Rimini",
                "city": "Rimini",
                "verified_identity": True,
            },
            {
                "name": "Poliform S.p.A.",
                "legal_name": "Poliform S.p.A.",
                "website": "https://www.poliform.it/",
                "career_page": "https://www.poliform.it/it/contatti/lavora-con-noi/",
                "industry": "Arredamento di Alta Gamma & Contract",
                "main_products": "Sistemi giorno/notte, cucine (Varenna), arredi su misura di lusso",
                "region": "Lombardia",
                "province": "Como",
                "city": "Inverigo (Brianza)",
                "verified_identity": True,
            },
            {
                "name": "Lube Cucine (Gruppo Lube)",
                "legal_name": "Cucine Lube S.r.l.",
                "website": "https://www.cucinelube.it/",
                "career_page": "https://www.cucinelube.it/it/lavora-con-noi/",
                "industry": "Produzione Cucine & Mobili",
                "main_products": "Cucine industriali ad alta automazione, arredo contract",
                "region": "Marche",
                "province": "Macerata",
                "city": "Treia",
                "verified_identity": True,
            },
            {
                "name": "Molteni&C S.p.A.",
                "legal_name": "Molteni&C S.p.A.",
                "website": "https://www.molteni.it/",
                "career_page": "https://www.molteni.it/it/careers",
                "industry": "Arredo Design e Contract Internazionale",
                "main_products": "Mobili di design, falegnameria su misura per hotel di lusso",
                "region": "Lombardia",
                "province": "Monza e Brianza",
                "city": "Giussano",
                "verified_identity": True,
            },
        ]
        for b in benchmarks:
            self.repo.upsert_employer(b)
        self._load_employers_table()

    def _on_employer_double_clicked(self) -> None:
        row = self.table_employers.currentRow()
        employers = self.repo.get_all_employers()
        if 0 <= row < len(employers):
            emp = employers[row]
            url = emp.career_page or emp.website
            if url:
                QDesktopServices.openUrl(QUrl(url))

    # ==========================================================================
    # DECRETO FLUSSI TRACKER
    # ==========================================================================
    def _load_decreto_flussi_table(self) -> None:
        programs = self.repo.get_all_programs()
        self.table_flussi.setRowCount(len(programs))
        for row, p in enumerate(programs):
            self.table_flussi.setItem(row, 0, QTableWidgetItem(str(p.program_year)))
            self.table_flussi.setItem(row, 1, QTableWidgetItem(p.legal_basis))
            self.table_flussi.setItem(row, 2, QTableWidgetItem(f"{p.quotas_total:,}" if p.quotas_total else "—"))
            self.table_flussi.setItem(row, 3, QTableWidgetItem(f"{p.quotas_subordinate_non_seasonal:,}" if p.quotas_subordinate_non_seasonal else "—"))
            self.table_flussi.setItem(row, 4, QTableWidgetItem(p.eligible_nationalities))
            self.table_flussi.setItem(row, 5, QTableWidgetItem(p.click_days or "—"))
            self.table_flussi.setItem(row, 6, QTableWidgetItem(p.required_authorizations))

    # ==========================================================================
    # APPLICATIONS PIPELINE
    # ==========================================================================
    def _load_applications_table(self) -> None:
        status = self.cb_app_status_filter.currentText()
        apps = self.repo.get_applications(None if status == "All Applications" else status)
        self.table_apps.setRowCount(len(apps))
        for row, a in enumerate(apps):
            self.table_apps.setItem(row, 0, QTableWidgetItem(a.application_status))
            comp = a.job.company if a.job else "—"
            title = a.job.title if a.job else "—"
            self.table_apps.setItem(row, 1, QTableWidgetItem(comp))
            self.table_apps.setItem(row, 2, QTableWidgetItem(title))
            self.table_apps.setItem(row, 3, QTableWidgetItem(a.contact_name or a.contact_email or "HR Team"))
            self.table_apps.setItem(row, 4, QTableWidgetItem(a.applied_date.strftime("%d/%m/%Y") if a.applied_date else "Pending"))
            self.table_apps.setItem(row, 5, QTableWidgetItem(a.follow_up_date.strftime("%d/%m/%Y") if a.follow_up_date else "—"))
            self.table_apps.setItem(row, 6, QTableWidgetItem(a.notes or "—"))

    # ==========================================================================
    # EMAIL ASSISTANT
    # ==========================================================================
    def _generate_email_draft(self) -> None:
        title = self.txt_email_title.text().strip() or "Responsabile Produzione Arredamento"
        company = self.txt_email_company.text().strip() or "Azienda Manifatturiera"
        t_type = self.cb_email_type.currentData() or "inquiry"
        lang = self.cb_email_lang.currentData() or "IT"
        prof = self.repo.get_or_create_candidate_profile()

        draft = generate_sponsorship_outreach_email(
            job_title=title,
            company_name=company,
            language=lang,
            template_type=t_type,
            candidate_profile=prof,
        )
        self.txt_email_subject.setText(draft["subject"])
        self.txt_email_body.setText(draft["body"])

    def _copy_email_to_clipboard(self) -> None:
        from PySide6.QtGui import QGuiApplication
        clip = QGuiApplication.clipboard()
        text = f"Subject: {self.txt_email_subject.text()}\n\n{self.txt_email_body.toPlainText()}"
        clip.setText(text)
        QMessageBox.information(self, "Clipboard", "Email subject and body copied to clipboard.")

    # ==========================================================================
    # SETTINGS & CANDIDATE PROFILE
    # ==========================================================================
    def _load_candidate_profile(self) -> None:
        p = self.repo.get_or_create_candidate_profile()
        self.cfg_name.setText(p.full_name)
        self.cfg_nationality.setText(p.nationality)
        self.cfg_location.setText(p.current_location)
        self.cfg_target.setText(p.target_country)
        self.cfg_exp.setValue(p.years_experience)
        self.cfg_role.setText(p.current_role)
        self.cfg_lang.setText(p.languages)
        self.cfg_skills.setText(p.skills_tags)
        self.cfg_bio.setText(p.bio_summary or "")
        self.cfg_cv.setText(p.cv_text or "")

    def _save_candidate_profile(self) -> None:
        data = {
            "full_name": self.cfg_name.text().strip(),
            "nationality": self.cfg_nationality.text().strip(),
            "current_location": self.cfg_location.text().strip(),
            "target_country": self.cfg_target.text().strip(),
            "years_experience": self.cfg_exp.value(),
            "current_role": self.cfg_role.text().strip(),
            "languages": self.cfg_lang.text().strip(),
            "skills_tags": self.cfg_skills.toPlainText().strip(),
            "bio_summary": self.cfg_bio.toPlainText().strip(),
            "cv_text": self.cfg_cv.toPlainText().strip(),
        }
        self.repo.update_candidate_profile(data)
        QMessageBox.information(self, "Profile Saved", "Candidate profile updated. Match scores recalculated.")
        self.load_data()

    # ==========================================================================
    # TABLE ACTIONS & CONTEXT MENU
    # ==========================================================================
    def _show_job_context_menu(self, pos) -> None:
        row = self.table_jobs.rowAt(pos.y())
        if not (0 <= row < len(self.current_jobs)):
            return

        job = self.current_jobs[row]
        menu = QMenu(self)

        act_open = menu.addAction("🌐  Open in Browser")
        act_email = menu.addAction("✉️  Generate Outreach Email")
        menu.addSeparator()
        act_p1 = menu.addAction("⭐  Mark as Priority 1 (Apply First)")
        act_apply = menu.addAction("📩  Add to Application Pipeline")
        menu.addSeparator()
        act_del = menu.addAction("🗑️  Delete Job")

        action = menu.exec(self.table_jobs.viewport().mapToGlobal(pos))
        if action == act_open:
            if job.source_url:
                QDesktopServices.openUrl(QUrl(job.source_url))
        elif action == act_email:
            self.txt_email_title.setText(job.title)
            self.txt_email_company.setText(job.company)
            self.tabs.setCurrentIndex(6)
            self._generate_email_draft()
        elif action == act_p1:
            job.priority_level = "PRIORITY_1"
            self.repo.upsert_job({"job_key": job.job_key, "priority_level": "PRIORITY_1"})
            self.load_data()
        elif action == act_apply:
            self.repo.upsert_application({"job_id": job.id, "application_status": "READY_TO_APPLY"})
            QMessageBox.information(self, "Pipeline", f"Job '{job.title}' added to Application Pipeline.")
            self.tabs.setCurrentIndex(5)
            self._load_applications_table()
        elif action == act_del:
            self.repo.delete_job(job.id)
            self.load_data()

    def _on_job_double_clicked(self) -> None:
        row = self.table_jobs.currentRow()
        if 0 <= row < len(self.current_jobs):
            job = self.current_jobs[row]
            if job.source_url:
                QDesktopServices.openUrl(QUrl(job.source_url))

    def delete_selected_jobs(self) -> None:
        selected_rows = [idx.row() for idx in self.table_jobs.selectionModel().selectedRows()]
        if not selected_rows:
            return

        reply = QMessageBox.question(
            self,
            "Confirm Delete",
            f"Are you sure you want to delete {len(selected_rows)} selected Italian job(s)?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            ids = [self.current_jobs[r].id for r in selected_rows if 0 <= r < len(self.current_jobs)]
            self.repo.delete_jobs(ids)
            self.load_data()

    def on_clear_all_jobs(self) -> None:
        total = self.repo.count_jobs()
        if total == 0:
            QMessageBox.information(self, "Clear Jobs", "The Italian jobs list is already empty.")
            return

        reply = QMessageBox.question(
            self,
            "Clear All Jobs",
            f"Are you sure you want to permanently delete all {total} Italian jobs from the database?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.repo.clear_all_jobs()
            self.load_data()

    def on_export_csv(self) -> None:
        if not self.current_jobs:
            QMessageBox.information(self, "Export", "No jobs to export.")
            return

        path, _ = QFileDialog.getSaveFileName(
            self, "Export Italy Jobs", "italy_woodworking_jobs.csv", "CSV Files (*.csv)"
        )
        if not path:
            return

        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f)
            writer.writerow([
                "ID", "Priority", "Category", "Title", "Company", "Region", "Location",
                "Software Tags", "Machinery Tags", "Sponsorship Status", "Match Score", "URL"
            ])
            for j in self.current_jobs:
                writer.writerow([
                    j.id, j.priority_level, j.category_code, j.title, j.company, j.region,
                    j.location_text, j.software_tags, j.machinery_tags, j.sponsorship_status,
                    j.candidate_match_score, j.source_url
                ])
        QMessageBox.information(self, "Export Successful", f"Exported {len(self.current_jobs)} jobs to {path}.")
