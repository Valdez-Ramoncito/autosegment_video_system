import json
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional, Set
from xml.sax.saxutils import escape

from core.track_tools import remux_without_tracks
from core.video_info import get_video_duration


def _source_key(path: Path) -> str:
    if not path:
        return ""
    try:
        return str(path.resolve())
    except Exception:
        return str(path)


def _disabled_for(disabled_tracks: Dict[str, Set[int]], path: Path) -> Set[int]:
    key = _source_key(path)
    if key not in disabled_tracks:
        return set()
    return set(disabled_tracks[key])


def _sec_to_edl_tc(seconds: float, fps: float = 30.0) -> str:
    if seconds < 0:
        seconds = 0.0
    total_frames = int(round(seconds * fps))
    ff = total_frames % int(fps)
    total_secs = total_frames // int(fps)
    ss = total_secs % 60
    total_mins = total_secs // 60
    mm = total_mins % 60
    hh = total_mins // 60
    return f"{hh:02d}:{mm:02d}:{ss:02d}:{ff:02d}"


def _write_edl(path: Path, clips: List[Dict[str, Any]], fps: float = 30.0) -> None:
    lines = ["TITLE: AutoSegment Sequence", "FCM: NON-DROP FRAME", ""]
    rec_start = 0.0
    for item in clips:
        dur = float(item.get("duration", 0) or 0)
        if dur <= 0:
            dur = 1.0
        src_in = _sec_to_edl_tc(0.0, fps)
        src_out = _sec_to_edl_tc(dur, fps)
        rec_in = _sec_to_edl_tc(rec_start, fps)
        rec_out = _sec_to_edl_tc(rec_start + dur, fps)
        event = item["index"]
        name = item["name"]
        lines.append(f"{event:03d}  AX       V     C        {src_in} {src_out} {rec_in} {rec_out}")
        lines.append(f"* FROM CLIP NAME: {name}")
        lines.append("")
        rec_start += dur
    path.write_text("\n".join(lines), encoding="utf-8")


def _write_fcpxml(path: Path, clips: List[Dict[str, Any]], fps: float = 30.0) -> None:
    frame_dur = f"100/{int(fps * 100)}"
    assets = []
    spine = []
    t = 0.0
    for item in clips:
        dur = float(item.get("duration", 0) or 0)
        if dur <= 0:
            dur = 1.0
        asset_id = f"r{item['index']}"
        name = escape(item["name"])
        rel = escape(item["path"].replace("\\", "/"))
        dur_frames = max(1, int(round(dur * fps)))
        offset_frames = int(round(t * fps))
        assets.append(
            f'    <asset id="{asset_id}" name="{name}" src="file://./{rel}" '
            f'start="0s" duration="{dur_frames}/{int(fps)}s" hasVideo="1" hasAudio="1"/>'
        )
        spine.append(
            f'      <asset-clip name="{name}" ref="{asset_id}" '
            f'offset="{offset_frames}/{int(fps)}s" duration="{dur_frames}/{int(fps)}s"/>'
        )
        t += dur
    total_frames = int(round(t * fps))
    xml = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<!DOCTYPE fcpxml>',
        '<fcpxml version="1.9">',
        "  <resources>",
        f'    <format id="r0" name="FFVideoFormat" frameDuration="{frame_dur}s"/>',
        *assets,
        "  </resources>",
        "  <library>",
        '    <event name="AutoSegment">',
        '      <project name="AutoSegment Sequence">',
        f'        <sequence format="r0" duration="{total_frames}/{int(fps)}s">',
        "          <spine>",
        *spine,
        "          </spine>",
        "        </sequence>",
        "      </project>",
        "    </event>",
        "  </library>",
        "</fcpxml>",
    ]
    path.write_text("\n".join(xml), encoding="utf-8")


def _write_import_guide(path: Path) -> None:
    text = """Editor handoff pack - how to import

This folder is made for common NLEs. Use the media files plus one of the timeline helpers.

Files
- media/           numbered clip files (001_, 002_, ...)
- handoff.json     machine-readable order and settings
- clips_index.txt  simple list of clip names
- sequence.edl     CMX-style EDL (Vegas, some Premiere workflows)
- sequence.fcpxml  Final Cut Pro XML (Premiere, some others)
- README_IMPORT.txt this guide

PowerDirector
1. Create or open a project.
2. Import the files inside media/ (or the whole media folder).
3. Sort by name so 001 comes first.
4. Drag clips to the timeline in order.
   PowerDirector does not always read EDL/FCPXML; media import is the reliable path.

VEGAS Pro
1. File > Import > Media and select the media folder (or files).
2. Optional: File > Import > EDL and choose sequence.edl if your version supports it.
3. If EDL paths look wrong, import media first, then assemble by the 001, 002 order.

Adobe Premiere Pro
1. Import the media folder.
2. Optional: File > Import sequence.fcpxml (or sequence.edl).
3. If XML/EDL does not link, import media then create a sequence and append clips in number order.

Adobe After Effects
AE is layer-based, not a traditional multi-track NLE sequence importer.
1. File > Import > File and select the clips in media/ (or import the folder as a composition if offered).
2. Or import into Premiere first, then use Dynamic Link / replace with AE comp for motion work.
3. Place layers in order 001, 002, ... and set sequential start times if needed.

General tip
Prefer MP4 exports for maximum editor compatibility when you leave this app.
Keep MKV Copy when you still need all subtitle streams for further processing here.
"""
    path.write_text(text, encoding="utf-8")


def export_editor_pack(
    dest_dir: Path,
    source_video: Optional[Path],
    clips: List[Path],
    disabled_tracks: Dict[str, Set[int]],
    settings: Optional[Dict[str, Any]] = None,
    apply_track_filters: bool = True,
    fps: float = 30.0
) -> Path:
    dest_dir = Path(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)
    media_dir = dest_dir / "media"
    media_dir.mkdir(parents=True, exist_ok=True)

    exported: List[Dict[str, Any]] = []
    for i, clip in enumerate(clips):
        if not clip.exists():
            continue
        out_name = f"{i + 1:03d}_{clip.stem}.mkv"
        out_path = media_dir / out_name
        disabled = _disabled_for(disabled_tracks, clip) if apply_track_filters else set()
        if disabled:
            remux_without_tracks(clip, set(disabled), out_path)
        else:
            shutil.copy2(clip, out_path)
        duration = 0.0
        try:
            duration = get_video_duration(out_path)
        except Exception:
            try:
                duration = get_video_duration(clip)
            except Exception:
                duration = 0.0
        exported.append({
            "index": i + 1,
            "name": out_name,
            "source_name": clip.name,
            "path": f"media/{out_name}",
            "duration": duration,
            "disabled_tracks": sorted(int(x) for x in disabled)
        })

    manifest = {
        "version": 2,
        "type": "editor_handoff",
        "source_video": str(source_video.resolve()) if source_video and source_video.exists() else (
            str(source_video) if source_video else ""
        ),
        "settings": settings or {},
        "fps": fps,
        "clip_count": len(exported),
        "clips": exported
    }
    with open(dest_dir / "handoff.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    with open(dest_dir / "clips_index.txt", "w", encoding="utf-8") as f:
        f.write("Editor handoff pack\n")
        if source_video:
            f.write(f"Source: {source_video.name}\n")
        f.write(f"Clips: {len(exported)}\n\n")
        for item in exported:
            f.write(f"{item['index']:03d}\t{item['name']}\t{item.get('duration', 0):.2f}s\n")

    _write_edl(dest_dir / "sequence.edl", exported, fps=fps)
    _write_fcpxml(dest_dir / "sequence.fcpxml", exported, fps=fps)
    _write_import_guide(dest_dir / "README_IMPORT.txt")

    return dest_dir
