# daylog

A Claude Code skill + standalone tool that mirrors every Claude session into your Obsidian vault — daily notes, project rollups, full session records, weekly one-liners — with rich multi-axis tagging. Append-only, idempotent, runs every 30 min via launchd.

## Why

Claude Code generates a lot of useful work — decisions, file edits, commits, learnings — that disappear into the transcript. `daylog` extracts the deterministic structure (files, commits, tasks, blockers) and writes it into your vault automatically, so your second brain stays in sync with what you actually did.

## What gets written

For each Claude session, `daylog` writes to four targets in your vault:

| Target                           | Format                                              | Mode               |
| -------------------------------- | --------------------------------------------------- | ------------------ |
| `Daily/YYYY-MM-DD.md`            | Appends a `## Session HH:MM — Project` block        | append + dedup     |
| `Projects/<Name>.md`             | Appends under `## Activity Log` heading             | heading-append     |
| `Daily/Sessions/<ts>-<proj>.md`  | Full record (frontmatter, sections, link-back nav) | overwrite          |
| `Daily/Weekly/YYYY-Www.md`       | One bullet per session                              | append + dedup     |

Each daily note also gets an auto-aggregated `<!-- daylog:tag-index -->` line at the top with all tags from that day's sessions — discoverable in Obsidian's tag panel.

## Tag axes (8)

Every session file's frontmatter carries:

- `session` (always)
- `project/<slug>` (one)
- `type/{decision,finding,bug,refactor,feature,docs,spike}` (zero or more)
- `status/{done,blocked}` (one)
- `tech/{typescript,python,react,go,css,docker,...}` (from file extensions + commit subjects)
- `scope/{frontend,backend,infra,docs,design,tests}` (from file paths)
- `activity/{shipping,exploration,debug,spike,refactor,planning}` (one, inferred)
- `duration/{quick,medium,deep}` (one, from session length)

## Architecture

```
~/.claude/projects/*/<session>.jsonl       Claude transcripts (read-only)
        │
        ▼
sync.py    ──┬──> transcript.py   parse JSONL
             ├──> extract.py      build SessionRecord (tags, files, blockers)
             ├──> git_info.py     commits in session window
             ├──> render.py       4 markdown targets
             ├──> state.py        sha-keyed idempotency
             └──> apply_writes    filesystem writes (with dedup guards)
        │
        ▼
~/Documents/Obsidian/<vault>/    Daily/, Projects/, Daily/Sessions/, Daily/Weekly/
```

Three trigger paths:
1. **launchd LaunchAgent** — every 30 min, `--scan --apply` (deterministic only)
2. **Claude SessionEnd hook** — fires on every session exit
3. **Manual `/daylog` slash command** — also fills LLM blanks (summary, decisions, findings) from live session context

## Install

Requires macOS, Python 3.10+, `uv`, and Obsidian.

```bash
# 1. Clone into ~/.claude/skills/
git clone git@github.com:notpritam/daylog.git ~/.claude/skills/daylog

# 2. Set up the skill venv
cd ~/.claude/skills/daylog
uv venv .venv
uv pip install --python .venv/bin/python pytest

# 3. Verify
.venv/bin/pytest tests/                  # expect 40 passing

# 4. Manual one-shot sync
.venv/bin/python sync.py --scan --apply

# 5. Wire up launchd (edit the plist's vault path first)
cp install/com.user.daylog.plist ~/Library/LaunchAgents/
launchctl load ~/Library/LaunchAgents/com.user.daylog.plist
```

The bundled `install/` directory has a sample launchd plist, hook script, and control script you can adapt.

## Configuration

`~/.claude/daylog/config.json` (created with defaults on first run):

```json
{
  "vault_root": "~/Documents/Obsidian/<your-vault>",
  "project_aliases": { "Documents": "Personal" },
  "daily_note_dir": "Daily",
  "session_note_dir": "Daily/Sessions",
  "weekly_note_dir": "Daily/Weekly",
  "project_note_dir": "Projects"
}
```

Override per-invocation with `--vault-root <path>`.

## CLI

```bash
sync.py                            # print JSON preview of writes for the most-recent session
sync.py --scan --apply             # scan all transcripts, write to vault
sync.py --session <path> --apply   # process one specific transcript
sync.py --scan --dry-run           # preview, no writes
```

Idempotent — re-runs print `applied=0` and don't touch the vault.

## Tests

```bash
.venv/bin/pytest tests/
```

40 tests covering: config defaults, transcript parsing, git info, atomic state writes, session record extraction (8 tag axes), markdown renderers, sync orchestrator (apply mode, dedup guards, tag-index aggregation).

## License

MIT
