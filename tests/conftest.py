import pytest

from radar.storage import Store


@pytest.fixture
def db(tmp_path):
    return Store(tmp_path / "test.db")


@pytest.fixture(autouse=True)
def no_keys(monkeypatch):
    for k in ("RADAR_LLM_KEY", "RADAR_LLM_MODEL", "RADAR_LLM_URL", "RADAR_GITHUB_TOKEN"):
        monkeypatch.delenv(k, raising=False)
