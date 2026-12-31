"""Job Detail dialog showing complete description, status pipeline, and application notes."""

from __future__ import annotations

from typing import Optional
from PySide6.QtWidgets import (
    QDialog,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QFrame,
    QScrollArea,
    QMessageBox,
)
from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices

from app.database.models import JobListing
from app.database.job_repository import JobRepository
from app.jobs.country_registry import get_country_by_name


class JobDetailDialog(QDialog):
    """Dialog for inspecting full job specifications and managing application status."""

    def __init__(self, job: JobListing, repository: Optional[JobRepository] = None, parent: QWidget | None = None):
        super().__init__(parent)
        self.job = job
        self.repo = repository or JobRepository()
        self.setWindowTitle(f"{job.title} — {job.company or 'Job Details'}")
        self.resize(750, 680)
        self.setMinimumSize(600, 500)
        self.setStyleSheet("background-color: #1a1a1a; color: #ffffff;")
        self._init_ui()

    def _init_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(16)

        # ---------------- Header ----------------
        top_bar = QHBoxLayout()
        country_info = get_country_by_name(self.job.country)
        flag = country_info.flag if country_info else "🌐"

        self.lbl_status = QLabel(f"Status: {self.job.status}")
        self._update_status_badge()
        top_bar.addWidget(self.lbl_status)
        top_bar.addStretch()

        posted_str = self.job.posted_date_text or "Recently"
        if self.job.posted_date:
            posted_str += f" • {self.job.posted_date.strftime('%b %d, %Y')}"
        lbl_posted = QLabel(f"📅 Posted: {posted_str}")
        lbl_posted.setStyleSheet("color: #81c784; font-size: 12px; font-weight: 500;")
        top_bar.addWidget(lbl_posted)
        layout.addLayout(top_bar)

        # Title & Company
        lbl_title = QLabel(self.job.title)
        lbl_title.setStyleSheet("font-size: 20px; font-weight: bold; color: #ffffff;")
        lbl_title.setWordWrap(True)
        layout.addWidget(lbl_title)

        loc_text = f"🏢  {self.job.company or 'Confidential'}   •   📍  {flag} {self.job.location} ({self.job.continent})"
        lbl_meta = QLabel(loc_text)
        lbl_meta.setStyleSheet("color: #80cbc4; font-size: 13px; font-weight: 500;")
        layout.addWidget(lbl_meta)

        # Tags & Salary Row
        tags_layout = QHBoxLayout()
        tags_layout.setSpacing(8)

        # Role badge
        lbl_role = QLabel(f"🏷️  {self.job.role_category or 'Management'}")
        lbl_role.setStyleSheet("background-color: #006064; color: #80deea; padding: 4px 10px; border-radius: 4px; font-weight: bold; font-size: 12px;")
        tags_layout.addWidget(lbl_role)

        # Industry tags
        if self.job.industry_tags:
            lbl_ind = QLabel(f"🏭  {self.job.industry_tags}")
            lbl_ind.setStyleSheet("background-color: #37474f; color: #b0bec5; padding: 4px 10px; border-radius: 4px; font-size: 12px;")
            tags_layout.addWidget(lbl_ind)

        # Software badge
        if self.job.software_tags:
            lbl_sw = QLabel(f"⚡  {self.job.software_tags}")
            lbl_sw.setStyleSheet("background-color: #f57f17; color: #fff9c4; padding: 4px 10px; border-radius: 4px; font-weight: bold; font-size: 12px;")
            tags_layout.addWidget(lbl_sw)

        # Salary badge
        if self.job.salary_text:
            lbl_sal = QLabel(f"💰  {self.job.salary_text}")
            lbl_sal.setStyleSheet("background-color: #1b5e20; color: #a5d6a7; padding: 4px 10px; border-radius: 4px; font-weight: bold; font-size: 12px;")
            tags_layout.addWidget(lbl_sal)

        tags_layout.addStretch()
        layout.addLayout(tags_layout)

        # Divider
        div = QFrame()
        div.setFrameShape(QFrame.Shape.HLine)
        div.setStyleSheet("background-color: #333333; max-height: 1px; margin: 4px 0;")
        layout.addWidget(div)

        # ---------------- Job Description ----------------
        lbl_desc_title = QLabel("Job Description & Requirements:")
        lbl_desc_title.setStyleSheet("font-weight: bold; color: #e0e0e0; font-size: 13px;")
        layout.addWidget(lbl_desc_title)

        txt_desc = QTextEdit()
        txt_desc.setReadOnly(True)
        txt_desc.setText(self.job.description or "No detailed description text captured.")
        txt_desc.setStyleSheet("""
            QTextEdit {
                background-color: #121212;
                color: #e0e0e0;
                border: 1px solid #333333;
                border-radius: 6px;
                padding: 10px;
                font-size: 13px;
                line-height: 1.5;
            }
        """)
        layout.addWidget(txt_desc, 1)

        # ---------------- Application Notes ----------------
        notes_box = QVBoxLayout()
        notes_box.setSpacing(4)
        lbl_notes = QLabel("Personal Application Notes (Auto-saved):")
        lbl_notes.setStyleSheet("font-size: 12px; color: #ffb74d; font-weight: bold;")
        self.txt_notes = QTextEdit()
        self.txt_notes.setMaximumHeight(70)
        self.txt_notes.setPlaceholderText("e.g. Sent CV to hiring manager on LinkedIn; follow up next week...")
        self.txt_notes.setText(self.job.notes or "")
        self.txt_notes.setStyleSheet("""
            QTextEdit {
                background-color: #1e1e1e;
                color: #ffffff;
                border: 1px solid #444444;
                border-radius: 4px;
                padding: 6px;
                font-size: 12px;
            }
        """)
        self.txt_notes.textChanged.connect(self._on_notes_changed)
        notes_box.addWidget(lbl_notes)
        notes_box.addWidget(self.txt_notes)
        layout.addLayout(notes_box)

        # ---------------- Action Buttons & Status Pipeline ----------------
        actions_layout = QHBoxLayout()
        actions_layout.setSpacing(10)

        # Pipeline status buttons
        btn_save = QPushButton("⭐ Save")
        btn_save.clicked.connect(lambda: self._set_status("SAVED"))
        btn_applied = QPushButton("📩 Applied")
        btn_applied.clicked.connect(lambda: self._set_status("APPLIED"))
        btn_interview = QPushButton("📅 Interview")
        btn_interview.clicked.connect(lambda: self._set_status("INTERVIEWING"))
        btn_offered = QPushButton("🎉 Offered")
        btn_offered.clicked.connect(lambda: self._set_status("OFFERED"))

        for b in (btn_save, btn_applied, btn_interview, btn_offered):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet("""
                QPushButton {
                    background-color: #2a2a2a;
                    color: #ffffff;
                    border: 1px solid #444444;
                    padding: 8px 12px;
                    border-radius: 6px;
                    font-size: 12px;
                    font-weight: 500;
                }
                QPushButton:hover {
                    background-color: #383838;
                    border: 1px solid #00bcd4;
                }
            """)
            actions_layout.addWidget(b)

        actions_layout.addStretch()

        # Open in Browser
        btn_open = QPushButton("🌐  Apply on Indeed")
        btn_open.setCursor(Qt.CursorShape.PointingHandCursor)
        btn_open.setStyleSheet("""
            QPushButton {
                background-color: #00838f;
                color: #ffffff;
                font-weight: bold;
                font-size: 13px;
                padding: 8px 18px;
                border: none;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #00acc1;
            }
        """)
        btn_open.clicked.connect(self._open_url)
        actions_layout.addWidget(btn_open)

        btn_close = QPushButton("Close")
        btn_close.setStyleSheet("padding: 8px 14px; background-color: #333333; color: white; border-radius: 6px;")
        btn_close.clicked.connect(self.accept)
        actions_layout.addWidget(btn_close)

        layout.addLayout(actions_layout)

    def _update_status_badge(self) -> None:
        status = self.job.status
        colors = {
            "DISCOVERED": ("#424242", "#b0bec5"),
            "SAVED": ("#e65100", "#ffe082"),
            "APPLIED": ("#1565c0", "#90caf9"),
            "INTERVIEWING": ("#6a1b9a", "#ce93d8"),
            "OFFERED": ("#2e7d32", "#a5d6a7"),
            "ARCHIVED": ("#263238", "#78909c"),
        }
        bg, fg = colors.get(status, ("#424242", "#ffffff"))
        self.lbl_status.setText(f"  Status: {status}  ")
        self.lbl_status.setStyleSheet(f"""
            background-color: {bg};
            color: {fg};
            font-weight: bold;
            font-size: 11px;
            border-radius: 4px;
            padding: 3px 6px;
        """)

    def _set_status(self, new_status: str) -> None:
        self.job.status = new_status
        self.repo.update_status(self.job.id, new_status)
        self._update_status_badge()

    def _on_notes_changed(self) -> None:
        notes = self.txt_notes.toPlainText()
        self.job.notes = notes
        self.repo.update_notes(self.job.id, notes)

    def _open_url(self) -> None:
        if self.job.url:
            QDesktopServices.openUrl(QUrl(self.job.url))
