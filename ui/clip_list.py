import asyncio
import flet as ft
from pathlib import Path
from typing import Any, Callable, Coroutine, Dict, List, Optional, Set, Union

from utils.file_utils import get_file_size_mb
from core.video_info import get_video_duration
from config import COLOR_ACCENT, COLOR_TEXT, COLOR_TEXT_MUTED, COLOR_BORDER, COLOR_SURFACE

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


def _clip_tile(
    clip: Path,
    on_select: OnSelect,
    selected: Optional[Path],
    selected_set: Optional[Set[Path]],
    on_toggle_select: Optional[Callable[[Path], None]],
) -> ft.ListTile:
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

    return ft.ListTile(
        title=ft.Text(clip.name, size=13, weight=ft.FontWeight.W_500, color=COLOR_TEXT),
        subtitle=ft.Text(subtitle, size=11, color=COLOR_TEXT_MUTED),
        leading=leading,
        selected=is_selected,
        on_click=handle_click,
        dense=True
    )


def populate_clip_list(
    list_view: ft.ListView,
    clips: List[Path],
    on_select: OnSelect,
    selected: Optional[Path] = None,
    selected_set: Optional[Set[Path]] = None,
    on_toggle_select: Optional[Callable[[Path], None]] = None,
    groups: Optional[List[Dict]] = None,
    on_toggle_group: Optional[Callable[[int], None]] = None,
) -> None:
    list_view.controls.clear()

    if groups:
        for gi, group in enumerate(groups):
            source = group.get("source")
            group_clips = group.get("clips") or []
            expanded = bool(group.get("expanded", True))
            src_name = source.name if isinstance(source, Path) else str(source or "Source")
            count = len(group_clips)
            icon = ft.Icons.EXPAND_MORE if expanded else ft.Icons.CHEVRON_RIGHT

            def handle_toggle(e, index=gi):
                if on_toggle_group:
                    on_toggle_group(index)

            header = ft.Container(
                content=ft.Row(
                    [
                        ft.IconButton(
                            icon=icon,
                            icon_size=18,
                            icon_color=COLOR_TEXT_MUTED,
                            on_click=handle_toggle,
                            tooltip="Expand / collapse"
                        ),
                        ft.Text(
                            f"{src_name}  ({count})",
                            size=12,
                            weight=ft.FontWeight.W_600,
                            color=COLOR_TEXT,
                            expand=True,
                        ),
                    ],
                    spacing=4,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                bgcolor=COLOR_SURFACE,
                border=ft.Border.all(1, COLOR_BORDER),
                border_radius=4,
                padding=ft.Padding.only(left=2, right=8, top=2, bottom=2),
            )
            list_view.controls.append(header)

            if expanded:
                for clip in group_clips:
                    list_view.controls.append(
                        _clip_tile(clip, on_select, selected, selected_set, on_toggle_select)
                    )
    else:
        for clip in clips:
            list_view.controls.append(
                _clip_tile(clip, on_select, selected, selected_set, on_toggle_select)
            )

    list_view.update()
