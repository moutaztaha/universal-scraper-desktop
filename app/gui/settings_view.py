"""Settings and credentials management view."""

from __future__ import annotations

import os
from pathlib import Path
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QGridLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QCheckBox,
    QDoubleSpinBox,
    QSpinBox,
    QFrame,
    QMessageBox,
    QScrollArea,
    QFileDialog,
)
from PySide6.QtCore import Qt
from app.config import config
from app.credentials.manager import CredentialManager
from app.services.archive_service import ArchiveService


class SettingsView(QWidget):
    """System settings, network proxy, rate limits, and secure credentials."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.archive_service = ArchiveService()
        self._init_ui()

    def _init_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 20, 20, 20)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(20)

        # Header
        header = QLabel("UniversalScraper Settings & Security")
        header.setStyleSheet("font-size: 20px; font-weight: bold; color: #ffffff;")
        layout.addWidget(header)

        # 1. Credentials Management Section
        cred_frame = QFrame()
        cred_frame.setStyleSheet("background-color: #242424; border: 1px solid #383838; border-radius: 8px; padding: 15px;")
        cred_layout = QVBoxLayout(cred_frame)

        cred_title = QLabel("Secure Credentials (Windows Credential Manager)")
        cred_title.setStyleSheet("font-size: 14px; font-weight: bold; color: #ffffff;")
        cred_layout.addWidget(cred_title)

        cred_desc = QLabel("Credentials are encrypted via Windows Credential Store (keyring) and never committed or logged in plaintext.")
        cred_desc.setStyleSheet("color: #888888; font-size: 11px;")
        cred_layout.addWidget(cred_desc)

        cred_grid = QGridLayout()
        cred_grid.setSpacing(10)

        self.txt_cred_domain = QLineEdit("example-forum.org")
        self.txt_cred_user = QLineEdit("your_username")
        self.txt_cred_pass = QLineEdit()
        self.txt_cred_pass.setEchoMode(QLineEdit.Password)
        self.txt_cred_pass.setPlaceholderText("Enter password to store securely...")

        for txt in [self.txt_cred_domain, self.txt_cred_user, self.txt_cred_pass]:
            txt.setStyleSheet("padding: 6px; background-color: #1a1a1a; color: white; border: 1px solid #444; border-radius: 4px;")

        btn_save_cred = QPushButton("Save Credential")
        btn_save_cred.setStyleSheet("background-color: #4caf50; color: white; padding: 6px 14px; font-weight: bold; border-radius: 4px;")
        btn_save_cred.clicked.connect(self.on_save_credential)

        btn_del_cred = QPushButton("Delete")
        btn_del_cred.setStyleSheet("background-color: #e91e63; color: white; padding: 6px 14px; border-radius: 4px;")
        btn_del_cred.clicked.connect(self.on_delete_credential)

        cred_grid.addWidget(QLabel("Target Domain:"), 0, 0)
        cred_grid.addWidget(self.txt_cred_domain, 0, 1)
        cred_grid.addWidget(QLabel("Account Username:"), 1, 0)
        cred_grid.addWidget(self.txt_cred_user, 1, 1)
        cred_grid.addWidget(QLabel("Password:"), 2, 0)
        cred_grid.addWidget(self.txt_cred_pass, 2, 1)

        btn_test_login = QPushButton("Test Login")
        btn_test_login.setStyleSheet("background-color: #2196f3; color: white; padding: 6px 14px; border-radius: 4px;")
        btn_test_login.clicked.connect(self.on_test_login)

        btn_box = QHBoxLayout()
        btn_box.addWidget(btn_save_cred)
        btn_box.addWidget(btn_test_login)
        btn_box.addWidget(btn_del_cred)
        btn_box.addStretch()
        cred_grid.addLayout(btn_box, 3, 1)

        cred_layout.addLayout(cred_grid)
        layout.addWidget(cred_frame)

        # 2. Network & Throttling
        net_frame = QFrame()
        net_frame.setStyleSheet("background-color: #242424; border: 1px solid #383838; border-radius: 8px; padding: 15px;")
        net_layout = QVBoxLayout(net_frame)

        net_title = QLabel("Network & Polite Throttling")
        net_title.setStyleSheet("font-size: 14px; font-weight: bold; color: #ffffff;")
        net_layout.addWidget(net_title)

        net_grid = QGridLayout()
        net_grid.setSpacing(10)

        self.spn_delay = QDoubleSpinBox()
        self.spn_delay.setRange(0.0, 30.0)
        self.spn_delay.setValue(config.request_delay)
        self.spn_delay.setSingleStep(0.5)

        self.spn_concurrency = QSpinBox()
        self.spn_concurrency.setRange(1, 10)
        self.spn_concurrency.setValue(config.max_concurrency)

        self.spn_retries = QSpinBox()
        self.spn_retries.setRange(0, 10)
        self.spn_retries.setValue(config.max_retries)

        self.txt_proxy = QLineEdit(config.http_proxy or "")
        self.txt_proxy.setPlaceholderText("http://127.0.0.1:7890 or socks5://127.0.0.1:1080")

        for w in [self.spn_delay, self.spn_concurrency, self.spn_retries, self.txt_proxy]:
            w.setStyleSheet("padding: 5px; background-color: #1a1a1a; color: white; border: 1px solid #444;")

        net_grid.addWidget(QLabel("Request Delay (seconds):"), 0, 0)
        net_grid.addWidget(self.spn_delay, 0, 1)
        net_grid.addWidget(QLabel("Max Concurrency:"), 1, 0)
        net_grid.addWidget(self.spn_concurrency, 1, 1)
        net_grid.addWidget(QLabel("Max Retries:"), 2, 0)
        net_grid.addWidget(self.spn_retries, 2, 1)
        net_grid.addWidget(QLabel("Proxy (HTTP/SOCKS5):"), 3, 0)
        net_grid.addWidget(self.txt_proxy, 3, 1)

        net_layout.addLayout(net_grid)
        layout.addWidget(net_frame)

        # 3. Storage & Backup
        storage_frame = QFrame()
        storage_frame.setStyleSheet("background-color: #242424; border: 1px solid #383838; border-radius: 8px; padding: 15px;")
        storage_layout = QVBoxLayout(storage_frame)

        storage_title = QLabel("Storage Management & Backups")
        storage_title.setStyleSheet("font-size: 14px; font-weight: bold; color: #ffffff;")
        storage_layout.addWidget(storage_title)

        storage_info = QLabel(f"Data Directory: {config.data_dir}\nDatabase: {config.database_path}")
        storage_info.setStyleSheet("color: #aaaaaa; font-family: Consolas, monospace;")
        storage_layout.addWidget(storage_info)

        storage_btns = QHBoxLayout()
        btn_open_folder = QPushButton("Open Data Folder")
        btn_open_folder.setStyleSheet("background-color: #333; color: white; padding: 8px 14px; border-radius: 4px;")
        btn_open_folder.clicked.connect(self.on_open_data_folder)

        btn_backup = QPushButton("Backup Database Now")
        btn_backup.setStyleSheet("background-color: #2196f3; color: white; padding: 8px 14px; border-radius: 4px;")
        btn_backup.clicked.connect(self.on_backup_db)

        btn_restore = QPushButton("Restore Database...")
        btn_restore.setStyleSheet("background-color: #e91e63; color: white; padding: 8px 14px; border-radius: 4px;")
        btn_restore.clicked.connect(self.on_restore_db)

        storage_btns.addWidget(btn_open_folder)
        storage_btns.addWidget(btn_backup)
        storage_btns.addWidget(btn_restore)
        storage_btns.addStretch()
        storage_layout.addLayout(storage_btns)

        layout.addWidget(storage_frame)

        scroll.setWidget(container)
        main_layout.addWidget(scroll)

    def on_save_credential(self) -> None:
        domain = self.txt_cred_domain.text().strip()
        user = self.txt_cred_user.text().strip()
        pwd = self.txt_cred_pass.text()

        if not domain or not user or not pwd:
            QMessageBox.warning(self, "Incomplete", "Please enter domain, username, and password.")
            return

        success = CredentialManager.save_credential(domain, user, pwd)
        if success:
            QMessageBox.information(self, "Saved", f"Password securely saved to Windows Credential Manager for {user}@{domain}.")
            self.txt_cred_pass.clear()
        else:
            QMessageBox.critical(self, "Error", "Failed to store credential in Windows keyring.")

    def on_delete_credential(self) -> None:
        domain = self.txt_cred_domain.text().strip()
        user = self.txt_cred_user.text().strip()
        CredentialManager.delete_credential(domain, user)
        QMessageBox.information(self, "Deleted", f"Credential deleted for {user}@{domain}.")

    def on_open_data_folder(self) -> None:
        if config.data_dir.exists():
            os.startfile(str(config.data_dir))

    def on_backup_db(self) -> None:
        try:
            backup_path = self.archive_service.backup_database()
            QMessageBox.information(self, "Backup Complete", f"Database backed up successfully to:\n{backup_path}")
        except Exception as e:
            QMessageBox.critical(self, "Backup Failed", f"Error backing up database: {e}")

    def on_restore_db(self) -> None:
        backup_file, _ = QFileDialog.getOpenFileName(self, "Select Database Backup to Restore", str(config.data_dir), "SQLite Database (*.db *.sqlite)")
        if not backup_file:
            return

        reply = QMessageBox.warning(
            self,
            "Confirm Database Restore",
            "Restoring will replace the current local archive database with the selected backup file.\n\n"
            "Are you sure you want to proceed?",
            QMessageBox.Yes | QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        try:
            import shutil
            shutil.copy2(backup_file, config.database_path)
            QMessageBox.information(self, "Restore Succeeded", "Database restored successfully. Please restart or refresh the view.")
        except Exception as e:
            QMessageBox.critical(self, "Restore Failed", f"Failed to restore database: {e}")

    def on_test_login(self) -> None:
        domain = self.txt_cred_domain.text().strip()
        user = self.txt_cred_user.text().strip()
        pwd = self.txt_cred_pass.text() or None

        if not pwd:
            _, pwd = CredentialManager.get_credential(domain, user)

        if not domain or not user or not pwd:
            QMessageBox.warning(self, "Missing Credentials", "Domain, username, and password are required to test login.")
            return

        from app.profiles.loader import ProfileLoader
        from app.adapters.generic import GenericProfileAdapter

        loader = ProfileLoader()
        profile = loader.find_by_domain(domain)
        if not profile:
            QMessageBox.warning(self, "No Profile Found", f"No profile configured for domain {domain}.")
            return

        adapter = GenericProfileAdapter(profile)
        cookies = adapter.perform_login(user, pwd)
        if cookies:
            QMessageBox.information(self, "Login Successful", f"Authenticated successfully! Received {len(cookies)} session cookies.")
        else:
            QMessageBox.warning(self, "Login Result", "Login attempt completed, but no session cookies or success indicator was matched.")
