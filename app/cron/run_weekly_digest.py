import argparse
import json
import logging
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.clients import jolpica_client
from app.config import get_settings
from app.storage import s3_store

log = logging.getLogger("cron")

def detect_latest(season=None):
    today = datetime.now(timezone.utc).date()
    years = [season] if season else [today.year, today.year-1]
    for year in years:
        last = jolpica_client.get_last_completed_round(year)
        if last.get("round") and last.get("date", "9999") <= today.isoformat():
            return str(year), str(last["round"])
    raise RuntimeError("could not detect a completed round")

def already_exists(season, round_):
    try:
        digest = s3_store.get_digest(season, round_)
    except FileNotFoundError:
        return False

    #a previous run might have stopped between the two S3 writes
    s3_store.update_latest(digest)
    return True

def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--season")
    parser.add_argument("--round")
    parser.add_argument("--force", action="store_true", help="regenerate even if digest exists")
    args = parser.parse_args(argv)
    if args.season is not None and not re.fullmatch("[0-9]{4}", args.season):
        parser.error("expected a four digit season")
    if args.round is not None and (not args.season or not re.fullmatch("[1-9][0-9]*", args.round)):
        parser.error("use --season YYYY with --round N where N is positive")

    settings = get_settings()
    settings.LOG_DIR.mkdir(parents=True, exist_ok=True)
    season, round_ = args.season, args.round
    try:
        if not round_:
            season, round_ = detect_latest(int(season) if season else None)
        if not args.force and already_exists(season, round_):
            log.info("%s/%s already exists, skipping (use --force)", season, round_)
            return 0

        from app.pipeline.graph import run_pipeline
        digest = run_pipeline(season, round_)
        s3_store.save_digest(digest)
        log.info("saved %s", digest["summary"])
    except Exception as error:
        #provider errors can include credentials
        failure = {
            "season": season, "round": round_, "error": type(error).__name__,
            "at_utc": datetime.now(timezone.utc).isoformat()
        }
        path = settings.LOG_DIR / "last_failure.json"
        path.write_text(json.dumps(failure, indent=1))
        log.error("failed for %s/%s (%s)", season, round_, failure["error"])
        raise
    return 0

if __name__ == "__main__":
    folder = get_settings().LOG_DIR
    folder.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.StreamHandler(sys.stdout), logging.FileHandler(folder / "cron.log")]
    )
    raise SystemExit(main())
