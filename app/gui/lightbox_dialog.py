"""Enlarged Image Lightbox Dialog with topic-to-topic navigation, mouse scroll zoom, and cross-page browsing."""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional, Dict, Any, Callable
from PySide6.QtWidgets import (
    QDialog,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QFrame,
    QApplication,
    QWidget,
    QSizePolicy,
)
from PySide6.QtGui import QPixmap, QKeyEvent, QMouseEvent, QWheelEvent, QDesktopServices, QPainter, QColor
from PySide6.QtCore import Qt, QUrl, QSize, QPoint
from app.database.models import Topic


class ClickableImageLabel(QLabel):
    """Image label supporting left/right click navigation, mouse wheel zoom, and drag panning."""

    def __init__(
        self,
        on_left_click=None,
        on_right_click=None,
        on_wheel=None,
        on_pan=None,
        on_double_click=None,
        parent=None,
    ):
        super().__init__(parent)
        self.on_left_click = on_left_click
        self.on_right_click = on_right_click
        self.on_wheel = on_wheel
        self.on_pan = on_pan
        self.on_double_click = on_double_click
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)
        self._is_dragging = False
        self._drag_start: Optional[QPoint] = None
        self._press_pos: Optional[QPoint] = None

    def wheelEvent(self, event: QWheelEvent) -> None:
        if self.on_wheel:
            self.on_wheel(event)
        else:
            super().wheelEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            self._is_dragging = True
            self._drag_start = event.pos()
            self._press_pos = event.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._is_dragging and self._drag_start:
            delta = event.pos() - self._drag_start
            self._drag_start = event.pos()
            if self.on_pan:
                self.on_pan(delta.x(), delta.y())
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton:
            self._is_dragging = False
            if self._press_pos:
                dist = (event.pos() - self._press_pos).manhattanLength()
                if dist < 6:
                    width = self.width()
                    click_x = event.position().x()
                    if click_x < width * 0.4:
                        if self.on_left_click:
                            self.on_left_click()
                    else:
                        if self.on_right_click:
                            self.on_right_click()
            self._press_pos = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if self.on_double_click:
            self.on_double_click()
        super().mouseDoubleClickEvent(event)


class ImageLightboxDialog(QDialog):
    """Modal dialog displaying an enlarged image at ~50% screen with zoom and cross-page navigation."""

    def __init__(
        self,
        topics: List[Topic],
        current_index: int = 0,
        total_count: Optional[int] = None,
        initial_offset: int = 0,
        fetch_topics_fn: Optional[Callable[[int, int], List[Topic]]] = None,
        parent: Optional[QWidget] = None,
    ):
        super().__init__(parent)
        self.topics = topics
        self.fetch_topics_fn = fetch_topics_fn
        self.total_topics = total_count if total_count is not None else len(topics)
        self.initial_offset = initial_offset
        self.global_index = initial_offset + max(0, min(current_index, len(topics) - 1)) if topics else 0

        # Topic cache: global_index -> Topic
        self._topics_cache: Dict[int, Topic] = {}
        for i, t in enumerate(topics):
            self._topics_cache[initial_offset + i] = t

        # Zoom & pan state
        self.zoom_factor: float = 1.0
        self.pan_x: int = 0
        self.pan_y: int = 0
        self.current_image_idx = 0
        self._current_pixmap: Optional[QPixmap] = None

        self._init_window()
        self._init_ui()
        self.ensure_topic_loaded(self.global_index)
        self.update_display()
        # Maximize after UI elements are created and populated
        self.showMaximized()

    @property
    def current_index(self) -> int:
        """Backward-compatible alias for global_index."""
        return self.global_index

    @current_index.setter
    def current_index(self, val: int) -> None:
        self.global_index = val

    def _init_window(self) -> None:
        self.setWindowTitle("Enlarged Cover Viewer")
        self.setModal(True)
        # Enable minimize, maximize, and close buttons on window frame
        self.setWindowFlags(self.windowFlags() | Qt.WindowMaximizeButtonHint | Qt.WindowMinimizeButtonHint)

        self.setStyleSheet("""
            QDialog {
                background-color: #121212;
            }
        """)

    def _init_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(16, 12, 16, 12)
        root_layout.setSpacing(8)

        # ----------------- Top Header Bar -----------------
        top_bar = QHBoxLayout()
        top_bar.setSpacing(10)

        meta_vbox = QVBoxLayout()
        meta_vbox.setSpacing(2)

        self.lbl_title = QLabel("Topic Title")
        self.lbl_title.setStyleSheet("font-size: 15px; font-weight: bold; color: #ffffff;")
        self.lbl_title.setWordWrap(True)
        meta_vbox.addWidget(self.lbl_title)

        tags_layout = QHBoxLayout()
        tags_layout.setSpacing(12)

        self.lbl_size = QLabel("Size: N/A")
        self.lbl_size.setStyleSheet("color: #4caf50; font-weight: bold; font-size: 12px;")
        tags_layout.addWidget(self.lbl_size)

        self.lbl_quality = QLabel("Quality: N/A")
        self.lbl_quality.setStyleSheet("color: #ff9800; font-weight: bold; font-size: 12px;")
        tags_layout.addWidget(self.lbl_quality)

        self.lbl_specs = QLabel("")
        self.lbl_specs.setStyleSheet("color: #aaaaaa; font-size: 11px;")
        tags_layout.addWidget(self.lbl_specs)

        tags_layout.addStretch()
        meta_vbox.addLayout(tags_layout)

        top_bar.addLayout(meta_vbox, stretch=1)

        # Topic Position Counter
        self.lbl_counter = QLabel("Topic 1 of 1")
        self.lbl_counter.setStyleSheet("color: #ffffff; font-weight: bold; font-size: 13px; padding-right: 8px;")
        top_bar.addWidget(self.lbl_counter)

        # Zoom Reset Button
        self.btn_zoom = QPushButton("🔍 100%")
        self.btn_zoom.setToolTip("Scroll mouse wheel to zoom in/out, or click to reset")
        self.btn_zoom.setStyleSheet("background-color: #242424; color: #aaaaaa; padding: 4px 10px; border-radius: 4px; font-size: 11px;")
        self.btn_zoom.clicked.connect(self.reset_zoom)
        top_bar.addWidget(self.btn_zoom)

        # Fullscreen / Maximize toggle button
        self.btn_fullscreen = QPushButton("⛶ Fullscreen")
        self.btn_fullscreen.setToolTip("Toggle Fullscreen (F11)")
        self.btn_fullscreen.setStyleSheet("background-color: #242424; color: #cccccc; padding: 4px 10px; border-radius: 4px; font-size: 11px;")
        self.btn_fullscreen.clicked.connect(self.toggle_fullscreen)
        top_bar.addWidget(self.btn_fullscreen)

        # Close button (✕)
        btn_close = QPushButton("✕")
        btn_close.setFixedSize(32, 32)
        btn_close.setStyleSheet("""
            QPushButton {
                background-color: #222222;
                color: #ffffff;
                font-size: 16px;
                font-weight: bold;
                border: 1px solid #444444;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #d32f2f;
                border-color: #d32f2f;
            }
        """)
        btn_close.clicked.connect(self.accept)
        top_bar.addWidget(btn_close)

        root_layout.addLayout(top_bar)

        # Divider line
        div = QFrame()
        div.setFrameShape(QFrame.HLine)
        div.setStyleSheet("color: #282828; margin-top: 2px; margin-bottom: 2px;")
        root_layout.addWidget(div)

        # ----------------- Middle Image & Navigation Row -----------------
        middle_layout = QHBoxLayout()
        middle_layout.setContentsMargins(0, 0, 0, 0)
        middle_layout.setSpacing(8)

        # Left Arrow Button (◀ Previous Topic)
        self.btn_prev = QPushButton("◀")
        self.btn_prev.setFixedSize(46, 90)
        self.btn_prev.setCursor(Qt.PointingHandCursor)
        self.btn_prev.setToolTip("Previous Topic (Left Arrow)")
        self.btn_prev.setStyleSheet("""
            QPushButton {
                background-color: rgba(35, 35, 35, 0.85);
                color: #ffffff;
                font-size: 20px;
                font-weight: bold;
                border: 1px solid #444444;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #00bcd4;
                border-color: #00bcd4;
                color: #000000;
            }
            QPushButton:disabled {
                background-color: #1a1a1a;
                color: #444444;
                border-color: #2a2a2a;
            }
        """)
        self.btn_prev.clicked.connect(self.prev_topic)
        middle_layout.addWidget(self.btn_prev)

        # Center Enlarged Image Frame
        self.img_frame = QFrame()
        self.img_frame.setStyleSheet("background-color: #0a0a0a; border: 1px solid #282828; border-radius: 6px;")
        img_frame_layout = QVBoxLayout(self.img_frame)
        img_frame_layout.setContentsMargins(4, 4, 4, 4)

        self.lbl_image = ClickableImageLabel(
            on_left_click=self.prev_topic,
            on_right_click=self.next_topic,
            on_wheel=self.on_wheel_zoom,
            on_pan=self.on_pan_image,
            on_double_click=self.toggle_zoom,
            parent=self.img_frame,
        )
        self.lbl_image.setAlignment(Qt.AlignCenter)
        self.lbl_image.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.lbl_image.setMinimumSize(320, 260)
        img_frame_layout.addWidget(self.lbl_image)

        middle_layout.addWidget(self.img_frame, 1)

        # Right Arrow Button (▶ Next Topic)
        self.btn_next = QPushButton("▶")
        self.btn_next.setFixedSize(46, 90)
        self.btn_next.setCursor(Qt.PointingHandCursor)
        self.btn_next.setToolTip("Next Topic (Right Arrow)")
        self.btn_next.setStyleSheet("""
            QPushButton {
                background-color: rgba(35, 35, 35, 0.85);
                color: #ffffff;
                font-size: 20px;
                font-weight: bold;
                border: 1px solid #444444;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #00bcd4;
                border-color: #00bcd4;
                color: #000000;
            }
            QPushButton:disabled {
                background-color: #1a1a1a;
                color: #444444;
                border-color: #2a2a2a;
            }
        """)
        self.btn_next.clicked.connect(self.next_topic)
        middle_layout.addWidget(self.btn_next)

        root_layout.addLayout(middle_layout, 1)

        # ----------------- Bottom Action Bar -----------------
        bottom_bar = QHBoxLayout()
        bottom_bar.setSpacing(10)

        self.lbl_img_status = QLabel("")
        self.lbl_img_status.setStyleSheet("color: #888888; font-size: 11px;")

        self.btn_fetch_cover = QPushButton("⬇️ Fetch Cover")
        self.btn_fetch_cover.setStyleSheet("background-color: #4caf50; color: white; padding: 5px 12px; border-radius: 4px; font-size: 11px; font-weight: bold;")
        self.btn_fetch_cover.clicked.connect(self.fetch_cover_for_current_topic)
        self.btn_fetch_cover.setVisible(False)

        self.btn_open_web = QPushButton("🌐 Open Topic in Browser")
        self.btn_open_web.setStyleSheet("background-color: #1976d2; color: white; padding: 5px 12px; border-radius: 4px; font-size: 11px;")
        self.btn_open_web.clicked.connect(self.open_current_in_browser)

        self.btn_open_file = QPushButton("📁 Open Image File")
        self.btn_open_file.setStyleSheet("background-color: #37474f; color: white; padding: 5px 12px; border-radius: 4px; font-size: 11px;")
        self.btn_open_file.clicked.connect(self.open_current_image_file)

        bottom_bar.addWidget(self.lbl_img_status)
        bottom_bar.addStretch()
        bottom_bar.addWidget(self.btn_fetch_cover)
        bottom_bar.addWidget(self.btn_open_web)
        bottom_bar.addWidget(self.btn_open_file)

        root_layout.addLayout(bottom_bar)

    def wheelEvent(self, event: QWheelEvent) -> None:
        """Allow mouse wheel zooming on dialog level as well."""
        self.on_wheel_zoom(event)

    def on_wheel_zoom(self, event: QWheelEvent) -> None:
        """Zoom in/out smoothly on mouse wheel scroll."""
        delta = event.angleDelta().y()
        if delta > 0:
            self.zoom_factor = min(self.zoom_factor * 1.15, 5.0)
        elif delta < 0:
            self.zoom_factor = max(self.zoom_factor / 1.15, 1.0)
            if self.zoom_factor <= 1.02:
                self.reset_zoom()
                return

        self._render_scaled_image()
        event.accept()

    def on_pan_image(self, dx: int, dy: int) -> None:
        """Pan image smoothly during drag when zoomed in."""
        if self.zoom_factor > 1.0:
            self.pan_x += dx
            self.pan_y += dy
            self._render_scaled_image()

    def toggle_zoom(self) -> None:
        """Toggle zoom between 1.0x (fit) and 2.0x on double click."""
        if self.zoom_factor == 1.0:
            self.zoom_factor = 2.0
        else:
            self.reset_zoom()
            return
        self._render_scaled_image()

    def reset_zoom(self) -> None:
        """Reset zoom factor to 1.0 (fit to frame) and clear pan offset."""
        self.zoom_factor = 1.0
        self.pan_x = 0
        self.pan_y = 0
        self._render_scaled_image()

    def toggle_fullscreen(self) -> None:
        """Toggle between full-screen mode and maximized window."""
        if self.isFullScreen():
            self.showMaximized()
            self.btn_fullscreen.setText("⛶ Fullscreen")
        else:
            self.showFullScreen()
            self.btn_fullscreen.setText("🗗 Window")

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Allow keyboard arrow navigation between topics and zoom shortcuts."""
        if event.key() == Qt.Key_Left:
            self.prev_topic()
            event.accept()
        elif event.key() == Qt.Key_Right:
            self.next_topic()
            event.accept()
        elif event.key() == Qt.Key_F11:
            self.toggle_fullscreen()
            event.accept()
        elif event.key() in (Qt.Key_Plus, Qt.Key_Equal):
            self.zoom_factor = min(self.zoom_factor * 1.2, 5.0)
            self._render_scaled_image()
            event.accept()
        elif event.key() == Qt.Key_Minus:
            self.zoom_factor = max(self.zoom_factor / 1.2, 1.0)
            if self.zoom_factor <= 1.02:
                self.reset_zoom()
            else:
                self._render_scaled_image()
            event.accept()
        elif event.key() == Qt.Key_0:
            self.reset_zoom()
            event.accept()
        elif event.key() == Qt.Key_Escape:
            if self.isFullScreen():
                self.showMaximized()
                self.btn_fullscreen.setText("⛶ Fullscreen")
            else:
                self.accept()
            event.accept()
        else:
            super().keyPressEvent(event)

    def resizeEvent(self, event) -> None:
        """Rescale image smoothly when dialog is resized."""
        super().resizeEvent(event)
        if hasattr(self, "lbl_image") and hasattr(self, "btn_zoom"):
            self._render_scaled_image()

    def ensure_topic_loaded(self, global_idx: int) -> None:
        """Fetch and cache a 50-topic chunk from repository if topic is not yet in memory."""
        if global_idx in self._topics_cache or not self.fetch_topics_fn:
            return
        page_size = 50
        page_offset = (global_idx // page_size) * page_size
        try:
            new_topics = self.fetch_topics_fn(page_offset, page_size)
            if new_topics:
                for i, t in enumerate(new_topics):
                    self._topics_cache[page_offset + i] = t
        except Exception:
            pass

    def get_current_topic(self) -> Optional[Topic]:
        """Return the topic at global_index, loading it on demand if necessary."""
        self.ensure_topic_loaded(self.global_index)
        if self.global_index in self._topics_cache:
            return self._topics_cache[self.global_index]
        if self.topics and 0 <= self.global_index < len(self.topics):
            return self.topics[self.global_index]
        return None

    def prev_topic(self) -> None:
        """Move to previous topic in sequence across all pages."""
        if self.global_index > 0:
            self.global_index -= 1
            self.reset_zoom()
            self.current_image_idx = 0
            self.ensure_topic_loaded(self.global_index)
            # Prefetch previous chunk if approaching boundary
            if self.global_index % 50 <= 2 and self.global_index >= 50:
                self.ensure_topic_loaded(self.global_index - 10)
            self.update_display()

    def next_topic(self) -> None:
        """Move to next topic in sequence across all pages."""
        if self.global_index < self.total_topics - 1:
            self.global_index += 1
            self.reset_zoom()
            self.current_image_idx = 0
            self.ensure_topic_loaded(self.global_index)
            # Prefetch next chunk if approaching boundary
            if self.global_index % 50 >= 47 and self.global_index + 10 < self.total_topics:
                self.ensure_topic_loaded(self.global_index + 10)
            self.update_display()

    def update_display(self) -> None:
        """Refresh title, metadata, arrows state, and loaded image."""
        topic = self.get_current_topic()
        if not topic:
            self.lbl_title.setText("Loading topic...")
            return

        # Update labels
        self.lbl_title.setText(topic.title)
        self.lbl_size.setText(f"Size: {topic.torrent_size_text or 'N/A'}")
        qual_str = topic.video_quality or "N/A"
        if getattr(topic, "resolution_height", None):
            res_tag = f"{topic.resolution_height}p" if topic.resolution_height in (2160, 1080, 720, 576, 540, 480, 360) else f"{topic.resolution_width}x{topic.resolution_height}"
            if qual_str != "N/A":
                qual_str = f"{qual_str} ({res_tag})"
            else:
                qual_str = res_tag
        self.lbl_quality.setText(f"Quality: {qual_str}")
        self.lbl_specs.setText(f"Specs: {topic.video_specs}" if topic.video_specs else "")
        self.lbl_counter.setText(f"Topic {self.global_index + 1} of {self.total_topics:,}")

        # Navigation buttons enabled states
        self.btn_prev.setEnabled(self.global_index > 0)
        self.btn_next.setEnabled(self.global_index < self.total_topics - 1)

        # Find image path
        img_path = None
        images = getattr(topic, "images", None) or []
        if images:
            first_img = images[min(self.current_image_idx, len(images) - 1)]
            img_path = first_img.local_path or first_img.thumbnail_path

        # If local image file exists on disk
        if img_path and Path(img_path).exists():
            if not hasattr(self, "_pixmap_cache"):
                self._pixmap_cache = {}
            if img_path in self._pixmap_cache:
                self._current_pixmap = self._pixmap_cache[img_path]
            else:
                self._current_pixmap = QPixmap(str(img_path))
                if len(self._pixmap_cache) >= 30:
                    for k in list(self._pixmap_cache.keys())[:10]:
                        self._pixmap_cache.pop(k, None)
                self._pixmap_cache[img_path] = self._current_pixmap
            self.lbl_img_status.setText(f"Local file: {Path(img_path).name} (Scroll mouse to zoom)")
            self.btn_open_file.setEnabled(True)
            self.btn_fetch_cover.setVisible(False)
        else:
            self._current_pixmap = None
            if getattr(topic, "cover_image_url", None):
                status_hint = f"Cover URL found: {topic.cover_image_url[:50]}... (Click 'Fetch Cover')"
                self.btn_fetch_cover.setVisible(True)
            else:
                status_hint = "No image downloaded yet (Run 'Enrich Topics' to download)."
                self.btn_fetch_cover.setVisible(False)
            self.lbl_img_status.setText(status_hint)
            self.btn_open_file.setEnabled(False)

        self._render_scaled_image()

    def fetch_cover_for_current_topic(self) -> None:
        """Download cover image on demand directly from the enlarged lightbox."""
        topic = self.get_current_topic()
        if not topic or not getattr(topic, "cover_image_url", None):
            return
        from app.storage.images import ImageStorageService
        from app.database.database import get_session_factory
        from app.database.repository import Repository
        from urllib.parse import urlparse

        self.btn_fetch_cover.setEnabled(False)
        self.btn_fetch_cover.setText("Fetching...")
        QApplication.processEvents()

        domain = urlparse(topic.url).netloc if topic.url else "example-forum.org"
        ext_id = topic.external_id or str(topic.id)
        service = ImageStorageService()
        meta = service.download_image(
            source_url=topic.cover_image_url,
            site_domain=domain,
            topic_id=ext_id,
            index=1,
        )
        if meta:
            session_factory = get_session_factory()
            with session_factory() as session:
                repo = Repository(session)
                repo.upsert_image(
                    topic_id=topic.id,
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
                updated_t = repo.get_topic(topic.id)
                if updated_t:
                    self._topics_cache[self.global_index] = updated_t
        self.btn_fetch_cover.setEnabled(True)
        self.btn_fetch_cover.setText("⬇️ Fetch Cover")
        self.update_display()

    def _render_scaled_image(self) -> None:
        """Scale image to fit the container maintaining high visual quality and zoom factor."""
        if self._current_pixmap and not self._current_pixmap.isNull():
            target_size = self.lbl_image.size()
            avail_w = max(200, target_size.width())
            avail_h = max(200, target_size.height())

            orig_w = self._current_pixmap.width()
            orig_h = self._current_pixmap.height()

            scale = min(avail_w / orig_w, avail_h / orig_h)
            base_w = max(10, int(orig_w * scale))
            base_h = max(10, int(orig_h * scale))

            zoomed_w = max(10, int(base_w * self.zoom_factor))
            zoomed_h = max(10, int(base_h * self.zoom_factor))

            scaled = self._current_pixmap.scaled(
                zoomed_w,
                zoomed_h,
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )

            # Clamp pan bounds
            if zoomed_w > avail_w:
                max_pan_x = (zoomed_w - avail_w) // 2 + 50
                self.pan_x = max(-max_pan_x, min(max_pan_x, self.pan_x))
            else:
                self.pan_x = 0

            if zoomed_h > avail_h:
                max_pan_y = (zoomed_h - avail_h) // 2 + 50
                self.pan_y = max(-max_pan_y, min(max_pan_y, self.pan_y))
            else:
                self.pan_y = 0

            # Render onto dark canvas
            canvas = QPixmap(avail_w, avail_h)
            canvas.fill(QColor("#0a0a0a"))
            painter = QPainter(canvas)
            draw_x = (avail_w - zoomed_w) // 2 + self.pan_x
            draw_y = (avail_h - zoomed_h) // 2 + self.pan_y
            painter.drawPixmap(draw_x, draw_y, scaled)
            painter.end()

            self.lbl_image.setPixmap(canvas)

            zoom_pct = int(self.zoom_factor * 100)
            self.btn_zoom.setText(f"🔍 {zoom_pct}%" + (" [Reset]" if self.zoom_factor != 1.0 else ""))
            if self.zoom_factor != 1.0:
                self.btn_zoom.setStyleSheet("background-color: #00bcd4; color: #000000; font-weight: bold; padding: 4px 10px; border-radius: 4px; font-size: 11px;")
            else:
                self.btn_zoom.setStyleSheet("background-color: #242424; color: #aaaaaa; padding: 4px 10px; border-radius: 4px; font-size: 11px;")
        else:
            topic = self.get_current_topic()
            quality_tag = getattr(topic, "video_quality", None) or "Unknown Quality" if topic else "N/A"
            size_tag = getattr(topic, "torrent_size_text", None) or "N/A" if topic else "N/A"
            title_tag = topic.title[:65] if topic else "Topic"
            placeholder_text = (
                f"\n\n\n[ No Image File Downloaded Yet ]\n\n"
                f"{title_tag}...\n\n"
                f"Torrent Size: {size_tag} | Quality: {quality_tag}\n\n"
                f"(Click Next/Prev arrows ▶ to browse other topics)\n"
            )
            self.lbl_image.setText(placeholder_text)
            self.lbl_image.setStyleSheet("color: #777777; font-size: 13px; font-weight: 500;")
            self.btn_zoom.setText("🔍 100%")
            self.btn_zoom.setStyleSheet("background-color: #242424; color: #aaaaaa; padding: 4px 10px; border-radius: 4px; font-size: 11px;")

    def open_current_in_browser(self) -> None:
        topic = self.get_current_topic()
        if topic and topic.url:
            url = topic.url
            brave_path = Path(r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe")
            if brave_path.exists():
                import subprocess
                try:
                    subprocess.Popen([str(brave_path), url])
                    return
                except Exception:
                    pass
            QDesktopServices.openUrl(QUrl(url))

    def open_current_image_file(self) -> None:
        topic = self.get_current_topic()
        if not topic:
            return
        images = getattr(topic, "images", None) or []
        if images and images[0].local_path:
            p = Path(images[0].local_path)
            if p.exists():
                import subprocess
                subprocess.Popen(["explorer", "/select,", str(p)], shell=False)
