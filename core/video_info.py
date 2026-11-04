import json
import shutil
import subprocess
from pathlib import Path

def _find_tool(name: str) -> str:
    path = shutil.which(name)
    if path:
        return path
    raise FileNotFoundError(
        f"{name} was not found on your system. "
        "Install FFmpeg and make sure it is added to your PATH. "
        "On Windows you can install it with: winget install ffmpeg"
    )

def get_video_duration(video_path: Path) -> float:
    ffprobe = _find_tool("ffprobe")
    cmd = [
        ffprobe,
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "json",
        str(video_path)
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(result.stdout)
    return float(data["format"]["duration"])

def get_video_info(video_path: Path) -> dict:
    ffprobe = _find_tool("ffprobe")
    cmd = [
        ffprobe,
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height,codec_name",
        "-show_entries", "format=duration,size",
        "-of", "json",
        str(video_path)
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(result.stdout)
    stream = data.get("streams", [{}])[0]
    fmt = data.get("format", {})
    return {
        "duration": float(fmt.get("duration", 0)),
        "width": stream.get("width"),
        "height": stream.get("height"),
        "codec": stream.get("codec_name"),
        "size": int(fmt.get("size", 0))
    }

def get_tracks(video_path: Path) -> dict:
    ffprobe = _find_tool("ffprobe")
    cmd = [
        ffprobe,
        "-v", "error",
        "-show_entries", "stream=index,codec_type,codec_name,tags",
        "-of", "json",
        str(video_path)
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(result.stdout)
    audio = []
    subtitle = []
    for s in data.get("streams", []):
        tags = s.get("tags") or {}
        lang = tags.get("language") or tags.get("LANGUAGE") or ""
        title = tags.get("title") or ""
        label = f"#{s.get('index')} {s.get('codec_name', '')}"
        if lang:
            label += f" ({lang})"
        if title:
            label += f" - {title}"
        if s.get("codec_type") == "audio":
            audio.append(label)
        elif s.get("codec_type") == "subtitle":
            subtitle.append(label)
    return {"audio": audio, "subtitle": subtitle}
