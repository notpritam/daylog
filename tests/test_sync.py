import json, subprocess, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

PYTHON = str(ROOT / ".venv" / "bin" / "python")

def test_scan_emits_empty_when_no_transcripts(tmp_path):
    projects_dir = tmp_path / "projects"
    projects_dir.mkdir()
    state_dir = tmp_path / "sync"
    r = subprocess.run(
        [PYTHON, str(ROOT / "sync.py"), "--scan",
         "--projects-dir", str(projects_dir),
         "--state-dir", str(state_dir)],
        capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stderr
    payload = json.loads(r.stdout)
    assert payload["writes"] == []
    assert payload["scanned"] == 0

def test_scan_emits_writes_for_new_transcript(tmp_path):
    projects_dir = tmp_path / "projects" / "-Users-x-forge"
    projects_dir.mkdir(parents=True)
    fixture = ROOT / "tests" / "fixtures" / "sample-transcript.jsonl"
    (projects_dir / "sess-1.jsonl").write_bytes(fixture.read_bytes())
    state_dir = tmp_path / "sync"
    r = subprocess.run(
        [PYTHON, str(ROOT / "sync.py"), "--scan",
         "--projects-dir", str(projects_dir.parent),
         "--state-dir", str(state_dir)],
        capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stderr
    payload = json.loads(r.stdout)
    assert payload["scanned"] == 1
    paths = [w["path"] for w in payload["writes"]]
    assert any(p.startswith("Daily/") and p.endswith(".md") for p in paths)
    assert any(p.startswith("Daily/Sessions/") for p in paths)
    assert any(p.startswith("Projects/") for p in paths)
    assert any(p.startswith("Daily/Weekly/") for p in paths)

def test_scan_is_idempotent(tmp_path):
    projects_dir = tmp_path / "projects" / "-Users-x-forge"
    projects_dir.mkdir(parents=True)
    fixture = ROOT / "tests" / "fixtures" / "sample-transcript.jsonl"
    (projects_dir / "sess-1.jsonl").write_bytes(fixture.read_bytes())
    state_dir = tmp_path / "sync"
    payload = None
    for _ in range(2):
        r = subprocess.run(
            [PYTHON, str(ROOT / "sync.py"), "--scan",
             "--projects-dir", str(projects_dir.parent),
             "--state-dir", str(state_dir),
             "--mark-processed"],
            capture_output=True, text=True,
        )
        assert r.returncode == 0, r.stderr
        payload = json.loads(r.stdout)
    # Second pass: nothing new to do
    assert payload["writes"] == []
    assert payload["skipped"] == 1


def test_apply_writes_session_file(tmp_path):
    projects_dir = tmp_path / "projects" / "-Users-x-forge"
    projects_dir.mkdir(parents=True)
    fixture = ROOT / "tests" / "fixtures" / "sample-transcript.jsonl"
    (projects_dir / "sess-1.jsonl").write_bytes(fixture.read_bytes())
    state_dir = tmp_path / "sync"
    vault = tmp_path / "vault"
    vault.mkdir()
    r = subprocess.run(
        [PYTHON, str(ROOT / "sync.py"), "--scan",
         "--projects-dir", str(projects_dir.parent),
         "--state-dir", str(state_dir),
         "--vault-root", str(vault),
         "--apply"],
        capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stderr
    sessions = list((vault / "Daily" / "Sessions").glob("*.md"))
    assert len(sessions) == 1, list((vault).rglob("*.md"))
    content = sessions[0].read_text()
    assert "## Summary" in content
    # Daily note created and contains session block
    daily = list((vault / "Daily").glob("2026-*.md"))
    assert any("Session" in d.read_text() for d in daily)
    # Project file created
    proj = list((vault / "Projects").glob("*.md"))
    assert len(proj) == 1
    assert "Activity Log" in proj[0].read_text()
    # Weekly file created
    weekly = list((vault / "Daily" / "Weekly").glob("*.md"))
    assert len(weekly) == 1


def test_apply_is_idempotent(tmp_path):
    projects_dir = tmp_path / "projects" / "-Users-x-forge"
    projects_dir.mkdir(parents=True)
    fixture = ROOT / "tests" / "fixtures" / "sample-transcript.jsonl"
    (projects_dir / "sess-1.jsonl").write_bytes(fixture.read_bytes())
    state_dir = tmp_path / "sync"
    vault = tmp_path / "vault"
    vault.mkdir()
    for _ in range(2):
        r = subprocess.run(
            [PYTHON, str(ROOT / "sync.py"), "--scan",
             "--projects-dir", str(projects_dir.parent),
             "--state-dir", str(state_dir),
             "--vault-root", str(vault),
             "--apply"],
            capture_output=True, text=True,
        )
        assert r.returncode == 0, r.stderr
    # After two runs, daily note should not contain the session block twice
    daily = list((vault / "Daily").glob("2026-*.md")).pop()
    txt = daily.read_text()
    assert txt.count("## Session") == 1, txt


def test_apply_refuses_create_or_replace_outside_sessions(tmp_path):
    # Direct unit-level check via imported function
    from sync import apply_writes
    vault = tmp_path / "vault"
    vault.mkdir()
    writes = [{"path": "Daily/2026-05-28.md", "mode": "create_or_replace", "content": "x"}]
    import pytest
    with pytest.raises(ValueError, match="create_or_replace only allowed under Daily/Sessions"):
        apply_writes(writes, vault)


def test_apply_aggregates_tags_into_daily_index(tmp_path):
    projects_dir = tmp_path / "projects" / "-Users-x-forge"
    projects_dir.mkdir(parents=True)
    fixture = ROOT / "tests" / "fixtures" / "sample-transcript.jsonl"
    (projects_dir / "sess-1.jsonl").write_bytes(fixture.read_bytes())
    state_dir = tmp_path / "sync"
    vault = tmp_path / "vault"
    vault.mkdir()
    r = subprocess.run(
        [PYTHON, str(ROOT / "sync.py"), "--scan",
         "--projects-dir", str(projects_dir.parent),
         "--state-dir", str(state_dir),
         "--vault-root", str(vault),
         "--apply"],
        capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stderr
    daily = list((vault / "Daily").glob("2026-*.md"))[0]
    txt = daily.read_text()
    assert "<!-- daylog:tag-index -->" in txt
    assert "**Tags today:**" in txt
    assert "#session" in txt


def test_apply_does_not_duplicate_daily_block_after_state_reset(tmp_path):
    projects_dir = tmp_path / "projects" / "-Users-x-forge"
    projects_dir.mkdir(parents=True)
    fixture = ROOT / "tests" / "fixtures" / "sample-transcript.jsonl"
    (projects_dir / "sess-1.jsonl").write_bytes(fixture.read_bytes())
    state_dir = tmp_path / "sync"
    vault = tmp_path / "vault"
    vault.mkdir()

    # First run: produces a daily note with one Session block
    subprocess.run(
        [PYTHON, str(ROOT / "sync.py"), "--scan",
         "--projects-dir", str(projects_dir.parent),
         "--state-dir", str(state_dir),
         "--vault-root", str(vault),
         "--apply"],
        capture_output=True, text=True, check=True,
    )
    daily = list((vault / "Daily").glob("2026-*.md"))[0]
    first_count = daily.read_text().count("## Session")
    assert first_count == 1

    # Wipe state.json to simulate a re-process. Re-run.
    (state_dir / "state.json").unlink()
    subprocess.run(
        [PYTHON, str(ROOT / "sync.py"), "--scan",
         "--projects-dir", str(projects_dir.parent),
         "--state-dir", str(state_dir),
         "--vault-root", str(vault),
         "--apply"],
        capture_output=True, text=True, check=True,
    )
    # Count must still be 1 — the daily note dedup should prevent the second append
    second_count = daily.read_text().count("## Session")
    assert second_count == 1, daily.read_text()

    # Weekly should also have only one bullet for this session
    weekly = list((vault / "Daily" / "Weekly").glob("*.md"))[0]
    # tight check: only one wikilink arrow per session
    session_link_count = weekly.read_text().count("|→]]")
    assert session_link_count == 1, weekly.read_text()


def test_apply_writes_hub_notes_for_session_tags(tmp_path):
    projects_dir = tmp_path / "projects" / "-Users-x-forge"
    projects_dir.mkdir(parents=True)
    fixture = ROOT / "tests" / "fixtures" / "sample-transcript.jsonl"
    (projects_dir / "sess-1.jsonl").write_bytes(fixture.read_bytes())
    state_dir = tmp_path / "sync"
    vault = tmp_path / "vault"
    vault.mkdir()
    r = subprocess.run(
        [PYTHON, str(ROOT / "sync.py"), "--scan",
         "--projects-dir", str(projects_dir.parent),
         "--state-dir", str(state_dir),
         "--vault-root", str(vault),
         "--apply"],
        capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stderr
    # At minimum a status hub should exist
    status_hubs = list((vault / "Tags" / "status").glob("*.md"))
    assert len(status_hubs) >= 1, list((vault / "Tags").rglob("*"))
    # Each hub note contains the session wikilink
    content = status_hubs[0].read_text()
    assert "Daily/Sessions/" in content


def test_rebuild_hubs_wipes_and_regenerates(tmp_path):
    # Pre-create a stale Tags/ structure
    vault = tmp_path / "vault"
    sessions_dir = vault / "Daily" / "Sessions"
    sessions_dir.mkdir(parents=True)
    # Write a minimal session file
    (sessions_dir / "2026-05-28-1534-forge.md").write_text(
        "---\ntags:\n  - session\n  - project/forge\n  - tech/typescript\n  - status/done\n"
        "date: '2026-05-28'\ntime: '15:34'\nproject: Forge\nsession_id: x\n"
        "---\n# Forge — 2026-05-28 15:34\n\n[[Projects/Forge|→ Project]]\n\n## Summary\nDid a thing.\n"
    )
    # Stale hub note
    stale_dir = vault / "Tags" / "tech"
    stale_dir.mkdir(parents=True)
    (stale_dir / "deprecated.md").write_text("# stale\n")
    state_dir = tmp_path / "sync"
    r = subprocess.run(
        [PYTHON, str(ROOT / "sync.py"), "--rebuild-hubs",
         "--vault-root", str(vault),
         "--state-dir", str(state_dir)],
        capture_output=True, text=True,
    )
    assert r.returncode == 0, r.stderr
    # Stale hub note removed
    assert not (stale_dir / "deprecated.md").exists()
    # New hub for tech/typescript exists with the session listed
    new_hub = vault / "Tags" / "tech" / "typescript.md"
    assert new_hub.exists(), list((vault / "Tags").rglob("*"))
    assert "2026-05-28-1534-forge" in new_hub.read_text()


def test_apply_does_not_duplicate_project_entry_after_state_reset(tmp_path):
    projects_dir = tmp_path / "projects" / "-Users-x-forge"
    projects_dir.mkdir(parents=True)
    fixture = ROOT / "tests" / "fixtures" / "sample-transcript.jsonl"
    (projects_dir / "sess-1.jsonl").write_bytes(fixture.read_bytes())
    state_dir = tmp_path / "sync"
    vault = tmp_path / "vault"
    vault.mkdir()
    # First run
    subprocess.run(
        [PYTHON, str(ROOT / "sync.py"), "--scan",
         "--projects-dir", str(projects_dir.parent),
         "--state-dir", str(state_dir),
         "--vault-root", str(vault),
         "--apply"],
        capture_output=True, text=True, check=True,
    )
    proj = list((vault / "Projects").glob("*.md"))[0]
    first_count = proj.read_text().count("|session]]")
    assert first_count == 1, proj.read_text()

    # Wipe state, re-run
    (state_dir / "state.json").unlink()
    subprocess.run(
        [PYTHON, str(ROOT / "sync.py"), "--scan",
         "--projects-dir", str(projects_dir.parent),
         "--state-dir", str(state_dir),
         "--vault-root", str(vault),
         "--apply"],
        capture_output=True, text=True, check=True,
    )
    second_count = proj.read_text().count("|session]]")
    assert second_count == 1, proj.read_text()
