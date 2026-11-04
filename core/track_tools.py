import json
import shutil
import subprocess
from pathlib import Path
from typing import List, Set

def _find_tool(name: str) -> str:
    path = shutil.which(name)
    if path:
        return path
    raise FileNotFoundError(f"{name} not found. Install FFmpeg and add it to PATH.")

def list_tracks(video_path: Path) -> List[dict]:
    ffprobe = _find_tool("ffprobe")
    cmd = [
        ffprobe, "-v", "error",
        "-show_entries", "stream=index,codec_type,codec_name,tags",
        "-of", "json",
        str(video_path)
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(result.stdout)
    tracks = []
    for s in data.get("streams", []):
        tags = s.get("tags") or {}
        tracks.append({
            "index": s.get("index"),
            "type": s.get("codec_type"),
            "codec": s.get("codec_name"),
            "language": tags.get("language") or tags.get("LANGUAGE") or "",
            "title": tags.get("title") or ""
        })
    return tracks

def subtitle_extension(codec: str) -> str:
    c = (codec or "").lower()
    if c in ("ass", "ssa"):
        return "ass"
    if c in ("subrip", "srt"):
        return "srt"
    if c in ("hdmv_pgs_subtitle", "pgssub", "pgs"):
        return "sup"
    if c in ("dvd_subtitle", "vobsub"):
        return "sub"
    if c in ("webvtt", "vtt"):
        return "vtt"
    return "mkv"

def audio_extension(codec: str) -> str:
    c = (codec or "").lower()
    if c in ("aac",):
        return "m4a"
    if c in ("mp3",):
        return "mp3"
    if c in ("flac",):
        return "flac"
    if c in ("opus",):
        return "opus"
    if c in ("ac3", "eac3"):
        return "ac3"
    return "mka"

def extract_track(video_path: Path, stream_index: int, output_path: Path) -> None:
    ffmpeg = _find_tool("ffmpeg")
    tracks = list_tracks(video_path)
    track = next((t for t in tracks if t["index"] == stream_index), None)
    codec = (track or {}).get("codec", "")
    out = Path(output_path)
    suffix = out.suffix.lower().lstrip(".")

    if track and track.get("type") == "subtitle":
        preferred = subtitle_extension(codec)
        if suffix in ("srt",) and preferred in ("ass", "ssa"):
            out = out.with_suffix(".ass")
        elif suffix in ("srt", "ass") and preferred not in ("srt", "ass", "ssa"):
            out = out.with_suffix("." + preferred)
        cmd = [
            ffmpeg, "-y",
            "-i", str(video_path),
            "-map", f"0:{stream_index}",
            "-c", "copy",
            str(out)
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0 and preferred in ("ass", "ssa") and out.suffix.lower() != ".mkv":
            out_mkv = out.with_suffix(".mkv")
            cmd = [
                ffmpeg, "-y",
                "-i", str(video_path),
                "-map", f"0:{stream_index}",
                "-c", "copy",
                str(out_mkv)
            ]
            subprocess.run(cmd, capture_output=True, check=True)
            return
        if result.returncode != 0:
            raise RuntimeError(result.stderr[-500:] if result.stderr else "Extract failed")
        return

    cmd = [
        ffmpeg, "-y",
        "-i", str(video_path),
        "-map", f"0:{stream_index}",
        "-c", "copy",
        str(out)
    ]
    subprocess.run(cmd, capture_output=True, check=True)

def remux_without_track(video_path: Path, stream_index: int, output_path: Path) -> None:
    remux_without_tracks(video_path, {stream_index}, output_path)

def remux_without_tracks(video_path: Path, stream_indices: Set[int], output_path: Path) -> None:
    ffmpeg = _find_tool("ffmpeg")
    tracks = list_tracks(video_path)
    maps = []
    for t in tracks:
        if t["index"] not in stream_indices:
            maps.extend(["-map", f"0:{t['index']}"])
    if not maps:
        maps = ["-map", "0"]
    cmd = [ffmpeg, "-y", "-i", str(video_path)] + maps + ["-c", "copy", str(output_path)]
    subprocess.run(cmd, capture_output=True, check=True)
