from unittest.mock import Mock

import boto3
import pytest
from moto import mock_aws

from app.clients import jolpica_client, llm_client, tavily_client
from app.config import get_settings
from app.storage import s3_store

def test_bundle_fixture_shape(bundle):
    assert bundle["race"]["raceName"] == "Abu Dhabi Grand Prix"
    assert bundle["is_sprint_weekend"] is False
    assert len(bundle["race"]["Results"]) >= 3

def test_sprint_flag_recorded(bundle):
    assert bundle["round_info"].get("Sprint") is None
    assert bundle["sprint"] == {}

def test_tavily_requires_key():
    with pytest.raises(RuntimeError, match="TAVILY_API_KEY"):
        tavily_client.search("test")

def test_llm_requires_key():
    with pytest.raises(RuntimeError, match="GOOGLE_AI_STUDIO_API_KEY"):
        llm_client.generate("hi")

def test_jolpica_override(monkeypatch):
    monkeypatch.setenv("JOLPICA_BASE_URL", "https://example.org/f1/")
    response = Mock()
    response.json.return_value = {"MRData": {"RaceTable": {"Races": []}}}
    get = Mock(return_value=response)
    monkeypatch.setattr(jolpica_client.requests, "get", get)
    assert jolpica_client.get_last_completed_round(2024) == {}
    assert get.call_args.args[0] == "https://example.org/f1/2024/last/results.json"
    with pytest.raises(ValueError, match="no race results"):
        jolpica_client.fetch_weekend_bundle(2024, 1)

@mock_aws
def test_mumbai_bucket_only(monkeypatch, tmp_path):
    monkeypatch.setenv("USE_SSM", "true")
    monkeypatch.delenv("AWS_REGION", raising=False)
    monkeypatch.chdir(tmp_path)
    region = "ap-south-1"
    ssm = boto3.client("ssm", region_name=region)
    ssm.put_parameter(Name="/gridprecis/S3_BUCKET_NAME", Value="gp-mumbai", Type="String")
    s3 = boto3.client("s3", region_name=region)
    s3.create_bucket(Bucket="gp-mumbai", CreateBucketConfiguration={"LocationConstraint": region})
    assert s3_store.list_digests() == []
    assert get_settings().AWS_REGION == region

@mock_aws
def test_parameter_store(monkeypatch, digest):
    monkeypatch.setenv("USE_SSM", "true")
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    ssm = boto3.client("ssm", region_name="us-east-1")
    with pytest.raises(ssm.exceptions.ParameterNotFound):
        get_settings()

    for name in ("GOOGLE_AI_STUDIO_API_KEY", "TAVILY_API_KEY", "S3_BUCKET_NAME"):
        ssm.put_parameter(Name="/gridprecis/" + name, Value="test-value", Type="SecureString")

    s3 = boto3.client("s3", region_name="us-east-1")
    s3.create_bucket(Bucket="test-value")
    s3_store.save_digest(digest)
    assert s3_store.get_latest() == digest
    assert s3.get_object(Bucket="test-value", Key="digests/latest.json")["ContentLength"] > 0

    post = Mock(return_value={"results": []})
    monkeypatch.setattr(tavily_client, "_post", post)
    tavily_client.search("practice")
    assert post.call_args.args[0]["api_key"] == "test-value"

    model = Mock()
    model.return_value.invoke.return_value.content = [{"text": "ok"}]
    monkeypatch.setattr("langchain_google_genai.ChatGoogleGenerativeAI", model)
    assert llm_client.generator(None)("test") == "ok"
    assert model.call_args.kwargs["api_key"] == "test-value"

def test_jolpica_rate_limit(monkeypatch):
    import requests
    limited = requests.Response()
    limited.status_code = 429
    limited.headers["Retry-After"] = "12"
    ok = Mock()
    ok.json.return_value = {"MRData": {"RaceTable": {"Races": [{"round": "24"}]}}}
    monkeypatch.setattr(requests, "get", Mock(side_effect=[limited, ok]))

    sleep = Mock()
    monkeypatch.setattr(jolpica_client._get.retry, "sleep", sleep)
    assert jolpica_client.get_last_completed_round(2024)["round"] == "24"
    sleep.assert_called_once_with(12)
