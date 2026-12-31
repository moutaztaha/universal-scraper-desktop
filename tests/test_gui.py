"""Automated smoke test for PySide6 MainWindow and View interactions."""

import os
import pytest

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtWidgets import QApplication
from app.gui.main_window import MainWindow
from app.database.database import init_db


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    yield app


def test_main_window_lifecycle(qapp):
    init_db()
    window = MainWindow()
    window.show()
    assert window.isVisible() is True
    assert window.root_stack.count() == 4
    assert window.root_stack.currentIndex() == 0  # Starts on Hub

    # Launch Torrents suite
    window.show_torrents_suite()
    assert window.root_stack.currentIndex() == 1
    assert window.stack.count() == 6

    # Test sub-view switching within Torrents suite
    for idx in range(6):
        window.switch_view(idx)

    # Return to Hub
    window.show_hub()
    assert window.root_stack.currentIndex() == 0

    # Launch Jobs suite
    window.show_jobs_suite()
    assert window.root_stack.currentIndex() == 2

    # Return to Hub
    window.show_hub()
    assert window.root_stack.currentIndex() == 0

    # Launch Italy Jobs & Visa Intelligence Suite (Suite 3)
    window.show_italy_suite()
    assert window.root_stack.currentIndex() == 3

    # Open Profile builder from Jobs
    window.open_profile_builder_for_jobs()
    assert window.root_stack.currentIndex() == 1
    assert window.stack.currentIndex() == 4
    assert window.view_builder.txt_name.text() == "Indeed"

    window.close()


def test_image_lightbox_navigation(qapp):
    from unittest.mock import MagicMock
    from app.gui.lightbox_dialog import ImageLightboxDialog

    t1 = MagicMock(title="Topic 1", torrent_size_text="1.5 GB", video_quality="DVDRip", video_specs="Xvid 696x464", images=[])
    t2 = MagicMock(title="Topic 2", torrent_size_text="4.2 GB", video_quality="1080p", video_specs="H.264 1920x1080", images=[])

    dlg = ImageLightboxDialog(topics=[t1, t2], current_index=0)
    assert dlg.current_index == 0
    assert "Topic 1" in dlg.lbl_title.text()
    assert "1.5 GB" in dlg.lbl_size.text()

    # Move next
    dlg.next_topic()
    assert dlg.current_index == 1
    assert "Topic 2" in dlg.lbl_title.text()
    assert "1080p" in dlg.lbl_quality.text()

    # Move prev
    dlg.prev_topic()
    assert dlg.current_index == 0
    assert "Topic 1" in dlg.lbl_title.text()

    dlg.close()


def test_profile_builder_view(qapp):
    from app.gui.profile_builder_view import ProfileBuilderView
    from scrapling import Selector

    view = ProfileBuilderView()
    assert view.txt_name.text() == "My Custom Forum"
    
    # Test setting cached selector and testing selectors
    view.cached_selector = Selector("<html><body><h1>Hello World</h1><a class='test-link' href='/topic/1'>Link 1</a></body></html>")
    view.test_selector("h1", "Title")
    assert "Hello World" in view.txt_results.toPlainText()
    assert "Matches Found: 1" in view.txt_results.toPlainText()

    view.close()

