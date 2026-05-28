import subprocess
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from git_info import commits_in_window, is_git_repo

def test_is_git_repo_false_for_tmp(tmp_path):
    assert is_git_repo(tmp_path) is False

def test_is_git_repo_true_after_init(tmp_path):
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=tmp_path, check=True)
    assert is_git_repo(tmp_path) is True

def test_commits_in_window_returns_matching(tmp_path):
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=tmp_path, check=True)
    (tmp_path / "a.txt").write_text("a")
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-q", "-m", "feat: a"], cwd=tmp_path, check=True)
    from datetime import datetime, timezone, timedelta
    start = datetime.now(timezone.utc) - timedelta(minutes=5)
    end = datetime.now(timezone.utc) + timedelta(minutes=5)
    commits = commits_in_window(tmp_path, start, end)
    assert len(commits) == 1
    assert commits[0]["subject"] == "feat: a"
    assert commits[0]["sha"]


def test_commits_with_unit_separator_in_subject_dont_crash(tmp_path):
    import subprocess
    from datetime import datetime, timezone, timedelta
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.name", "T"], cwd=tmp_path, check=True)
    (tmp_path / "a.txt").write_text("a")
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    # commit subject with a literal \x1f character (chr 31)
    subprocess.run(["git", "commit", "-q", "-m", f"weird\x1fmessage"], cwd=tmp_path, check=True)
    start = datetime.now(timezone.utc) - timedelta(minutes=5)
    end = datetime.now(timezone.utc) + timedelta(minutes=5)
    commits = commits_in_window(tmp_path, start, end)
    # Either the line is skipped (len(commits)==0) or split with maxsplit=2 keeps it intact.
    # Both are acceptable - just must NOT raise.
    assert isinstance(commits, list)
