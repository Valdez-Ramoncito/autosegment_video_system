import shutil
import subprocess
from pathlib import Path
from typing import List


def _find_ffmpeg() -> str:
    path = shutil.which("ffmpeg")
    if path:
        return path
    raise FileNotFoundError(
        "ffmpeg was not found on your system. "
        "Install FFmpeg and make sure it is added to your PATH. "
        "On Windows you can install it with: winget install ffmpeg"
    )


def trim_clip(source: Path, dest: Path, start: float, duration: float) -> None:
    if start < 0:
        start = 0.0
    if duration <= 0:
        raise ValueError("Trim duration must be greater than 0")
    ffmpeg = _find_ffmpeg()
    cmd = [
        ffmpeg,
        "-y",
        "-ss", str(start),
        "-i", str(source),
        "-t", str(duration),
        "-map", "0",
        "-c", "copy",
        "-avoid_negative_ts", "make_zero",
        str(dest)
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(result.stderr[-500:] if result.stderr else "Trim failed")


def merge_clips(clips: List[Path], dest: Path) -> None:
    if not clips:
        raise ValueError("No clips to merge")
    for c in clips:
        if not c.exists():
            raise FileNotFoundError(f"Clip not found: {c}")
    ffmpeg = _find_ffmpeg()
    list_file = dest.parent / f"_concat_{dest.stem}.txt"
    try:
        with open(list_file, "w", encoding="utf-8") as f:
            for c in clips:
                path_str = str(c.resolve()).replace("'", "'\\''")
                f.write(f"file '{path_str}'\n")
        cmd = [
            ffmpeg,
            "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(list_file),
            "-c", "copy",
            str(dest)
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(result.stderr[-500:] if result.stderr else "Merge failed")
    finally:
        if list_file.exists():
            list_file.unlink(missing_ok=True)
