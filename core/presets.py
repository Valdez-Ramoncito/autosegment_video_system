import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from config import BASE_DIR, DEFAULT_INTERVAL, OUTPUT_PREFIX

PRESETS_FILE = BASE_DIR / "user_presets.json"

BUILTIN_PRESETS: List[Dict[str, Any]] = [
    {
        "name": "Default 30s",
        "interval": float(DEFAULT_INTERVAL),
        "start_offset": 0.0,
        "end_offset": 0.0,
        "prefix": OUTPUT_PREFIX.rstrip("_")
    },
    {
        "name": "Shorts 59s",
        "interval": 59.0,
        "start_offset": 0.0,
        "end_offset": 0.0,
        "prefix": "short"
    },
    {
        "name": "YouTube 5 min",
        "interval": 300.0,
        "start_offset": 0.0,
        "end_offset": 0.0,
        "prefix": "chapter"
    },
    {
        "name": "Lecture 10 min",
        "interval": 600.0,
        "start_offset": 0.0,
        "end_offset": 0.0,
        "prefix": "lecture"
    },
    {
        "name": "TikTok 15s",
        "interval": 15.0,
        "start_offset": 0.0,
        "end_offset": 0.0,
        "prefix": "tiktok"
    }
]


def _load_user_presets() -> List[Dict[str, Any]]:
    if not PRESETS_FILE.exists():
        return []
    try:
        with open(PRESETS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return [p for p in data if isinstance(p, dict) and p.get("name")]
    except Exception:
        pass
    return []


def _save_user_presets(presets: List[Dict[str, Any]]) -> None:
    with open(PRESETS_FILE, "w", encoding="utf-8") as f:
        json.dump(presets, f, indent=2)


def list_presets() -> List[Dict[str, Any]]:
    user = _load_user_presets()
    names = {p["name"] for p in user}
    out = list(user)
    for p in BUILTIN_PRESETS:
        if p["name"] not in names:
            out.append(dict(p))
    return out


def get_preset(name: str) -> Optional[Dict[str, Any]]:
    for p in list_presets():
        if p.get("name") == name:
            return dict(p)
    return None


def save_user_preset(
    name: str,
    interval: float,
    start_offset: float,
    end_offset: float,
    prefix: str
) -> None:
    name = (name or "").strip()
    if not name:
        raise ValueError("Preset name is required")
    if interval <= 0:
        raise ValueError("Interval must be greater than 0")
    entry = {
        "name": name,
        "interval": float(interval),
        "start_offset": float(start_offset),
        "end_offset": float(end_offset),
        "prefix": (prefix or "clip").strip() or "clip"
    }
    user = _load_user_presets()
    user = [p for p in user if p.get("name") != name]
    user.append(entry)
    _save_user_presets(user)


def delete_user_preset(name: str) -> bool:
    user = _load_user_presets()
    new_user = [p for p in user if p.get("name") != name]
    if len(new_user) == len(user):
        return False
    _save_user_presets(new_user)
    return True
