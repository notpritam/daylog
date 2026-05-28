from datetime import datetime, timezone
from extract import SessionRecord

def _slug(name: str) -> str:
    return name.lower().replace(" ", "-")

def session_filename(rec: SessionRecord) -> str:
    t = rec.start_time
    return f"Daily/Sessions/{t:%Y-%m-%d-%H%M}-{_slug(rec.project_name)}.md"

def daily_filename(rec: SessionRecord) -> str:
    return f"Daily/{rec.start_time:%Y-%m-%d}.md"

def week_of(d: datetime) -> str:
    iso = d.isocalendar()
    return f"{iso[0]}-W{iso[1]:02d}"

def weekly_filename(rec: SessionRecord) -> str:
    return f"Daily/Weekly/{week_of(rec.start_time)}.md"

def _frontmatter(rec: SessionRecord) -> str:
    lines = ["---", "tags:"]
    for tag in rec.tags:
        lines.append(f"  - {tag}")
    lines.append(f"date: '{rec.start_time:%Y-%m-%d}'")
    lines.append(f"time: '{rec.start_time:%H:%M}'")
    lines.append(f"project: {rec.project_name}")
    lines.append(f"cwd: {rec.cwd}")
    lines.append(f"session_id: {rec.session_id}")
    if rec.start_time and rec.end_time:
        dur = int((rec.end_time - rec.start_time).total_seconds() // 60)
        lines.append(f"duration_min: {dur}")
    lines.append("---")
    return "\n".join(lines)

def render_related_section(tags: list[str]) -> str:
    """Emit a ## Related section with wikilinks to hub notes for each tag.

    Skips the bare 'session' tag and any 'project/*' tags — those are
    handled elsewhere.
    """
    hub_parts = []
    for tag in tags:
        if tag == "session":
            continue
        if tag.startswith("project/"):
            continue
        # tag is like "tech/typescript" → axis=tech, value=typescript
        hub_parts.append(f"`#{tag}` [[Tags/{tag}]]")
    if not hub_parts:
        return ""
    return "## Related\n\n" + " · ".join(hub_parts)


def render_hub_note(axis: str, value: str, sessions: list[dict]) -> str:
    """Render a hub note for Tags/<axis>/<value>.md.

    Each session dict must have:
      - path: vault-relative path WITHOUT .md, e.g. Daily/Sessions/2026-05-28-1534-forge
      - project: project name string
      - start_time: datetime (timezone-aware)
      - summary: str (may be empty)
    Sessions are sorted newest first.
    """
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")
    sorted_sessions = sorted(sessions, key=lambda s: s["start_time"], reverse=True)

    fm_lines = [
        "---",
        "tags:",
        "  - hub",
        f"  - hub/{axis}",
        f"date_built: '{now_iso}'",
        "---",
    ]
    fm = "\n".join(fm_lines)

    header_lines = [
        f"# {axis}/{value}",
        "",
        f"Auto-generated index of every session tagged `#{axis}/{value}`.",
        "",
        f"## Sessions ({len(sorted_sessions)})",
        "",
    ]

    session_lines = []
    for s in sorted_sessions:
        dt = s["start_time"]
        date_str = dt.strftime("%Y-%m-%d %H:%M")
        summary = (s.get("summary") or "").strip()
        # Skip placeholder text
        if summary.startswith("_(fill"):
            summary = ""
        project = s.get("project", "")
        if summary:
            label = f"{project} — {summary}"
        else:
            label = project
        path = s["path"]
        session_lines.append(f"- {date_str} — [[{path}|{label}]]")

    parts = [fm, ""] + header_lines + session_lines + ["", "<!-- daylog:rebuild-on-sync -->"]
    return "\n".join(parts) + "\n"


def render_session_file(rec: SessionRecord) -> str:
    fm = _frontmatter(rec)
    proj_link = f"[[Projects/{rec.project_name}|→ Project]]"
    parts = [
        fm,
        f"# {rec.project_name} — {rec.start_time:%Y-%m-%d %H:%M}",
        "",
        proj_link,
        "",
        "## Summary",
        rec.summary or "_(fill from session context)_",
        "",
        "## Tasks Done",
    ]
    if rec.tasks_done:
        parts.extend(f"- [x] {t}" for t in rec.tasks_done)
    else:
        parts.append("- _(none)_")
    parts.append("")
    parts.append("## Decisions")
    if rec.decisions:
        for d in rec.decisions:
            parts.append(f"### {d['title']}")
            parts.append(f"**Why:** {d.get('why', '')}")
            parts.append(f"**How to apply:** {d.get('how', '')}")
            parts.append("")
    else:
        parts.append("_(none)_")
        parts.append("")
    parts.append("## Findings / Gotchas")
    if rec.findings:
        parts.extend(f"- {f}" for f in rec.findings)
    else:
        parts.append("_(none)_")
    parts.append("")
    parts.append("## Files Changed")
    if rec.files_changed:
        parts.extend(f"- `{f}`" for f in rec.files_changed)
    else:
        parts.append("_(none)_")
    parts.append("")
    parts.append("## Commits")
    if rec.commits:
        for c in rec.commits:
            parts.append(f"- `[{rec.project_name}] {c['subject']}` — {c['sha'][:7]}")
    else:
        parts.append("_(none)_")
    parts.append("")
    parts.append("## Blockers / Carry-forward")
    if rec.blockers:
        parts.extend(f"- {b}" for b in rec.blockers)
    else:
        parts.append("_(none)_")
    parts.append("")
    related = render_related_section(rec.tags)
    if related:
        parts.append(related)
    return "\n".join(parts) + "\n"

def render_daily_block(rec: SessionRecord) -> str:
    sess_path = session_filename(rec).removesuffix(".md")
    parts = [
        f"## Session {rec.start_time:%H:%M} — {rec.project_name}",
        "",
        f"> [[{sess_path}|Full record]]",
        "",
        f"**Did:** {rec.summary or '_(see full record)_'}",
    ]
    if rec.decisions:
        parts.append(f"**Decided:** {rec.decisions[0]['title']}")
    if rec.findings:
        parts.append(f"**Found:** {rec.findings[0]}")
    if rec.blockers:
        parts.append(f"**Carry:** {rec.blockers[0]}")
    parts.append("")
    parts.append("Tags: " + " ".join(f"#{t}" for t in rec.tags))
    return "\n".join(parts) + "\n"

def render_project_block(rec: SessionRecord) -> str:
    sess_path = session_filename(rec).removesuffix(".md")
    lines = [
        f"### {rec.start_time:%Y-%m-%d %H:%M} — [[{sess_path}|session]]",
    ]
    if rec.summary:
        lines.append(f"- {rec.summary}")
    for d in rec.decisions[:2]:
        lines.append(f"- Decided: {d['title']}")
    if rec.files_changed:
        lines.append(f"- Files: {', '.join(f'`{f}`' for f in rec.files_changed[:4])}"
                     + (" (+more)" if len(rec.files_changed) > 4 else ""))
    if rec.commits:
        lines.append(f"- Commits: {len(rec.commits)}")
    return "\n".join(lines) + "\n"

def render_weekly_line(rec: SessionRecord) -> str:
    sess_path = session_filename(rec).removesuffix(".md")
    one = rec.summary or (rec.decisions[0]["title"] if rec.decisions else "session")
    return f"- `{rec.start_time:%Y-%m-%d %H:%M}` **{rec.project_name}** — {one}. [[{sess_path}|→]]"


def render_daily_tag_index(tags: list[str]) -> str:
    """Emit a deduped, sorted tag index block for a daily note.

    The output contains two lines:
        <!-- daylog:tag-index -->
        **Tags today:** #tag-a · #tag-b · ...
    """
    unique_sorted = sorted(set(tags))
    tag_str = " · ".join(f"#{t}" for t in unique_sorted)
    return f"<!-- daylog:tag-index -->\n**Tags today:** {tag_str}"
