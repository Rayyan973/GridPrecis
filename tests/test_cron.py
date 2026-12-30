import json

import pytest

from app.clients import jolpica_client
from app.cron import run_weekly_digest as cron
from app.storage import s3_store

def test_local_run(monkeypatch, bundle, tmp_path):
    monkeypatch.setattr(jolpica_client, "fetch_weekend_bundle", lambda *args: bundle)
    args = ["--season", "2024", "--round", "24"]
    assert cron.main(args) == 0
    digest = json.loads((tmp_path / "digest_2024_24.json").read_text())
    assert digest == s3_store.get_latest()
    assert "Lando Norris wins" in digest["summary"]

    bundle["race"]["Results"] = []
    assert cron.main(args) == 0
    with pytest.raises(ValueError, match="results"):
        cron.main(args + ["--force"])
    assert s3_store.get_latest() == digest
    assert json.loads((tmp_path / "last_failure.json").read_text())["round"] == "24"

def test_detect_prior_season(monkeypatch):
    years = []
    def last(year):
        years.append(year)
        if len(years) == 1:
            return {}
        return {"round": "24", "date": "2024-12-08"}

    monkeypatch.setattr(jolpica_client, "get_last_completed_round", last)
    assert cron.detect_latest() == (str(years[0]-1), "24")
    assert years[1] == years[0]-1

@pytest.mark.parametrize("args", [["--round", "1"], ["--season", "x"], ["--season", "2024", "--round", "-1"]])
def test_bad_args(args):
    with pytest.raises(SystemExit) as error:
        cron.main(args)
    assert error.value.code == 2
