import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

# ---------------------------------------------------------------------------
# Extension → tech tag map
# ---------------------------------------------------------------------------
_EXT_TO_TECH: dict[str, str] = {
    ".ts": "tech/typescript",
    ".tsx": "tech/typescript",
    ".js": "tech/javascript",
    ".jsx": "tech/javascript",
    ".mjs": "tech/javascript",
    ".py": "tech/python",
    ".go": "tech/go",
    ".rs": "tech/rust",
    ".swift": "tech/swift",
    ".java": "tech/java",
    ".kt": "tech/kotlin",
    ".css": "tech/css",
    ".scss": "tech/css",
    ".html": "tech/html",
    ".md": "tech/markdown",
    ".yml": "tech/yaml",
    ".yaml": "tech/yaml",
    ".json": "tech/json",
    ".sh": "tech/shell",
    ".bash": "tech/shell",
    ".sql": "tech/sql",
    ".dockerfile": "tech/docker",
}

# Keywords in commit subjects → tech tags
_COMMIT_TECH_KEYWORDS: list[tuple[str, str]] = [
    ("react", "tech/react"),
    ("next", "tech/nextjs"),
    ("vue", "tech/vue"),
    ("svelte", "tech/svelte"),
    ("tailwind", "tech/tailwind"),
    ("prisma", "tech/prisma"),
    ("postgres", "tech/postgres"),
    ("redis", "tech/redis"),
]

@dataclass
class SessionRecord:
    session_id: str
    cwd: Path
    project_name: str
    start_time: Optional[object]
    end_time: Optional[object]
    summary: str = ""
    tasks_done: list[str] = field(default_factory=list)
    decisions: list[dict] = field(default_factory=list)  # {title, why, how}
    findings: list[str] = field(default_factory=list)
    files_changed: list[str] = field(default_factory=list)
    commits: list[dict] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)
    types: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)

BLOCKER_PAT = re.compile(r"(?i)(?:todo later|carry forward|blocked on|left for tomorrow)[:\-]?\s*(.+)")

FILE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}

def build_session_record(*, session_id, cwd: Path, events, project_name, commits) -> SessionRecord:
    files = []
    for ev in events:
        for tu in ev.tool_uses:
            if tu.name in FILE_TOOLS:
                fp = tu.input.get("file_path") or tu.input.get("notebook_path")
                if fp and fp not in files:
                    files.append(fp)
    blockers = []
    for ev in events:
        for m in BLOCKER_PAT.finditer(ev.text or ""):
            blockers.append(m.group(1).strip())
    start = events[0].timestamp if events else None
    end = events[-1].timestamp if events else None
    types = _infer_types(events, commits)
    tech = _infer_tech(files, commits)
    scope = _infer_scope(files, commits)
    activity = _infer_activity(events, commits, blockers)
    duration = _infer_duration(start, end)
    rec = SessionRecord(
        session_id=session_id, cwd=cwd, project_name=project_name,
        start_time=start, end_time=end,
        files_changed=files, commits=commits, blockers=blockers, types=types,
    )
    rec.tags = infer_tags(project_name, types, blockers,
                          tech=tech, scope=scope, activity=activity, duration=duration)
    return rec

def _infer_tech(files: list[str], commits: list[dict]) -> list[str]:
    """Infer tech/* tags from file extensions and commit subjects."""
    tags: set[str] = set()
    for fp in files:
        p = Path(fp)
        # Special case for Dockerfile (no extension)
        if p.name == "Dockerfile" or p.suffix.lower() == ".dockerfile":
            tags.add("tech/docker")
            continue
        ext = p.suffix.lower()
        if ext in _EXT_TO_TECH:
            tags.add(_EXT_TO_TECH[ext])
    commit_text = " ".join(c.get("subject", "").lower() for c in commits)
    for keyword, tag in _COMMIT_TECH_KEYWORDS:
        if keyword in commit_text:
            tags.add(tag)
    return sorted(tags)


def _infer_scope(files: list[str], commits: list[dict]) -> list[str]:
    """Infer scope/* tags from file paths and commit subjects."""
    tags: set[str] = set()
    for fp in files:
        fp_lower = fp.lower()
        p = Path(fp)
        ext = p.suffix.lower()
        name = p.name.lower()
        # frontend
        if any(seg in fp_lower for seg in ("components/", "pages/", "/app/", "src/ui/")):
            tags.add("scope/frontend")
        if ext in (".tsx", ".css", ".html", ".scss"):
            tags.add("scope/frontend")
        # backend
        if any(seg in fp_lower for seg in ("api/", "server/", "backend/", "routes/", "controllers/")):
            tags.add("scope/backend")
        if ext == ".py" and not any(seg in fp_lower for seg in ("tests/", "test/", "__tests__")):
            tags.add("scope/backend")
        # infra
        if name in ("dockerfile",) or any(seg in fp_lower for seg in (
            ".github/", "terraform/", "k8s/", "helm/", "tiltfile", "docker-compose"
        )):
            tags.add("scope/infra")
        # docs
        if any(seg in fp_lower for seg in ("docs/",)) or name in ("readme",) or ext == ".md":
            tags.add("scope/docs")
        # design
        if any(seg in fp_lower for seg in ("design/", "figma/")) or ext == ".fig":
            tags.add("scope/design")
        # tests
        if any(seg in fp_lower for seg in ("tests/", "test/", "__tests__")):
            tags.add("scope/tests")
        if name.endswith("_test.py") or fp_lower.endswith(".test.ts") or fp_lower.endswith(".spec.ts"):
            tags.add("scope/tests")
    # Commit prefix → infra
    commit_subjects = [c.get("subject", "") for c in commits]
    for subj in commit_subjects:
        if re.match(r"^(chore|ci|build):", subj, re.IGNORECASE):
            tags.add("scope/infra")
    return sorted(tags)


def _infer_activity(events, commits: list[dict], blockers: list[str]) -> str:
    """Infer the single dominant activity/* tag."""
    # Collect all text
    all_text = " ".join((ev.text or "").lower() for ev in events)
    for c in commits:
        all_text += " " + c.get("subject", "").lower()
    # Count edits
    edit_count = sum(
        1 for ev in events for tu in ev.tool_uses
        if tu.name in FILE_TOOLS
    )
    # debug: blockers or "bug"/"fix" in text
    if blockers or "bug" in all_text or "fix" in all_text:
        return "activity/debug"
    # spike
    if any(kw in all_text for kw in ("spike", "experiment", "prototype", "poc")):
        return "activity/spike"
    # refactor
    if "refactor" in all_text:
        return "activity/refactor"
    # shipping: many edits + commits
    if edit_count > 5 and len(commits) > 0:
        return "activity/shipping"
    # planning: task/spec/plan files + heavy text discussion
    plan_keywords = ("taskcreat", "spec", "plan", "planning")
    if any(kw in all_text for kw in plan_keywords) and edit_count == 0:
        return "activity/planning"
    # exploration: many reads, few edits
    return "activity/exploration"


def _infer_duration(start, end) -> Optional[str]:
    """Infer duration/* tag from start/end timestamps. Returns None for single-event sessions."""
    if not start or not end:
        return None
    delta_minutes = (end - start).total_seconds() / 60.0
    if delta_minutes == 0:
        return None
    if delta_minutes < 10:
        return "duration/quick"
    if delta_minutes <= 60:
        return "duration/medium"
    return "duration/deep"


def _infer_types(events, commits) -> list[str]:
    types = set()
    text = " ".join((ev.text or "") for ev in events).lower()
    for c in commits:
        text += " " + c.get("subject", "").lower()
    if any(k in text for k in ("decided", "decision:", "we chose", "we'll use")):
        types.add("decision")
    if any(k in text for k in ("found that", "turns out", "gotcha", "surprise")):
        types.add("finding")
    if any(k in text for k in ("fix:", "bug:", "fixes ", "regression")):
        types.add("bug")
    if any(k in text for k in ("refactor:",)):
        types.add("refactor")
    if any(k in text for k in ("feat:", "feature:")):
        types.add("feature")
    if any(k in text for k in ("docs:", "readme")):
        types.add("docs")
    if any(k in text for k in ("spike", "experiment", "prototype")):
        types.add("spike")
    return sorted(types)

def infer_tags(
    project_name: str,
    types: list[str],
    blockers: list[str],
    *,
    tech: Optional[list[str]] = None,
    scope: Optional[list[str]] = None,
    activity: Optional[str] = None,
    duration: Optional[str] = None,
) -> list[str]:
    tags = ["session", f"project/{project_name.lower().replace(' ', '-')}"]
    for t in types:
        tags.append(f"type/{t}")
    if blockers:
        tags.append("status/blocked")
    else:
        tags.append("status/done")
    if tech:
        tags.extend(tech)
    if scope:
        tags.extend(scope)
    if activity:
        tags.append(activity)
    if duration:
        tags.append(duration)
    return tags
