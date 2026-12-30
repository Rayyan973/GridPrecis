import json
from pathlib import Path

import pytest

from app.config import get_settings

FIXTURES = Path(__file__).parent / "fixtures"

@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    #keep the deploy tests away from the instance role and local .env
    for name in ("GOOGLE_AI_STUDIO_API_KEY", "TAVILY_API_KEY", "S3_BUCKET_NAME"):
        monkeypatch.setenv(name, "")
    monkeypatch.setenv("USE_SSM", "false")
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    monkeypatch.setenv("LOG_DIR", str(tmp_path))
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()

@pytest.fixture
def bundle():
    return json.loads((FIXTURES / "sample_race_data.json").read_text())

@pytest.fixture
def digest():
    return json.loads((FIXTURES / "sample_digest_2024_24.json").read_text())
