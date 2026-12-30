import json
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

import boto3
from botocore.exceptions import ClientError

from app.config import get_settings

LATEST = "digests/latest.json"
ROUND_KEY = re.compile(r"digests/([0-9]{4})/([1-9][0-9]*)\.json")

def _client(region=None):
    return boto3.client("s3", region_name=region or get_settings().AWS_REGION)

def _key(season, round_):
    key = f"digests/{season}/{round_}.json"
    if not ROUND_KEY.fullmatch(key):
        raise ValueError("invalid season or round")
    return key

def _local_path(season, round_):
    return get_settings().LOG_DIR / f"digest_{season}_{round_}.json"

def _read(s3, bucket, key):
    try:
        obj = s3.get_object(Bucket=bucket, Key=key)
    except ClientError as error:
        if error.response["Error"]["Code"] == "NoSuchKey":
            raise FileNotFoundError(key) from error
        raise

    with obj["Body"] as file:
        return json.load(file)

def _race(digest):
    return int(digest["season"]), int(digest["round"])

def update_latest(digest, bucket=None, region=None, s3=None):
    bucket = bucket or get_settings().S3_BUCKET_NAME
    if not bucket:
        return

    s3 = s3 or _client(region)
    try:
        latest = _read(s3, bucket, LATEST)
        if _race(latest) > _race(digest) or latest == digest:
            return
    except FileNotFoundError:
        pass

    body = json.dumps(digest, indent=1).encode()
    s3.put_object(Bucket=bucket, Key=LATEST, Body=body, ContentType="application/json")

def save_digest(digest, bucket=None, region=None, s3=None):
    bucket = bucket or get_settings().S3_BUCKET_NAME
    key = _key(digest["season"], digest["round"])
    body = json.dumps(digest, indent=1).encode()

    if bucket:
        s3 = s3 or _client(region)
        s3.put_object(Bucket=bucket, Key=key, Body=body, ContentType="application/json")
        update_latest(digest, bucket, region, s3)
    else:
        #the API can read a round while cron is regenerating it
        path = _local_path(digest["season"], digest["round"])
        path.parent.mkdir(parents=True, exist_ok=True)
        file = NamedTemporaryFile(dir=path.parent, delete=False)
        temp = Path(file.name)
        try:
            with file:
                file.write(body)
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)

    return {"bucket": bucket, "key": key}

def get_digest(season, round_, bucket=None, region=None, s3=None):
    bucket = bucket or get_settings().S3_BUCKET_NAME
    key = _key(season, round_)
    if bucket:
        return _read(s3 or _client(region), bucket, key)

    path = _local_path(season, round_)
    return json.loads(path.read_bytes())

def list_digests(bucket=None, region=None, s3=None):
    bucket = bucket or get_settings().S3_BUCKET_NAME
    keys = []
    if bucket:
        s3 = s3 or _client(region)
        pages = s3.get_paginator("list_objects_v2")
        for page in pages.paginate(Bucket=bucket, Prefix="digests/"):
            keys.extend(obj["Key"] for obj in page.get("Contents", []))
    else:
        for path in get_settings().LOG_DIR.glob("digest_*_*.json"):
            match = re.fullmatch(r"digest_([0-9]{4})_([1-9][0-9]*)\.json", path.name)
            if match:
                keys.append(_key(*match.groups()))

    rounds = []
    for key in keys:
        match = ROUND_KEY.fullmatch(key)
        if match:
            season, round_ = match.groups()
            rounds.append({"season": season, "round": round_, "key": key})
    return sorted(rounds, key=_race)

def get_latest(bucket=None, region=None, s3=None):
    bucket = bucket or get_settings().S3_BUCKET_NAME
    if bucket:
        return _read(s3 or _client(region), bucket, LATEST)

    rounds = list_digests()
    if not rounds:
        raise FileNotFoundError("no local digests")
    latest = rounds[-1]
    return get_digest(latest["season"], latest["round"])
