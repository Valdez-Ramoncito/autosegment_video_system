import flet as ft
import flet_video as ftv
from pathlib import Path

def create_preview_player() -> ftv.Video:
    player = ftv.Video(
        playlist=[],
        autoplay=False,
        aspect_ratio=16 / 9,
        volume=100,
        filter_quality=ft.FilterQuality.HIGH,
        width=480,
        height=270
    )
    player.expand = False
    return player

async def clear_preview(player: ftv.Video) -> None:
    try:
        player.playlist = []
        await player.pause()
    except Exception:
        try:
            player.playlist = []
        except Exception:
            pass

async def load_clip(player: ftv.Video, clip_path: Path) -> None:
    if not clip_path or not clip_path.exists():
        await clear_preview(player)
        return
    path_str = str(clip_path)
    try:
        player.playlist = []
        await player.pause()
    except Exception:
        pass
    player.playlist = [ftv.VideoMedia(path_str)]
    try:
        await player.play()
    except Exception:
        pass
