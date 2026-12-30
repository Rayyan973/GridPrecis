from importlib.util import find_spec
from datetime import datetime, timedelta, timezone

import boto3
import pytest
from fastapi.testclient import TestClient
from moto import mock_aws

from app.api import main
from app.storage import s3_store

BUCKET = "gp-test"

@pytest.fixture
def s3mock(monkeypatch):
    monkeypatch.setenv("S3_BUCKET_NAME", BUCKET)
    with mock_aws():
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket=BUCKET)
        yield s3

@pytest.fixture
def client(monkeypatch):
    now = datetime(2026, 9, 15, tzinfo=timezone.utc)
    monkeypatch.setattr(main, "utc_now", lambda: now)
    return TestClient(main.app, backend_options={"use_uvloop": find_spec("uvloop") is not None})

def test_s3_roundtrip(s3mock, digest):
    s3_store.save_digest(digest, bucket=BUCKET, s3=s3mock)
    assert s3_store.get_digest("2024", "24", bucket=BUCKET, s3=s3mock) == digest
    assert s3_store.get_latest(bucket=BUCKET, s3=s3mock) == digest
    assert s3_store.list_digests(bucket=BUCKET, s3=s3mock) == [
        {"season": "2024", "round": "24", "key": "digests/2024/24.json"}
    ]

def test_api_endpoints(s3mock, client, digest):
    s3_store.save_digest(digest)
    assert client.get("/digest/2024/24").status_code == 200
    assert client.get("/digest/latest").json()["race_name"] == "Abu Dhabi Grand Prix"
    assert client.get("/digest/2024/99").status_code == 404
    assert client.get("/digest/2024/invalid").status_code == 422
    assert client.get("/digests").json()[0]["round"] == "24"

    health = client.get("/health").json()
    assert health["status"] == "ok"
    assert health["latest_digest_age_hours"] == 0.4
    assert health["stale"] is False

def test_local_health(client, digest):
    assert client.get("/digest/latest").status_code == 404
    assert client.get("/health").json() == {
        "status": "ok", "latest_digest_age_hours": None, "stale": "unknown"
    }
    for hours in (192, 193):
        generated = main.utc_now() - timedelta(hours=hours)
        digest["generated_at_utc"] = generated.isoformat().replace("+00:00", "Z")
        s3_store.save_digest(digest)
        health = client.get("/health").json()
        assert health["latest_digest_age_hours"] == hours
        assert health["stale"] is (hours > 192)

def test_backfill(s3mock, digest):
    s3_store.save_digest(digest)
    s3_store.save_digest(dict(digest, round="3"))
    s3mock.put_object(Bucket=BUCKET, Key="digests/2024/notes.json", Body=b"{}")
    assert s3_store.get_latest() == digest
    assert [d["round"] for d in s3_store.list_digests()] == ["3", "24"]

def test_unavailable_bucket(s3mock, client):
    s3mock.delete_bucket(Bucket=BUCKET)
    for path in ("/digest/latest", "/digest/2024/24", "/digests"):
        assert client.get(path).status_code == 500

def test_repair_latest(s3mock, digest):
    from app.cron import run_weekly_digest as cron
    s3_store.save_digest(digest)
    s3mock.delete_object(Bucket=BUCKET, Key="digests/latest.json")
    assert cron.main(["--season", "2024", "--round", "24"]) == 0
    assert s3_store.get_latest() == digest
