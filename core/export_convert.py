import shutil
import subprocess
from pathlib import Path
from typing import Optional, Set

from core.track_tools import remux_without_tracks, list_tracks


def _find_ffmpeg() -> str:
    path = shutil.which("ffmpeg")
    if path:
        return path
    raise FileNotFoundError(
        "ffmpeg was not found on your system. "
        "Install FFmpeg and add it to PATH."
    )


QUALITY_PRESETS = {
    "copy": {
        "label": "Copy (fast, same quality)",
        "mode": "copy"
    },
    "high": {
        "label": "High quality",
        "mode": "encode",
        "crf": "18",
        "preset": "medium",
        "audio_bitrate": "192k"
    },
    "medium": {
        "label": "Medium (balanced)",
        "mode": "encode",
        "crf": "23",
        "preset": "medium",
        "audio_bitrate": "128k"
    },
    "small": {
        "label": "Small file",
        "mode": "encode",
        "crf": "28",
        "preset": "faster",
        "audio_bitrate": "96k",
        "scale": "1280:-2"
    }
}

FORMAT_OPTIONS = {
    "mkv": {"ext": "mkv", "label": "MKV"},
    "mp4": {"ext": "mp4", "label": "MP4"},
    "mov": {"ext": "mov", "label": "MOV"},
    "webm": {"ext": "webm", "label": "WebM"},
    "avi": {"ext": "avi", "label": "AVI"},
    "m4v": {"ext": "m4v", "label": "M4V"},
    "ts": {"ext": "ts", "label": "MPEG-TS"},
    "flv": {"ext": "flv", "label": "FLV"}
}

FFMPEG_TIMEOUT = 900


def format_extension(fmt: str) -> str:
    key = (fmt or "mkv").lower()
    if key in FORMAT_OPTIONS:
        return FORMAT_OPTIONS[key]["ext"]
    return "mkv"


def _run_ffmpeg(cmd: list, timeout: int = FFMPEG_TIMEOUT) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout
    )


def _escape_subtitles_path(path: Path) -> str:
    s = str(path.resolve()).replace("\\", "/")
    s = s.replace(":", "\\:")
    s = s.replace("'", "\\'")
    return s


def _has_subtitle_stream(source: Path, disabled: Set[int]) -> bool:
    try:
        tracks = list_tracks(source)
    except Exception:
        return False
    for t in tracks:
        if t.get("type") != "subtitle":
            continue
        idx = t.get("index")
        if idx is None:
            continue
        if int(idx) in disabled:
            continue
        return True
    return False


def export_clip(
    source: Path,
    dest: Path,
    fmt: str = "mkv",
    quality: str = "copy",
    disabled_tracks: Optional[Set[int]] = None,
    burn_subs: bool = False
) -> None:
    source = Path(source)
    dest = Path(dest)
    if not source.exists():
        raise FileNotFoundError(f"Source not found: {source}")

    fmt = (fmt or "mkv").lower()
    quality = (quality or "copy").lower()
    if quality not in QUALITY_PRESETS:
        quality = "copy"
    if fmt not in FORMAT_OPTIONS:
        fmt = "mkv"

    ext = FORMAT_OPTIONS[fmt]["ext"]
    if dest.suffix.lower().lstrip(".") != ext:
        dest = dest.with_suffix("." + ext)

    dest.parent.mkdir(parents=True, exist_ok=True)
    disabled = set(disabled_tracks or set())
    q = QUALITY_PRESETS[quality]
    ffmpeg = _find_ffmpeg()

    work = source
    temp_filtered = None
    try:
        if disabled:
            temp_filtered = dest.parent / f"_tmp_filter_{source.stem}.mkv"
            remux_without_tracks(source, disabled, temp_filtered)
            work = temp_filtered

        want_burn = bool(burn_subs) and _has_subtitle_stream(work, set())
        if want_burn and fmt != "mkv":
            encode_q = q if q["mode"] == "encode" else QUALITY_PRESETS["medium"]
            _encode(ffmpeg, work, dest, fmt, encode_q, burn_subs=True)
            return

        if fmt in ("webm", "avi", "flv", "ts"):
            encode_q = q if q["mode"] == "encode" else QUALITY_PRESETS["medium"]
            _encode(ffmpeg, work, dest, fmt, encode_q, burn_subs=False)
            return

        if q["mode"] == "copy":
            if _try_copy(ffmpeg, work, dest, fmt):
                return
            _encode(ffmpeg, work, dest, fmt, QUALITY_PRESETS["medium"], burn_subs=False)
            return

        _encode(ffmpeg, work, dest, fmt, q, burn_subs=False)
    except subprocess.TimeoutExpired:
        raise RuntimeError(
            "Export timed out. Try quality Medium/Small, or MKV + Copy."
        )
    finally:
        if temp_filtered and temp_filtered.exists():
            try:
                temp_filtered.unlink()
            except Exception:
                pass


def _try_copy(ffmpeg: str, source: Path, dest: Path, fmt: str) -> bool:
    if fmt == "mkv":
        cmd = [
            ffmpeg, "-y",
            "-i", str(source),
            "-map", "0",
            "-c", "copy",
            str(dest)
        ]
        result = _run_ffmpeg(cmd)
        return result.returncode == 0 and dest.exists() and dest.stat().st_size > 0

    cmd = [
        ffmpeg, "-y",
        "-i", str(source),
        "-map", "0:v:0",
        "-map", "0:a?",
        "-c", "copy",
        "-sn",
        "-dn"
    ]
    if fmt in ("mp4", "mov", "m4v"):
        cmd.extend(["-movflags", "+faststart", "-brand", "mp42"])
    cmd.append(str(dest))
    result = _run_ffmpeg(cmd)
    if result.returncode == 0 and dest.exists() and dest.stat().st_size > 0:
        return True

    cmd2 = [
        ffmpeg, "-y",
        "-i", str(source),
        "-map", "0:v:0",
        "-map", "0:a:0?",
        "-c:v", "copy",
        "-c:a", "aac",
        "-b:a", "192k",
        "-sn",
        "-dn"
    ]
    if fmt in ("mp4", "mov", "m4v"):
        cmd2.extend(["-movflags", "+faststart"])
    cmd2.append(str(dest))
    result2 = _run_ffmpeg(cmd2)
    return result2.returncode == 0 and dest.exists() and dest.stat().st_size > 0


def _encode(
    ffmpeg: str,
    source: Path,
    dest: Path,
    fmt: str,
    q: dict,
    burn_subs: bool = False
) -> None:
    cmd = [ffmpeg, "-y", "-i", str(source)]
    filters = []
    if q.get("scale"):
        filters.append(f"scale={q['scale']}")
    if burn_subs:
        escaped = _escape_subtitles_path(source)
        filters.append(f"subtitles='{escaped}'")
    if filters:
        cmd.extend(["-vf", ",".join(filters)])

    if fmt == "webm":
        cmd.extend([
            "-c:v", "libvpx-vp9",
            "-crf", str(q.get("crf", "30")),
            "-b:v", "0",
            "-c:a", "libopus",
            "-b:a", q.get("audio_bitrate", "128k"),
            "-sn"
        ])
    elif fmt == "avi":
        cmd.extend([
            "-map", "0:v:0",
            "-map", "0:a?",
            "-c:v", "libx264",
            "-preset", q.get("preset", "medium"),
            "-crf", str(q.get("crf", "23")),
            "-c:a", "mp3",
            "-b:a", q.get("audio_bitrate", "128k"),
            "-pix_fmt", "yuv420p",
            "-sn"
        ])
    elif fmt in ("ts", "flv"):
        cmd.extend([
            "-map", "0:v:0",
            "-map", "0:a?",
            "-c:v", "libx264",
            "-preset", q.get("preset", "medium"),
            "-crf", str(q.get("crf", "23")),
            "-c:a", "aac",
            "-b:a", q.get("audio_bitrate", "128k"),
            "-pix_fmt", "yuv420p",
            "-sn"
        ])
    else:
        cmd.extend([
            "-map", "0:v:0",
            "-map", "0:a?",
            "-c:v", "libx264",
            "-preset", q.get("preset", "medium"),
            "-crf", str(q.get("crf", "23")),
            "-c:a", "aac",
            "-b:a", q.get("audio_bitrate", "128k"),
            "-pix_fmt", "yuv420p",
            "-sn",
            "-dn"
        ])
        if fmt in ("mp4", "mov", "m4v"):
            cmd.extend(["-movflags", "+faststart"])

    cmd.append(str(dest))
    result = _run_ffmpeg(cmd)
    if result.returncode != 0:
        err = result.stderr[-500:] if result.stderr else "Export encode failed"
        raise RuntimeError(err)
    if not dest.exists() or dest.stat().st_size <= 0:
        raise RuntimeError("Export produced an empty file")
