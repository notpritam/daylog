---
name: daylog
description: Mirror the current/recent Claude session into the Obsidian vault — daily note, project rollup, full session record, weekly one-liner. Multi-axis tags. Append-only, never overwrites. Works from any cwd. Modes: live (no args fills LLM blanks from session context), --scan (process new transcripts), --session <path>, --dry-run.
---

# daylog

Sync this session (or recent sessions) into the Obsidian vault at `~/Documents/Obsidian/notpritam/`.

## When to invoke

- User typed `/daylog` (any args)
- launchd LaunchAgent fires `--scan --apply` every 30 min (no LLM, fills deterministic fields only)
- SessionEnd hook runs `--scan --mark-processed` (no LLM)

## Files & locations

- Skill: `~/.claude/skills/daylog/`
- Orchestrator: `~/.claude/skills/daylog/sync.py` (use the skill venv python: `~/.claude/skills/daylog/.venv/bin/python`)
- State: `~/.claude/daylog/state.json` + `log.txt`
- LaunchAgent: `~/Library/LaunchAgents/com.notpritamm.daylog.plist` (every 1800s)
- Hook: `~/.claude/hooks/daylog-pending.sh`
- Spec: `~/.claude/specs/2026-05-28-update-obsidian-design.md`

## Steps when user invokes you

1. **Determine mode** from args:
   - No args → live mode (you have session context to fill LLM blanks)
   - `--scan` → scan all transcripts, sync new ones
   - `--session <path>` → process a specific .jsonl
   - `--dry-run` → preview only, no writes

2. **Run the orchestrator** to compute and apply writes:

```bash
~/.claude/skills/daylog/.venv/bin/python ~/.claude/skills/daylog/sync.py <args> --apply
```

For live mode without an explicit session path, fall back to `--scan --apply`. The `--apply` flag writes directly to the vault filesystem — no MCP needed for the mechanical writes.

3. **Read the output.** With `--apply`:
   - Prints one line per applied session: `applied <session_id>: N writes`
   - Final summary: `summary: scanned=N applied=M errors=K`

   Without `--apply`: prints JSON payload describing writes.

4. **Fill the LLM-judgment blanks** (live mode only). The deterministic markdown is now in the vault, but it has these placeholders in the session record file (`Daily/Sessions/<date>-<time>-<project>.md`):
   - `## Summary` → `_(fill from session context)_`
   - `## Decisions` → `_(none)_` (or partial)
   - `## Findings / Gotchas` → `_(none)_` (or partial)
   - `## Tasks Done` may be `- _(none)_` if no TaskUpdate calls happened

   Use the Obsidian MCP `obsidian_get_file_contents` to read the session file, then write the updated content back using the MCP write/patch tools. Replace the placeholder text with:
   - **Summary:** one prose paragraph of what happened
   - **Decisions:** `### Title` + `**Why:**` + `**How to apply:**` per decision worth recording (architecture choices, library picks, approach changes — not every micro-choice)
   - **Findings / Gotchas:** debugging discoveries, surprising behaviors, things to remember

   Skip this step in `--scan` mode unless the user explicitly asked for it. Scan mode is for historical/cron use; live mode is where you have the context to fill blanks.

5. **Report back** in one line: "Synced N writes for this session to `<vault-relative-paths>`. Live blanks filled." Don't dump the file content.

## Safety rules

- Always pass `--apply` when the user wants writes. Without it, the script only prints JSON.
- Never overwrite files outside `Daily/Sessions/`. The orchestrator enforces this with a `ValueError`, but be aware.
- Idempotent: re-running prints `applied=0`. Don't worry, just report.
- On MCP errors when filling blanks, leave the placeholders and report the error. Don't break the existing file.

## Config

`~/.claude/daylog/config.json` — defaults written on first run. Keys:
- `vault_root` — vault path (default `~/Documents/Obsidian/notpritam`)
- `project_aliases` — `{ "cwd_basename": "Vault Project Name" }`. Useful: `"Documents": "Personal"` since many ad-hoc sessions launch from `~/Documents`
- `daily_note_dir`, `session_note_dir`, `weekly_note_dir`, `project_note_dir` — vault-relative paths if you reorganize

## Tagging axes (auto-applied)

Frontmatter on every session file:
- `session` (always)
- `project/<slugified-name>` (always exactly one)
- `type/...` — zero or more of: `decision`, `finding`, `bug`, `refactor`, `feature`, `docs`, `spike` (inferred from text + commit subjects)
- `status/done` (default) or `status/blocked` (if any blockers detected)

## Common invocations

- `/daylog` — sync this session + fill blanks via LLM
- `/daylog --dry-run` — preview JSON payload, no writes
- `/daylog --scan` — sync any other unsynced sessions, no LLM fills
- `/daylog --session /path/to/transcript.jsonl` — sync one specific transcript
