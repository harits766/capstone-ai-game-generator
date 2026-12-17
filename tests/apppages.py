"""Helper AppTest: halaman host di app.py, halaman data & model di admin_app.py."""
from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
APP = str(ROOT / "app.py")
ADMIN_APP = str(ROOT / "admin_app.py")
ADMIN_PAGES = ("Feedback & Alert", "Status", "Tren", "Ground Truth", "Model")
TEST_PASSWORD = "uji-admin"


def open_page(label: str) -> AppTest:
    if label in ADMIN_PAGES:
        at = AppTest.from_file(ADMIN_APP, default_timeout=60)
        at.secrets["ADMIN_PASSWORD"] = TEST_PASSWORD
        at.run()
        at.text_input(key="admin-password").set_value(TEST_PASSWORD)
        at.button[0].click().run()
        at.sidebar.radio(key="nav").set_value(label).run()
        return at
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    if label:
        at.sidebar.radio(key="nav").set_value(label).run()
    return at
