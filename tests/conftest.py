import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
# Set before importing server so tests never touch your real database.
os.environ["PMS_DB_PATH"] = str(Path(tempfile.mkdtemp()) / "import.db")

import server  # noqa: E402


@pytest.fixture
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "DB_PATH", tmp_path / "test.db")
    server.init_db()
    return server
