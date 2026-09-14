"""Weekly cron entrypoint: most-recent completed round → pipeline → S3 → logs.

Usage:
    python -m app.cron.run_weekly_digest [--season YYYY] [--round N] [--force]
No args = auto-detect most recently completed round (UTC).
"""
from __future__ import annotations

import argparse
import datetime
import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

from app.config import get_settings

LOG_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "logs")
os.makedirs(LOG_DIR, exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    handlers=[logging.StreamHandler(),
              logging.FileHandler(os.path.join(LOG_DIR, "cron.log"))],
)
log = logging.getLogger("cron")


def detect_latest(season: int | None = None) -> tuple[str, str]:
    """Most recently completed (season, round) in UTC. Falls back to prior season."""
    from app.clients import jolpica_client
    now = datetime.datetime.now(datetime.timezone.utc)
    candidates = [season] if season else [now.year, now.year - 1]
    for s in candidates:
        try:
            last = jolpica_client.get_last_completed_round(s)
            if last and last.get("round"):
                # Confirm the race date has passed (schedule could list future 'last')
                if last.get("date", "9999") <= now.strftime("%Y-%m-%d"):
                    return str(s), str(last["round"])
                log.info("last round %s/%s dated %s is in the future, trying prior data", s, last.get("round"), last.get("date"))
        except Exception as e:
            log.warning("detect failed for season %s: %s", s, e)
    raise RuntimeError("could not detect a completed round")


def already_exists(season: str, round_: str) -> bool:
    from app.storage import s3_store
    try:
        s3_store.get_digest(season, round_)
        return True
    except Exception:
        return False


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", default=None)
    ap.add_argument("--round", default=None)
    ap.add_argument("--force", action="store_true", help="regenerate even if digest exists")
    args = ap.parse_args(argv)
    settings = get_settings()

    if args.season and args.round:
        season, round_ = str(args.season), str(args.round)
    elif args.season:
        season, round_ = detect_latest(int(args.season))
    else:
        season, round_ = detect_latest()
    log.info("target: season=%s round=%s (force=%s)", season, round_, args.force)

    if not args.force and settings.S3_BUCKET_NAME and already_exists(season, round_):
        log.info("digest %s/%s already exists, skipping (use --force)", season, round_)
        return 0

    from app.pipeline.graph import run_pipeline
    digest = run_pipeline(season, round_)
    log.info("pipeline done: %s | confidence=%s", digest.get("summary"),
             (digest.get("critic_note") or {}).get("confidence"))

    if settings.S3_BUCKET_NAME:
        from app.storage import s3_store
        loc = s3_store.save_digest(digest)
        log.info("saved → s3://%s/%s", loc["bucket"], loc["key"])
    else:
        out = os.path.join(LOG_DIR, f"digest_{season}_{round_}.json")
        import json
        with open(out, "w") as f:
            json.dump(digest, f, indent=1)
        log.warning("S3_BUCKET_NAME unset → wrote local fallback %s", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
