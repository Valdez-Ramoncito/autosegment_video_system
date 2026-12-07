import asyncio
import flet as ft
from pathlib import Path
from typing import Any, Callable, Coroutine, List, Optional, Set, Union

from utils.file_utils import get_file_size_mb
from core.video_info import get_video_duration
from config import COLOR_ACCENT, COLOR_TEXT, COLOR_TEXT_MUTED

OnSelect = Callable[[Path], Union[None, Coroutine[Any, Any, None]]]

def create_clip_list(
    on_select: OnSelect
) -> ft.ListView:
    lv = ft.ListView(
        spacing=4,
        padding=8,
        auto_scroll=False
    )
    lv.expand = True
    return lv

def populate_clip_list(
    list_view: ft.ListView,
    clips: List[Path],
    on_select: OnSelect,
    selected: Optional[Path] = None,
    selected_set: Optional[Set[Path]] = None,
    on_toggle_select: Optional[Callable[[Path], None]] = None
) -> None:
    list_view.controls.clear()
    for clip in clips:
        try:
            duration = get_video_duration(clip)
            size_mb = get_file_size_mb(clip)
            subtitle = f"{duration:.1f}s  |  {size_mb} MB"
        except Exception:
            subtitle = "Unable to read info"

        is_selected = selected is not None and clip == selected
        is_checked = selected_set is not None and clip in selected_set

        async def handle_click(e, p=clip):
            result = on_select(p)
            if asyncio.iscoroutine(result):
                await result

        def handle_check(e, p=clip):
            if on_toggle_select:
                on_toggle_select(p)

        leading = ft.Checkbox(
            value=is_checked,
            on_change=handle_check
        ) if on_toggle_select else ft.Icon(ft.Icons.MOVIE_OUTLINED, color=COLOR_ACCENT)

        tile = ft.ListTile(
            title=ft.Text(clip.name, size=13, weight=ft.FontWeight.W_500, color=COLOR_TEXT),
            subtitle=ft.Text(subtitle, size=11, color=COLOR_TEXT_MUTED),
            leading=leading,
            selected=is_selected,
            on_click=handle_click,
            dense=True
        )
        list_view.controls.append(tile)
    list_view.update()
