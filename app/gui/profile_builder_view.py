"""Profile Builder view for interactively testing and saving YAML profiles."""

from __future__ import annotations

import logging
import threading
from typing import Optional
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTextEdit,
    QFrame,
    QMessageBox,
    QScrollArea,
    QFileDialog,
)
from PySide6.QtCore import Qt, Signal, QObject
from scrapling import Fetcher, Selector
from app.profiles.schema import SiteProfile, SelectorRule, ListingConfig, TopicConfig, ProfileOptions
from app.profiles.loader import ProfileLoader

logger = logging.getLogger(__name__)


class BuilderSignals(QObject):
    fetched = Signal(object)
    error = Signal(str)
    status = Signal(str)


class ProfileBuilderView(QWidget):
    """Interactive selector test and YAML site profile generator."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.loader = ProfileLoader()
        self.signals = BuilderSignals()
        self.cached_selector: Optional[Selector] = None
        self._init_ui()
        self.signals.fetched.connect(self._on_page_fetched)
        self.signals.error.connect(self._on_fetch_error)
        self.signals.status.connect(self._on_fetch_status)

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 20, 20, 20)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(15)

        # Header
        header = QLabel("Interactive Site Profile Builder")
        header.setStyleSheet("font-size: 20px; font-weight: bold; color: #ffffff;")
        layout.addWidget(header)

        # URL Input & Fetch
        fetch_frame = QFrame()
        fetch_frame.setStyleSheet("background-color: #242424; border: 1px solid #383838; border-radius: 6px; padding: 10px;")
        fetch_layout = QHBoxLayout(fetch_frame)

        self.txt_url = QLineEdit("https://example-forum.org/forum/viewforum.php?f=508")
        self.txt_url.setStyleSheet("padding: 6px; background-color: #1a1a1a; color: white; border: 1px solid #444;")
        
        btn_fetch = QPushButton("Fetch Page HTML")
        btn_fetch.setStyleSheet("background-color: #2196f3; color: white; padding: 6px 14px; font-weight: bold; border-radius: 4px;")
        btn_fetch.clicked.connect(self.on_fetch_page)

        fetch_layout.addWidget(QLabel("Test URL:"))
        fetch_layout.addWidget(self.txt_url)
        fetch_layout.addWidget(btn_fetch)
        layout.addWidget(fetch_frame)

        self.lbl_fetch_status = QLabel("Status: No page loaded yet.")
        self.lbl_fetch_status.setStyleSheet("color: #aaaaaa;")
        layout.addWidget(self.lbl_fetch_status)

        # Profile metadata
        meta_grid = QGridLayout()
        self.txt_name = QLineEdit("My Custom Forum")
        self.txt_name.setStyleSheet("padding: 5px; background-color: #1a1a1a; color: white; border: 1px solid #444;")
        self.txt_domain = QLineEdit("example.com")
        self.txt_domain.setStyleSheet("padding: 5px; background-color: #1a1a1a; color: white; border: 1px solid #444;")
        
        meta_grid.addWidget(QLabel("Profile Name:"), 0, 0)
        meta_grid.addWidget(self.txt_name, 0, 1)
        meta_grid.addWidget(QLabel("Domain:"), 0, 2)
        meta_grid.addWidget(self.txt_domain, 0, 3)
        layout.addLayout(meta_grid)

        # Selectors Section
        sel_grid = QGridLayout()
        sel_grid.setSpacing(10)

        self.txt_topic_links = QLineEdit("a.tt-text, a.topictitle")
        self.txt_next_page = QLineEdit("a.pg:last-child")
        self.txt_title = QLineEdit("h1.maintitle, title")
        self.txt_size = QLineEdit("span[title*='Размер'], .tor-size")
        self.txt_images = QLineEdit(".post_body img, var.postImg")

        for txt in [self.txt_topic_links, self.txt_next_page, self.txt_title, self.txt_size, self.txt_images]:
            txt.setStyleSheet("padding: 5px; background-color: #1a1a1a; color: white; border: 1px solid #444;")

        btn_test_links = QPushButton("Test")
        btn_test_links.clicked.connect(lambda: self.test_selector(self.txt_topic_links.text(), "Topic Links"))
        btn_test_next = QPushButton("Test")
        btn_test_next.clicked.connect(lambda: self.test_selector(self.txt_next_page.text(), "Next Page"))
        btn_test_title = QPushButton("Test")
        btn_test_title.clicked.connect(lambda: self.test_selector(self.txt_title.text(), "Title"))
        btn_test_size = QPushButton("Test")
        btn_test_size.clicked.connect(lambda: self.test_selector(self.txt_size.text(), "Torrent Size"))
        btn_test_images = QPushButton("Test")
        btn_test_images.clicked.connect(lambda: self.test_selector(self.txt_images.text(), "Images"))

        sel_grid.addWidget(QLabel("Topic Link Selector:"), 0, 0)
        sel_grid.addWidget(self.txt_topic_links, 0, 1)
        sel_grid.addWidget(btn_test_links, 0, 2)

        sel_grid.addWidget(QLabel("Next Page Selector:"), 1, 0)
        sel_grid.addWidget(self.txt_next_page, 1, 1)
        sel_grid.addWidget(btn_test_next, 1, 2)

        sel_grid.addWidget(QLabel("Topic Title Selector:"), 2, 0)
        sel_grid.addWidget(self.txt_title, 2, 1)
        sel_grid.addWidget(btn_test_title, 2, 2)

        sel_grid.addWidget(QLabel("Torrent Size Selector:"), 3, 0)
        sel_grid.addWidget(self.txt_size, 3, 1)
        sel_grid.addWidget(btn_test_size, 3, 2)

        sel_grid.addWidget(QLabel("Image Selector:"), 4, 0)
        sel_grid.addWidget(self.txt_images, 4, 1)
        sel_grid.addWidget(btn_test_images, 4, 2)

        layout.addLayout(sel_grid)

        # Test results preview
        layout.addWidget(QLabel("Selector Test Results:"))
        self.txt_results = QTextEdit()
        self.txt_results.setReadOnly(True)
        self.txt_results.setMaximumHeight(160)
        self.txt_results.setStyleSheet("background-color: #121212; color: #80cbc4; font-family: Consolas, monospace;")
        layout.addWidget(self.txt_results)

        # Auto-generate candidate selectors toolbar
        cand_frame = QFrame()
        cand_frame.setStyleSheet("background-color: #2a2a2a; border: 1px solid #444; border-radius: 6px; padding: 10px;")
        cand_layout = QHBoxLayout(cand_frame)
        lbl_cand = QLabel("Smart Candidate Generator:")
        lbl_cand.setStyleSheet("font-weight: bold; color: #ffca28;")
        btn_auto_suggest = QPushButton("Auto-Detect Selectors from Page DOM")
        btn_auto_suggest.setStyleSheet("background-color: #ff9800; color: white; padding: 6px 14px; font-weight: bold; border-radius: 4px;")
        btn_auto_suggest.clicked.connect(self.on_auto_generate_candidates)
        cand_layout.addWidget(lbl_cand)
        cand_layout.addWidget(btn_auto_suggest)
        cand_layout.addStretch()
        layout.addWidget(cand_frame)

        # Actions Bar: Save, Import, Export
        actions_box = QHBoxLayout()
        btn_import = QPushButton("Import Profile...")
        btn_import.setStyleSheet("background-color: #333333; color: white; padding: 8px 16px; border-radius: 4px;")
        btn_import.clicked.connect(self.on_import_profile)

        btn_export = QPushButton("Export Profile...")
        btn_export.setStyleSheet("background-color: #333333; color: white; padding: 8px 16px; border-radius: 4px;")
        btn_export.clicked.connect(self.on_export_profile)

        btn_save = QPushButton("Save Site Profile (YAML)")
        btn_save.setStyleSheet("background-color: #4caf50; color: white; padding: 8px 20px; font-weight: bold; border-radius: 4px;")
        btn_save.clicked.connect(self.on_save_profile)

        actions_box.addWidget(btn_import)
        actions_box.addWidget(btn_export)
        actions_box.addStretch()
        actions_box.addWidget(btn_save)
        layout.addLayout(actions_box)

        scroll.setWidget(container)
        main_layout.addWidget(scroll)

    def on_fetch_page(self) -> None:
        url = self.txt_url.text().strip()
        if not url:
            QMessageBox.warning(self, "URL Required", "Please enter a valid page URL to inspect.")
            return

        self.lbl_fetch_status.setText("Fetching page...")

        def worker():
            try:
                from app.crawler.brave_bridge import BraveBridge
                res = None

                # Check if Brave CDP is active (e.g., user is running Brave with VPN proxy)
                if BraveBridge.is_port_listening(timeout=0.6):
                    try:
                        self.signals.status.emit("Fetching page via Brave Browser (CDP)...")
                        bridge = BraveBridge()
                        try:
                            res = bridge.fetch_response(url, timeout_sec=25)
                        finally:
                            bridge.close()
                    except Exception as be:
                        logger.warning("Brave CDP fetch attempt failed: %s, falling back to direct fetch", be)

                if not res or res.status != 200:
                    self.signals.status.emit("Fetching page directly...")
                    res = Fetcher.get(url, timeout=20, follow_redirects=True)

                if res and res.status == 200:
                    self.signals.fetched.emit(res)
                else:
                    status = res.status if res else "Unknown"
                    self.signals.error.emit(f"HTTP {status}")
            except Exception as e:
                err_msg = str(e)
                try:
                    from app.crawler.brave_bridge import BraveBridge
                    if not BraveBridge.is_port_listening(timeout=0.5):
                        err_msg += "\n\n💡 Tip: If this website is blocked or requires a VPN proxy, launch Brave Browser (Port 9222) with uVPN active in the Crawler tab first."
                except Exception:
                    pass
                self.signals.error.emit(err_msg)

        threading.Thread(target=worker, daemon=True).start()

    def _on_fetch_status(self, msg: str) -> None:
        self.lbl_fetch_status.setText(msg)

    def _on_page_fetched(self, res: Selector) -> None:
        self.cached_selector = res
        self.lbl_fetch_status.setText(f"Page loaded successfully! Title: {res.css('title::text').get() or 'N/A'}")

    def _on_fetch_error(self, err: str) -> None:
        self.lbl_fetch_status.setText(f"Error fetching page: {err}")
        QMessageBox.warning(self, "Fetch Failed", f"Could not fetch page:\n{err}")

    def test_selector(self, query: str, label: str) -> None:
        if not self.cached_selector:
            QMessageBox.information(self, "Page Required", "Please fetch a page first or load HTML to test selectors.")
            return

        try:
            matches = self.cached_selector.css(query)
            sample_texts = [m.get_all_text(strip=True)[:80] for m in matches[:5]]
            
            output = f"Selector: CSS: '{query}'\nTarget: {label}\nMatches Found: {len(matches)}\nSamples:\n"
            for i, s in enumerate(sample_texts, 1):
                output += f"  {i}. {s}\n"

            self.txt_results.setText(output)
        except Exception as e:
            self.txt_results.setText(f"Error executing selector '{query}': {e}")

    def on_auto_generate_candidates(self) -> None:
        """Analyze cached page DOM and generate candidate CSS/XPath selectors."""
        if not self.cached_selector:
            QMessageBox.information(self, "Page Required", "Please fetch a page first before generating selectors.")
            return

        sel = self.cached_selector
        candidates = {}

        # 1. Topic links candidates
        topic_candidates = []
        for candidate_query in [
            "a[href*='viewtopic']", "a[href*='/threads/']", "a[href*='/topic/']",
            "a.topictitle", "a.tt-text", "tr.hl-tr a.genmed", ".topic-title a"
        ]:
            try:
                matches = sel.css(candidate_query)
                if matches:
                    topic_candidates.append((candidate_query, len(matches), matches[0]))
            except Exception:
                pass

        if topic_candidates:
            best_query, count, elem = max(topic_candidates, key=lambda x: x[1])
            candidates["topic_links"] = f"{best_query} ({count} matches)"
            css_gen = getattr(elem, "generate_css_selector", "")
            xpath_gen = getattr(elem, "generate_xpath_selector", "")
            self.txt_topic_links.setText(best_query)

        # 2. Next page candidates
        next_candidates = []
        for candidate_query in [
            "a[rel='next']", "a.pg:last-child", ".pagination a:last-child",
            "a:contains('Next')", "a:contains('След')", "a:contains('»')"
        ]:
            try:
                matches = sel.css(candidate_query)
                if matches:
                    next_candidates.append((candidate_query, matches[0]))
            except Exception:
                pass
        if next_candidates:
            q, elem = next_candidates[0]
            candidates["next_page"] = q
            self.txt_next_page.setText(q)

        # 3. Title candidates
        for title_q in ["h1.maintitle", "h1", "h2.topic-title", "title"]:
            try:
                m = sel.css(title_q)
                if m:
                    candidates["title"] = title_q
                    self.txt_title.setText(title_q)
                    break
            except Exception:
                pass

        # 4. Images candidates
        for img_q in [".post_body img", "var.postImg", ".message-body img", ".topic-content img", "img.postImg"]:
            try:
                m = sel.css(img_q)
                if m:
                    candidates["images"] = img_q
                    self.txt_images.setText(img_q)
                    break
            except Exception:
                pass

        summary = "Smart Selector Detection Results:\n"
        for k, v in candidates.items():
            summary += f"  • {k}: {v}\n"
        summary += "\nCandidate selectors auto-populated into fields above. Click 'Test' on any selector to verify matches."
        self.txt_results.setText(summary)


    def on_save_profile(self) -> None:
        name = self.txt_name.text().strip()
        domain = self.txt_domain.text().strip()
        if not name or not domain:
            QMessageBox.warning(self, "Validation Error", "Name and domain are required.")
            return

        profile = SiteProfile(
            name=name,
            domains=[domain],
            site_type="forum",
            listing=ListingConfig(
                topic_link_selector=SelectorRule(css=self.txt_topic_links.text().strip()),
                next_page_selector=SelectorRule(css=self.txt_next_page.text().strip()) if self.txt_next_page.text().strip() else None,
            ),
            topic=TopicConfig(
                title_selector=SelectorRule(css=self.txt_title.text().strip()),
                torrent_size_selector=SelectorRule(css=self.txt_size.text().strip()) if self.txt_size.text().strip() else None,
                image_selector=SelectorRule(css=self.txt_images.text().strip()) if self.txt_images.text().strip() else None,
            ),
            options=ProfileOptions(download_images=True),
        )

        path = self.loader.save_profile(profile)
        QMessageBox.information(self, "Profile Saved", f"Profile successfully saved to:\n{path}")

    def on_import_profile(self) -> None:
        file_path, _ = QFileDialog.getOpenFileName(self, "Import Profile", "", "YAML Files (*.yaml *.yml)")
        if not file_path:
            return

        from pathlib import Path
        profile = self.loader.load_profile_file(Path(file_path))
        if not profile:
            QMessageBox.critical(self, "Import Error", "Failed to parse YAML profile.")
            return

        self.txt_name.setText(profile.name)
        self.txt_domain.setText(profile.domains[0] if profile.domains else "")
        self.txt_topic_links.setText(
            profile.listing.topic_link_selector.css
            if isinstance(profile.listing.topic_link_selector.css, str)
            else ", ".join(profile.listing.topic_link_selector.css or [])
        )
        if profile.listing.next_page_selector:
            self.txt_next_page.setText(
                profile.listing.next_page_selector.css
                if isinstance(profile.listing.next_page_selector.css, str)
                else ", ".join(profile.listing.next_page_selector.css or [])
            )
        self.txt_title.setText(
            profile.topic.title_selector.css
            if isinstance(profile.topic.title_selector.css, str)
            else ", ".join(profile.topic.title_selector.css or [])
        )
        if profile.topic.torrent_size_selector:
            self.txt_size.setText(
                profile.topic.torrent_size_selector.css
                if isinstance(profile.topic.torrent_size_selector.css, str)
                else ", ".join(profile.topic.torrent_size_selector.css or [])
            )
        if profile.topic.image_selector:
            self.txt_images.setText(
                profile.topic.image_selector.css
                if isinstance(profile.topic.image_selector.css, str)
                else ", ".join(profile.topic.image_selector.css or [])
            )
        QMessageBox.information(self, "Profile Imported", f"Imported profile: {profile.name}")

    def on_export_profile(self) -> None:
        file_path, _ = QFileDialog.getSaveFileName(self, "Export Profile", f"{self.txt_name.text().strip().lower().replace(' ', '_')}.yaml", "YAML Files (*.yaml)")
        if not file_path:
            return

        import yaml
        from pathlib import Path
        profile = SiteProfile(
            name=self.txt_name.text().strip() or "Exported Profile",
            domains=[self.txt_domain.text().strip()] if self.txt_domain.text().strip() else ["example.com"],
            site_type="forum",
            listing=ListingConfig(
                topic_link_selector=SelectorRule(css=self.txt_topic_links.text().strip()),
                next_page_selector=SelectorRule(css=self.txt_next_page.text().strip()) if self.txt_next_page.text().strip() else None,
            ),
            topic=TopicConfig(
                title_selector=SelectorRule(css=self.txt_title.text().strip()),
                torrent_size_selector=SelectorRule(css=self.txt_size.text().strip()) if self.txt_size.text().strip() else None,
                image_selector=SelectorRule(css=self.txt_images.text().strip()) if self.txt_images.text().strip() else None,
            ),
            options=ProfileOptions(download_images=True),
        )

        data = profile.model_dump(mode="json", exclude_none=True)
        with open(file_path, "w", encoding="utf-8") as f:
            yaml.safe_dump(data, f, sort_keys=False, allow_unicode=True)

        QMessageBox.information(self, "Profile Exported", f"Successfully exported profile to:\n{file_path}")
