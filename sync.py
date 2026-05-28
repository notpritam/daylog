#!/usr/bin/env python3
import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from transcript import parse_transcript
from extract import build_session_record
from git_info import commits_in_window
from render import (
    render_session_file, render_daily_block, render_project_block, render_weekly_line,
    render_daily_tag_index, render_hub_note,
    session_filename, daily_filename, weekly_filename,
)
from state import load_state, mark_processed, is_processed, transcript_sha
from config import load_config


def decode_cwd_from_project_dir(name: str) -> Path:
    # Claude encodes paths as "-Users-x-forge" (leading dash, slashes -> dashes).
    s = name.lstrip("-")
    return Path("/" + s.replace("-", "/"))


def resolve_project_name(cwd: Path, aliases: dict) -> str:
    base = cwd.name or "unknown"
    if base in aliases:
        return aliases[base]
    return base.replace("-", " ").replace("_", " ").title()


def process_one(transcript_path: Path, project_dir: Path, config: dict) -> dict | None:
    events = parse_transcript(transcript_path)
    if not events:
        return None
    cwd = decode_cwd_from_project_dir(project_dir.name)
    project_name = resolve_project_name(cwd, config.get("project_aliases", {}))
    start, end = events[0].timestamp, events[-1].timestamp
    if start and end:
        commits = commits_in_window(cwd, start, end)
    else:
        commits = []
    rec = build_session_record(
        session_id=transcript_path.stem,
        cwd=cwd, events=events,
        project_name=project_name, commits=commits,
    )
    if not rec.start_time:
        rec.start_time = datetime.now(timezone.utc)
        rec.end_time = rec.start_time
    return {
        "session_id": rec.session_id,
        "writes": [
            {"path": session_filename(rec), "mode": "create_or_replace",
             "content": render_session_file(rec),
             "hub_meta": {
                 "tags": rec.tags,
                 "project": rec.project_name,
                 "start_time": rec.start_time,
                 "summary": rec.summary,
             }},
            {"path": daily_filename(rec), "mode": "append",
             "content": "\n" + render_daily_block(rec)},
            {"path": f"Projects/{rec.project_name}.md", "mode": "append_under_heading",
             "heading": "Activity Log",
             "content": render_project_block(rec)},
            {"path": weekly_filename(rec), "mode": "append",
             "content": render_weekly_line(rec) + "\n"},
        ],
    }


def _apply_append_under_heading(file_path: Path, heading: str, content: str) -> None:
    """Append content under the given ## heading, creating heading if absent."""
    if file_path.exists():
        text = file_path.read_text(encoding="utf-8")
    else:
        text = ""

    heading_pattern = re.compile(r"^## ", re.MULTILINE)
    target_pattern = re.compile(r"^## " + re.escape(heading) + r"\s*$", re.MULTILINE)

    match = target_pattern.search(text)
    if match:
        # Find next ## heading at the same level after this one
        rest_start = match.end()
        next_match = heading_pattern.search(text, rest_start)
        if next_match:
            insert_pos = next_match.start()
            # Insert before the next heading, ensuring separation
            before = text[:insert_pos].rstrip("\n")
            after = text[insert_pos:]
            new_text = before + "\n" + content.rstrip("\n") + "\n\n" + after
        else:
            # No next heading — append at end
            before = text.rstrip("\n")
            new_text = before + "\n" + content.rstrip("\n") + "\n"
    else:
        # Heading doesn't exist — append heading + content at end
        before = text.rstrip("\n")
        separator = "\n\n" if before else ""
        new_text = before + separator + f"## {heading}\n" + content.rstrip("\n") + "\n"

    file_path.write_text(new_text, encoding="utf-8")


_DAILY_NOTE_RE = re.compile(r"^Daily/\d{4}-\d{2}-\d{2}\.md$")
_WEEKLY_NOTE_RE = re.compile(r"^Daily/Weekly/\d{4}-W\d{2}\.md$")
_TAGS_LINE_RE = re.compile(r"^Tags: (.+)$", re.MULTILINE)
_TAG_ITEM_RE = re.compile(r"#([\w/\-]+)")
_TAG_INDEX_MARKER = "<!-- daylog:tag-index -->"
_SESSION_WIKILINK_RE = re.compile(r"\[\[Daily/Sessions/[^|\]]+\|[^\]]+\]\]")
_HUB_REBUILD_MARKER = "<!-- daylog:rebuild-on-sync -->"

# Regex to parse session lines inside a hub note:  "- 2026-05-28 15:34 — [[path|label]]"
_HUB_SESSION_LINE_RE = re.compile(
    r"^- (\d{4}-\d{2}-\d{2} \d{2}:\d{2}) — \[\[([^\]|]+)(?:\|[^\]]+)?\]\]"
)


def _update_daily_tag_index(file_path: Path) -> None:
    """Aggregate all per-session Tags: lines in a daily note into a tag-index block."""
    if not file_path.exists():
        return
    text = file_path.read_text(encoding="utf-8")

    # Collect all tags from every "Tags: #..." line in the file
    all_tags: list[str] = []
    for m in _TAGS_LINE_RE.finditer(text):
        all_tags.extend(_TAG_ITEM_RE.findall(m.group(1)))

    if not all_tags:
        return

    index_block = render_daily_tag_index(all_tags)
    tag_line = index_block.split("\n", 1)[1]  # The **Tags today:** line

    if _TAG_INDEX_MARKER in text:
        # Replace the line immediately after the marker
        lines = text.splitlines(keepends=True)
        new_lines = []
        i = 0
        while i < len(lines):
            new_lines.append(lines[i])
            if lines[i].rstrip("\n") == _TAG_INDEX_MARKER:
                # Skip the old tag line (next line) and insert fresh one
                i += 1
                if i < len(lines) and lines[i].startswith("**Tags today:**"):
                    i += 1  # consume old tag line
                new_lines.append(tag_line + "\n")
                continue
            i += 1
        text = "".join(new_lines)
    else:
        # Insert after the H1 line, or at the top if no H1
        h1_match = re.search(r"^# .+$", text, re.MULTILINE)
        if h1_match:
            insert_pos = h1_match.end()
            text = text[:insert_pos] + "\n" + index_block + "\n" + text[insert_pos:]
        else:
            text = index_block + "\n" + text

    file_path.write_text(text, encoding="utf-8")


def _hub_axes_from_tags(tags: list[str]) -> list[tuple[str, str]]:
    """Extract (axis, value) pairs from tags, skipping 'session' and 'project/*'."""
    result = []
    for tag in tags:
        if tag == "session":
            continue
        if tag.startswith("project/"):
            continue
        if "/" in tag:
            axis, value = tag.split("/", 1)
            result.append((axis, value))
    return result


def _write_hub_note(
    vault_root: Path,
    axis: str,
    value: str,
    new_session: dict,
) -> None:
    """Write or update a hub note at Tags/<axis>/<value>.md.

    new_session must have: path, project, start_time, summary.
    """
    hub_path = vault_root / "Tags" / axis / f"{value}.md"
    hub_path.parent.mkdir(parents=True, exist_ok=True)

    if not hub_path.exists():
        # First write: single session
        content = render_hub_note(axis, value, [new_session])
        hub_path.write_text(content, encoding="utf-8")
        return

    existing = hub_path.read_text(encoding="utf-8")

    if _HUB_REBUILD_MARKER not in existing:
        print(
            f"warning: hub note {hub_path} has no rebuild marker — treating as user-managed, skipping",
            file=sys.stderr,
        )
        return

    # Parse existing session list from the auto-managed section
    # Find the section between the H1 heading and the marker
    h1_match = re.search(r"^# .+$", existing, re.MULTILINE)
    marker_idx = existing.index(_HUB_REBUILD_MARKER)
    section = existing[h1_match.start() if h1_match else 0 : marker_idx]

    # Collect existing sessions (by path) so we can dedup
    existing_paths: dict[str, dict] = {}
    for m in _HUB_SESSION_LINE_RE.finditer(section):
        date_str, path = m.group(1), m.group(2)
        # Parse timestamp from the date string
        try:
            dt = datetime.strptime(date_str, "%Y-%m-%d %H:%M").replace(tzinfo=timezone.utc)
        except ValueError:
            dt = datetime.now(timezone.utc)
        existing_paths[path] = {"path": path, "start_time": dt,
                                "project": "", "summary": ""}

    # Add new session if not already present
    if new_session["path"] not in existing_paths:
        existing_paths[new_session["path"]] = new_session

    # Preserve any user content after the marker
    user_content_after = existing[marker_idx + len(_HUB_REBUILD_MARKER):]

    all_sessions = list(existing_paths.values())
    new_content = render_hub_note(axis, value, all_sessions)

    # Append user content (if any non-whitespace content follows marker)
    stripped_user = user_content_after.strip()
    if stripped_user:
        new_content = new_content.rstrip("\n") + "\n" + stripped_user + "\n"

    hub_path.write_text(new_content, encoding="utf-8")


def apply_writes(writes: list[dict], vault_root: Path) -> None:
    """Apply a list of write operations to the vault filesystem."""
    daily_notes_written: set[Path] = set()

    for write in writes:
        rel_path: str = write["path"]
        mode: str = write["mode"]
        content: str = write["content"]
        target = vault_root / rel_path

        if mode == "create_or_replace":
            if not rel_path.startswith("Daily/Sessions/"):
                raise ValueError(
                    f"create_or_replace only allowed under Daily/Sessions, got: {rel_path}"
                )
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            # Write hub notes for each non-project, non-session tag
            hub_meta = write.get("hub_meta")
            if hub_meta and vault_root is not None:
                sess_path = rel_path.removesuffix(".md")
                new_session = {
                    "path": sess_path,
                    "project": hub_meta["project"],
                    "start_time": hub_meta["start_time"],
                    "summary": hub_meta["summary"],
                }
                for axis, value in _hub_axes_from_tags(hub_meta["tags"]):
                    _write_hub_note(vault_root, axis, value, new_session)

        elif mode == "append":
            target.parent.mkdir(parents=True, exist_ok=True)
            # Dedup check for daily notes and weekly notes: skip if session wikilink already present
            if _DAILY_NOTE_RE.match(rel_path) or _WEEKLY_NOTE_RE.match(rel_path):
                link_match = _SESSION_WIKILINK_RE.search(content)
                if link_match and target.exists():
                    existing = target.read_text(encoding="utf-8")
                    session_path = link_match.group(0).split("|")[0].lstrip("[[")
                    if session_path in existing:
                        print(
                            f"skipped duplicate {'daily' if _DAILY_NOTE_RE.match(rel_path) else 'weekly'}"
                            f" append for {session_path}",
                            file=sys.stderr,
                        )
                        # Still track daily note for tag-index refresh if it exists
                        if _DAILY_NOTE_RE.match(rel_path):
                            daily_notes_written.add(target)
                        continue
            with target.open("a", encoding="utf-8") as fh:
                fh.write(content)
            # Track daily notes (not Sessions/ or Weekly/) for tag-index refresh
            if _DAILY_NOTE_RE.match(rel_path):
                daily_notes_written.add(target)

        elif mode == "append_under_heading":
            heading = write.get("heading", "")
            target.parent.mkdir(parents=True, exist_ok=True)
            # Dedup check for project files: skip if session wikilink already present
            link_match = _SESSION_WIKILINK_RE.search(content)
            if link_match and target.exists():
                existing = target.read_text(encoding="utf-8")
                session_path = link_match.group(0).split("|")[0].lstrip("[[")
                if session_path in existing:
                    print(
                        f"skipped duplicate project append for {session_path}",
                        file=sys.stderr,
                    )
                    continue
            _apply_append_under_heading(target, heading, content)

        else:
            raise ValueError(f"Unknown write mode: {mode!r}")

    # After all writes, refresh tag-index for any daily notes that were appended to
    for daily_path in daily_notes_written:
        _update_daily_tag_index(daily_path)


_FRONTMATTER_TAGS_RE = re.compile(r"^tags:\s*\n((?:  - .+\n)+)", re.MULTILINE)
_FRONTMATTER_PROJECT_RE = re.compile(r"^project:\s*(.+)$", re.MULTILINE)
_FRONTMATTER_DATE_RE = re.compile(r"^date:\s*'?(\d{4}-\d{2}-\d{2})'?", re.MULTILINE)
_FRONTMATTER_TIME_RE = re.compile(r"^time:\s*'?(\d{2}:\d{2})'?", re.MULTILINE)
_SUMMARY_SECTION_RE = re.compile(r"^## Summary\s*\n(.*?)(?=^## |\Z)", re.MULTILINE | re.DOTALL)


def _parse_session_file(path: Path) -> dict | None:
    """Parse a session .md file and return hub-relevant metadata, or None on failure."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None

    # Extract frontmatter block
    fm_match = re.match(r"^---\n(.*?)\n---", text, re.DOTALL)
    if not fm_match:
        return None
    fm_text = fm_match.group(1)

    # Tags
    tags_match = _FRONTMATTER_TAGS_RE.search(fm_text)
    tags: list[str] = []
    if tags_match:
        for line in tags_match.group(1).splitlines():
            tag = line.strip().lstrip("- ").strip()
            if tag:
                tags.append(tag)

    # Project
    proj_match = _FRONTMATTER_PROJECT_RE.search(fm_text)
    project = proj_match.group(1).strip() if proj_match else path.stem

    # Date + time
    date_match = _FRONTMATTER_DATE_RE.search(fm_text)
    time_match = _FRONTMATTER_TIME_RE.search(fm_text)
    if date_match and time_match:
        try:
            start_time = datetime.strptime(
                f"{date_match.group(1)} {time_match.group(1)}", "%Y-%m-%d %H:%M"
            ).replace(tzinfo=timezone.utc)
        except ValueError:
            start_time = datetime.now(timezone.utc)
    else:
        start_time = datetime.now(timezone.utc)

    # Summary (first non-empty, non-placeholder line after ## Summary)
    summary = ""
    summary_match = _SUMMARY_SECTION_RE.search(text)
    if summary_match:
        raw = summary_match.group(1).strip()
        if raw and not raw.startswith("_(fill"):
            summary = raw

    # vault-relative path without .md, under Daily/Sessions/
    stem = path.stem
    vault_rel_path = f"Daily/Sessions/{stem}"

    return {
        "path": vault_rel_path,
        "project": project,
        "start_time": start_time,
        "summary": summary,
        "tags": tags,
    }


def rebuild_hubs(vault_root: Path) -> None:
    """Wipe Tags/ and rebuild every hub note from all session files."""
    sessions_dir = vault_root / "Daily" / "Sessions"
    if not sessions_dir.exists():
        print("No Sessions directory found — nothing to rebuild.", file=sys.stderr)
        return

    # Wipe Tags/ directory
    tags_root = vault_root / "Tags"
    if tags_root.exists():
        import shutil
        shutil.rmtree(tags_root)
    tags_root.mkdir(parents=True, exist_ok=True)

    # Walk every session file and parse metadata
    hub_map: dict[tuple[str, str], list[dict]] = {}
    session_count = 0
    for sess_file in sorted(sessions_dir.glob("*.md")):
        meta = _parse_session_file(sess_file)
        if not meta:
            continue
        session_count += 1
        for axis, value in _hub_axes_from_tags(meta["tags"]):
            key = (axis, value)
            if key not in hub_map:
                hub_map[key] = []
            hub_map[key].append({
                "path": meta["path"],
                "project": meta["project"],
                "start_time": meta["start_time"],
                "summary": meta["summary"],
            })

    # Write hub notes
    hub_count = 0
    for (axis, value), sessions in hub_map.items():
        hub_path = tags_root / axis / f"{value}.md"
        hub_path.parent.mkdir(parents=True, exist_ok=True)
        hub_path.write_text(render_hub_note(axis, value, sessions), encoding="utf-8")
        hub_count += 1

    print(f"rebuild-hubs: scanned {session_count} sessions, wrote {hub_count} hub notes")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scan", action="store_true")
    ap.add_argument("--session", type=Path)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--projects-dir", type=Path,
                    default=Path.home() / ".claude" / "projects")
    ap.add_argument("--state-dir", type=Path,
                    default=Path.home() / ".claude" / "obsidian-sync")
    ap.add_argument("--mark-processed", action="store_true",
                    help="(testing) treat the writes as if applied; update state.json")
    ap.add_argument("--apply", action="store_true",
                    help="Apply computed writes directly to the Obsidian vault filesystem")
    ap.add_argument("--vault-root", type=str, default=None,
                    help="Path to Obsidian vault root (overrides config)")
    ap.add_argument("--rebuild-hubs", action="store_true",
                    help="Wipe Tags/ and rebuild all hub notes from existing session files")
    args = ap.parse_args()

    config = load_config(args.state_dir / "config.json")
    state_path = args.state_dir / "state.json"
    pending = args.state_dir / "pending"
    if pending.exists():
        pending.unlink()

    # Resolve vault_root: CLI flag > config > default
    if args.vault_root is not None:
        vault_root = Path(args.vault_root).expanduser()
    else:
        vault_root = Path(config.get("vault_root", "~/Documents/Obsidian/notpritam")).expanduser()

    if args.rebuild_hubs:
        rebuild_hubs(vault_root)
        return

    transcripts: list[tuple[Path, Path]] = []
    if args.session:
        transcripts.append((args.session, args.session.parent))
    elif args.scan:
        if args.projects_dir.exists():
            for proj_dir in args.projects_dir.iterdir():
                if not proj_dir.is_dir():
                    continue
                for tp in proj_dir.glob("*.jsonl"):
                    transcripts.append((tp, proj_dir))

    if args.apply:
        applied = 0
        errors = 0
        scanned = 0
        skipped = 0
        for tp, pd in transcripts:
            scanned += 1
            sha = transcript_sha(tp)
            if is_processed(state_path, tp.stem, sha):
                skipped += 1
                continue
            result = process_one(tp, pd, config)
            if not result:
                continue
            try:
                apply_writes(result["writes"], vault_root)
                mark_processed(state_path, result["session_id"], sha,
                               [w["path"] for w in result["writes"]])
                n = len(result["writes"])
                print(f"applied {result['session_id']}: {n} writes")
                applied += 1
            except IOError as exc:
                print(f"error {result['session_id']}: {exc}", file=sys.stderr)
                errors += 1
        print(f"summary: scanned={scanned} applied={applied} errors={errors}")
    else:
        payload = {"scanned": 0, "skipped": 0, "writes": []}
        for tp, pd in transcripts:
            payload["scanned"] += 1
            sha = transcript_sha(tp)
            if is_processed(state_path, tp.stem, sha):
                payload["skipped"] += 1
                continue
            result = process_one(tp, pd, config)
            if not result:
                continue
            payload["writes"].extend(result["writes"])
            if args.mark_processed and not args.dry_run:
                mark_processed(state_path, result["session_id"], sha,
                               [w["path"] for w in result["writes"]])

        print(json.dumps(payload, indent=2, default=str))


if __name__ == "__main__":
    main()
