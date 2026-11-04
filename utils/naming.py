from typing import Optional
from config import OUTPUT_PREFIX

def make_clip_name(index: int, extension: str = "mkv", prefix: Optional[str] = None) -> str:
    p = prefix if prefix else OUTPUT_PREFIX.rstrip("_")
    return f"{p}_{index:03d}.{extension}"
