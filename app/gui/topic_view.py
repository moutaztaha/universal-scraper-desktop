"""Topic Detail View with metadata summary, action buttons, and thumbnail gallery."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Optional, Callable
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QFrame,
    QGridLayout,
    QApplication,
)
from PySide6.QtGui import QPixmap, QDesktopServices
from PySide6.QtCore import Qt, QUrl
from app.database.database import get_session_factory
from app.database.repository import Repository
from app.database.models import Topic


class TopicDetailView(QWidget):
    """Inspects a single topic with local metadata and image gallery."""

    def __init__(self, on_back: Optional[Callable[[], None]] = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.on_back = on_back
        self.current_topic: Optional[Topic] = None
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)

        # Top Bar with Back Button
        top_bar = QHBoxLayout()
        btn_back = QPushButton("◀ Back to Library")
        btn_back.setStyleSheet("background-color: #333333; color: white; padding: 6px 14px; border-radius: 4px;")
        if self.on_back:
            btn_back.clicked.connect(self.on_back)
        top_bar.addWidget(btn_back)
        top_bar.addStretch()

        self.btn_open_url = QPushButton("Open Original Website")
        self.btn_open_url.setStyleSheet("background-color: #2196f3; color: white; padding: 6px 14px; border-radius: 4px;")
        self.btn_open_url.clicked.connect(self.on_open_original)

        self.btn_copy_url = QPushButton("Copy URL")
        self.btn_copy_url.setStyleSheet("background-color: #555555; color: white; padding: 6px 14px; border-radius: 4px;")
        self.btn_copy_url.clicked.connect(self.on_copy_url)

        self.btn_open_folder = QPushButton("Open Image Folder")
        self.btn_open_folder.setStyleSheet("background-color: #ff9800; color: white; padding: 6px 14px; border-radius: 4px;")
        self.btn_open_folder.clicked.connect(self.on_open_folder)

        self.btn_enlarge = QPushButton("🔍 Enlarge Cover (50% Screen)")
        self.btn_enlarge.setStyleSheet("background-color: #9c27b0; color: white; padding: 6px 14px; font-weight: bold; border-radius: 4px;")
        self.btn_enlarge.clicked.connect(lambda: self.open_lightbox(0))

        top_bar.addWidget(self.btn_enlarge)
        top_bar.addWidget(self.btn_open_url)
        top_bar.addWidget(self.btn_copy_url)
        top_bar.addWidget(self.btn_open_folder)
        layout.addLayout(top_bar)

        # Topic Metadata Card
        meta_frame = QFrame()
        meta_frame.setStyleSheet("background-color: #242424; border: 1px solid #383838; border-radius: 8px; padding: 15px;")
        meta_layout = QVBoxLayout(meta_frame)

        self.lbl_title = QLabel("Topic Title")
        self.lbl_title.setWordWrap(True)
        self.lbl_title.setStyleSheet("font-size: 18px; font-weight: bold; color: #ffffff;")
        meta_layout.addWidget(self.lbl_title)

        grid = QGridLayout()
        grid.setSpacing(10)

        self.lbl_size = QLabel("Size: N/A")
        self.lbl_size.setStyleSheet("color: #4caf50; font-size: 14px; font-weight: bold;")
        self.lbl_author = QLabel("Author: N/A")
        self.lbl_author.setStyleSheet("color: #cccccc;")
        self.lbl_category = QLabel("Category: N/A")
        self.lbl_category.setStyleSheet("color: #cccccc;")
        self.lbl_status = QLabel("Status: N/A")
        self.lbl_status.setStyleSheet("color: #00bcd4;")
        self.lbl_scraped_at = QLabel("Scraped: N/A")
        self.lbl_scraped_at.setStyleSheet("color: #888888;")
        self.lbl_quality = QLabel("Video Quality: N/A")
        self.lbl_quality.setStyleSheet("color: #ffb74d; font-weight: bold;")
        self.lbl_specs = QLabel("Video Specs: N/A")
        self.lbl_specs.setStyleSheet("color: #80cbc4;")
        self.lbl_specs.setWordWrap(True)

        grid.addWidget(self.lbl_size, 0, 0)
        grid.addWidget(self.lbl_author, 0, 1)
        grid.addWidget(self.lbl_category, 0, 2)
        grid.addWidget(self.lbl_status, 1, 0)
        grid.addWidget(self.lbl_scraped_at, 1, 1)
        grid.addWidget(self.lbl_quality, 1, 2)
        grid.addWidget(self.lbl_specs, 2, 0, 1, 3)

        meta_layout.addLayout(grid)
        layout.addWidget(meta_frame)

        # Image Gallery Scroll Area
        layout.addWidget(QLabel("Downloaded Images Gallery:"))
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setStyleSheet("background-color: #1a1a1a; border: 1px solid #333;")

        self.gallery_widget = QWidget()
        self.gallery_layout = QGridLayout(self.gallery_widget)
        self.gallery_layout.setSpacing(15)
        self.scroll_area.setWidget(self.gallery_widget)

        layout.addWidget(self.scroll_area)

    def load_topic(self, topic_id: int) -> None:
        """Load topic details and render thumbnail gallery."""
        session_factory = get_session_factory()
        with session_factory() as session:
            repo = Repository(session)
            self.current_topic = repo.get_topic(topic_id)

        if not self.current_topic:
            return

        t = self.current_topic
        self.lbl_title.setText(t.title)
        self.lbl_size.setText(f"Torrent Size: {t.torrent_size_text or 'N/A'}")
        self.lbl_author.setText(f"Author: {t.author or 'Unknown'}")
        self.lbl_category.setText(f"Category: {t.category or 'General'}")
        self.lbl_status.setText(f"Crawl Status: {t.status}")
        self.lbl_scraped_at.setText(f"Scraped At: {t.scraped_at.strftime('%Y-%m-%d %H:%M') if t.scraped_at else 'Never'}")
        self.lbl_quality.setText(f"Video Quality: {t.video_quality or 'N/A'}")
        self.lbl_specs.setText(f"Video Specs: {t.video_specs or 'N/A'}")

        # Clear existing gallery
        while self.gallery_layout.count():
            child = self.gallery_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        # Render images
        images = t.images
        cols = 3
        for idx, img in enumerate(images):
            img_path = img.thumbnail_path or img.local_path
            if img_path and Path(img_path).exists():
                pix = QPixmap(img_path)
                if not pix.isNull():
                    scaled_pix = pix.scaled(250, 250, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                    lbl_img = QLabel()
                    lbl_img.setPixmap(scaled_pix)
                    lbl_img.setAlignment(Qt.AlignCenter)
                    lbl_img.setCursor(Qt.PointingHandCursor)
                    lbl_img.setToolTip("Click to enlarge (50% screen) and browse topics")
                    lbl_img.setStyleSheet("background-color: #111; border: 1px solid #444; border-radius: 4px; padding: 4px;")
                    
                    def make_click_handler(img_index=idx):
                        return lambda event: self.open_lightbox(img_index)
                    lbl_img.mousePressEvent = make_click_handler(idx)

                    row = idx // cols
                    col = idx % cols
                    self.gallery_layout.addWidget(lbl_img, row, col)

        valid_images = [img for img in images if (img.local_path and Path(img.local_path).exists()) or (img.thumbnail_path and Path(img.thumbnail_path).exists())]
        if not valid_images:
            no_img_box = QWidget()
            no_img_layout = QVBoxLayout(no_img_box)
            no_img_layout.setContentsMargins(10, 10, 10, 10)
            no_img_layout.setSpacing(10)

            lbl_hint = QLabel("No local image downloaded for this topic yet.")
            lbl_hint.setStyleSheet("color: #aaaaaa; font-style: italic; font-size: 13px;")
            no_img_layout.addWidget(lbl_hint)

            if t.cover_image_url:
                lbl_url = QLabel(f"Cover URL: {t.cover_image_url}")
                lbl_url.setStyleSheet("color: #00bcd4; font-size: 11px;")
                lbl_url.setWordWrap(True)
                no_img_layout.addWidget(lbl_url)

                btn_fetch = QPushButton("⬇️ Download Cover Image Now")
                btn_fetch.setStyleSheet("background-color: #4caf50; color: white; padding: 8px 16px; font-weight: bold; border-radius: 4px; max-width: 260px;")
                btn_fetch.clicked.connect(self.download_cover_for_current_topic)
                no_img_layout.addWidget(btn_fetch)

            self.gallery_layout.addWidget(no_img_box, 0, 0)

    def download_cover_for_current_topic(self) -> None:
        """Download cover image on demand using ImageStorageService."""
        if not self.current_topic or not self.current_topic.cover_image_url:
            return
        from app.storage.images import ImageStorageService
        from urllib.parse import urlparse
        service = ImageStorageService()
        domain = urlparse(self.current_topic.url).netloc if self.current_topic.url else "example-forum.org"
        ext_id = self.current_topic.external_id or str(self.current_topic.id)
        meta = service.download_image(
            source_url=self.current_topic.cover_image_url,
            site_domain=domain,
            topic_id=ext_id,
            index=1,
        )
        if meta:
            session_factory = get_session_factory()
            with session_factory() as session:
                repo = Repository(session)
                repo.upsert_image(
                    topic_id=self.current_topic.id,
                    source_url=meta["source_url"],
                    local_path=meta["local_path"],
                    thumbnail_path=meta["thumbnail_path"],
                    filename=meta["filename"],
                    mime_type=meta["mime_type"],
                    width=meta["width"],
                    height=meta["height"],
                    file_size=meta["file_size"],
                    sha256=meta["sha256"],
                    download_status="DOWNLOADED",
                )
            self.load_topic(self.current_topic.id)

    def open_lightbox(self, img_idx: int = 0) -> None:
        if not self.current_topic:
            return
        from app.gui.lightbox_dialog import ImageLightboxDialog
        topics_list = getattr(self, "all_topics_list", None) or [self.current_topic]
        curr_topic_idx = 0
        for i, t in enumerate(topics_list):
            if t.id == self.current_topic.id:
                curr_topic_idx = i
                break

        dlg = ImageLightboxDialog(topics=topics_list, current_index=curr_topic_idx, parent=self)
        dlg.current_image_idx = img_idx
        dlg.update_display()
        dlg.exec()

    def on_open_original(self) -> None:
        if self.current_topic and self.current_topic.url:
            url = self.current_topic.url
            brave_path = Path(r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe")
            if brave_path.exists():
                try:
                    subprocess.Popen([str(brave_path), url])
                    return
                except Exception:
                    pass
            QDesktopServices.openUrl(QUrl(url))

    def on_copy_url(self) -> None:
        if self.current_topic and self.current_topic.url:
            QApplication.clipboard().setText(self.current_topic.url)

    def on_open_folder(self) -> None:
        if self.current_topic and self.current_topic.images:
            first_img = self.current_topic.images[0]
            if first_img.local_path:
                folder = Path(first_img.local_path).parent
                if folder.exists():
                    os.startfile(str(folder))
