import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from state import load_state, mark_processed, is_processed, transcript_sha

def test_load_state_missing_returns_empty(tmp_path):
    s = load_state(tmp_path / "state.json")
    assert s == {}

def test_mark_processed_writes_atomically(tmp_path):
    p = tmp_path / "state.json"
    mark_processed(p, "sess-1", "abc123", ["Daily/2026-05-28.md"])
    on_disk = json.loads(p.read_text())
    assert on_disk["sess-1"]["sha"] == "abc123"
    assert on_disk["sess-1"]["obsidian_paths"] == ["Daily/2026-05-28.md"]

def test_is_processed_detects_unchanged(tmp_path):
    p = tmp_path / "state.json"
    mark_processed(p, "sess-1", "abc123", [])
    assert is_processed(p, "sess-1", "abc123") is True
    assert is_processed(p, "sess-1", "def456") is False
    assert is_processed(p, "sess-2", "abc123") is False

def test_transcript_sha_stable(tmp_path):
    f = tmp_path / "t.jsonl"
    f.write_text("hello\n")
    a = transcript_sha(f)
    b = transcript_sha(f)
    assert a == b
    f.write_text("hello\nworld\n")
    assert transcript_sha(f) != a
