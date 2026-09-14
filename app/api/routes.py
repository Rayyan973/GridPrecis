"""API routes: GET /digest/{season}/{round}, GET /digest/latest (+ /digests list)."""
from __future__ import annotations

import logging

from fastapi import APIRouter, HTTPException

from app.api import schemas
from app.storage import s3_store

log = logging.getLogger(__name__)
router = APIRouter()


@router.get("/digest/latest", response_model=schemas.DigestResponse)
def get_latest():
    try:
        return s3_store.get_latest()
    except Exception as e:
        log.warning("latest miss: %s", e)
        raise HTTPException(status_code=404, detail="no digest found")


@router.get("/digest/{season}/{round}", response_model=schemas.DigestResponse)
def get_digest(season: str, round: str):
    try:
        return s3_store.get_digest(season, round)
    except Exception as e:
        log.warning("digest %s/%s miss: %s", season, round, e)
        raise HTTPException(status_code=404, detail=f"digest {season}/{round} not found")


@router.get("/digests", response_model=list[schemas.DigestListItem])
def list_digests():
    try:
        return s3_store.list_digests()
    except Exception as e:
        log.warning("list failed: %s", e)
        raise HTTPException(status_code=500, detail="storage unavailable")
