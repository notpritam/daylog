#!/usr/bin/env python3
"""De-duplicate entries in Daily, Weekly, and Projects vault files.

Daily notes  (Daily/YYYY-MM-DD.md)   — block-based, key = [[...|Full record]]
Weekly notes (Daily/Weekly/YYYY-W##.md) — line-based, key = [[...|→]]
Project notes (Projects/*.md)        — line-based, key = [[...|session]]
"""
import re
import sys
from pathlib import Path

VAULT = Path.home() / "Documents" / "Obsidian" / "notpritam"

# ── Daily: block-based ────────────────────────────────────────────────────────

SESSION_HEADER = re.compile(r"^## Session \d{2}:\d{2} — .+$", re.MULTILINE)
WIKILINK_FULL = re.compile(r"\[\[Daily/Sessions/[^|\]]+\|Full record\]\]")


def _split_session_blocks(text: str) -> list[tuple[str, str]]:
    """Return (dedup_key, block_text) pairs. Non-session preamble uses key=''."""
    parts: list[tuple[str, str]] = []
    headers = list(SESSION_HEADER.finditer(text))
    if not headers:
        return [("", text)]
    if headers[0].start() > 0:
        parts.append(("", text[: headers[0].start()]))
    for i, m in enumerate(headers):
        end = headers[i + 1].start() if i + 1 < len(headers) else len(text)
        block = text[m.start() : end]
        link_match = WIKILINK_FULL.search(block)
        key = link_match.group(0) if link_match else m.group(0)
        parts.append((key, block))
    return parts


def _dedupe_blocks(text: str) -> tuple[str, int]:
    parts = _split_session_blocks(text)
    seen: set[str] = set()
    out: list[str] = []
    removed = 0
    for key, block in parts:
        if key == "":
            out.append(block)
            continue
        if key in seen:
            removed += 1
            continue
        seen.add(key)
        out.append(block)
    return "".join(out), removed


# ── Line-based (Weekly + Projects) ───────────────────────────────────────────

def _dedupe_lines(text: str, key_pattern: re.Pattern) -> tuple[str, int]:
    """Remove duplicate lines whose dedup key matches key_pattern.

    A line is kept if it either:
    - contains no key match (always kept), or
    - contains a key match that hasn't been seen yet.
    """
    lines = text.splitlines(keepends=True)
    seen: set[str] = set()
    out: list[str] = []
    removed = 0
    for line in lines:
        m = key_pattern.search(line)
        if m is None:
            out.append(line)
            continue
        key = m.group(0)
        if key in seen:
            removed += 1
            continue
        seen.add(key)
        out.append(line)
    return "".join(out), removed


WIKILINK_ARROW = re.compile(r"\[\[Daily/Sessions/[^|\]]+\|→\]\]")
WIKILINK_SESSION = re.compile(r"\[\[Daily/Sessions/[^|\]]+\|session\]\]")


# ── Category runners ──────────────────────────────────────────────────────────

def _process_category(
    label: str,
    files: list[Path],
    dedupe_fn,
) -> int:
    total = 0
    for f in sorted(files):
        original = f.read_text(encoding="utf-8")
        new, removed = dedupe_fn(original)
        if removed > 0:
            f.write_text(new, encoding="utf-8")
            print(f"  {label}/{f.name}: removed {removed} duplicate entries")
            total += removed
    return total


def main() -> None:
    grand_total = 0

    # Daily: YYYY-MM-DD.md files directly under Daily/ (not Sessions/ or Weekly/)
    daily_files = [
        f for f in (VAULT / "Daily").glob("2*.md")
        if f.parent.name not in ("Sessions", "Weekly", "Templates")
    ]
    grand_total += _process_category(
        "Daily",
        daily_files,
        _dedupe_blocks,
    )

    # Weekly: Daily/Weekly/YYYY-W##.md
    weekly_files = list((VAULT / "Daily" / "Weekly").glob("*.md"))
    grand_total += _process_category(
        "Daily/Weekly",
        weekly_files,
        lambda text: _dedupe_lines(text, WIKILINK_ARROW),
    )

    # Projects: Projects/*.md
    projects_dir = VAULT / "Projects"
    project_files: list[Path] = []
    if projects_dir.exists():
        project_files = [f for f in projects_dir.glob("*.md") if f.is_file()]
    grand_total += _process_category(
        "Projects",
        project_files,
        lambda text: _dedupe_lines(text, WIKILINK_SESSION),
    )

    print(f"Total duplicates removed: {grand_total}")


if __name__ == "__main__":
    main()
