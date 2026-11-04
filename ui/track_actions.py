import shutil
import time
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from core.track_tools import remux_without_tracks
from utils.file_utils import create_session_dir


def source_key(path: Path) -> str:
    if not path:
        return ""
    return str(path.resolve())


def disabled_for(disabled_tracks: Dict[str, Set[int]], path: Path) -> Set[int]:
    key = source_key(path)
    if key not in disabled_tracks:
        disabled_tracks[key] = set()
    return disabled_tracks[key]


def export_with_track_settings(
    source: Path,
    dest: Path,
    disabled_tracks: Dict[str, Set[int]]
) -> None:
    disabled = disabled_for(disabled_tracks, source)
    if not disabled:
        shutil.copy2(source, dest)
        return
    remux_without_tracks(source, set(disabled), dest)


def build_preview_file(
    source: Path,
    disabled_tracks: Dict[str, Set[int]],
    session_dir: Optional[Path]
) -> Path:
    disabled = disabled_for(disabled_tracks, source)
    if not disabled:
        return source
    preview_dir = session_dir if session_dir else create_session_dir()
    preview_dir.mkdir(parents=True, exist_ok=True)
    out = preview_dir / f"_preview_{source.stem}_{int(time.time() * 1000)}.mkv"
    remux_without_tracks(source, set(disabled), out)
    return out


def track_option_labels(
    tracks: List[dict],
    disabled: Set[int]
) -> List[Tuple[str, str]]:
    options: List[Tuple[str, str]] = []
    for t in tracks:
        if t["type"] not in ("audio", "subtitle"):
            continue
        state = "OFF" if t["index"] in disabled else "ON"
        label = f"[{state}] [{t['type']}] #{t['index']} {t['codec']}"
        if t.get("language"):
            label += f" ({t['language']})"
        options.append((str(t["index"]), label))
    return options
