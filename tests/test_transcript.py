from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from transcript import parse_transcript

FIXTURE = Path(__file__).parent / "fixtures" / "sample-transcript.jsonl"

def test_parse_returns_events_in_order():
    events = parse_transcript(FIXTURE)
    assert len(events) == 3
    assert events[0].role == "user"
    assert events[0].text == "please fix the bug"
    assert events[1].role == "assistant"
    assert events[1].tool_uses[0].name == "Edit"
    assert events[1].tool_uses[0].input["file_path"] == "/tmp/foo.py"
    assert events[2].role == "user"
    assert events[2].tool_results[0].tool_use_id == "toolu_1"

def test_parse_extracts_timestamps():
    events = parse_transcript(FIXTURE)
    assert events[0].timestamp is not None
    assert events[-1].timestamp >= events[0].timestamp

def test_parse_handles_missing_file():
    import pytest
    with pytest.raises(FileNotFoundError):
        parse_transcript(Path("/no/such/file.jsonl"))
