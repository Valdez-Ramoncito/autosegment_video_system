import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from config import BASE_DIR

RULES_FILE = BASE_DIR / "user_batch_rules.json"


def _load_raw() -> List[Dict[str, Any]]:
    if not RULES_FILE.exists():
        return []
    try:
        with open(RULES_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return [r for r in data if isinstance(r, dict) and r.get("name")]
    except Exception:
        pass
    return []


def _save_raw(rules: List[Dict[str, Any]]) -> None:
    with open(RULES_FILE, "w", encoding="utf-8") as f:
        json.dump(rules, f, indent=2)


def list_rules() -> List[Dict[str, Any]]:
    return _load_raw()


def get_rule(name: str) -> Optional[Dict[str, Any]]:
    for r in _load_raw():
        if r.get("name") == name:
            return dict(r)
    return None


def delete_rule(name: str) -> bool:
    rules = _load_raw()
    new_rules = [r for r in rules if r.get("name") != name]
    if len(new_rules) == len(rules):
        return False
    _save_raw(new_rules)
    return True


def save_rule_from_tracks(
    name: str,
    tracks: List[dict],
    disabled_indexes: Set[int]
) -> None:
    name = (name or "").strip()
    if not name:
        raise ValueError("Rule name is required")
    conditions = []
    for t in tracks:
        if t.get("type") not in ("audio", "subtitle"):
            continue
        if t.get("index") not in disabled_indexes:
            continue
        conditions.append({
            "type": t.get("type") or "",
            "codec": (t.get("codec") or "").lower(),
            "language": (t.get("language") or "").lower(),
            "title": (t.get("title") or "").lower()
        })
    if not conditions:
        raise ValueError("No disabled tracks to save. Toggle some tracks Off first.")
    entry = {"name": name, "disable": conditions}
    rules = [r for r in _load_raw() if r.get("name") != name]
    rules.append(entry)
    _save_raw(rules)


def _track_matches(track: dict, condition: Dict[str, Any]) -> bool:
    if (track.get("type") or "") != (condition.get("type") or ""):
        return False
    lang = (track.get("language") or "").lower()
    title = (track.get("title") or "").lower()
    codec = (track.get("codec") or "").lower()
    c_lang = (condition.get("language") or "").lower()
    c_title = (condition.get("title") or "").lower()
    c_codec = (condition.get("codec") or "").lower()
    if c_lang and lang != c_lang:
        return False
    if c_codec and codec != c_codec:
        return False
    if c_title and c_title not in title and title != c_title:
        return False
    return True


def match_disabled_indexes(tracks: List[dict], rule: Dict[str, Any]) -> Set[int]:
    conditions = rule.get("disable") or []
    matched: Set[int] = set()
    for t in tracks:
        if t.get("type") not in ("audio", "subtitle"):
            continue
        for cond in conditions:
            if _track_matches(t, cond):
                idx = t.get("index")
                if idx is not None:
                    matched.add(int(idx))
                break
    return matched
