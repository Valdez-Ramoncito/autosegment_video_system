import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Set


MANIFEST_VERSION = 1


def build_manifest(
    source_video: Optional[Path],
    interval: float,
    start_offset: float,
    end_offset: float,
    prefix: str,
    clips: List[Path],
    selected_set: Set[Path],
    disabled_tracks: Dict[str, Set[int]]
) -> Dict[str, Any]:
    clip_entries = []
    for c in clips:
        clip_entries.append({
            "path": str(c.resolve()) if c.exists() else str(c),
            "name": c.name
        })
    selected = []
    for c in clips:
        if c in selected_set:
            selected.append(str(c.resolve()) if c.exists() else str(c))
    disabled: Dict[str, List[int]] = {}
    for key, idxs in disabled_tracks.items():
        disabled[key] = sorted(int(i) for i in idxs)
    return {
        "version": MANIFEST_VERSION,
        "source_video": str(source_video.resolve()) if source_video and source_video.exists() else (
            str(source_video) if source_video else ""
        ),
        "settings": {
            "interval": float(interval),
            "start_offset": float(start_offset),
            "end_offset": float(end_offset),
            "prefix": prefix or "clip"
        },
        "clips": clip_entries,
        "selected_clips": selected,
        "disabled_tracks": disabled
    }


def save_manifest(data: Dict[str, Any], path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def load_manifest(path: Path) -> Dict[str, Any]:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Manifest not found: {path}")
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict):
        raise ValueError("Invalid manifest: root must be an object")
    version = data.get("version", 0)
    if version > MANIFEST_VERSION:
        raise ValueError(f"Unsupported manifest version: {version}")
    return data


def apply_manifest(data: Dict[str, Any]) -> Dict[str, Any]:
    settings = data.get("settings") or {}
    source_raw = data.get("source_video") or ""
    source = Path(source_raw) if source_raw else None
    if source and not source.exists():
        source = None

    clips: List[Path] = []
    for entry in data.get("clips") or []:
        if isinstance(entry, dict):
            raw = entry.get("path") or ""
        else:
            raw = str(entry)
        if not raw:
            continue
        p = Path(raw)
        if p.exists():
            clips.append(p)

    selected_set: Set[Path] = set()
    selected_raw = data.get("selected_clips") or []
    clip_by_str = {str(c.resolve()): c for c in clips}
    clip_by_name = {c.name: c for c in clips}
    for raw in selected_raw:
        p = Path(raw)
        if p.exists() and p in clips:
            selected_set.add(p)
            continue
        key = str(p.resolve()) if p.exists() else str(p)
        if key in clip_by_str:
            selected_set.add(clip_by_str[key])
            continue
        if p.name in clip_by_name:
            selected_set.add(clip_by_name[p.name])

    if not selected_set and clips:
        selected_set = set(clips)

    disabled_tracks: Dict[str, Set[int]] = {}
    for key, idxs in (data.get("disabled_tracks") or {}).items():
        try:
            disabled_tracks[str(key)] = {int(i) for i in idxs}
        except Exception:
            continue

    return {
        "source_video": source,
        "interval": float(settings.get("interval", 30)),
        "start_offset": float(settings.get("start_offset", 0)),
        "end_offset": float(settings.get("end_offset", 0)),
        "prefix": str(settings.get("prefix") or "clip"),
        "clips": clips,
        "selected_set": selected_set,
        "disabled_tracks": disabled_tracks,
        "missing_source": bool(source_raw) and source is None,
        "missing_clip_count": max(0, len(data.get("clips") or []) - len(clips))
    }
