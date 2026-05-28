import json
from pathlib import Path

DEFAULT_CONFIG = {
    "vault": "default",
    "cron_interval_min": 30,
    "filter": "everything",
    "project_aliases": {},
    "include_subagents": False,
    "vault_root_paths": ["~/Documents"],
    "weekly_note_dir": "Daily/Weekly",
    "session_note_dir": "Daily/Sessions",
    "daily_note_dir": "Daily",
    "project_note_dir": "Projects",
    "vault_root": "~/Documents/Obsidian/notpritam",
}

def load_config(path: Path) -> dict:
    path = Path(path)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(DEFAULT_CONFIG, indent=2))
        return dict(DEFAULT_CONFIG)
    on_disk = json.loads(path.read_text())
    return {**DEFAULT_CONFIG, **on_disk}
