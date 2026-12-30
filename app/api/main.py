import logging
from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.config import get_settings
from app.storage import s3_store

STALE_AFTER_HOURS = 8 * 24
log = logging.getLogger(__name__)

app = FastAPI(title="GridPrécis API", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET"], allow_headers=["*"])
app.include_router(router)

def utc_now():
    return datetime.now(timezone.utc)

@app.get("/health")
def health():
    result = {"status": "ok", "latest_digest_age_hours": None, "stale": "unknown"}
    try:
        latest = s3_store.get_latest()
        generated = datetime.fromisoformat(latest["generated_at_utc"].replace("Z", "+00:00"))
        hours = (utc_now() - generated).total_seconds()/3600
        result["latest_digest_age_hours"] = round(hours, 1)
        result["stale"] = hours > STALE_AFTER_HOURS
    except FileNotFoundError:
        pass
    except Exception as error:
        log.warning("couldn't check digest age (%s)", type(error).__name__)
    return result

if __name__ == "__main__":
    import uvicorn
    settings = get_settings()
    uvicorn.run(app, host=settings.API_HOST, port=settings.API_PORT)
