import shutil
import subprocess
from pathlib import Path
from typing import Callable, List, Optional

from utils.naming import make_clip_name
from core.video_info import get_video_duration

def _find_ffmpeg() -> str:
    path = shutil.which("ffmpeg")
    if path:
        return path
    raise FileNotFoundError(
        "ffmpeg was not found on your system. "
        "Install FFmpeg and make sure it is added to your PATH. "
        "On Windows you can install it with: winget install ffmpeg"
    )

def split_video(
    video_path: Path,
    output_dir: Path,
    interval: float,
    start_offset: float = 0.0,
    end_offset: float = 0.0,
    prefix: str = "clip",
    progress_callback: Optional[Callable[[float], None]] = None
) -> List[Path]:
    if not video_path.exists():
        raise FileNotFoundError(f"Video file not found: {video_path}")

    ffmpeg = _find_ffmpeg()
    duration = get_video_duration(video_path)
    effective_end = duration - end_offset if end_offset > 0 else duration
    if effective_end <= start_offset:
        raise ValueError("Invalid offsets: resulting duration is zero or negative")

    total_length = effective_end - start_offset
    num_clips = int(total_length // interval)
    if total_length % interval > 0.1:
        num_clips += 1

    if num_clips < 1:
        raise ValueError("No clips to generate with the given interval and offsets")

    output_dir.mkdir(parents=True, exist_ok=True)
    clips: List[Path] = []

    for i in range(num_clips):
        clip_start = start_offset + (i * interval)
        clip_duration = min(interval, effective_end - clip_start)
        if clip_duration <= 0.05:
            break

        out_name = make_clip_name(i + 1, prefix=prefix, extension="mkv")
        out_path = output_dir / out_name

        cmd = [
            ffmpeg,
            "-y",
            "-ss", str(clip_start),
            "-i", str(video_path),
            "-t", str(clip_duration),
            "-map", "0",
            "-c", "copy",
            "-avoid_negative_ts", "make_zero",
            str(out_path)
        ]
        subprocess.run(cmd, capture_output=True, check=True)
        clips.append(out_path)

        if progress_callback:
            progress_callback((i + 1) / num_clips)

    return clips
