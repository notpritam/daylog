import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional


@dataclass
class ToolUse:
    name: str
    input: dict
    id: str = ""


@dataclass
class ToolResult:
    tool_use_id: str
    content: Any
    is_error: bool = False


@dataclass
class Event:
    role: str
    timestamp: Optional[datetime]
    text: str = ""
    tool_uses: list[ToolUse] = field(default_factory=list)
    tool_results: list[ToolResult] = field(default_factory=list)
    raw: dict = field(default_factory=dict)


def _parse_ts(s: Optional[str]) -> Optional[datetime]:
    if not s:
        return None
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def parse_transcript(path: Path) -> list[Event]:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(path)
    events: list[Event] = []
    with path.open() as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            msg = rec.get("message")
            if not msg:
                # envelope/metadata line — skip
                continue
            role = msg.get("role") or rec.get("type") or "unknown"
            ts = _parse_ts(rec.get("timestamp") or msg.get("timestamp"))
            ev = Event(role=role, timestamp=ts, raw=rec)
            content = msg.get("content")
            if isinstance(content, str):
                ev.text = content
            elif isinstance(content, list):
                for part in content:
                    if not isinstance(part, dict):
                        continue
                    t = part.get("type")
                    if t == "text":
                        ev.text += part.get("text", "")
                    elif t == "tool_use":
                        ev.tool_uses.append(ToolUse(
                            name=part.get("name", ""),
                            input=part.get("input", {}),
                            id=part.get("id", ""),
                        ))
                    elif t == "tool_result":
                        ev.tool_results.append(ToolResult(
                            tool_use_id=part.get("tool_use_id", ""),
                            content=part.get("content"),
                            is_error=bool(part.get("is_error")),
                        ))
            events.append(ev)
    return events
