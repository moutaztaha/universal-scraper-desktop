"""Local offline library table view with numeric size sorting, search, and exports."""

import logging
import threading
from pathlib import Path
from typing import Optional, Callable, List
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QComboBox,
    QSpinBox,
    QFileDialog,
    QMessageBox,
    QProgressDialog,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QStyle,
)
from PySide6.QtGui import QPixmap, QIcon, QPainter, QColor
from PySide6.QtCore import Qt, QTimer, QMetaObject, Q_ARG, Signal, QObject, QSize, QRect, QModelIndex
from sqlalchemy import select, func
from app.database.database import get_session_factory
from app.database.repository import Repository
from app.database.models import Topic
from app.services.export_service import ExportService

logger = logging.getLogger(__name__)


class CoverThumbnailDelegate(QStyledItemDelegate):
    """Hardware-accelerated item delegate for rendering centered cover thumbnails with zero child widget overhead."""

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        if option.state & QStyle.State_Selected:
            painter.fillRect(option.rect, option.palette.highlight())

        icon = index.data(Qt.DecorationRole)
        if icon and not icon.isNull():
            rect = option.rect
            target_rect = QRect(
                rect.x() + (rect.width() - 52) // 2,
                rect.y() + (rect.height() - 52) // 2,
                52,
                52,
            )
            painter.save()
            painter.setRenderHint(QPainter.Antialiasing, True)
            painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
            pix = icon.pixmap(52, 52)
            painter.drawPixmap(target_rect, pix)
            painter.restore()
        else:
            text = index.data(Qt.DisplayRole) or "—"
            painter.save()
            color = QColor("#00bcd4" if "Cover" in text else "#666666")
            painter.setPen(color)
            painter.drawText(option.rect, Qt.AlignCenter, text)
            painter.restore()


class BatchCoverSignals(QObject):
    """Thread-safe signals for batch cover image downloading dialog."""
    progress = Signal(int, int, int)
    finished = Signal(int, int)


class LibraryView(QWidget):
    """Browses stored topics locally with fast filtering, sorting, and export."""

    def __init__(self, on_topic_selected: Optional[Callable[[int], None]] = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.on_topic_selected = on_topic_selected
        self.export_service = ExportService()
        self._thumb_cache: dict[str, QIcon] = {}
        self._max_cache_size = 500

        self.current_page = 0
        self.page_size = 50
        self.total_topics = 0
        self.current_sort_col = "torrent_size_bytes"
        self.current_sort_asc = False

        self._init_ui()
        self.refresh_websites()
        self.refresh_categories()
        self.load_data()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)

        # Header
        header = QLabel("Local Offline Archive Library")
        header.setStyleSheet("font-size: 20px; font-weight: bold; color: #ffffff;")
        layout.addWidget(header)

        # Search & Filter Row (Row 1)
        filter_row = QHBoxLayout()
        self.txt_search = QLineEdit()
        self.txt_search.setPlaceholderText("Search titles or authors...")
        self.txt_search.setStyleSheet("padding: 6px; background-color: #1a1a1a; color: #ffffff; border: 1px solid #444; border-radius: 4px;")
        self.txt_search.returnPressed.connect(self.on_filter_changed)

        btn_search = QPushButton("Search")
        btn_search.setStyleSheet("background-color: #2196f3; color: white; padding: 6px 12px; border-radius: 4px;")
        btn_search.clicked.connect(self.on_filter_changed)

        lbl_website = QLabel("Website:")
        lbl_website.setStyleSheet("color: #dddddd; font-weight: bold;")
        self.cmb_website = QComboBox()
        self.cmb_website.setStyleSheet("background-color: #1a1a1a; color: #ffffff; padding: 4px; border: 1px solid #444; min-width: 120px;")
        self.cmb_website.currentIndexChanged.connect(self.on_website_changed)

        lbl_section = QLabel("Section:")
        lbl_section.setStyleSheet("color: #dddddd; font-weight: bold;")
        self.cmb_category = QComboBox()
        self.cmb_category.setStyleSheet("background-color: #1a1a1a; color: #ffffff; padding: 4px; border: 1px solid #444; min-width: 140px;")
        self.cmb_category.currentIndexChanged.connect(self.on_category_changed)

        lbl_resolution = QLabel("Resolution:")
        lbl_resolution.setStyleSheet("color: #dddddd; font-weight: bold;")
        self.cmb_resolution = QComboBox()
        self.cmb_resolution.setStyleSheet("background-color: #1a1a1a; color: #ffffff; padding: 4px; border: 1px solid #444; min-width: 110px;")
        self.cmb_resolution.addItem("All Resolutions", "")
        self.cmb_resolution.addItem("HD+ (720p+)", "HD+")
        self.cmb_resolution.addItem("576p - 540p", "576p")
        self.cmb_resolution.addItem("480p", "480p")
        self.cmb_resolution.addItem("Low (<400p)", "Low")
        self.cmb_resolution.addItem("Unknown / None", "Unknown")
        self.cmb_resolution.currentIndexChanged.connect(self.on_filter_changed)

        lbl_min_size = QLabel("Min Size (GB):")
        lbl_min_size.setStyleSheet("color: #dddddd;")
        self.spn_min_gb = QSpinBox()
        self.spn_min_gb.setRange(0, 1000)
        self.spn_min_gb.setValue(0)
        self.spn_min_gb.valueChanged.connect(self.on_filter_changed)

        lbl_sort = QLabel("Sort By:")
        lbl_sort.setStyleSheet("color: #dddddd;")
        self.cmb_sort = QComboBox()
        self.cmb_sort.addItems([
            "Size (Largest First)",
            "Size (Smallest First)",
            "Resolution (Highest First)",
            "Resolution (Lowest First)",
            "Title (A-Z)",
            "Title (Z-A)",
            "Newest First",
            "Oldest First",
        ])
        self.cmb_sort.currentIndexChanged.connect(self.on_sort_changed)

        filter_row.addWidget(self.txt_search, 2)
        filter_row.addWidget(btn_search)
        filter_row.addWidget(lbl_website)
        filter_row.addWidget(self.cmb_website)
        filter_row.addWidget(lbl_section)
        filter_row.addWidget(self.cmb_category)
        filter_row.addWidget(lbl_resolution)
        filter_row.addWidget(self.cmb_resolution)
        filter_row.addWidget(lbl_min_size)
        filter_row.addWidget(self.spn_min_gb)
        filter_row.addWidget(lbl_sort)
        filter_row.addWidget(self.cmb_sort)
        layout.addLayout(filter_row)

        # Action Toolbar (Row 2)
        action_row = QHBoxLayout()
        btn_lightbox = QPushButton("🔍 Enlarge Covers (◀ / ▶)")
        btn_lightbox.setStyleSheet("background-color: #9c27b0; color: white; padding: 6px 14px; font-weight: bold; border-radius: 4px;")
        btn_lightbox.clicked.connect(self.on_open_lightbox)

        self.btn_batch_images = QPushButton("⬇️ Download All Pending Covers")
        self.btn_batch_images.setStyleSheet("background-color: #2e7d32; color: white; padding: 6px 14px; font-weight: bold; border-radius: 4px;")
        self.btn_batch_images.setToolTip("Download covers for all topics that have a cover URL waiting in one click")
        self.btn_batch_images.clicked.connect(self.on_download_all_pending_covers)

        self.lbl_batch_status = QLabel("")
        self.lbl_batch_status.setStyleSheet("color: #ffb74d; font-size: 11px;")

        action_row.addWidget(btn_lightbox)
        action_row.addWidget(self.btn_batch_images)
        action_row.addWidget(self.lbl_batch_status, 1)
        layout.addLayout(action_row)

        # Table
        self.table = QTableWidget(0, 9)
        self.table.setHorizontalHeaderLabels([
            "Cover", "ID", "Topic Title", "Torrent Size", "Quality / Res", "Video Specs", "Images", "Author", "Status"
        ])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        self.table.setColumnWidth(0, 68)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Interactive)
        self.table.setColumnWidth(1, 80)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Interactive)
        self.table.setColumnWidth(3, 110)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.Interactive)
        self.table.setColumnWidth(4, 115)
        self.table.horizontalHeader().setSectionResizeMode(5, QHeaderView.Interactive)
        self.table.setColumnWidth(5, 150)
        self.table.horizontalHeader().setSectionResizeMode(6, QHeaderView.Interactive)
        self.table.setColumnWidth(6, 75)
        self.table.horizontalHeader().setSectionResizeMode(7, QHeaderView.Interactive)
        self.table.setColumnWidth(7, 130)
        self.table.horizontalHeader().setSectionResizeMode(8, QHeaderView.Interactive)
        self.table.setColumnWidth(8, 95)
        self.table.verticalHeader().setDefaultSectionSize(62)
        self.table.setIconSize(QSize(52, 52))
        self.table.setItemDelegateForColumn(0, CoverThumbnailDelegate(self.table))
        self.table.horizontalHeader().setSectionsClickable(True)
        self.table.horizontalHeader().setSortIndicatorShown(True)
        self.table.horizontalHeader().setSortIndicator(3, Qt.DescendingOrder)
        self.table.horizontalHeader().sectionClicked.connect(self.on_header_clicked)
        self.table.setStyleSheet("""
            QTableWidget {
                background-color: #1e1e1e;
                color: #ffffff;
                gridline-color: #333333;
                selection-background-color: #0d47a1;
            }
            QHeaderView::section {
                background-color: #2a2a2a;
                color: #ffffff;
                padding: 6px;
                border: 1px solid #333;
                font-weight: bold;
            }
            QHeaderView::section:hover {
                background-color: #383838;
            }
        """)
        self.table.cellDoubleClicked.connect(self.on_row_double_clicked)
        self.table.cellClicked.connect(self.on_cell_clicked)
        layout.addWidget(self.table)

        # Bottom Bar: Pagination & Exports
        bottom_bar = QHBoxLayout()
        self.lbl_page_info = QLabel("Showing 0 of 0 topics")
        self.lbl_page_info.setStyleSheet("color: #aaaaaa;")

        btn_prev = QPushButton("◀ Prev Page")
        btn_prev.setStyleSheet("background-color: #333; color: white; padding: 5px 10px; border-radius: 4px;")
        btn_prev.clicked.connect(self.on_prev_page)

        btn_next = QPushButton("Next Page ▶")
        btn_next.setStyleSheet("background-color: #333; color: white; padding: 5px 10px; border-radius: 4px;")
        btn_next.clicked.connect(self.on_next_page)

        btn_export_csv = QPushButton("Export CSV")
        btn_export_csv.setStyleSheet("background-color: #4caf50; color: white; padding: 5px 12px; border-radius: 4px;")
        btn_export_csv.clicked.connect(lambda: self.on_export("csv"))

        btn_export_json = QPushButton("Export JSON")
        btn_export_json.setStyleSheet("background-color: #9c27b0; color: white; padding: 5px 12px; border-radius: 4px;")
        btn_export_json.clicked.connect(lambda: self.on_export("json"))

        bottom_bar.addWidget(self.lbl_page_info)
        bottom_bar.addStretch()
        bottom_bar.addWidget(btn_prev)
        bottom_bar.addWidget(btn_next)
        bottom_bar.addWidget(btn_export_csv)
        bottom_bar.addWidget(btn_export_json)
        layout.addLayout(bottom_bar)

    def refresh_websites(self) -> None:
        """Populate the website dropdown from database records."""
        current_id = self.cmb_website.currentData() if hasattr(self, "cmb_website") else None
        self.cmb_website.blockSignals(True)
        self.cmb_website.clear()
        self.cmb_website.addItem("All Websites", 0)
        try:
            session_factory = get_session_factory()
            with session_factory() as session:
                repo = Repository(session)
                websites = repo.list_websites()
                for site in websites:
                    self.cmb_website.addItem(site.domain or site.name, site.id)
        except Exception as e:
            logger.debug("Failed to list websites for LibraryView: %s", e)

        if current_id is not None:
            idx = self.cmb_website.findData(current_id)
            if idx >= 0:
                self.cmb_website.setCurrentIndex(idx)
        self.cmb_website.blockSignals(False)

    def refresh_categories(self) -> None:
        """Populate the section / category dropdown based on current website selection."""
        selected_site_id = self.cmb_website.currentData() if hasattr(self, "cmb_website") else None
        website_filter_id = selected_site_id if (selected_site_id and selected_site_id > 0) else None

        current_cat = self.cmb_category.currentData() if hasattr(self, "cmb_category") else None
        self.cmb_category.blockSignals(True)
        self.cmb_category.clear()
        self.cmb_category.addItem("All Sections", "")
        try:
            session_factory = get_session_factory()
            with session_factory() as session:
                repo = Repository(session)
                categories = repo.list_categories(website_id=website_filter_id)
                for cat in categories:
                    self.cmb_category.addItem(cat, cat)
        except Exception as e:
            logger.debug("Failed to list categories for LibraryView: %s", e)

        if current_cat:
            idx = self.cmb_category.findData(current_cat)
            if idx >= 0:
                self.cmb_category.setCurrentIndex(idx)
        self.cmb_category.blockSignals(False)

    def on_website_changed(self, index: int) -> None:
        self.refresh_categories()
        self.current_page = 0
        self.load_data()

    def on_category_changed(self, index: int) -> None:
        self.current_page = 0
        self.load_data()

    def load_data(self) -> None:
        """Fetch filtered and sorted topics from repository."""
        query = self.txt_search.text().strip() or None
        min_gb = self.spn_min_gb.value()
        min_bytes = (min_gb * 1024**3) if min_gb > 0 else None

        selected_site_id = self.cmb_website.currentData() if hasattr(self, "cmb_website") else None
        website_filter_id = selected_site_id if (selected_site_id and selected_site_id > 0) else None

        selected_cat = self.cmb_category.currentData() if hasattr(self, "cmb_category") else None
        category_filter = selected_cat if selected_cat else None

        selected_res = self.cmb_resolution.currentData() if hasattr(self, "cmb_resolution") else None
        resolution_filter = selected_res if selected_res else None

        offset = self.current_page * self.page_size

        session_factory = get_session_factory()
        with session_factory() as session:
            repo = Repository(session)
            topics, total = repo.query_topics(
                website_id=website_filter_id,
                category=category_filter,
                resolution_tier=resolution_filter,
                query=query,
                min_size_bytes=min_bytes,
                sort_by=self.current_sort_col,
                sort_asc=self.current_sort_asc,
                offset=offset,
                limit=self.page_size,
            )

        self.total_topics = total
        self.current_topics = topics
        self.table.setUpdatesEnabled(False)
        self.table.setRowCount(len(topics))

        for r_idx, t in enumerate(topics):
            # Column 0: Cover Thumbnail
            img_path = None
            if t.images:
                img_path = t.images[0].thumbnail_path or t.images[0].local_path

            item0 = QTableWidgetItem()
            item0.setTextAlignment(Qt.AlignCenter)

            if img_path and Path(img_path).exists():
                icon = self._thumb_cache.get(img_path)
                if not icon:
                    pix = QPixmap(str(img_path))
                    if not pix.isNull():
                        scaled_pix = pix.scaled(52, 52, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                        icon = QIcon(scaled_pix)
                        if len(self._thumb_cache) >= self._max_cache_size:
                            for k in list(self._thumb_cache.keys())[:100]:
                                self._thumb_cache.pop(k, None)
                        self._thumb_cache[img_path] = icon
                if icon:
                    item0.setIcon(icon)
                    item0.setToolTip("Click to enlarge cover (50% screen)")
            elif getattr(t, "cover_image_url", None):
                item0.setText("🖼️\nCover")
                item0.setToolTip("Cover available on web — click to preview & fetch")
            else:
                item0.setText("—")

            self.table.setItem(r_idx, 0, item0)

            # Helper for text cells with vertical centering
            def make_item(text: str, align=Qt.AlignVCenter | Qt.AlignLeft):
                it = QTableWidgetItem(text)
                it.setTextAlignment(align)
                return it

            self.table.setItem(r_idx, 1, make_item(str(t.id), Qt.AlignCenter))
            self.table.setItem(r_idx, 2, make_item(t.title))
            self.table.setItem(r_idx, 3, make_item(t.torrent_size_text or "N/A", Qt.AlignVCenter | Qt.AlignRight))

            # Quality & Resolution display
            res_str = ""
            if getattr(t, "resolution_height", None):
                res_str = f"{t.resolution_height}p" if t.resolution_height in (2160, 1080, 720, 576, 540, 480, 360) else f"{t.resolution_width}x{t.resolution_height}"

            quality_disp = t.video_quality or ""
            if res_str and quality_disp:
                quality_cell_text = f"{quality_disp} ({res_str})"
            elif res_str:
                quality_cell_text = res_str
            else:
                quality_cell_text = quality_disp or "—"

            it_qual = make_item(quality_cell_text, Qt.AlignCenter)
            if res_str:
                it_qual.setToolTip(f"Quality: {t.video_quality or 'N/A'}\nResolution: {t.resolution_width}x{t.resolution_height}")
            self.table.setItem(r_idx, 4, it_qual)
            self.table.setItem(r_idx, 5, make_item(t.video_specs or "—"))
            self.table.setItem(r_idx, 6, make_item(str(len(t.images)), Qt.AlignCenter))
            self.table.setItem(r_idx, 7, make_item(t.author or "Unknown"))
            self.table.setItem(r_idx, 8, make_item(t.status, Qt.AlignCenter))

        self.table.setUpdatesEnabled(True)

        start_idx = offset + 1 if total > 0 else 0
        end_idx = min(offset + self.page_size, total)
        self.lbl_page_info.setText(f"Showing {start_idx}-{end_idx} of {total:,} topics")

        # Update pending covers count and button state
        try:
            with session_factory() as session:
                stmt_pending = select(func.count(Topic.id)).where(
                    Topic.cover_image_url.is_not(None),
                    Topic.cover_image_url != "",
                    ~Topic.images.any(),
                )
                if website_filter_id:
                    stmt_pending = stmt_pending.where(Topic.website_id == website_filter_id)
                pending_cnt = session.execute(stmt_pending).scalar() or 0

            if pending_cnt > 0:
                self.btn_batch_images.setText(f"⬇️ Download All Pending Covers ({pending_cnt:,})")
                self.btn_batch_images.setEnabled(True)
                self.btn_batch_images.setStyleSheet("background-color: #2e7d32; color: white; padding: 6px 14px; font-weight: bold; border-radius: 4px;")
            else:
                self.btn_batch_images.setText("✅ All Covers Downloaded")
                self.btn_batch_images.setEnabled(False)
                self.btn_batch_images.setStyleSheet("background-color: #1b5e20; color: #a5d6a7; padding: 6px 14px; font-weight: bold; border-radius: 4px;")
        except Exception as e:
            logger.debug("Failed to update pending cover count: %s", e)

    def fetch_topics_for_lightbox(self, offset: int, limit: int) -> List[Topic]:
        """Fetch a page slice of topics for seamless lightbox navigation across pages."""
        query = self.txt_search.text().strip() or None
        min_gb = self.spn_min_gb.value()
        min_bytes = (min_gb * 1024**3) if min_gb > 0 else None

        selected_site_id = self.cmb_website.currentData() if hasattr(self, "cmb_website") else None
        website_filter_id = selected_site_id if (selected_site_id and selected_site_id > 0) else None

        selected_cat = self.cmb_category.currentData() if hasattr(self, "cmb_category") else None
        category_filter = selected_cat if selected_cat else None

        selected_res = self.cmb_resolution.currentData() if hasattr(self, "cmb_resolution") else None
        resolution_filter = selected_res if selected_res else None

        session_factory = get_session_factory()
        with session_factory() as session:
            repo = Repository(session)
            topics, _ = repo.query_topics(
                website_id=website_filter_id,
                category=category_filter,
                resolution_tier=resolution_filter,
                query=query,
                min_size_bytes=min_bytes,
                sort_by=self.current_sort_col,
                sort_asc=self.current_sort_asc,
                offset=offset,
                limit=limit,
            )
            return topics

    def open_lightbox(self, row_idx: int = 0) -> None:
        if not getattr(self, "current_topics", None):
            QMessageBox.information(self, "No Topics", "No topics available in current view.")
            return
        start_idx = max(0, min(row_idx, len(self.current_topics) - 1))
        initial_offset = self.current_page * self.page_size

        from app.gui.lightbox_dialog import ImageLightboxDialog
        dlg = ImageLightboxDialog(
            topics=self.current_topics,
            current_index=start_idx,
            total_count=self.total_topics,
            initial_offset=initial_offset,
            fetch_topics_fn=self.fetch_topics_for_lightbox,
            parent=self,
        )
        dlg.exec()

        # Update table page to match where the user navigated in the lightbox
        new_page = dlg.global_index // self.page_size
        if new_page != self.current_page:
            self.current_page = new_page
        self.load_data()

    def on_open_lightbox(self) -> None:
        sel_row = self.table.currentRow()
        start_idx = sel_row if sel_row >= 0 else 0
        self.open_lightbox(start_idx)

    def on_cell_clicked(self, row: int, col: int) -> None:
        if col == 0:
            if hasattr(self, "current_topics") and 0 <= row < len(self.current_topics):
                topic = self.current_topics[row]
                has_image = bool(topic.images and any((img.thumbnail_path or img.local_path) and Path(img.thumbnail_path or img.local_path).exists() for img in topic.images))
                if not has_image and topic.cover_image_url:
                    self.download_single_cover_inline(row, topic)
                    return
            self.open_lightbox(row)

    def download_single_cover_inline(self, row: int, topic: Topic) -> None:
        """Quickly download cover image for a single row when placeholder is clicked."""
        from app.storage.images import ImageStorageService
        from urllib.parse import urlparse
        storage = ImageStorageService()
        domain = urlparse(topic.url).netloc if topic.url else "example-forum.org"
        ext = topic.external_id or str(topic.id)

        self.lbl_batch_status.setText(f"Downloading cover for topic #{topic.id}...")
        meta = storage.download_image(
            source_url=topic.cover_image_url,
            site_domain=domain,
            topic_id=ext,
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
            self._thumb_cache.pop(meta["thumbnail_path"], None)
            self.lbl_batch_status.setText(f"Cover downloaded for topic #{topic.id}!")
            self.load_data()
            self.open_lightbox(row)
        else:
            self.lbl_batch_status.setText(f"Cover image unavailable for topic #{topic.id}.")
            self.open_lightbox(row)

    def on_row_double_clicked(self, row: int, col: int) -> None:
        if col == 0:
            if hasattr(self, "current_topics") and 0 <= row < len(self.current_topics):
                topic = self.current_topics[row]
                has_image = bool(topic.images and any((img.thumbnail_path or img.local_path) and Path(img.thumbnail_path or img.local_path).exists() for img in topic.images))
                if not has_image and topic.cover_image_url:
                    self.download_single_cover_inline(row, topic)
                    return
            self.open_lightbox(row)
            return
        item = self.table.item(row, 1)
        if item and self.on_topic_selected:
            topic_id = int(item.text())
            self.on_topic_selected(topic_id)

    def on_filter_changed(self) -> None:
        self.current_page = 0
        self.load_data()

    def on_sort_changed(self, index: int) -> None:
        if index == 0:  # Size largest
            self.current_sort_col = "torrent_size_bytes"
            self.current_sort_asc = False
            self.table.horizontalHeader().setSortIndicator(3, Qt.DescendingOrder)
        elif index == 1:  # Size smallest
            self.current_sort_col = "torrent_size_bytes"
            self.current_sort_asc = True
            self.table.horizontalHeader().setSortIndicator(3, Qt.AscendingOrder)
        elif index == 2:  # Resolution highest
            self.current_sort_col = "resolution_height"
            self.current_sort_asc = False
            self.table.horizontalHeader().setSortIndicator(4, Qt.DescendingOrder)
        elif index == 3:  # Resolution lowest
            self.current_sort_col = "resolution_height"
            self.current_sort_asc = True
            self.table.horizontalHeader().setSortIndicator(4, Qt.AscendingOrder)
        elif index == 4:  # Title A-Z
            self.current_sort_col = "title"
            self.current_sort_asc = True
            self.table.horizontalHeader().setSortIndicator(2, Qt.AscendingOrder)
        elif index == 5:  # Title Z-A
            self.current_sort_col = "title"
            self.current_sort_asc = False
            self.table.horizontalHeader().setSortIndicator(2, Qt.DescendingOrder)
        elif index == 6:  # Newest
            self.current_sort_col = "id"
            self.current_sort_asc = False
            self.table.horizontalHeader().setSortIndicator(1, Qt.DescendingOrder)
        elif index == 7:  # Oldest
            self.current_sort_col = "id"
            self.current_sort_asc = True
            self.table.horizontalHeader().setSortIndicator(1, Qt.AscendingOrder)
        self.current_page = 0
        self.load_data()

    def on_header_clicked(self, logical_index: int) -> None:
        """Handle clicking table column headers to toggle sorting."""
        if logical_index == 1:  # ID
            if self.current_sort_col == "id":
                self.current_sort_asc = not self.current_sort_asc
            else:
                self.current_sort_col = "id"
                self.current_sort_asc = False
            self.cmb_sort.blockSignals(True)
            self.cmb_sort.setCurrentIndex(7 if self.current_sort_asc else 6)
            self.cmb_sort.blockSignals(False)
        elif logical_index == 2:  # Title
            if self.current_sort_col == "title":
                self.current_sort_asc = not self.current_sort_asc
            else:
                self.current_sort_col = "title"
                self.current_sort_asc = True
            self.cmb_sort.blockSignals(True)
            self.cmb_sort.setCurrentIndex(4 if self.current_sort_asc else 5)
            self.cmb_sort.blockSignals(False)
        elif logical_index == 3:  # Torrent Size
            if self.current_sort_col == "torrent_size_bytes":
                self.current_sort_asc = not self.current_sort_asc
            else:
                self.current_sort_col = "torrent_size_bytes"
                self.current_sort_asc = False
            self.cmb_sort.blockSignals(True)
            self.cmb_sort.setCurrentIndex(1 if self.current_sort_asc else 0)
            self.cmb_sort.blockSignals(False)
        elif logical_index in (4, 5):  # Quality / Video Specs -> Resolution
            if self.current_sort_col == "resolution_height":
                self.current_sort_asc = not self.current_sort_asc
            else:
                self.current_sort_col = "resolution_height"
                self.current_sort_asc = False
            self.cmb_sort.blockSignals(True)
            self.cmb_sort.setCurrentIndex(3 if self.current_sort_asc else 2)
            self.cmb_sort.blockSignals(False)
        elif logical_index == 7:  # Author
            if self.current_sort_col == "author":
                self.current_sort_asc = not self.current_sort_asc
            else:
                self.current_sort_col = "author"
                self.current_sort_asc = True
        else:
            return

        order = Qt.AscendingOrder if self.current_sort_asc else Qt.DescendingOrder
        self.table.horizontalHeader().setSortIndicator(logical_index, order)
        self.current_page = 0
        self.load_data()

    def on_prev_page(self) -> None:
        if self.current_page > 0:
            self.current_page -= 1
            self.load_data()

    def on_next_page(self) -> None:
        if (self.current_page + 1) * self.page_size < self.total_topics:
            self.current_page += 1
            self.load_data()

    def on_export(self, fmt: str) -> None:
        query = self.txt_search.text().strip() or None
        min_gb = self.spn_min_gb.value()
        min_bytes = (min_gb * 1024**3) if min_gb > 0 else None

        selected_site_id = self.cmb_website.currentData() if hasattr(self, "cmb_website") else None
        website_filter_id = selected_site_id if (selected_site_id and selected_site_id > 0) else None

        path = self.export_service.export_topics(
            output_format=fmt,
            website_id=website_filter_id,
            min_size_bytes=min_bytes,
            query=query,
        )
        QMessageBox.information(self, "Export Complete", f"Successfully exported to:\n{path}")

    def on_download_all_pending_covers(self) -> None:
        """Batch download cover images for all topics that have a cover_image_url in one click."""
        selected_site_id = self.cmb_website.currentData() if hasattr(self, "cmb_website") else None
        website_filter_id = selected_site_id if (selected_site_id and selected_site_id > 0) else None
        site_name = self.cmb_website.currentText() if hasattr(self, "cmb_website") else "Selected Website"

        session_factory = get_session_factory()
        with session_factory() as session:
            stmt = select(Topic.id, Topic.url, Topic.cover_image_url, Topic.external_id).where(
                Topic.cover_image_url.is_not(None),
                Topic.cover_image_url != "",
                ~Topic.images.any(),
            )
            if website_filter_id:
                stmt = stmt.where(Topic.website_id == website_filter_id)
            pending_items = session.execute(stmt).all()

        if not pending_items:
            QMessageBox.information(
                self,
                "Cover Images Complete",
                f"All recorded topics under '{site_name}' already have cover images downloaded!",
            )
            return

        reply = QMessageBox.question(
            self,
            "Download All Pending Covers",
            f"Found {len(pending_items):,} topic(s) with cover URLs waiting to be downloaded under '{site_name}'.\n\n"
            "Would you like to start downloading all cover images now in the background?\n\n"
            "• Downloads will run silently in parallel without opening any browser windows.\n"
            "• You can stop anytime and keep downloaded covers.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.Yes,
        )
        if reply != QMessageBox.Yes:
            return

        self.btn_batch_images.setEnabled(False)
        self.lbl_batch_status.setText(f"Downloading covers for {len(pending_items):,} topics...")

        progress_dlg = QProgressDialog(
            f"Downloading cover images (0/{len(pending_items):,})...",
            "Stop",
            0,
            len(pending_items),
            self,
        )
        progress_dlg.setWindowTitle("Download Pending Covers")
        progress_dlg.setWindowModality(Qt.WindowModal)
        progress_dlg.setMinimumDuration(0)
        progress_dlg.setValue(0)
        progress_dlg.show()

        signals = BatchCoverSignals()
        cancel_event = threading.Event()

        def on_progress(cur_idx: int, tot: int, succ: int) -> None:
            progress_dlg.setValue(cur_idx)
            progress_dlg.setLabelText(f"Downloading cover images ({cur_idx:,}/{tot:,})...\nSuccess: {succ:,}")

        def on_finish(succ: int, fail: int) -> None:
            progress_dlg.close()
            self.btn_batch_images.setEnabled(True)
            self.lbl_batch_status.setText(f"Download complete: {succ:,} covers saved, {fail:,} unavailable.")
            from app.database.database import checkpoint_db
            checkpoint_db()
            self._thumb_cache.clear()
            self.load_data()
            QMessageBox.information(
                self,
                "Download Complete",
                f"Finished downloading cover images for '{site_name}'.\n\n"
                f"Successfully downloaded: {succ:,} covers\n"
                f"Unavailable / Failed: {fail:,}",
            )

        signals.progress.connect(on_progress)
        signals.finished.connect(on_finish)
        progress_dlg.canceled.connect(cancel_event.set)

        def worker():
            from app.storage.images import ImageStorageService
            from urllib.parse import urlparse
            from concurrent.futures import ThreadPoolExecutor, as_completed

            storage = ImageStorageService()
            success_count = 0
            fail_count = 0
            processed_count = 0

            def download_single(item):
                t_id, t_url, cover_url, ext_id = item
                domain = urlparse(t_url).netloc if t_url else "example-forum.org"
                ext = ext_id or str(t_id)
                try:
                    meta = storage.download_image(
                        source_url=cover_url,
                        site_domain=domain,
                        topic_id=ext,
                        index=1,
                    )
                    if meta:
                        with session_factory() as s:
                            rep = Repository(s)
                            rep.upsert_image(
                                topic_id=t_id,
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
                        return True
                except Exception as dl_err:
                    logger.debug("Failed to download cover for topic %s: %s", t_id, dl_err)
                return False

            with ThreadPoolExecutor(max_workers=6) as executor:
                futures = {executor.submit(download_single, it): it for it in pending_items}
                for fut in as_completed(futures):
                    if cancel_event.is_set():
                        executor.shutdown(wait=False, cancel_futures=True)
                        break
                    processed_count += 1
                    try:
                        ok = fut.result()
                        if ok:
                            success_count += 1
                        else:
                            fail_count += 1
                    except Exception:
                        fail_count += 1

                    if processed_count % 5 == 0 or processed_count == len(pending_items):
                        signals.progress.emit(processed_count, len(pending_items), success_count)

            signals.finished.emit(success_count, fail_count)

        threading.Thread(target=worker, daemon=True, name="BatchDownloadCoversWorker").start()
