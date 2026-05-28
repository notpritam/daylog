import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from config import load_config, DEFAULT_CONFIG

def test_load_config_creates_defaults_when_missing(tmp_path):
    cfg_path = tmp_path / "config.json"
    cfg = load_config(cfg_path)
    assert cfg == DEFAULT_CONFIG
    assert cfg_path.exists()
    on_disk = json.loads(cfg_path.read_text())
    assert on_disk == DEFAULT_CONFIG

def test_load_config_merges_user_overrides(tmp_path):
    cfg_path = tmp_path / "config.json"
    cfg_path.write_text(json.dumps({"cron_interval_min": 15}))
    cfg = load_config(cfg_path)
    assert cfg["cron_interval_min"] == 15
    assert cfg["filter"] == DEFAULT_CONFIG["filter"]
