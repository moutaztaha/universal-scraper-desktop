"""Crawler execution view with URL analysis, test modes, controls, and live logs."""

from __future__ import annotations

import threading
from typing import Optional
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QComboBox,
    QProgressBar,
    QTextEdit,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QFrame,
    QSpinBox,
    QCheckBox,
    QMessageBox,
    QDialog,
    QDialogButtonBox,
)
from PySide6.QtCore import Qt, Signal, QObject
from urllib.parse import urlparse
from app.profiles.loader import ProfileLoader
from app.adapters.detector import SiteDetector
from app.crawler.job_manager import job_manager
from app.crawler.events import CrawlProgressEvent
from app.database.database import get_session_factory
from app.database.repository import Repository
from app.config import config


class CrawlerSignals(QObject):
    """Signals for thread-safe UI updates from background crawler workers."""
    progress = Signal(object)
    log = Signal(str)
    test_complete = Signal(object)
    detection_complete = Signal(object)
    brave_status = Signal(bool, str)


class ResumeJobDialog(QDialog):
    """Dialog allowing user to inspect and resume unfinished or interrupted crawl jobs."""

    def __init__(self, incomplete_jobs: list, parent: QWidget | None = None):
        super().__init__(parent)
        self.setWindowTitle("Resume Interrupted Crawl Job")
        self.resize(750, 320)
        self.setStyleSheet("background-color: #242424; color: #ffffff;")
        self.selected_job_id: Optional[int] = None

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Select an incomplete or saved job to resume from its last checkpoint:"))

        self.tbl_jobs = QTableWidget(len(incomplete_jobs), 7)
        self.tbl_jobs.setHorizontalHeaderLabels(["Job ID", "Domain", "Status", "Stage", "Pages", "Topics", "Checkpoint"])
        self.tbl_jobs.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.tbl_jobs.setSelectionBehavior(QTableWidget.SelectRows)
        self.tbl_jobs.setStyleSheet("background-color: #1a1a1a; color: #ffffff; gridline-color: #333;")

        self.jobs_data = incomplete_jobs
        for row, j in enumerate(incomplete_jobs):
            self.tbl_jobs.setItem(row, 0, QTableWidgetItem(str(j["job_id"])))
            self.tbl_jobs.setItem(row, 1, QTableWidgetItem(j.get("domain", "")))
            self.tbl_jobs.setItem(row, 2, QTableWidgetItem(j.get("status", "")))
            self.tbl_jobs.setItem(row, 3, QTableWidgetItem(j.get("stage", "")))
            self.tbl_jobs.setItem(row, 4, QTableWidgetItem(str(j.get("pages_processed", 0))))
            self.tbl_jobs.setItem(row, 5, QTableWidgetItem(str(j.get("topics_processed", 0))))
            has_chk = "Yes (Ready)" if j.get("has_checkpoint") else "No"
            self.tbl_jobs.setItem(row, 6, QTableWidgetItem(has_chk))

        layout.addWidget(self.tbl_jobs)

        btn_row = QHBoxLayout()
        btn_resume = QPushButton("Resume Selected Job")
        btn_resume.setStyleSheet("background-color: #00bcd4; color: white; padding: 6px 16px; font-weight: bold; border-radius: 4px;")
        btn_resume.clicked.connect(self._on_resume_clicked)
        btn_cancel = QPushButton("Cancel")
        btn_cancel.setStyleSheet("background-color: #444; color: white; padding: 6px 14px; border-radius: 4px;")
        btn_cancel.clicked.connect(self.reject)

        btn_row.addStretch()
        btn_row.addWidget(btn_resume)
        btn_row.addWidget(btn_cancel)
        layout.addLayout(btn_row)

    def _on_resume_clicked(self) -> None:
        selected_rows = self.tbl_jobs.selectionModel().selectedRows()
        if not selected_rows:
            QMessageBox.warning(self, "Selection Required", "Please select a job to resume.")
            return
        row = selected_rows[0].row()
        self.selected_job_id = self.jobs_data[row]["job_id"]
        self.accept()


class CrawlerView(QWidget):
    """Main crawler controls, URL input, auto-detection, and live progress."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.profile_loader = ProfileLoader()
        self.detector = SiteDetector(self.profile_loader)
        self.signals = CrawlerSignals()

        self.current_job_id: Optional[int] = None
        self._init_ui()
        self._connect_signals()
        self._load_profiles()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)

        # Header
        header = QLabel("Web Crawler & Scraper Engine")
        header.setStyleSheet("font-size: 20px; font-weight: bold; color: #ffffff;")
        layout.addWidget(header)

        # URL Input & Auto-Detect
        url_frame = QFrame()
        url_frame.setStyleSheet("background-color: #242424; border: 1px solid #383838; border-radius: 6px; padding: 10px;")
        url_layout = QVBoxLayout(url_frame)

        input_row = QHBoxLayout()
        lbl_url = QLabel("Target URL:")
        lbl_url.setStyleSheet("font-weight: 500; color: #dddddd;")
        self.txt_url = QLineEdit("https://example-forum.org/forum/viewforum.php?f=508&order=20")
        self.txt_url.setStyleSheet("padding: 6px; background-color: #1a1a1a; color: #ffffff; border: 1px solid #444; border-radius: 4px;")
        
        self.btn_detect = QPushButton("Auto-Detect (Probe)")
        self.btn_detect.setStyleSheet("background-color: #2196f3; color: white; padding: 6px 14px; font-weight: 500; border-radius: 4px;")
        self.btn_detect.clicked.connect(self.on_auto_detect)

        input_row.addWidget(lbl_url)
        input_row.addWidget(self.txt_url)
        input_row.addWidget(self.btn_detect)
        url_layout.addLayout(input_row)

        # Proxy Configuration Row
        proxy_row = QHBoxLayout()
        lbl_proxy = QLabel("Proxy (HTTP/SOCKS5):")
        lbl_proxy.setStyleSheet("font-weight: 500; color: #dddddd;")
        self.txt_proxy = QLineEdit(config.http_proxy or "")
        self.txt_proxy.setPlaceholderText("e.g. http://127.0.0.1:8080 or socks5://127.0.0.1:1080 (Leave empty for system VPN/direct)")
        self.txt_proxy.setStyleSheet("padding: 6px; background-color: #1a1a1a; color: #ffffff; border: 1px solid #444; border-radius: 4px;")
        
        self.btn_test_proxy = QPushButton("Test Proxy")
        self.btn_test_proxy.setStyleSheet("background-color: #3f51b5; color: white; padding: 6px 14px; font-weight: 500; border-radius: 4px;")
        self.btn_test_proxy.clicked.connect(self.on_test_proxy)

        proxy_row.addWidget(lbl_proxy)
        proxy_row.addWidget(self.txt_proxy, 1)
        proxy_row.addWidget(self.btn_test_proxy)
        url_layout.addLayout(proxy_row)

        # Brave Browser (uVPN Extension) Integration Row
        brave_frame = QFrame()
        brave_frame.setStyleSheet("background-color: #1a222d; border: 1px solid #2d3b4e; border-radius: 4px;")
        brave_layout = QHBoxLayout(brave_frame)
        brave_layout.setContentsMargins(8, 4, 8, 4)

        self.chk_brave_vpn = QCheckBox("Route via Brave Browser (uVPN Extension)")
        self.chk_brave_vpn.setChecked(getattr(config, "use_brave_browser", False))
        self.chk_brave_vpn.setStyleSheet("font-weight: bold; color: #ffb74d;")
        self.chk_brave_vpn.toggled.connect(self.on_toggle_brave)

        self.btn_launch_brave = QPushButton("Launch Brave")
        self.btn_launch_brave.setStyleSheet("background-color: #e65100; color: white; padding: 4px 10px; font-weight: bold; border-radius: 4px;")
        self.btn_launch_brave.clicked.connect(self.on_launch_brave)

        self.btn_restart_brave = QPushButton("Restart Brave (Port 9222)")
        self.btn_restart_brave.setStyleSheet("background-color: #d32f2f; color: white; padding: 4px 10px; font-weight: bold; border-radius: 4px;")
        self.btn_restart_brave.clicked.connect(self.on_restart_brave)

        self.lbl_brave_status = QLabel("Checking Brave CDP...")
        self.lbl_brave_status.setStyleSheet("color: #aaaaaa; font-size: 11px;")

        brave_layout.addWidget(self.chk_brave_vpn)
        brave_layout.addWidget(self.btn_launch_brave)
        brave_layout.addWidget(self.btn_restart_brave)
        brave_layout.addWidget(self.lbl_brave_status, 1)
        url_layout.addWidget(brave_frame)

        # Detection Results Badge
        self.lbl_detection_result = QLabel("Enter a URL and click Auto-Detect to inspect live website structure...")
        self.lbl_detection_result.setStyleSheet("color: #4caf50; font-size: 12px; margin-top: 5px;")
        url_layout.addWidget(self.lbl_detection_result)

        layout.addWidget(url_frame)

        # Data Quality Metrics Banner
        self.metrics_frame = QFrame()
        self.metrics_frame.setStyleSheet("background-color: #1e262c; border: 1px solid #2e4050; border-radius: 6px; padding: 6px 12px;")
        metrics_layout = QHBoxLayout(self.metrics_frame)
        metrics_layout.setContentsMargins(10, 4, 10, 4)

        self.lbl_quality_metrics = QLabel("Data Quality: Ready (Will calculate completeness when crawling or analyzing)")
        self.lbl_quality_metrics.setStyleSheet("color: #80cbc4; font-weight: 500; font-size: 12px;")

        self.btn_retry_failed_banner = QPushButton("Retry Failed Topics")
        self.btn_retry_failed_banner.setStyleSheet("background-color: #f44336; color: white; padding: 4px 12px; font-weight: bold; border-radius: 4px; font-size: 11px;")
        self.btn_retry_failed_banner.clicked.connect(self.on_retry_failed_shortcut)
        self.btn_retry_failed_banner.setVisible(False)

        metrics_layout.addWidget(self.lbl_quality_metrics, 1)
        metrics_layout.addWidget(self.btn_retry_failed_banner)
        layout.addWidget(self.metrics_frame)

        # Options & Profile Selection
        opt_layout = QHBoxLayout()
        lbl_profile = QLabel("Site Profile:")
        lbl_profile.setStyleSheet("color: #dddddd;")
        self.cmb_profiles = QComboBox()
        self.cmb_profiles.setStyleSheet("background-color: #1a1a1a; color: #ffffff; padding: 4px; border: 1px solid #444;")

        lbl_mode = QLabel("Crawl Mode:")
        lbl_mode.setStyleSheet("color: #dddddd;")
        self.cmb_mode = QComboBox()
        self.cmb_mode.setStyleSheet("background-color: #1a1a1a; color: #ffffff; padding: 4px; border: 1px solid #444;")
        self.cmb_mode.addItems([
            "Crawl Everything (Stage A + B)",
            "Crawl Index Only (Stage A)",
            "Enrich Topics Only (Stage B)",
            "Retry Failed Topics",
            "Update Existing Topics",
        ])

        # Page Range Controls
        lbl_from = QLabel("From Page:")
        lbl_from.setStyleSheet("color: #dddddd;")
        self.spn_start_page = QSpinBox()
        self.spn_start_page.setRange(1, 50000)
        self.spn_start_page.setValue(1)
        self.spn_start_page.setToolTip("Start crawl from this page number (1 = beginning)")
        self.spn_start_page.setStyleSheet("background-color: #1a1a1a; color: #ffffff; padding: 4px; min-width: 60px;")

        lbl_to = QLabel("To Page:")
        lbl_to.setStyleSheet("color: #dddddd;")
        self.spn_end_page = QSpinBox()
        self.spn_end_page.setRange(0, 50000)
        self.spn_end_page.setSpecialValueText("End (All)")
        self.spn_end_page.setValue(0)
        self.spn_end_page.setToolTip("End page number (e.g. 10 to crawl pages 1 to 10), or 0 for all pages to the end")
        self.spn_end_page.setStyleSheet("background-color: #1a1a1a; color: #ffffff; padding: 4px; min-width: 80px;")

        self.chk_unlimited_pages = QCheckBox("Crawl All")
        self.chk_unlimited_pages.setChecked(True)
        self.chk_unlimited_pages.setStyleSheet("color: #dddddd;")

        def on_start_page_changed(val: int):
            if self.spn_end_page.value() > 0 and self.spn_end_page.value() < val:
                self.spn_end_page.setValue(val)

        def on_end_page_changed(val: int):
            self.chk_unlimited_pages.blockSignals(True)
            self.chk_unlimited_pages.setChecked(val == 0)
            self.chk_unlimited_pages.blockSignals(False)

        def on_unlimited_toggled(checked: bool):
            self.spn_end_page.blockSignals(True)
            if checked:
                self.spn_end_page.setValue(0)
            elif self.spn_end_page.value() == 0:
                self.spn_end_page.setValue(self.spn_start_page.value() + 9)
            self.spn_end_page.blockSignals(False)

        self.spn_start_page.valueChanged.connect(on_start_page_changed)
        self.spn_end_page.valueChanged.connect(on_end_page_changed)
        self.chk_unlimited_pages.toggled.connect(on_unlimited_toggled)

        def on_mode_changed(text: str):
            is_listing_crawl = "Stage A" in text or "Everything" in text
            self.spn_start_page.setEnabled(is_listing_crawl)
            self.spn_end_page.setEnabled(is_listing_crawl)
            self.chk_unlimited_pages.setEnabled(is_listing_crawl)
            if not is_listing_crawl:
                self.txt_log.append(f"[Mode Note] '{text}' processes topics already saved in your database. To crawl new listing pages from the web (e.g. Pages 20 to 30), select 'Crawl Everything (Stage A + B)'.")

        self.cmb_mode.currentTextChanged.connect(on_mode_changed)

        self.chk_update = QCheckBox("Update Existing")
        self.chk_update.setStyleSheet("color: #dddddd;")

        opt_layout.addWidget(lbl_profile)
        opt_layout.addWidget(self.cmb_profiles, 1)
        opt_layout.addWidget(lbl_mode)
        opt_layout.addWidget(self.cmb_mode, 1)
        opt_layout.addWidget(lbl_from)
        opt_layout.addWidget(self.spn_start_page)
        opt_layout.addWidget(lbl_to)
        opt_layout.addWidget(self.spn_end_page)
        opt_layout.addWidget(self.chk_unlimited_pages)
        opt_layout.addWidget(self.chk_update)
        layout.addLayout(opt_layout)

        # Control Buttons
        btn_layout = QHBoxLayout()

        self.btn_dry_run = QPushButton("Dry Run (1 Page)")
        self.btn_dry_run.setStyleSheet("background-color: #ff9800; color: white; padding: 8px 14px; font-weight: 500; border-radius: 4px;")
        self.btn_dry_run.clicked.connect(self.on_dry_run)

        self.btn_test_5 = QPushButton("Test First 5 Topics")
        self.btn_test_5.setStyleSheet("background-color: #9c27b0; color: white; padding: 8px 14px; font-weight: 500; border-radius: 4px;")
        self.btn_test_5.clicked.connect(self.on_test_5_topics)

        self.btn_start = QPushButton("Start Crawl")
        self.btn_start.setStyleSheet("background-color: #4caf50; color: white; padding: 8px 18px; font-weight: bold; border-radius: 4px;")
        self.btn_start.clicked.connect(self.on_start_crawl)

        self.btn_pause = QPushButton("Pause")
        self.btn_pause.setEnabled(False)
        self.btn_pause.setStyleSheet("background-color: #ff5722; color: white; padding: 8px 14px; border-radius: 4px;")
        self.btn_pause.clicked.connect(self.on_pause)

        self.btn_resume = QPushButton("Resume")
        self.btn_resume.setEnabled(False)
        self.btn_resume.setStyleSheet("background-color: #00bcd4; color: white; padding: 8px 14px; border-radius: 4px;")
        self.btn_resume.clicked.connect(self.on_resume)

        self.btn_resume_job = QPushButton("Resume Saved Job...")
        self.btn_resume_job.setStyleSheet("background-color: #0288d1; color: white; padding: 8px 14px; border-radius: 4px;")
        self.btn_resume_job.clicked.connect(self.on_open_resume_dialog)

        self.btn_cancel = QPushButton("Cancel")
        self.btn_cancel.setEnabled(False)
        self.btn_cancel.setStyleSheet("background-color: #e91e63; color: white; padding: 8px 14px; border-radius: 4px;")
        self.btn_cancel.clicked.connect(self.on_cancel)

        btn_layout.addWidget(self.btn_dry_run)
        btn_layout.addWidget(self.btn_test_5)
        btn_layout.addWidget(self.btn_start)
        btn_layout.addWidget(self.btn_pause)
        btn_layout.addWidget(self.btn_resume)
        btn_layout.addWidget(self.btn_resume_job)
        btn_layout.addWidget(self.btn_cancel)
        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        # Progress Status
        self.lbl_progress = QLabel("Status: Ready")
        self.lbl_progress.setStyleSheet("color: #00bcd4; font-weight: 500;")
        layout.addWidget(self.lbl_progress)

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
                height: 20px;
            }
            QProgressBar::chunk {
                background-color: #4caf50;
                border-radius: 4px;
            }
        """)
        layout.addWidget(self.progress_bar)

        # Preview Table (for Dry Run and samples)
        self.tbl_preview = QTableWidget(0, 4)
        self.tbl_preview.setHorizontalHeaderLabels(["Title", "URL", "Size", "External ID"])
        self.tbl_preview.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tbl_preview.setStyleSheet("background-color: #1c1c1c; color: #ffffff; gridline-color: #333;")
        self.tbl_preview.setMaximumHeight(150)
        layout.addWidget(QLabel("Extraction Preview / Sample Topics:"))
        layout.addWidget(self.tbl_preview)

        # Live Log Console
        layout.addWidget(QLabel("Live Crawl Engine Log:"))
        self.txt_log = QTextEdit()
        self.txt_log.setReadOnly(True)
        self.txt_log.setStyleSheet("background-color: #121212; color: #a4e786; font-family: Consolas, monospace; font-size: 11px;")
        layout.addWidget(self.txt_log)

    def _connect_signals(self) -> None:
        self.signals.progress.connect(self._on_progress_update)
        self.signals.log.connect(self._on_log_message)
        self.signals.test_complete.connect(self._on_test_complete)
        self.signals.detection_complete.connect(self._on_detection_complete)
        self.signals.brave_status.connect(self._on_brave_status_update)
        self.txt_url.editingFinished.connect(self.refresh_data_quality_metrics)
        self.refresh_brave_status()

    def _load_profiles(self) -> None:
        profiles = self.profile_loader.load_all_profiles()
        self.cmb_profiles.clear()
        for name in profiles.keys():
            self.cmb_profiles.addItem(name)
        # Default select SampleForum if available
        if "SampleForum" in profiles:
            self.cmb_profiles.setCurrentText("SampleForum")
        self.refresh_data_quality_metrics()

    def refresh_brave_status(self) -> None:
        """Check in the background if Brave CDP remote debugging port is reachable."""
        def worker():
            from app.crawler.brave_bridge import BraveBridge
            is_listening = BraveBridge.is_port_listening(timeout=1.0)
            msg = "● Brave CDP: Active (127.0.0.1:9222)" if is_listening else "○ Brave CDP: Disconnected"
            self.signals.brave_status.emit(is_listening, msg)
        threading.Thread(target=worker, daemon=True).start()

    def _on_brave_status_update(self, is_alive: bool, msg: str) -> None:
        self.lbl_brave_status.setText(msg)
        if is_alive:
            self.lbl_brave_status.setStyleSheet("color: #4caf50; font-size: 11px; font-weight: bold;")
            if not self.chk_brave_vpn.isChecked():
                self.chk_brave_vpn.setChecked(True)
        else:
            self.lbl_brave_status.setStyleSheet("color: #ff5252; font-size: 11px;")

    def on_toggle_brave(self, checked: bool) -> None:
        config.use_brave_browser = checked
        config.save_to_yaml()
        if checked:
            self.refresh_brave_status()

    def on_launch_brave(self) -> None:
        self.btn_launch_brave.setEnabled(False)
        self.chk_brave_vpn.setChecked(True)
        self.txt_log.append("Launching Brave browser with remote debugging on port 9222...")

        def worker():
            from app.crawler.brave_bridge import BraveBridge
            ok, msg = BraveBridge.launch_brave()
            self.signals.log.emit(msg)
            self.signals.brave_status.emit(ok, "● Brave CDP: Active (127.0.0.1:9222)" if ok else "○ Brave CDP: Disconnected")
            if not ok:
                self.signals.detection_complete.emit({"_alert_msg": msg})

        def enable_btn():
            time.sleep(2.0)
            self.btn_launch_brave.setEnabled(True)

        import time
        threading.Thread(target=worker, daemon=True).start()
        threading.Thread(target=enable_btn, daemon=True).start()

    def on_restart_brave(self) -> None:
        self.btn_restart_brave.setEnabled(False)
        self.chk_brave_vpn.setChecked(True)
        self.txt_log.append("Closing existing Brave instances and launching with remote debugging on port 9222...")

        def worker():
            from app.crawler.brave_bridge import BraveBridge
            ok, msg = BraveBridge.restart_brave()
            self.signals.log.emit(msg)
            self.signals.brave_status.emit(ok, "● Brave CDP: Active (127.0.0.1:9222)" if ok else "○ Brave CDP: Disconnected")
            if not ok:
                self.signals.detection_complete.emit({"_alert_msg": msg})

        def enable_btn():
            time.sleep(3.0)
            self.btn_restart_brave.setEnabled(True)

        import time
        threading.Thread(target=worker, daemon=True).start()
        threading.Thread(target=enable_btn, daemon=True).start()

    def _ensure_brave_route_if_listening(self) -> bool:
        """If port 9222 is active, ensure Brave routing is enabled so requests aren't blocked."""
        from app.crawler.brave_bridge import BraveBridge
        if BraveBridge.is_port_listening(timeout=0.5):
            if not self.chk_brave_vpn.isChecked():
                self.chk_brave_vpn.setChecked(True)
                self.txt_log.append("Detected active Brave browser on port 9222 — enabled Route via Brave (uVPN).")
            return True
        return self.chk_brave_vpn.isChecked()

    def on_test_proxy(self) -> None:
        proxy_val = self.txt_proxy.text().strip() or None
        target_url = self.txt_url.text().strip() or "https://httpbin.org/ip"
        use_brave = self._ensure_brave_route_if_listening()
        self.btn_test_proxy.setEnabled(False)
        label_mode = "Brave Browser (uVPN Extension)" if use_brave else (proxy_val or "DIRECT")
        self.txt_log.append(f"Testing connectivity ({label_mode}) to {target_url}...")

        def worker():
            try:
                if use_brave:
                    from app.crawler.brave_bridge import BraveBridge
                    bridge = BraveBridge()
                    try:
                        res = bridge.fetch_response(target_url, timeout_sec=15.0)
                        status = res.status if res else 0
                    finally:
                        bridge.close()
                else:
                    from scrapling import Fetcher
                    res = Fetcher.get(target_url, proxy=proxy_val, timeout=12.0, follow_redirects=True)
                    status = res.status if res else 0

                if status in (200, 301, 302):
                    msg = f"Connectivity test SUCCESS! Target returned HTTP {status}."
                else:
                    msg = f"Connectivity test returned HTTP {status}."
            except Exception as e:
                msg = f"Connectivity test FAILED: {e}"
            self.signals.log.emit(msg)
            self.signals.detection_complete.emit({"_proxy_test_done": True, "msg": msg})

        threading.Thread(target=worker, daemon=True).start()

    def refresh_data_quality_metrics(self) -> None:
        url = self.txt_url.text().strip()
        if not url:
            return
        domain = urlparse(url).netloc
        if not domain:
            return

        try:
            with get_session_factory() as session:
                repo = Repository(session)
                website = repo.get_website_by_domain(domain)
                if not website:
                    self.lbl_quality_metrics.setText(f"Data Quality ({domain}): No topics indexed yet.")
                    self.btn_retry_failed_banner.setVisible(False)
                    return
                metrics = repo.get_data_quality_metrics(website.id)
                total = metrics["total_topics"]
                if total == 0:
                    self.lbl_quality_metrics.setText(f"Data Quality ({domain}): 0 topics.")
                    self.btn_retry_failed_banner.setVisible(False)
                    return

                text = (
                    f"Quality ({domain} - {total} topics): "
                    f"Title: {metrics['title_completeness_pct']}% | "
                    f"Size: {metrics['size_completeness_pct']}% | "
                    f"Content: {metrics['content_completeness_pct']}% | "
                    f"Images: {metrics['images_completeness_pct']}% | "
                    f"Failed: {metrics['failed_topics_count']} ({metrics['failed_pct']}%)"
                )
                self.lbl_quality_metrics.setText(text)
                self.btn_retry_failed_banner.setVisible(metrics["failed_topics_count"] > 0)
        except Exception:
            pass

    def on_retry_failed_shortcut(self) -> None:
        self.cmb_mode.setCurrentText("Retry Failed Topics")
        self.on_start_crawl()

    def on_auto_detect(self) -> None:
        url = self.txt_url.text().strip()
        if not url:
            return
        proxy = self.txt_proxy.text().strip() or None
        use_brave = self._ensure_brave_route_if_listening()
        self.btn_detect.setEnabled(False)
        self.lbl_detection_result.setText("Probing target URL over live network...")
        route_str = "Brave CDP (uVPN)" if use_brave else (proxy or "Direct")
        self.txt_log.append(f"Auto-detect: Probing live DOM structure for {url} (Route: {route_str})...")

        def worker():
            try:
                analysis = self.detector.probe_url(url, proxy=proxy, use_brave=use_brave)
                self.signals.detection_complete.emit(analysis)
            except Exception as e:
                self.signals.detection_complete.emit({"error": str(e), "domain": ""})

        threading.Thread(target=worker, daemon=True).start()

    def _on_detection_complete(self, analysis: dict) -> None:
        if analysis.get("_alert_msg"):
            QMessageBox.warning(self, "Brave Browser", analysis["_alert_msg"])
            return

        if analysis.get("_proxy_test_done"):
            self.btn_test_proxy.setEnabled(True)
            QMessageBox.information(self, "Connectivity Test", analysis.get("msg", ""))
            return

        self.btn_detect.setEnabled(True)
        if "error" in analysis and not analysis.get("matched_profile_name"):
            self.lbl_detection_result.setText(f"Probe Error: {analysis['error']}")
            return

        domain = analysis.get("domain", "")
        ptype = analysis.get("page_type", "Unknown")
        conf = analysis.get("confidence", 50)
        conf_lbl = analysis.get("confidence_label", "Medium")
        profile = analysis.get("matched_profile_name") or "Generic"
        pag = "Yes" if analysis.get("pagination_detected") else "No"
        login = "Yes" if analysis.get("login_form_present") else "No"
        links_count = analysis.get("potential_topic_links_count", 0)

        self.lbl_detection_result.setText(
            f"Domain: {domain} | Type: {ptype} | Pagination: {pag} | Login Form: {login} | "
            f"Topic Candidates: {links_count} | Suggested: {profile} ({conf_lbl} {conf}%)"
        )
        if analysis.get("matched_profile_name"):
            self.cmb_profiles.setCurrentText(analysis["matched_profile_name"])
        self.txt_log.append(f"Auto-detect complete for {domain}. Selected profile: {profile}")
        self.refresh_data_quality_metrics()

    def on_dry_run(self) -> None:
        url = self.txt_url.text().strip()
        profile_name = self.cmb_profiles.currentText()
        profile = self.profile_loader.get_profile(profile_name)
        if not profile:
            QMessageBox.warning(self, "Profile Missing", "Please select a valid profile.")
            return

        proxy = self.txt_proxy.text().strip() or None
        use_brave = self._ensure_brave_route_if_listening()
        route_str = "Brave CDP (uVPN)" if use_brave else (proxy or "Direct")
        self.txt_log.append(f"Starting dry run on {url} using profile {profile.name} (Route: {route_str})...")

        def worker():
            from app.adapters.generic import GenericProfileAdapter
            from app.crawler.engine import CrawlerEngine
            adapter = GenericProfileAdapter(profile)
            engine = CrawlerEngine(
                adapter=adapter,
                profile=profile,
                job_id=0,
                proxy=proxy,
                log_cb=lambda m: self.signals.log.emit(m),
                use_brave=use_brave,
            )
            result = engine.test_listing_sample(url)
            self.signals.test_complete.emit(result)

        threading.Thread(target=worker, daemon=True).start()

    def on_test_5_topics(self) -> None:
        url = self.txt_url.text().strip()
        profile_name = self.cmb_profiles.currentText()
        profile = self.profile_loader.get_profile(profile_name)
        if not profile:
            QMessageBox.warning(self, "Profile Missing", "Please select a valid profile.")
            return

        proxy = self.txt_proxy.text().strip() or None
        use_brave = self._ensure_brave_route_if_listening()
        route_str = "Brave CDP (uVPN)" if use_brave else (proxy or "Direct")
        self.txt_log.append(f"Starting test of first 5 topics on {url} using profile {profile.name} (Route: {route_str})...")

        def worker():
            from app.adapters.generic import GenericProfileAdapter
            from app.crawler.engine import CrawlerEngine
            adapter = GenericProfileAdapter(profile)
            engine = CrawlerEngine(
                adapter=adapter,
                profile=profile,
                job_id=0,
                proxy=proxy,
                log_cb=lambda m: self.signals.log.emit(m),
                use_brave=use_brave,
            )
            result = engine.test_first_topics(url, count=5)
            self.signals.test_complete.emit(result)

        threading.Thread(target=worker, daemon=True).start()

    def _on_test_complete(self, result: dict) -> None:
        if "error" in result and not result.get("tested_topics") and not result.get("sample_topics"):
            QMessageBox.critical(self, "Test Error", result["error"])
            return

        topics = result.get("tested_topics") or result.get("sample_topics", [])
        self.tbl_preview.setRowCount(0)
        for t in topics:
            r = self.tbl_preview.rowCount()
            self.tbl_preview.insertRow(r)
            self.tbl_preview.setItem(r, 0, QTableWidgetItem(t.get("title", "")))
            self.tbl_preview.setItem(r, 1, QTableWidgetItem(t.get("url", "")))
            size_display = t.get("torrent_size_text") or ("Images: " + str(t.get("images_found", 0)) if "images_found" in t else "N/A")
            self.tbl_preview.setItem(r, 2, QTableWidgetItem(size_display))
            self.tbl_preview.setItem(r, 3, QTableWidgetItem(str(t.get("external_id", ""))))

        if "tested_topics" in result:
            self.lbl_progress.setText(f"Enrichment Test Complete! Successfully tested {len(topics)} topics with metadata.")
        else:
            self.lbl_progress.setText(f"Dry Run Complete! Found {result.get('topics_count', 0)} topics on page.")

    def on_start_crawl(self) -> None:
        url = self.txt_url.text().strip()
        profile_name = self.cmb_profiles.currentText()
        profile = self.profile_loader.get_profile(profile_name)
        if not profile:
            QMessageBox.warning(self, "Profile Missing", "Please select a valid profile.")
            return

        mode_text = self.cmb_mode.currentText()
        if "Index Only" in mode_text:
            mode = "index"
        elif "Enrich Topics Only" in mode_text:
            mode = "enrich"
        elif "Retry Failed" in mode_text:
            mode = "retry"
        elif "Update Existing" in mode_text:
            mode = "update"
        else:
            mode = "all"

        start_page = self.spn_start_page.value()
        end_page = self.spn_end_page.value()

        if self.chk_unlimited_pages.isChecked() or end_page == 0:
            max_pages = None
            range_label = f"Page {start_page} to End (All)"
        else:
            if end_page < start_page:
                end_page = start_page
                self.spn_end_page.setValue(end_page)
            max_pages = (end_page - start_page + 1)
            range_label = f"Pages {start_page} to {end_page} ({max_pages} pages)"

        update_existing = self.chk_update.isChecked()

        self.btn_start.setEnabled(False)
        self.btn_pause.setEnabled(True)
        self.btn_cancel.setEnabled(True)
        self.btn_resume.setEnabled(False)
        self.progress_bar.setValue(0)

        proxy = self.txt_proxy.text().strip() or None
        use_brave = self.chk_brave_vpn.isChecked()
        if use_brave:
            from app.crawler.brave_bridge import BraveBridge
            if not BraveBridge.is_port_listening(timeout=1.0):
                self.txt_log.append("Brave CDP port 9222 is not active. Prompting to restart Brave...")
                reply = QMessageBox.question(
                    self,
                    "Brave Debugging Not Active",
                    "Route via Brave (uVPN) is selected, but Brave is not listening on debugging port 9222.\n\n"
                    "This happens when Brave was started normally without remote debugging.\n\n"
                    "Would you like to restart Brave now with port 9222 enabled?\n"
                    "(Your open tabs will be preserved).",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.Yes,
                )
                if reply == QMessageBox.Yes:
                    self.txt_log.append("Restarting Brave browser with port 9222 enabled...")
                    ok, msg = BraveBridge.restart_brave()
                    self.txt_log.append(msg)
                    if not ok:
                        QMessageBox.warning(self, "Brave Launch Failed", msg)
                        self.btn_start.setEnabled(True)
                        self.btn_pause.setEnabled(False)
                        self.btn_cancel.setEnabled(False)
                        return
                    self.lbl_brave_status.setText("● Brave CDP: Active (127.0.0.1:9222)")
                    self.lbl_brave_status.setStyleSheet("color: #4caf50; font-size: 11px; font-weight: bold;")
                else:
                    self.btn_start.setEnabled(True)
                    self.btn_pause.setEnabled(False)
                    self.btn_cancel.setEnabled(False)
                    return

        self.current_job_id = job_manager.start_crawl(
            start_url=url,
            profile=profile,
            proxy=proxy,
            max_pages=max_pages,
            update_existing=update_existing,
            mode=mode,
            progress_cb=lambda evt: self.signals.progress.emit(evt),
            log_cb=lambda msg: self.signals.log.emit(msg),
            use_brave=use_brave,
            start_page=start_page,
        )
        route_lbl = "Brave CDP (uVPN)" if use_brave else (proxy or "Direct")
        self.txt_log.append(f"Crawl Job #{self.current_job_id} launched (Mode: {mode}, Range: {range_label}, Route: {route_lbl}).")

    def on_open_resume_dialog(self) -> None:
        incomplete = job_manager.detect_incomplete_jobs()
        if not incomplete:
            QMessageBox.information(self, "No Resumable Jobs", "No unfinished jobs or checkpoints were found.")
            return

        dlg = ResumeJobDialog(incomplete, self)
        if dlg.exec() and dlg.selected_job_id:
            target_id = dlg.selected_job_id
            self.current_job_id = target_id
            self.btn_start.setEnabled(False)
            self.btn_pause.setEnabled(True)
            self.btn_cancel.setEnabled(True)
            self.btn_resume.setEnabled(False)
            proxy = self.txt_proxy.text().strip() or None
            use_brave = self.chk_brave_vpn.isChecked()
            route_lbl = "Brave CDP (uVPN)" if use_brave else (proxy or "Direct")
            self.txt_log.append(f"Resuming Job #{target_id} from checkpoint (Route: {route_lbl})...")
            started = job_manager.resume_job_from_disk(
                job_id=target_id,
                proxy=proxy,
                progress_cb=lambda evt: self.signals.progress.emit(evt),
                log_cb=lambda msg: self.signals.log.emit(msg),
                use_brave=use_brave,
            )
            if not started:
                QMessageBox.critical(self, "Resume Error", f"Failed to resume job #{target_id}.")
                self.btn_start.setEnabled(True)
                self.btn_pause.setEnabled(False)
                self.btn_cancel.setEnabled(False)

    def on_pause(self) -> None:
        if self.current_job_id:
            self.txt_log.append(f"Pausing Crawl Job #{self.current_job_id}...")
            job_manager.pause_job(self.current_job_id)
            self.btn_pause.setEnabled(False)
            self.btn_resume.setEnabled(True)

    def on_resume(self) -> None:
        if self.current_job_id:
            proxy = self.txt_proxy.text().strip() or None
            use_brave = self.chk_brave_vpn.isChecked()
            route_lbl = "Brave CDP (uVPN)" if use_brave else (proxy or "Direct")
            self.txt_log.append(f"Resuming Crawl Job #{self.current_job_id} (Route: {route_lbl})...")
            resumed = job_manager.resume_job(
                self.current_job_id,
                proxy=proxy,
                progress_cb=lambda evt: self.signals.progress.emit(evt),
                log_cb=lambda msg: self.signals.log.emit(msg),
                use_brave=use_brave,
            )
            if resumed:
                self.btn_pause.setEnabled(True)
                self.btn_resume.setEnabled(False)
                self.btn_cancel.setEnabled(True)
                self.btn_start.setEnabled(False)
            else:
                self.txt_log.append(f"Job #{self.current_job_id} could not be resumed directly. Use 'Resume Saved Job...' to select a checkpoint.")

    def on_cancel(self) -> None:
        if self.current_job_id:
            job_manager.cancel_job(self.current_job_id)
            self.btn_start.setEnabled(True)
            self.btn_pause.setEnabled(False)
            self.btn_resume.setEnabled(False)
            self.btn_cancel.setEnabled(False)

    def _on_progress_update(self, evt: CrawlProgressEvent) -> None:
        status_text = (
            f"Job #{evt.job_id} [{evt.status}] Stage: {evt.stage} | "
            f"Pages: {evt.pages_processed} | Topics: {evt.topics_discovered} (Enriched: {evt.topics_processed}) | "
            f"Images: {evt.images_downloaded} | Errors: {evt.errors_count}"
        )
        self.lbl_progress.setText(status_text)

        if evt.status == "PAUSED":
            self.btn_pause.setEnabled(False)
            self.btn_resume.setEnabled(True)
            self.btn_cancel.setEnabled(True)
            self.btn_start.setEnabled(False)
        elif evt.status == "RUNNING":
            self.btn_pause.setEnabled(True)
            self.btn_resume.setEnabled(False)
            self.btn_cancel.setEnabled(True)
            self.btn_start.setEnabled(False)

        if evt.stage == "INDEX":
            pct = min(50, evt.pages_processed * 5)
            self.progress_bar.setValue(pct)
        elif evt.stage == "ENRICH" and evt.topics_discovered > 0:
            pct = 50 + int((evt.topics_processed / evt.topics_discovered) * 50)
            self.progress_bar.setValue(min(100, pct))
        elif evt.status == "CHALLENGE_REQUIRED":
            self.btn_pause.setEnabled(False)
            self.btn_resume.setEnabled(True)
            self.lbl_progress.setText("Status: Crawl Paused — Manual CAPTCHA/Verification Required")
            reply = QMessageBox.question(
                self,
                "Verification Required",
                f"The target website requires interactive human verification (CAPTCHA / Cloudflare challenge).\n\n"
                f"URL: {evt.current_url or ''}\n\n"
                "Would you like to open this page in your web browser to complete verification?",
                QMessageBox.Yes | QMessageBox.No,
            )
            if reply == QMessageBox.Yes and evt.current_url:
                from PySide6.QtGui import QDesktopServices
                from PySide6.QtCore import QUrl
                QDesktopServices.openUrl(QUrl(evt.current_url))

        elif evt.status in ("COMPLETED", "FAILED", "CANCELLED", "PARTIAL"):
            self.progress_bar.setValue(100 if evt.status == "COMPLETED" else self.progress_bar.value())
            self.btn_start.setEnabled(True)
            self.btn_pause.setEnabled(False)
            self.btn_resume.setEnabled(False)
            self.btn_cancel.setEnabled(False)
            self.refresh_data_quality_metrics()

    def _on_log_message(self, msg: str) -> None:
        self.txt_log.append(msg)
