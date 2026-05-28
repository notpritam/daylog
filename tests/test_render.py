from datetime import datetime, timezone
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from extract import SessionRecord
from render import (
    render_session_file, render_daily_block, render_project_block, render_weekly_line,
    session_filename, daily_filename, weekly_filename, week_of,
    render_related_section, render_hub_note,
)

def _sample():
    t = datetime(2026, 5, 28, 15, 34, tzinfo=timezone.utc)
    return SessionRecord(
        session_id="abc", cwd=Path("/Users/n/forge"), project_name="Forge",
        start_time=t, end_time=t, summary="Wired dashboard tabs.",
        tasks_done=["Wire dashboard tabs"],
        decisions=[{"title": "Use SWR", "why": "Simple needs", "how": "Default for new fetches"}],
        findings=["Vite double-bundled lodash"],
        files_changed=["/Users/n/forge/app/page.tsx"],
        commits=[{"sha": "3f2a9c1", "subject": "feat: tabs", "date": "2026-05-28T15:40:00+00:00"}],
        blockers=["Safari rerender flaky"],
        types=["decision", "finding", "feature"],
        tags=["session", "project/forge", "type/decision", "type/feature", "status/blocked"],
    )

def test_session_filename_format():
    rec = _sample()
    assert session_filename(rec) == "Daily/Sessions/2026-05-28-1534-forge.md"

def test_daily_filename_format():
    rec = _sample()
    assert daily_filename(rec) == "Daily/2026-05-28.md"

def test_week_of_returns_iso_week():
    d = datetime(2026, 5, 28, tzinfo=timezone.utc)
    assert week_of(d) == "2026-W22"

def test_weekly_filename_format():
    rec = _sample()
    assert weekly_filename(rec) == "Daily/Weekly/2026-W22.md"

def test_session_file_contains_all_sections():
    rec = _sample()
    md = render_session_file(rec)
    assert "# Forge — 2026-05-28 15:34" in md
    assert "## Summary" in md
    assert "## Tasks Done" in md
    assert "## Decisions" in md
    assert "### Use SWR" in md
    assert "**Why:** Simple needs" in md
    assert "## Findings / Gotchas" in md
    assert "Vite double-bundled lodash" in md
    assert "## Files Changed" in md
    assert "/Users/n/forge/app/page.tsx" in md
    assert "## Commits" in md
    assert "3f2a9c1" in md
    assert "## Blockers / Carry-forward" in md
    assert "Safari rerender flaky" in md
    assert "tags:" in md
    assert "  - project/forge" in md

def test_daily_block_links_to_session_file():
    rec = _sample()
    md = render_daily_block(rec)
    assert "## Session 15:34 — Forge" in md
    assert "[[Daily/Sessions/2026-05-28-1534-forge|Full record]]" in md
    assert "Wired dashboard tabs" in md
    assert "Tags: #session #project/forge" in md

def test_project_block_appends_to_activity_log():
    rec = _sample()
    md = render_project_block(rec)
    assert "### 2026-05-28 15:34 —" in md
    assert "session" in md

def test_weekly_line_one_line():
    rec = _sample()
    line = render_weekly_line(rec)
    assert line.startswith("- `2026-05-28 15:34` **Forge**")
    assert "Daily/Sessions/2026-05-28-1534-forge" in line
    assert "\n" not in line.rstrip("\n")


def test_render_daily_tag_index_emits_marker_and_sorted_unique():
    from render import render_daily_tag_index
    out = render_daily_tag_index([
        "session", "project/forge", "tech/typescript", "tech/typescript",
        "scope/frontend", "activity/shipping",
    ])
    assert "<!-- daylog:tag-index -->" in out
    assert "**Tags today:**" in out
    # deduplicated + sorted + hash-prefixed
    assert out.count("#tech/typescript") == 1
    # alphabetical order check
    idx_a = out.index("#activity/shipping")
    idx_p = out.index("#project/forge")
    idx_s = out.index("#session")
    assert idx_a < idx_p < idx_s


def test_session_file_no_daily_backlink():
    rec = _sample()
    md = render_session_file(rec)
    assert "← Daily note" not in md
    assert "[[Projects/Forge|→ Project]]" in md


def test_session_file_has_related_section():
    rec = _sample()
    md = render_session_file(rec)
    assert "## Related" in md
    # _sample has type/decision, type/feature, status/blocked
    assert "[[Tags/type/decision]]" in md
    assert "[[Tags/status/blocked]]" in md
    # session and project tags must NOT produce hub wikilinks
    assert "[[Tags/session]]" not in md
    assert "[[Tags/project/forge]]" not in md


def test_render_related_section_skips_session_and_project_tags():
    out = render_related_section([
        "session", "project/forge", "type/decision", "tech/typescript", "status/done",
    ])
    assert "[[Tags/session]]" not in out
    assert "[[Tags/project/forge]]" not in out
    assert "[[Tags/type/decision]]" in out
    assert "[[Tags/tech/typescript]]" in out
    assert "[[Tags/status/done]]" in out


def test_render_hub_note_sorts_newest_first():
    sessions = [
        {"path": "Daily/Sessions/2026-05-27-0900-forge", "project": "Forge",
         "start_time": datetime(2026, 5, 27, 9, 0, tzinfo=timezone.utc), "summary": "older"},
        {"path": "Daily/Sessions/2026-05-28-1534-forge", "project": "Forge",
         "start_time": datetime(2026, 5, 28, 15, 34, tzinfo=timezone.utc), "summary": "newer"},
    ]
    out = render_hub_note("tech", "typescript", sessions)
    assert "# tech/typescript" in out
    assert "<!-- daylog:rebuild-on-sync -->" in out
    idx_newer = out.index("newer")
    idx_older = out.index("older")
    assert idx_newer < idx_older
