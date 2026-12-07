import asyncio
from pathlib import Path

import flet as ft
import flet_video as ftv


def create_preview_player() -> ftv.Video:
    player = ftv.Video(
        playlist=[],
        autoplay=False,
        aspect_ratio=16 / 9,
        volume=100,
        filter_quality=ft.FilterQuality.HIGH,
        width=480,
        height=270,
    )
    player.expand = False
    return player


async def clear_preview(player: ftv.Video) -> None:
    if player is None:
        return
    try:
        player.playlist = []
    except Exception:
        pass


async def load_clip(player: ftv.Video, clip_path: Path) -> None:
    if player is None:
        return
    if not clip_path or not clip_path.exists():
        await clear_preview(player)
        return

    path_str = str(clip_path)
    try:
        player.playlist = [ftv.VideoMedia(path_str)]
    except Exception:
        return

    try:
        await asyncio.wait_for(player.play(), timeout=2.0)
    except Exception:
        try:
            player.autoplay = True
            player.playlist = [ftv.VideoMedia(path_str)]
        except Exception:
            pass
