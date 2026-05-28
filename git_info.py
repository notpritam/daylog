import subprocess
from datetime import datetime
from pathlib import Path


def is_git_repo(cwd: Path) -> bool:
    try:
        r = subprocess.run(
            ["git", "rev-parse", "--is-inside-work-tree"],
            cwd=cwd, capture_output=True, text=True, timeout=3,
        )
        return r.returncode == 0 and r.stdout.strip() == "true"
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return False


def commits_in_window(cwd: Path, start: datetime, end: datetime) -> list[dict]:
    if not is_git_repo(cwd):
        return []
    fmt = "%H%x1f%s%x1f%aI"
    try:
        r = subprocess.run(
            ["git", "log", f"--since={start.isoformat()}", f"--until={end.isoformat()}",
             f"--pretty=format:{fmt}"],
            cwd=cwd, capture_output=True, text=True, timeout=10,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return []
    if r.returncode != 0:
        return []
    out = []
    for line in r.stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split("\x1f", 2)
        if len(parts) != 3:
            continue
        sha, subject, iso = parts
        out.append({"sha": sha, "subject": subject, "date": iso})
    return out
