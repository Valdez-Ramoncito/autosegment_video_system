import os
from pathlib import Path

APP_NAME = "AutoSegment Video System"
DEFAULT_INTERVAL = 30
SUPPORTED_FORMATS = ["mp4"]
TEMP_DIR_NAME = "autosegment_temp"
OUTPUT_PREFIX = "clip_"
ZIP_NAME = "clips_batch.zip"

BASE_DIR = Path(__file__).resolve().parent
TEMP_ROOT = Path(os.getenv("TEMP", os.getenv("TMP", "/tmp"))) / TEMP_DIR_NAME

COLOR_BG = "#000000"
COLOR_SURFACE = "#3E3636"
COLOR_ACCENT = "#D72323"
COLOR_TEXT = "#F5EDED"
COLOR_TEXT_MUTED = "#A89F9F"
COLOR_BORDER = "#3E3636"
