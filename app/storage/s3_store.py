"""Flat-JSON persistence on S3. Layout: digests/{season}/{round}.json + digests/latest.json."""
from __future__ import annotations

import json
import logging
import os
from typing import Any, Optional

log = logging.getLogger(__name__)


def _client(region: Optional[str] = None):
    import boto3
    return boto3.client("s3", region_name=region or os.getenv("AWS_REGION", "us-east-1"))


def _bucket(bucket: Optional[str] = None) -> str:
    b = bucket or os.getenv("S3_BUCKET_NAME", "")
    if not b:
        raise RuntimeError("S3_BUCKET_NAME is not set")
    return b


def _key(season: str, round_: str) -> str:
    return f"digests/{season}/{round_}.json"


def save_digest(digest: dict[str, Any], bucket: Optional[str] = None,
                region: Optional[str] = None, s3=None) -> dict[str, str]:
    s3 = s3 or _client(region)
    b = _bucket(bucket)
    body = json.dumps(digest, indent=1)
    k = _key(str(digest["season"]), str(digest["round"]))
    s3.put_object(Bucket=b, Key=k, Body=body.encode(), ContentType="application/json")
    s3.put_object(Bucket=b, Key="digests/latest.json", Body=body.encode(), ContentType="application/json")
    log.info("saved digest %s/%s → s3://%s/%s (+ latest)", digest["season"], digest["round"], b, k)
    return {"bucket": b, "key": k}


def get_digest(season: str, round_: str, bucket: Optional[str] = None,
               region: Optional[str] = None, s3=None) -> dict[str, Any]:
    s3 = s3 or _client(region)
    obj = s3.get_object(Bucket=_bucket(bucket), Key=_key(str(season), str(round_)))
    return json.loads(obj["Body"].read().decode())


def get_latest(bucket: Optional[str] = None, region: Optional[str] = None, s3=None) -> dict[str, Any]:
    s3 = s3 or _client(region)
    obj = s3.get_object(Bucket=_bucket(bucket), Key="digests/latest.json")
    return json.loads(obj["Body"].read().decode())


def list_digests(bucket: Optional[str] = None, region: Optional[str] = None, s3=None) -> list[dict[str, str]]:
    s3 = s3 or _client(region)
    b = _bucket(bucket)
    out, token = [], None
    while True:
        kw: dict[str, Any] = {"Bucket": b, "Prefix": "digests/"}
        if token:
            kw["ContinuationToken"] = token
        resp = s3.list_objects_v2(**kw)
        for o in resp.get("Contents", []):
            key = o["Key"]
            parts = key.split("/")
            if len(parts) == 3 and parts[2].endswith(".json") and parts[2] != "latest.json":
                out.append({"season": parts[1], "round": parts[2][:-5], "key": key})
        token = resp.get("NextContinuationToken")
        if not token:
            break
    return sorted(out, key=lambda d: (d["season"], int(d["round"])))
