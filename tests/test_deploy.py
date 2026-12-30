import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]

def test_setup_cron(tmp_path):
    #run the installer twice without touching systemd or the user's crontab
    (tmp_path / "systemd").symlink_to(ROOT / "systemd")
    commands = {
        "sudo": 'if [ "$1" = tee ]; then cat > unit; fi',
        "crontab": """
if [ "$1" = "-" ]; then
    cat > jobs
elif [ -f jobs ]; then
    cat jobs
else
    echo 'no crontab for ubuntu' >&2
    exit 1
fi
"""
    }
    for name, body in commands.items():
        path = tmp_path / name
        path.write_text("#!/bin/sh\n" + body + "\n")
        path.chmod(0o700)

    env = dict(os.environ, APP_DIR=str(tmp_path), TZ="UTC", PATH=f"{tmp_path}:/usr/bin:/bin")
    env.pop("AWS_REGION", None)
    def install():
        subprocess.run(["bash", ROOT / "scripts/setup_cron.sh"], env=env, check=True)
        return (tmp_path / "jobs").read_text()

    jobs = install()
    assert jobs.startswith("0 6 * * * ")
    assert jobs.count("app.cron.run_weekly_digest") == 1
    assert "AWS_REGION=ap-south-1 " in jobs
    assert "Environment=AWS_REGION=ap-south-1\n" in (tmp_path / "unit").read_text()
    assert f"WorkingDirectory={tmp_path}" in (tmp_path / "unit").read_text()

    other = "0 7 * * * echo run_weekly_digest\n"
    (tmp_path / "jobs").write_text(other + jobs.replace("ap-south-1", "us-east-1"))
    assert install() == other + jobs
    assert install() == other + jobs

    env["AWS_REGION"] = "us-east-1"
    assert install() == other + jobs.replace("ap-south-1", "us-east-1")
    assert "Environment=AWS_REGION=us-east-1\n" in (tmp_path / "unit").read_text()

def test_deploy_rejects_dirty_checkout(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    path = tmp_path / "local.txt"
    path.write_text("keep me")
    env = dict(os.environ, APP_DIR=str(tmp_path))
    result = subprocess.run(["bash", ROOT / "scripts/deploy.sh"], env=env, capture_output=True)
    assert result.returncode == 1
    assert b"local changes" in result.stderr
    assert path.read_text() == "keep me"
