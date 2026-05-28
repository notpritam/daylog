import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

def load_state(path: Path) -> dict:
    path = Path(path)
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError:
        return {}

def mark_processed(path: Path, session_id: str, sha: str, obsidian_paths: list[str]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    state = load_state(path)
    state[session_id] = {
        "sha": sha,
        "last_processed": datetime.now(timezone.utc).isoformat(),
        "obsidian_paths": obsidian_paths,
    }
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".state-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(state, f, indent=2)
        os.replace(tmp, path)
    except Exception:
        os.unlink(tmp)
        raise

def is_processed(path: Path, session_id: str, sha: str) -> bool:
    state = load_state(path)
    entry = state.get(session_id)
    return bool(entry and entry.get("sha") == sha)

def transcript_sha(path: Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(64 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()
