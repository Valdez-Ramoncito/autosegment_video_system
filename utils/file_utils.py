import shutil
import time
import uuid
from pathlib import Path
from config import TEMP_ROOT

def ensure_temp_dir() -> Path:
    TEMP_ROOT.mkdir(parents=True, exist_ok=True)
    return TEMP_ROOT

def create_session_dir() -> Path:
    ensure_temp_dir()
    name = f"session_{int(time.time())}_{uuid.uuid4().hex[:8]}"
    session = TEMP_ROOT / name
    session.mkdir(parents=True, exist_ok=True)
    return session

def cleanup_session(session_dir: Path) -> None:
    if not session_dir or not session_dir.exists():
        return
    for _ in range(3):
        try:
            shutil.rmtree(session_dir, ignore_errors=False)
            return
        except Exception:
            time.sleep(0.3)
    shutil.rmtree(session_dir, ignore_errors=True)

def get_file_size_mb(path: Path) -> float:
    if not path.exists():
        return 0.0
    return round(path.stat().st_size / (1024 * 1024), 2)
