"""Storage + API tests — moto S3 mock, no real AWS."""
import json
import os

import boto3
import pytest
from moto import mock_aws

FIX = os.path.join(os.path.dirname(__file__), "fixtures", "sample_digest_2024_24.json")
BUCKET = "gp-test"


@pytest.fixture()
def s3mock():
    with mock_aws():
        s3 = boto3.client("s3", region_name="us-east-1")
        s3.create_bucket(Bucket=BUCKET)
        yield s3


def _digest():
    with open(FIX) as f:
        return json.load(f)


def test_s3_roundtrip(s3mock):
    from app.storage import s3_store
    d = _digest()
    s3_store.save_digest(d, bucket=BUCKET, s3=s3mock)
    assert s3_store.get_digest("2024", "24", bucket=BUCKET, s3=s3mock) == d
    assert s3_store.get_latest(bucket=BUCKET, s3=s3mock)["season"] == "2024"
    assert s3_store.list_digests(bucket=BUCKET, s3=s3mock) == [
        {"season": "2024", "round": "24", "key": "digests/2024/24.json"}]


def test_api_endpoints(s3mock, monkeypatch):
    monkeypatch.setenv("S3_BUCKET_NAME", BUCKET)
    from app.storage import s3_store
    s3_store.save_digest(_digest(), bucket=BUCKET, s3=s3mock)
    # Route the app's boto3 client into the mock by patching _client
    import app.storage.s3_store as store
    monkeypatch.setattr(store, "_client", lambda region=None: s3mock)
    from fastapi.testclient import TestClient
    from app.api.main import app
    c = TestClient(app)
    assert c.get("/digest/2024/24").status_code == 200
    assert c.get("/digest/latest").json()["race_name"] == "Abu Dhabi Grand Prix"
    assert c.get("/digest/2024/99").status_code == 404
    assert c.get("/health").json() == {"status": "ok"}
