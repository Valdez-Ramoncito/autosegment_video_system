import os
import subprocess
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple


EDITOR_PROCESS_MAP: Dict[str, List[str]] = {
    "Adobe Premiere Pro": [
        "adobe premiere pro.exe",
        "premiere pro.exe",
        "adobe premiere pro (beta).exe"
    ],
    "Adobe After Effects": [
        "afterfx.exe",
        "after effects.exe",
        "adobe after effects.exe"
    ],
    "VEGAS Pro": [
        "vegas180.exe",
        "vegas190.exe",
        "vegas200.exe",
        "vegas210.exe",
        "vegas220.exe",
        "vegas pro.exe",
        "vegas.exe"
    ],
    "PowerDirector": [
        "powerdirector.exe",
        "powerdirector20.exe",
        "powerdirector21.exe",
        "powerdirector22.exe",
        "pdr.exe"
    ],
    "DaVinci Resolve": [
        "resolve.exe",
        "davinci resolve.exe"
    ],
    "Final Cut Pro": [
        "final cut pro"
    ],
    "CapCut": [
        "capcut.exe",
        "jianyingpro.exe"
    ]
}


def _running_process_names() -> List[str]:
    names: List[str] = []
    try:
        if sys.platform.startswith("win"):
            result = subprocess.run(
                ["tasklist", "/fo", "csv", "/nh"],
                capture_output=True,
                text=True,
                timeout=15
            )
            for line in (result.stdout or "").splitlines():
                parts = line.strip().strip('"').split('","')
                if parts:
                    names.append(parts[0].lower())
        else:
            result = subprocess.run(
                ["ps", "-A", "-o", "comm="],
                capture_output=True,
                text=True,
                timeout=15
            )
            for line in (result.stdout or "").splitlines():
                names.append(line.strip().lower())
    except Exception:
        pass
    return names


def detect_running_editors() -> List[str]:
    running = _running_process_names()
    found: List[str] = []
    for editor, process_names in EDITOR_PROCESS_MAP.items():
        for pname in process_names:
            if any(pname in r or r in pname for r in running):
                if editor not in found:
                    found.append(editor)
                break
    return found


def open_in_file_manager(path: Path) -> None:
    path = Path(path)
    target = path if path.is_dir() else path.parent
    if not target.exists():
        raise FileNotFoundError(f"Path not found: {target}")
    if sys.platform.startswith("win"):
        os.startfile(str(target))
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(target)])
    else:
        subprocess.Popen(["xdg-open", str(target)])


def copy_paths_to_clipboard(paths: List[Path]) -> str:
    text = "\n".join(str(p.resolve()) for p in paths if p.exists())
    if not text:
        raise ValueError("No existing files to copy")
    if sys.platform.startswith("win"):
        subprocess.run(
            ["clip"],
            input=text,
            text=True,
            check=False
        )
    elif sys.platform == "darwin":
        subprocess.run(
            ["pbcopy"],
            input=text,
            text=True,
            check=False
        )
    else:
        try:
            subprocess.run(
                ["xclip", "-selection", "clipboard"],
                input=text,
                text=True,
                check=False
            )
        except Exception:
            subprocess.run(
                ["xsel", "--clipboard", "--input"],
                input=text,
                text=True,
                check=False
            )
    return text


def send_paths_help(editor_name: str) -> str:
    guides = {
        "Adobe Premiere Pro": (
            "Paths copied / folder opened. In Premiere use File > Import "
            "or paste is not always supported; drag from the opened folder into Project."
        ),
        "Adobe After Effects": (
            "Folder opened. In AE use File > Import > File and select the clips, "
            "or drag from Explorer into the Project panel."
        ),
        "VEGAS Pro": (
            "Folder opened. In VEGAS use File > Import > Media or drag files "
            "from Explorer onto the timeline/project media."
        ),
        "PowerDirector": (
            "Folder opened. In PowerDirector import from the media room "
            "or drag files from Explorer into the media library."
        ),
        "DaVinci Resolve": (
            "Folder opened. In Resolve Media page, right-click > Import Media "
            "or drag from Explorer."
        ),
        "CapCut": (
            "Folder opened. Drag clips from Explorer into CapCut's media panel."
        ),
    }
    return guides.get(
        editor_name,
        "Folder opened and paths copied when possible. Drag files from the folder into your editor."
    )
