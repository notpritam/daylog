from datetime import datetime, timezone
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from transcript import Event, ToolUse
from extract import build_session_record, infer_tags

def make_event(role, ts, tool_uses=None, text=""):
    return Event(role=role, timestamp=ts, text=text, tool_uses=tool_uses or [], raw={})

def test_files_changed_collected_from_edit_and_write():
    t = datetime(2026, 5, 28, 15, 34, tzinfo=timezone.utc)
    events = [
        make_event("user", t, text="please fix"),
        make_event("assistant", t, tool_uses=[
            ToolUse(name="Edit", input={"file_path": "/r/a.py"}),
            ToolUse(name="Write", input={"file_path": "/r/b.py"}),
        ]),
    ]
    rec = build_session_record(
        session_id="s1", cwd=Path("/r"), events=events,
        project_name="R", commits=[],
    )
    assert "/r/a.py" in rec.files_changed
    assert "/r/b.py" in rec.files_changed

def test_blockers_inferred_from_explicit_text():
    t = datetime(2026, 5, 28, tzinfo=timezone.utc)
    events = [
        make_event("assistant", t, text="todo later: rerender flaky on Safari"),
    ]
    rec = build_session_record(
        session_id="s1", cwd=Path("/r"), events=events,
        project_name="R", commits=[],
    )
    assert any("Safari" in b for b in rec.blockers)

def test_infer_tags_status_blocked_when_blockers_present():
    tags = infer_tags(project_name="Forge", types=["decision"], blockers=["x"])
    assert "status/blocked" in tags
    assert "project/forge" in tags
    assert "type/decision" in tags
    assert "session" in tags

def test_infer_tags_status_done_default():
    tags = infer_tags(project_name="Forge", types=["feature"], blockers=[])
    assert "status/done" in tags


def test_tech_tags_from_file_extensions():
    from datetime import datetime, timezone
    from pathlib import Path
    from transcript import Event, ToolUse
    from extract import build_session_record
    t = datetime(2026, 5, 28, 15, 30, tzinfo=timezone.utc)
    events = [
        Event(role="assistant", timestamp=t, raw={}, tool_uses=[
            ToolUse(name="Edit", input={"file_path": "/r/app.tsx"}),
            ToolUse(name="Edit", input={"file_path": "/r/api/server.py"}),
            ToolUse(name="Edit", input={"file_path": "/r/styles.css"}),
        ]),
    ]
    rec = build_session_record(
        session_id="s1", cwd=Path("/r"), events=events,
        project_name="R", commits=[],
    )
    assert "tech/typescript" in rec.tags
    assert "tech/python" in rec.tags
    assert "tech/css" in rec.tags


def test_scope_tags_from_paths():
    from datetime import datetime, timezone
    from pathlib import Path
    from transcript import Event, ToolUse
    from extract import build_session_record
    t = datetime(2026, 5, 28, tzinfo=timezone.utc)
    events = [
        Event(role="assistant", timestamp=t, raw={}, tool_uses=[
            ToolUse(name="Edit", input={"file_path": "/r/components/Button.tsx"}),
            ToolUse(name="Edit", input={"file_path": "/r/Dockerfile"}),
            ToolUse(name="Edit", input={"file_path": "/r/tests/foo_test.py"}),
        ]),
    ]
    rec = build_session_record(
        session_id="s1", cwd=Path("/r"), events=events,
        project_name="R", commits=[],
    )
    assert "scope/frontend" in rec.tags
    assert "scope/infra" in rec.tags
    assert "scope/tests" in rec.tags


def test_activity_shipping_when_many_edits_and_commits():
    from datetime import datetime, timezone
    from pathlib import Path
    from transcript import Event, ToolUse
    from extract import build_session_record
    t = datetime(2026, 5, 28, tzinfo=timezone.utc)
    events = [
        Event(role="assistant", timestamp=t, raw={}, tool_uses=[
            ToolUse(name="Edit", input={"file_path": f"/r/f{i}.ts"}) for i in range(6)
        ]),
    ]
    rec = build_session_record(
        session_id="s1", cwd=Path("/r"), events=events,
        project_name="R",
        commits=[{"sha": "a", "subject": "feat: x", "date": "2026-05-28T10:00:00+00:00"}],
    )
    assert "activity/shipping" in rec.tags


def test_activity_debug_when_blockers_present():
    from datetime import datetime, timezone
    from pathlib import Path
    from transcript import Event
    from extract import build_session_record
    t = datetime(2026, 5, 28, tzinfo=timezone.utc)
    events = [Event(role="assistant", timestamp=t, text="todo later: fix the bug", raw={})]
    rec = build_session_record(
        session_id="s1", cwd=Path("/r"), events=events,
        project_name="R", commits=[],
    )
    assert "activity/debug" in rec.tags


def test_duration_tags():
    from datetime import datetime, timezone, timedelta
    from pathlib import Path
    from transcript import Event
    from extract import build_session_record
    start = datetime(2026, 5, 28, 10, 0, tzinfo=timezone.utc)

    # quick: < 10 min
    rec_q = build_session_record(
        session_id="q", cwd=Path("/r"),
        events=[Event(role="user", timestamp=start, raw={}), Event(role="assistant", timestamp=start + timedelta(minutes=3), raw={})],
        project_name="R", commits=[],
    )
    assert "duration/quick" in rec_q.tags

    # deep: > 60 min
    rec_d = build_session_record(
        session_id="d", cwd=Path("/r"),
        events=[Event(role="user", timestamp=start, raw={}), Event(role="assistant", timestamp=start + timedelta(minutes=90), raw={})],
        project_name="R", commits=[],
    )
    assert "duration/deep" in rec_d.tags
