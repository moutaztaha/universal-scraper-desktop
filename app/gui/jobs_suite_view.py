"""Comprehensive Jobs & Opportunities Suite for Furniture & Interior manufacturing roles."""

from __future__ import annotations

import csv
from datetime import datetime
import threading
from typing import Callable, List, Optional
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
)
from PySide6.QtCore import Qt, Signal, QObject, QUrl
from PySide6.QtGui import QDesktopServices, QAction, QColor, QBrush, QShortcut, QKeySequence

from app.database.job_repository import JobRepository
from app.database.models import JobListing
from app.jobs.country_registry import (
    CountryInfo,
    get_continents,
    get_countries_for_continent,
    get_country_by_name,
    get_all_countries,
)
from app.jobs.query_builder import TARGET_ROLES, TARGET_INDUSTRIES
from app.jobs.crawler import JobsCrawler
from app.gui.job_detail_dialog import JobDetailDialog


class CrawlerSignals(QObject):
    status = Signal(str)
    finished = Signal(dict)


class JobsSuiteView(QWidget):
    """Full-featured Jobs Suite specialized in the Furniture & Interior industries."""

    def __init__(
        self,
        on_back_to_hub: Optional[Callable[[], None]] = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.on_back_to_hub = on_back_to_hub
        self.repo = JobRepository()
        self.crawler = JobsCrawler(self.repo)
        self.signals = CrawlerSignals()
        self.is_crawling = False
        self.current_jobs: List[JobListing] = []

        self._init_ui()
        self.signals.status.connect(self._on_crawl_status)
        self.signals.finished.connect(self._on_crawl_finished)
        self.load_data()
        self._update_engine_status()

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(18, 16, 18, 16)
        main_layout.setSpacing(12)

        # ---------------- 1. Top Header Bar ----------------
        top_bar = QHBoxLayout()
        top_bar.setSpacing(12)

        btn_hub = QPushButton("⮌  Main Hub")
        btn_hub.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_hub.setStyleSheet("""
            QPushButton {
                background-color: #212121;
                color: #80cbc4;
                border: 1px solid #37474f;
                border-radius: 6px;
                padding: 7px 14px;
                font-size: 12px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #263238;
                color: #ffffff;
                border: 1px solid #00bcd4;
            }
        """)
        if self.on_back_to_hub:
            btn_hub.clicked.connect(self.on_back_to_hub)
        top_bar.addWidget(btn_hub)

        header_title = QLabel("💼 Jobs Suite — Furniture, Cabinet, Kitchen & Hotel Interiors")
        header_title.setStyleSheet("font-size: 17px; font-weight: bold; color: #ffffff;")
        top_bar.addWidget(header_title)

        top_bar.addStretch()

        self.lbl_stats = QLabel("Loading metrics...")
        self.lbl_stats.setStyleSheet("color: #b0bec5; font-size: 12px; font-weight: 500;")
        top_bar.addWidget(self.lbl_stats)

        main_layout.addLayout(top_bar)

        # ---------------- 2. Search & Crawler Control Panel ----------------
        crawl_box = QFrame()
        crawl_box.setStyleSheet("""
            QFrame#crawl_box {
                background-color: #1a1a1a;
                border: 1px solid #2d2d2d;
                border-radius: 8px;
                padding: 12px;
            }
        """)
        crawl_box.setObjectName("crawl_box")
        crawl_layout = QVBoxLayout(crawl_box)
        crawl_layout.setContentsMargins(12, 10, 12, 10)
        crawl_layout.setSpacing(10)

        # Browser Engine bar (Cloudflare / CDP Status & Controls)
        engine_bar = QHBoxLayout()
        engine_bar.setSpacing(10)

        self.chk_use_brave = QCheckBox("Route via Brave Browser (Port 9222)")
        self.chk_use_brave.setStyleSheet("font-size: 11px; font-weight: bold; color: #ffb74d;")
        self.chk_use_brave.setChecked(True)
        self.chk_use_brave.toggled.connect(self._update_engine_status)
        engine_bar.addWidget(self.chk_use_brave)

        self.lbl_engine_status = QLabel("🌐 Browser Engine: Checking status...")
        self.lbl_engine_status.setStyleSheet("font-size: 11px; font-weight: bold; color: #80deea;")
        engine_bar.addWidget(self.lbl_engine_status)

        self.btn_launch_engine = QPushButton("🚀 Launch Browser (Port 9222)")
        self.btn_launch_engine.setStyleSheet("""
            QPushButton {
                background-color: #2e7d32;
                color: #ffffff;
                font-size: 11px;
                font-weight: bold;
                padding: 4px 10px;
                border: none;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #388e3c;
            }
        """)
        self.btn_launch_engine.clicked.connect(self._on_launch_engine)
        engine_bar.addWidget(self.btn_launch_engine)

        self.btn_restart_engine = QPushButton("🔄 Restart Browser")
        self.btn_restart_engine.setStyleSheet("""
            QPushButton {
                background-color: #c62828;
                color: #ffffff;
                font-size: 11px;
                font-weight: bold;
                padding: 4px 10px;
                border: none;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #d32f2f;
            }
        """)
        self.btn_restart_engine.clicked.connect(self._on_restart_engine)
        engine_bar.addWidget(self.btn_restart_engine)

        engine_bar.addStretch()
        crawl_layout.addLayout(engine_bar)

        # First row: Geographic Target (Continent & Country)
        geo_row = QHBoxLayout()
        geo_row.setSpacing(12)

        lbl_geo = QLabel("🌍 Target Region:")
        lbl_geo.setStyleSheet("font-weight: bold; color: #ffb74d;")
        geo_row.addWidget(lbl_geo)

        self.cb_crawl_continent = QComboBox()
        self.cb_crawl_continent.addItems([
            "Middle East & Gulf",
            "Europe",
            "North America",
            "Asia-Pacific",
            "Worldwide",
        ])
        self.cb_crawl_continent.setStyleSheet("background-color: #262626; color: white; padding: 5px; border: 1px solid #444; border-radius: 4px;")
        self.cb_crawl_continent.currentTextChanged.connect(self._on_crawl_continent_changed)
        geo_row.addWidget(self.cb_crawl_continent)

        self.cb_crawl_country = QComboBox()
        self.cb_crawl_country.setStyleSheet("background-color: #262626; color: white; padding: 5px; border: 1px solid #444; border-radius: 4px; min-width: 180px;")
        self._populate_crawl_countries("Middle East & Gulf")
        geo_row.addWidget(self.cb_crawl_country)

        geo_row.addWidget(QLabel("📅 Range:"))
        self.cb_crawl_date = QComboBox()
        self.cb_crawl_date.addItems([
            "Anytime",
            "Today (24h)",
            "Within 7 Days",
            "Within 14 Days",
            "Within 1 Month (30 Days)",
        ])
        self.cb_crawl_date.setStyleSheet("background-color: #262626; color: #81c784; font-weight: bold; padding: 4px 8px; border: 1px solid #444; border-radius: 4px;")
        geo_row.addWidget(self.cb_crawl_date)

        geo_row.addWidget(QLabel("Pages:"))
        self.sp_pages = QSpinBox()
        self.sp_pages.setRange(1, 10)
        self.sp_pages.setValue(2)
        self.sp_pages.setStyleSheet("background-color: #262626; color: white; padding: 4px; border: 1px solid #444;")
        geo_row.addWidget(QLabel("🌐 Portal:"))
        self.cb_crawl_portal = QComboBox()
        self.cb_crawl_portal.addItems([
            "All Portals (Combined)",
            "Indeed (Global)",
            "JobLeads.com (Executive)",
        ])
        self.cb_crawl_portal.setStyleSheet("background-color: #262626; color: #80deea; font-weight: bold; padding: 4px 8px; border: 1px solid #444; border-radius: 4px;")
        geo_row.addWidget(self.cb_crawl_portal)

        geo_row.addStretch()

        self.btn_crawl = QPushButton("🚀  Start Job Search")
        self.btn_crawl.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_crawl.setStyleSheet("""
            QPushButton {
                background-color: #e65100;
                color: #ffffff;
                font-weight: bold;
                padding: 7px 18px;
                border: none;
                border-radius: 6px;
                font-size: 13px;
            }
            QPushButton:hover {
                background-color: #f57c00;
            }
        """)
        self.btn_crawl.clicked.connect(self.on_start_crawl)
        geo_row.addWidget(self.btn_crawl)

        self.btn_stop_crawl = QPushButton("Stop")
        self.btn_stop_crawl.setEnabled(False)
        self.btn_stop_crawl.setStyleSheet("background-color: #333333; color: #888888; padding: 7px 12px; border-radius: 6px;")
        self.btn_stop_crawl.clicked.connect(self.on_stop_crawl)
        geo_row.addWidget(self.btn_stop_crawl)

        self.btn_reset_crawl = QPushButton("🧹 Reset Form")
        self.btn_reset_crawl.setToolTip("Reset crawler criteria to defaults")
        self.btn_reset_crawl.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_reset_crawl.setStyleSheet("""
            QPushButton {
                background-color: #37474f;
                color: #eceff1;
                font-weight: 500;
                padding: 7px 12px;
                border: none;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #455a64;
            }
        """)
        self.btn_reset_crawl.clicked.connect(self.on_reset_crawl_form)
        geo_row.addWidget(self.btn_reset_crawl)

        crawl_layout.addLayout(geo_row)

        # Second row: Roles & Industry Chips / Checkboxes
        filters_row = QHBoxLayout()
        filters_row.setSpacing(14)

        lbl_roles = QLabel("👔 Roles:")
        lbl_roles.setStyleSheet("font-weight: bold; color: #80deea; font-size: 12px;")
        filters_row.addWidget(lbl_roles)

        self.cb_role_select = QComboBox()
        self.cb_role_select.addItems(["All Management Roles"] + TARGET_ROLES)
        self.cb_role_select.setStyleSheet("background-color: #262626; color: white; padding: 4px 8px; border: 1px solid #444; border-radius: 4px;")
        filters_row.addWidget(self.cb_role_select)

        lbl_ind = QLabel("🏭 Industry Sector:")
        lbl_ind.setStyleSheet("font-weight: bold; color: #a5d6a7; font-size: 12px;")
        filters_row.addWidget(lbl_ind)

        self.cb_industry_select = QComboBox()
        self.cb_industry_select.addItems(["All Furniture & Interiors"] + TARGET_INDUSTRIES)
        self.cb_industry_select.setStyleSheet("background-color: #262626; color: white; padding: 4px 8px; border: 1px solid #444; border-radius: 4px;")
        filters_row.addWidget(self.cb_industry_select)

        # CAD/CAM software target in crawler
        lbl_sw = QLabel("⚡ Software:")
        lbl_sw.setStyleSheet("font-weight: bold; color: #ffd54f; font-size: 12px;")
        filters_row.addWidget(lbl_sw)

        self.cb_crawl_software = QComboBox()
        self.cb_crawl_software.addItems([
            "Any Software",
            "Polyboard 3D ⭐",
            "Vectric Aspire ⭐",
            "Polyboard + Aspire",
            "AlphaCAM",
            "WoodWOP",
            "bSolid",
            "Cabinet Vision",
        ])
        self.cb_crawl_software.setStyleSheet("background-color: #262626; color: #ffd54f; font-weight: bold; padding: 4px 8px; border: 1px solid #444; border-radius: 4px;")
        filters_row.addWidget(self.cb_crawl_software)

        # Visa sponsorship target in crawler
        self.chk_visa_crawl = QCheckBox("🛂 Visa Sponsorship Only")
        self.chk_visa_crawl.setStyleSheet("color: #80cbc4; font-weight: bold; font-size: 11px;")
        filters_row.addWidget(self.chk_visa_crawl)

        # Custom refinement
        filters_row.addWidget(QLabel("Custom Keyword:"))
        self.txt_custom_kw = QLineEdit()
        self.txt_custom_kw.setPlaceholderText("e.g. hotel, CNC, solid wood")
        self.txt_custom_kw.setClearButtonEnabled(True)
        self.txt_custom_kw.setStyleSheet("background-color: #262626; color: white; padding: 4px 8px; border: 1px solid #444; border-radius: 4px;")
        filters_row.addWidget(self.txt_custom_kw)

        filters_row.addStretch()
        crawl_layout.addLayout(filters_row)

        # Status / Log banner
        self.lbl_crawl_status = QLabel("Ready to search. Select region and click Crawl.")
        self.lbl_crawl_status.setStyleSheet("color: #888888; font-size: 11px;")
        crawl_layout.addWidget(self.lbl_crawl_status)

        main_layout.addWidget(crawl_box)

        # ---------------- 3. Explorer Filter Bar ----------------
        filter_box = QHBoxLayout()
        filter_box.setSpacing(10)

        filter_box.addWidget(QLabel("Filter By:"))

        # Continent filter
        self.filter_continent = QComboBox()
        self.filter_continent.addItem("All Continents")
        self.filter_continent.addItems([
            "Middle East & Gulf",
            "Europe",
            "North America",
            "Asia-Pacific",
        ])
        self.filter_continent.setStyleSheet("background-color: #1e1e1e; color: white; padding: 5px; border: 1px solid #444; border-radius: 4px;")
        self.filter_continent.currentTextChanged.connect(self._on_filter_continent_changed)
        filter_box.addWidget(self.filter_continent)

        # Country filter
        self.filter_country = QComboBox()
        self.filter_country.setStyleSheet("background-color: #1e1e1e; color: white; padding: 5px; border: 1px solid #444; border-radius: 4px;")
        self.filter_country.addItem("All Countries")
        for c in get_all_countries():
            self.filter_country.addItem(c.display_name, c.name)
        self.filter_country.currentTextChanged.connect(self.apply_table_filters)
        filter_box.addWidget(self.filter_country)

        # Role filter
        self.filter_role = QComboBox()
        self.filter_role.addItem("All Roles")
        self.filter_role.addItems(TARGET_ROLES)
        self.filter_role.setStyleSheet("background-color: #1e1e1e; color: white; padding: 5px; border: 1px solid #444; border-radius: 4px;")
        self.filter_role.currentTextChanged.connect(self.apply_table_filters)
        filter_box.addWidget(self.filter_role)

        # Industry filter
        self.filter_industry = QComboBox()
        self.filter_industry.addItem("All Industries")
        self.filter_industry.addItems(TARGET_INDUSTRIES)
        self.filter_industry.setStyleSheet("background-color: #1e1e1e; color: white; padding: 5px; border: 1px solid #444; border-radius: 4px;")
        self.filter_industry.currentTextChanged.connect(self.apply_table_filters)
        filter_box.addWidget(self.filter_industry)

        # Software filter
        self.filter_software = QComboBox()
        self.filter_software.addItems([
            "All Software",
            "Polyboard 3D ⭐",
            "Vectric Aspire ⭐",
            "Polyboard or Aspire ⭐",
            "AlphaCAM",
            "WoodWOP",
            "Any CAD/CAM Software",
        ])
        self.filter_software.setStyleSheet("background-color: #1e1e1e; color: #ffd54f; font-weight: bold; padding: 5px; border: 1px solid #444; border-radius: 4px;")
        self.filter_software.currentTextChanged.connect(self.apply_table_filters)
        filter_box.addWidget(self.filter_software)

        # Status filter
        self.filter_status = QComboBox()
        self.filter_status.addItems([
            "All Statuses",
            "SAVED",
            "APPLIED",
            "INTERVIEWING",
            "OFFERED",
            "DISCOVERED",
        ])
        self.filter_status.setStyleSheet("background-color: #1e1e1e; color: white; padding: 5px; border: 1px solid #444; border-radius: 4px;")
        self.filter_status.currentTextChanged.connect(self.apply_table_filters)
        filter_box.addWidget(self.filter_status)

        # Date filter
        self.filter_date = QComboBox()
        self.filter_date.addItems([
            "All Dates",
            "Today (24h)",
            "Within 7 Days",
            "Within 14 Days",
            "Within 1 Month (30 Days)",
        ])
        self.filter_date.setStyleSheet("background-color: #1e1e1e; color: #81c784; font-weight: bold; padding: 5px; border: 1px solid #444; border-radius: 4px;")
        self.filter_date.currentTextChanged.connect(self.apply_table_filters)
        filter_box.addWidget(self.filter_date)

        # Visa sponsorship filter
        self.filter_visa = QComboBox()
        self.filter_visa.addItems([
            "All Jobs",
            "🛂 Visa Sponsored Only",
        ])
        self.filter_visa.setStyleSheet("background-color: #1e1e1e; color: #80cbc4; font-weight: bold; padding: 5px; border: 1px solid #444; border-radius: 4px;")
        self.filter_visa.currentTextChanged.connect(self.apply_table_filters)
        filter_box.addWidget(self.filter_visa)

        # Source portal filter
        self.filter_portal = QComboBox()
        self.filter_portal.addItems([
            "All Portals",
            "Indeed",
            "JobLeads",
        ])
        self.filter_portal.setStyleSheet("background-color: #1e1e1e; color: #80deea; font-weight: bold; padding: 5px; border: 1px solid #444; border-radius: 4px;")
        self.filter_portal.currentTextChanged.connect(self.apply_table_filters)
        filter_box.addWidget(self.filter_portal)

        # Search box
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("🔍 Search title, company, location...")
        self.txt_search.setClearButtonEnabled(True)
        self.txt_search.setStyleSheet("background-color: #1e1e1e; color: white; padding: 5px 10px; border: 1px solid #444; border-radius: 4px;")
        self.txt_search.textChanged.connect(self.apply_table_filters)
        filter_box.addWidget(self.txt_search)

        btn_clear = QPushButton("🧹 Clear Filters")
        btn_clear.setToolTip("Reset all filters to defaults and show all jobs")
        btn_clear.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_clear.setStyleSheet("""
            QPushButton {
                background-color: #37474f;
                color: #eceff1;
                font-weight: bold;
                padding: 5px 10px;
                border: none;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #455a64;
            }
        """)
        btn_clear.clicked.connect(self.on_clear_table_filters)
        filter_box.addWidget(btn_clear)

        btn_refresh = QPushButton("🔄")
        btn_refresh.setToolTip("Refresh table")
        btn_refresh.setStyleSheet("background-color: #2a2a2a; color: white; padding: 5px 10px; border-radius: 4px;")
        btn_refresh.clicked.connect(self.load_data)
        filter_box.addWidget(btn_refresh)

        btn_export = QPushButton("📥  Export CSV")
        btn_export.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_export.setStyleSheet("background-color: #2e7d32; color: white; font-weight: bold; padding: 5px 12px; border-radius: 4px;")
        btn_export.clicked.connect(self.on_export_csv)
        filter_box.addWidget(btn_export)

        btn_clear_list = QPushButton("🗑️  Clear All Jobs")
        btn_clear_list.setToolTip("Permanently clear and empty all scraped jobs from the database")
        btn_clear_list.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_clear_list.setStyleSheet("""
            QPushButton {
                background-color: #b71c1c;
                color: #ffffff;
                font-weight: bold;
                padding: 5px 12px;
                border: none;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #d32f2f;
            }
        """)
        btn_clear_list.clicked.connect(self.on_clear_all_jobs)
        filter_box.addWidget(btn_clear_list)

        main_layout.addLayout(filter_box)

        # ---------------- 4. Jobs Table ----------------
        self.table = QTableWidget()
        self.table.setColumnCount(10)
        self.table.setHorizontalHeaderLabels([
            "Status",
            "Role Category",
            "Job Title",
            "⚡ Software",
            "🛂 Visa Support",
            "Company",
            "Country & Location",
            "Salary",
            "Posted",
            "🔗 Direct Link",
        ])
        self.table.setStyleSheet("""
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
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)  # Job Title stretch
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_context_menu)
        self.table.doubleClicked.connect(self._on_table_double_clicked)
        self.table.cellClicked.connect(self._on_table_cell_clicked)

        # Delete key shortcut on table
        del_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Delete), self.table)
        del_shortcut.activated.connect(self.delete_selected_jobs)

        main_layout.addWidget(self.table, 1)

    def _populate_crawl_countries(self, continent: str) -> None:
        self.cb_crawl_country.clear()
        countries = get_countries_for_continent(continent)
        for c in countries:
            self.cb_crawl_country.addItem(c.display_name, c)

    def _on_crawl_continent_changed(self, continent: str) -> None:
        self._populate_crawl_countries(continent)

    def _on_filter_continent_changed(self, continent: str) -> None:
        # Update country filter options
        self.filter_country.blockSignals(True)
        self.filter_country.clear()
        self.filter_country.addItem("All Countries")
        countries = get_countries_for_continent(continent)
        for c in countries:
            self.filter_country.addItem(c.display_name, c.name)
        self.filter_country.blockSignals(False)
        self.apply_table_filters()

    def on_start_crawl(self) -> None:
        if self.is_crawling:
            return

        country: Optional[CountryInfo] = self.cb_crawl_country.currentData()
        if not country:
            QMessageBox.warning(self, "Country Required", "Please select a target country to search.")
            return

        role = self.cb_role_select.currentText()
        if role == "All Management Roles":
            role = None

        industry = self.cb_industry_select.currentText()
        if industry == "All Furniture & Interiors":
            industry = None

        software = self.cb_crawl_software.currentText()
        if software == "Any Software":
            software = None

        custom_kw = self.txt_custom_kw.text().strip() or None
        pages = self.sp_pages.value()
        crawl_date = self.cb_crawl_date.currentText()
        date_range_val = None if crawl_date == "Anytime" else crawl_date
        visa_only = self.chk_visa_crawl.isChecked()
        portal_text = self.cb_crawl_portal.currentText()
        if "Indeed" in portal_text:
            portal_mode = "indeed"
        elif "JobLeads" in portal_text:
            portal_mode = "jobleads"
        else:
            portal_mode = "all"

        self.is_crawling = True
        self.btn_crawl.setEnabled(False)
        self.btn_stop_crawl.setEnabled(True)
        self.lbl_crawl_status.setText(f"Starting crawl for {country.display_name} ({portal_mode.title()})...")

        def worker():
            try:
                use_brave = self.chk_use_brave.isChecked()
                stats = self.crawler.crawl_search(
                    country=country,
                    role=role,
                    industry=industry,
                    software=software,
                    custom_query=custom_kw,
                    date_range=date_range_val,
                    visa_only=visa_only,
                    portal=portal_mode,
                    max_pages=pages,
                    use_brave_browser=use_brave,
                    status_callback=lambda msg: self.signals.status.emit(msg),
                )
                self.signals.finished.emit(stats)
            except Exception as e:
                self.signals.status.emit(f"Error during crawl: {e}")
                self.signals.finished.emit({"error": str(e)})

        threading.Thread(target=worker, daemon=True).start()

    def on_stop_crawl(self) -> None:
        self.crawler.cancel()
        self.btn_stop_crawl.setEnabled(False)
        self.lbl_crawl_status.setText("Stopping crawl...")

    def on_reset_crawl_form(self) -> None:
        """Reset crawler search criteria to start a new search."""
        self.cb_crawl_continent.setCurrentIndex(0)
        self.cb_crawl_date.setCurrentIndex(0)
        self.cb_crawl_portal.setCurrentIndex(0)
        self.sp_pages.setValue(2)
        self.cb_role_select.setCurrentIndex(0)
        self.cb_industry_select.setCurrentIndex(0)
        self.cb_crawl_software.setCurrentIndex(0)
        self.chk_visa_crawl.setChecked(False)
        self.txt_custom_kw.clear()
        self.lbl_crawl_status.setText("Search form reset. Ready to configure new search.")

    def _on_crawl_status(self, msg: str) -> None:
        self.lbl_crawl_status.setText(msg)

    def _on_crawl_finished(self, stats: dict) -> None:
        self.is_crawling = False
        self.btn_crawl.setEnabled(True)
        self.btn_stop_crawl.setEnabled(False)
        self.load_data()
        self._update_engine_status()

    def _update_engine_status(self) -> None:
        from app.crawler.brave_bridge import BraveBridge
        port_ok = BraveBridge.is_port_listening(timeout=0.3)
        if self.chk_use_brave.isChecked():
            if port_ok:
                self.lbl_engine_status.setText("🌐 Browser Engine: Brave Bridge ● Connected (Port 9222) 🟢")
                self.lbl_engine_status.setStyleSheet("font-size: 11px; font-weight: bold; color: #81c784;")
            else:
                self.lbl_engine_status.setText("🌐 Browser Engine: Brave Bridge Selected (Will auto-launch) 🟡")
                self.lbl_engine_status.setStyleSheet("font-size: 11px; font-weight: bold; color: #ffb74d;")
        else:
            self.lbl_engine_status.setText("🌐 Browser Engine: Automated Anti-Bot Engine Active ⚡ (Auto-Solves Cloudflare)")
            self.lbl_engine_status.setStyleSheet("font-size: 11px; font-weight: bold; color: #80deea;")

    def _on_launch_engine(self) -> None:
        from app.crawler.brave_bridge import BraveBridge
        ok, msg = BraveBridge.launch_brave()
        self._update_engine_status()
        if ok:
            QMessageBox.information(self, "Browser Engine", msg)
        else:
            QMessageBox.warning(self, "Browser Engine", msg)

    def _on_restart_engine(self) -> None:
        from app.crawler.brave_bridge import BraveBridge
        ok, msg = BraveBridge.restart_brave()
        self._update_engine_status()
        if ok:
            QMessageBox.information(self, "Browser Engine", msg)
        else:
            QMessageBox.warning(self, "Browser Engine", msg)

    def load_data(self) -> None:
        """Fetch matching jobs from database and populate table."""
        self.apply_table_filters()
        self.update_stats_counter()

    def update_stats_counter(self) -> None:
        stats = self.repo.get_stats()
        self.lbl_stats.setText(
            f"📊 Total Jobs: {stats['total']}  •  ⭐ Saved: {stats['saved']}  •  "
            f"📩 Applied: {stats['applied']}  •  📅 Interview: {stats['interview']}"
        )

    def on_clear_table_filters(self) -> None:
        """Reset all table filters to defaults and reload all jobs."""
        self.txt_search.blockSignals(True)
        self.txt_search.clear()
        self.txt_search.blockSignals(False)

        self.filter_continent.blockSignals(True)
        self.filter_continent.setCurrentIndex(0)
        self.filter_continent.blockSignals(False)

        self._on_filter_continent_changed("All Continents")

        self.filter_role.blockSignals(True)
        self.filter_role.setCurrentIndex(0)
        self.filter_role.blockSignals(False)

        self.filter_industry.blockSignals(True)
        self.filter_industry.setCurrentIndex(0)
        self.filter_industry.blockSignals(False)

        self.filter_software.blockSignals(True)
        self.filter_software.setCurrentIndex(0)
        self.filter_software.blockSignals(False)

        self.filter_status.blockSignals(True)
        self.filter_status.setCurrentIndex(0)
        self.filter_status.blockSignals(False)

        self.filter_date.blockSignals(True)
        self.filter_date.setCurrentIndex(0)
        self.filter_date.blockSignals(False)

        self.filter_visa.blockSignals(True)
        self.filter_visa.setCurrentIndex(0)
        self.filter_visa.blockSignals(False)

        self.filter_portal.blockSignals(True)
        self.filter_portal.setCurrentIndex(0)
        self.filter_portal.blockSignals(False)

        self.load_data()

    def apply_table_filters(self) -> None:
        continent = self.filter_continent.currentText()
        country = self.filter_country.currentData()
        role = self.filter_role.currentText()
        industry = self.filter_industry.currentText()
        software = self.filter_software.currentText()
        status = self.filter_status.currentText()
        search = self.txt_search.text().strip() or None
        date_range = self.filter_date.currentText()
        date_range_val = None if date_range in ("All Dates", "Anytime") else date_range
        visa_filter = self.filter_visa.currentText()
        visa_only = (visa_filter == "🛂 Visa Sponsored Only")
        portal_filter = self.filter_portal.currentText()
        portal_val = None if portal_filter == "All Portals" else portal_filter

        self.current_jobs = self.repo.query_jobs(
            continent=continent,
            country=country,
            role=role,
            industry=industry,
            software=software,
            status=status,
            search=search,
            date_range=date_range_val,
            visa_only=visa_only,
            portal=portal_val,
            limit=300,
        )

        self.table.setRowCount(len(self.current_jobs))
        now = datetime.utcnow()
        for row, job in enumerate(self.current_jobs):
            # Col 0: Status
            status_item = QTableWidgetItem(job.status)
            status_colors = {
                "SAVED": "#ffb74d",
                "APPLIED": "#64b5f6",
                "INTERVIEWING": "#ba68c8",
                "OFFERED": "#81c784",
                "DISCOVERED": "#90a4ae",
            }
            status_item.setForeground(QBrush(QColor(status_colors.get(job.status, "#ffffff"))))
            status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.table.setItem(row, 0, status_item)

            # Col 1: Role Category
            role_item = QTableWidgetItem(job.role_category or "Management")
            role_item.setForeground(QBrush(QColor("#80deea")))
            self.table.setItem(row, 1, role_item)

            # Col 2: Title
            title_item = QTableWidgetItem(job.title)
            title_item.setToolTip(f"{job.title}\n(Double-click row to open job link directly in browser)")
            self.table.setItem(row, 2, title_item)

            # Col 3: CAD/CAM Software
            if job.software_tags:
                sw_display = f"⚡ {job.software_tags}"
            else:
                sw_display = "—"
            sw_item = QTableWidgetItem(sw_display)
            if job.software_tags and any(s in job.software_tags for s in ("Polyboard", "Aspire", "Vectric")):
                sw_item.setForeground(QBrush(QColor("#ffd54f")))
            elif job.software_tags:
                sw_item.setForeground(QBrush(QColor("#80cbc4")))
            else:
                sw_item.setForeground(QBrush(QColor("#616161")))
            self.table.setItem(row, 3, sw_item)

            # Col 4: Visa Support
            if job.visa_sponsorship:
                v_display = f"🛂 {job.visa_tags or 'Sponsored'}"
                v_color = "#81c784"
            else:
                v_display = "—"
                v_color = "#616161"
            v_item = QTableWidgetItem(v_display)
            v_item.setForeground(QBrush(QColor(v_color)))
            if job.visa_sponsorship:
                v_item.setToolTip(f"Visa Sponsorship / Relocation Support:\n{job.visa_tags or 'Yes'}")
            self.table.setItem(row, 4, v_item)

            # Col 5: Company & Portal Badge
            source_domain = (job.source_domain or "").lower()
            portal_label = "JobLeads" if "jobleads" in source_domain else "Indeed"
            comp_display = f"{job.company or 'Confidential'}  [{portal_label}]"
            comp_item = QTableWidgetItem(comp_display)
            comp_item.setForeground(QBrush(QColor("#e0e0e0")))
            comp_item.setToolTip(f"Company: {job.company or 'Confidential'}\nPortal: {portal_label}")
            self.table.setItem(row, 5, comp_item)

            # Col 6: Country & Location
            country_info = get_country_by_name(job.country)
            flag = country_info.flag if country_info else "🌐"
            loc_text = f"{flag} {job.location}"
            loc_item = QTableWidgetItem(loc_text)
            self.table.setItem(row, 6, loc_item)

            # Col 7: Salary
            sal_text = job.salary_text or "—"
            sal_item = QTableWidgetItem(sal_text)
            if job.salary_text:
                sal_item.setForeground(QBrush(QColor("#a5d6a7")))
            else:
                sal_item.setForeground(QBrush(QColor("#757575")))
            self.table.setItem(row, 7, sal_item)

            # Col 8: Posted Date
            dt_display = job.posted_date_text or "—"
            color = "#90a4ae"

            if job.posted_date:
                delta_days = max(0, (now - job.posted_date).days)
                if delta_days <= 1:
                    dt_display = f"🟢 {job.posted_date_text or 'Today'}"
                    color = "#81c784"
                elif delta_days <= 7:
                    dt_display = f"🟡 {job.posted_date_text or f'{delta_days}d ago'}"
                    color = "#ffd54f"
                elif delta_days <= 14:
                    dt_display = f"🔵 {job.posted_date_text or f'{delta_days}d ago'}"
                    color = "#64b5f6"
                else:
                    dt_display = f"⚪ {job.posted_date_text or f'{delta_days}d ago'}"
                    color = "#90a4ae"
            elif job.posted_date_text:
                p_lower = job.posted_date_text.lower()
                if any(k in p_lower for k in ("today", "just", "aujourd", "heute", "hoy", "اليوم")):
                    dt_display = f"🟢 {job.posted_date_text}"
                    color = "#81c784"
                else:
                    dt_display = f"📅 {job.posted_date_text}"
                    color = "#b0bec5"

            post_item = QTableWidgetItem(dt_display)
            post_item.setForeground(QBrush(QColor(color)))
            if job.posted_date:
                post_item.setToolTip(
                    f"Estimated Post Date: {job.posted_date.strftime('%Y-%m-%d')}\nRaw Text: {job.posted_date_text or 'N/A'}"
                )
            self.table.setItem(row, 8, post_item)

            # Col 9: Direct Link Action Button
            is_jl = "jobleads" in (job.source_domain or "").lower()
            btn_title = "🔗 JobLeads" if is_jl else "🔗 Indeed"
            btn_bg = "#283593" if is_jl else "#0277bd"
            btn_hover = "#3949ab" if is_jl else "#0288d1"
            btn_open = QPushButton(btn_title)
            btn_open.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_open.setStyleSheet(f"""
                QPushButton {{
                    background-color: {btn_bg};
                    color: #ffffff;
                    font-size: 11px;
                    font-weight: bold;
                    padding: 3px 8px;
                    border: none;
                    border-radius: 4px;
                }}
                QPushButton:hover {{
                    background-color: {btn_hover};
                }}
            """)
            btn_open.clicked.connect(lambda checked=False, u=job.url: QDesktopServices.openUrl(QUrl(u)))
            self.table.setCellWidget(row, 9, btn_open)

    def _on_table_double_clicked(self) -> None:
        row = self.table.currentRow()
        if 0 <= row < len(self.current_jobs):
            job = self.current_jobs[row]
            if job.url:
                QDesktopServices.openUrl(QUrl(job.url))

    def _on_table_cell_clicked(self, row: int, col: int) -> None:
        if col == 9 and 0 <= row < len(self.current_jobs):
            job = self.current_jobs[row]
            if job.url:
                QDesktopServices.openUrl(QUrl(job.url))

    def _show_context_menu(self, pos) -> None:
        row = self.table.rowAt(pos.y())
        if not (0 <= row < len(self.current_jobs)):
            return

        selected_model_indexes = self.table.selectionModel().selectedRows()
        selected_rows = sorted(set(idx.row() for idx in selected_model_indexes if 0 <= idx.row() < len(self.current_jobs)))
        if row not in selected_rows:
            selected_rows = [row]

        job = self.current_jobs[row]
        menu = QMenu(self)

        act_view = menu.addAction("👁️  View Full Details")
        menu.addSeparator()
        act_save = menu.addAction("⭐  Mark as Saved")
        act_apply = menu.addAction("📩  Mark as Applied")
        act_interview = menu.addAction("📅  Mark as Interviewing")
        menu.addSeparator()
        portal_name = "JobLeads" if "jobleads" in (job.source_domain or "").lower() else "Indeed"
        act_open_url = menu.addAction(f"🌐  Open on {portal_name} (Apply)")
        menu.addSeparator()
        del_label = f"🗑️  Delete Selected Jobs ({len(selected_rows)})" if len(selected_rows) > 1 else "🗑️  Delete Job"
        act_delete = menu.addAction(del_label)
        menu.addSeparator()
        act_clear_all = menu.addAction("💥  Clear All Jobs from Database...")

        action = menu.exec(self.table.viewport().mapToGlobal(pos))
        if action == act_view:
            dlg = JobDetailDialog(job, self.repo, self)
            dlg.exec()
            self.load_data()
        elif action == act_save:
            for r in selected_rows:
                self.repo.update_status(self.current_jobs[r].id, "SAVED")
            self.load_data()
        elif action == act_apply:
            for r in selected_rows:
                self.repo.update_status(self.current_jobs[r].id, "APPLIED")
            self.load_data()
        elif action == act_interview:
            for r in selected_rows:
                self.repo.update_status(self.current_jobs[r].id, "INTERVIEWING")
            self.load_data()
        elif action == act_open_url:
            if job.url:
                QDesktopServices.openUrl(QUrl(job.url))
        elif action == act_delete:
            self.delete_selected_jobs()
        elif action == act_clear_all:
            self.on_clear_all_jobs()

    def delete_selected_jobs(self) -> None:
        selected_model_indexes = self.table.selectionModel().selectedRows()
        selected_rows = sorted(set(idx.row() for idx in selected_model_indexes if 0 <= idx.row() < len(self.current_jobs)))

        if not selected_rows:
            curr = self.table.currentRow()
            if 0 <= curr < len(self.current_jobs):
                selected_rows = [curr]

        if not selected_rows:
            return

        count = len(selected_rows)
        if count == 1:
            title = self.current_jobs[selected_rows[0]].title
            msg = f"Are you sure you want to delete this job listing?\n\n\"{title}\""
        else:
            msg = f"Are you sure you want to delete {count} selected job listings from the database?"

        reply = QMessageBox.question(
            self,
            "Confirm Delete",
            msg,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            job_ids = [self.current_jobs[r].id for r in selected_rows]
            deleted = self.repo.delete_jobs(job_ids)
            self.lbl_crawl_status.setText(f"Deleted {deleted} job listing(s) from database.")
            self.load_data()

    def on_clear_all_jobs(self) -> None:
        total = self.repo.count_jobs()
        if total == 0:
            QMessageBox.information(self, "Clear Jobs", "The jobs list is already empty.")
            return

        reply = QMessageBox.question(
            self,
            "Clear All Jobs",
            f"Are you sure you want to permanently delete ALL {total} job listings from the database?\n\n"
            "This will completely clear the list and cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            deleted = self.repo.clear_all_jobs()
            self.lbl_crawl_status.setText(f"Successfully cleared all {deleted} job listings from database.")
            self.load_data()

    def on_export_csv(self) -> None:
        if not self.current_jobs:
            QMessageBox.information(self, "Export", "No job listings to export.")
            return

        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Job Listings",
            "furniture_jobs_export.csv",
            "CSV Files (*.csv);;All Files (*)",
        )
        if not path:
            return

        try:
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow([
                    "ID",
                    "Status",
                    "Role Category",
                    "Job Title",
                    "CAD/CAM Software",
                    "Visa Sponsorship",
                    "Visa Tags",
                    "Company",
                    "Location",
                    "Country",
                    "Continent",
                    "Industry Tags",
                    "Salary",
                    "Date Posted Text",
                    "Estimated Post Date",
                    "URL",
                    "Notes",
                ])
                for j in self.current_jobs:
                    writer.writerow([
                        j.id,
                        j.status,
                        j.role_category,
                        j.title,
                        j.software_tags or "",
                        "Yes" if j.visa_sponsorship else "No",
                        j.visa_tags or "",
                        j.company,
                        j.location,
                        j.country,
                        j.continent,
                        j.industry_tags,
                        j.salary_text or "",
                        j.posted_date_text or "",
                        j.posted_date.strftime("%Y-%m-%d") if j.posted_date else "",
                        j.url,
                        j.notes or "",
                    ])

            QMessageBox.information(
                self,
                "Export Complete",
                f"Successfully exported {len(self.current_jobs)} job listings to:\n{path}",
            )
        except Exception as e:
            QMessageBox.critical(self, "Export Failed", f"Could not write CSV file:\n{e}")
