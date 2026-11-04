import zipfile
from pathlib import Path
from typing import List

from config import ZIP_NAME

def pack_clips(clips: List[Path], output_dir: Path) -> Path:
    zip_path = output_dir / ZIP_NAME
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for clip in clips:
            if clip.exists():
                zf.write(clip, arcname=clip.name)
    return zip_path
