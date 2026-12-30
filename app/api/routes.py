import logging

from fastapi import APIRouter, HTTPException, Path

from app.api import schemas
from app.storage import s3_store

log = logging.getLogger(__name__)
router = APIRouter()

def read_storage(read, *args):
    try:
        return read(*args)
    except FileNotFoundError as error:
        detail = f"digest {args[0]}/{args[1]} not found" if args else "no digest found"
        raise HTTPException(status_code=404, detail=detail) from error
    except Exception as error:
        log.error("%s failed (%s)", read.__name__, type(error).__name__)
        raise HTTPException(status_code=500, detail="storage unavailable") from error

@router.get("/digest/latest", response_model=schemas.DigestResponse)
def get_latest():
    return read_storage(s3_store.get_latest)

@router.get("/digest/{season}/{round}", response_model=schemas.DigestResponse)
def get_digest(season: str = Path(pattern="^[0-9]{4}$"), round: str = Path(pattern="^[1-9][0-9]*$")):
    return read_storage(s3_store.get_digest, season, round)

@router.get("/digests", response_model=list[schemas.DigestListItem])
def list_digests():
    return read_storage(s3_store.list_digests)
