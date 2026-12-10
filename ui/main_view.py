import asyncio
import flet as ft
from pathlib import Path
from typing import List, Optional, Set
import threading

from config import (
    DEFAULT_INTERVAL,
    OUTPUT_PREFIX,
    COLOR_BG,
    COLOR_SURFACE,
    COLOR_ACCENT,
    COLOR_TEXT,
    COLOR_TEXT_MUTED,
    COLOR_BORDER,
)
from core.video_splitter import split_video
from core.video_info import get_video_duration
from core.track_tools import list_tracks
from core.queue_jobs import JobQueue
from utils.file_utils import create_session_dir, cleanup_session, get_file_size_mb
from ui.progress_bar import create_progress_bar
from ui.preview_player import create_preview_player, clear_preview
from ui.clip_list import create_clip_list, populate_clip_list
from ui.track_handlers import TrackHandlers
from ui.clip_ops_handlers import ClipOpsHandlers
from ui.project_handlers import ProjectHandlers

class MainView(TrackHandlers, ClipOpsHandlers, ProjectHandlers):
    def __init__(self, page: ft.Page):
        self.page = page
        self.video_path: Optional[Path] = None
        self.session_dir: Optional[Path] = None
        self.clips: List[Path] = []
        self.clip_groups: List[dict] = []
        self.selected_clip: Optional[Path] = None
        self.selected_set: Set[Path] = set()
        self.deleted_stack: List[Path] = []
        self.disabled_tracks: dict = {}
        self._preview_lock = asyncio.Lock()
        self._processing = False
        self._load_gen = 0
        self._active_source: Optional[Path] = None
        self.job_queue = JobQueue()

        self.file_picker = ft.FilePicker()
        self.save_picker = ft.FilePicker()

        self.interval_field = ft.TextField(label="Interval (s)", width=100, text_size=12)
        self.interval_field.value = str(DEFAULT_INTERVAL)
        self.interval_field.keyboard_type = ft.KeyboardType.NUMBER
        self.interval_field.on_change = self._on_interval_change

        self.interval_minutes_label = ft.Text("= 0.50 min", size=11, color=COLOR_TEXT_MUTED)

        self.start_offset_field = ft.TextField(label="Start (s)", width=90, text_size=12)
        self.start_offset_field.value = "0"
        self.start_offset_field.keyboard_type = ft.KeyboardType.NUMBER

        self.end_offset_field = ft.TextField(label="End (s)", width=90, text_size=12)
        self.end_offset_field.value = "0"
        self.end_offset_field.keyboard_type = ft.KeyboardType.NUMBER

        self.prefix_field = ft.TextField(label="Prefix", width=110, text_size=12)
        self.prefix_field.value = OUTPUT_PREFIX.rstrip("_")

        self.preset_dropdown = ft.Dropdown(label="Preset", width=140, text_size=12)
        self.preset_dropdown.options = []

        self.apply_preset_btn = ft.Button()
        self.apply_preset_btn.content = "Apply"
        self.apply_preset_btn.on_click = self._on_apply_preset

        self.save_preset_btn = ft.Button()
        self.save_preset_btn.content = "Save Preset"
        self.save_preset_btn.on_click = self._on_save_preset

        self.preset_name_field = ft.TextField(label="New preset name", width=130, text_size=12)
        self.preset_name_field.value = ""

        self.trim_start_field = ft.TextField(label="Trim start (s)", width=100, text_size=12)
        self.trim_start_field.value = "0"
        self.trim_start_field.keyboard_type = ft.KeyboardType.NUMBER

        self.trim_duration_field = ft.TextField(label="Trim duration (s)", width=110, text_size=12)
        self.trim_duration_field.value = ""
        self.trim_duration_field.keyboard_type = ft.KeyboardType.NUMBER

        self.video_label = ft.Text(
            "No video selected",
            size=11,
            color=COLOR_TEXT_MUTED,
            overflow=ft.TextOverflow.ELLIPSIS,
            max_lines=2,
            expand=True
        )
        self.status_text = ft.Text("", size=11, color=COLOR_TEXT_MUTED)

        self.progress = create_progress_bar()
        self.preview = create_preview_player()
        self.preview_container = ft.Container(
            content=self.preview,
            border=ft.Border.all(1, COLOR_BORDER),
            border_radius=6,
            padding=4,
            bgcolor=COLOR_SURFACE
        )
        self.clip_list_view = create_clip_list(self._on_clip_selected)

        self.clip_info_text = ft.Text(
            "Select a clip to see details",
            size=11,
            color=COLOR_TEXT_MUTED
        )
        self.track_dropdown = ft.Dropdown(
            label="Track",
            width=240,
            text_size=12,
            on_select=self._on_track_dropdown_change
        )
        self.track_dropdown.options = []

        self.extract_track_btn = ft.Button()
        self.extract_track_btn.content = "Extract Track"
        self.extract_track_btn.icon = ft.Icons.FILE_DOWNLOAD_OUTLINED
        self.extract_track_btn.on_click = self._on_extract_track
        self.extract_track_btn.disabled = True

        self.track_clip_switch = ft.Switch(
            label="Track for this clip",
            value=True,
            on_change=self._on_track_clip_switch
        )
        self.track_clip_switch.disabled = True

        self.apply_tracks_all_btn = ft.Button()
        self.apply_tracks_all_btn.content = "Apply to all clips"
        self.apply_tracks_all_btn.on_click = self._on_apply_tracks_all

        self.track_all_switch = ft.Switch(
            label="Track for all clips",
            value=True,
            on_change=self._on_track_all_switch
        )

        self.load_source_btn = ft.Button()
        self.load_source_btn.content = "Load original video"
        self.load_source_btn.icon = ft.Icons.VIDEO_FILE
        self.load_source_btn.on_click = self._on_load_source

        self.rule_dropdown = ft.Dropdown(label="Track export rule", width=200, text_size=12)
        self.rule_dropdown.options = []

        self.apply_rule_btn = ft.Button()
        self.apply_rule_btn.content = "Apply Rule"
        self.apply_rule_btn.on_click = self._on_apply_rule

        self.apply_rule_all_btn = ft.Button()
        self.apply_rule_all_btn.content = "Apply Rule to All"
        self.apply_rule_all_btn.on_click = self._on_apply_rule_all

        self.rule_name_field = ft.TextField(label="New rule name", width=140, text_size=12)
        self.rule_name_field.value = ""

        self.save_rule_btn = ft.Button()
        self.save_rule_btn.content = "Save Rule from Off tracks"
        self.save_rule_btn.on_click = self._on_save_rule

        self._current_tracks: List[dict] = []

        self.process_btn = ft.Button()
        self.process_btn.content = "Process Video"
        self.process_btn.icon = ft.Icons.PLAY_ARROW
        self.process_btn.on_click = self._on_process
        self.process_btn.disabled = True

        self.download_clip_btn = ft.Button()
        self.download_clip_btn.content = "Download Clip"
        self.download_clip_btn.icon = ft.Icons.DOWNLOAD
        self.download_clip_btn.on_click = self._on_download_clip
        self.download_clip_btn.disabled = True

        self.download_batch_btn = ft.Button()
        self.download_batch_btn.content = "Download Batch (ZIP)"
        self.download_batch_btn.icon = ft.Icons.FOLDER_ZIP
        self.download_batch_btn.on_click = self._on_download_batch
        self.download_batch_btn.disabled = True

        self.export_editor_btn = ft.Button()
        self.export_editor_btn.content = "Export for Editor"
        self.export_editor_btn.icon = ft.Icons.FOLDER_SPECIAL
        self.export_editor_btn.on_click = self._on_export_editor
        self.export_editor_btn.disabled = True

        self.export_format_dropdown = ft.Dropdown(label="Export format", width=110, text_size=12)
        opt_mkv = ft.dropdown.Option()
        opt_mkv.key = "mkv"
        opt_mkv.text = "MKV"
        opt_mp4 = ft.dropdown.Option()
        opt_mp4.key = "mp4"
        opt_mp4.text = "MP4"
        opt_mov = ft.dropdown.Option()
        opt_mov.key = "mov"
        opt_mov.text = "MOV"
        opt_webm = ft.dropdown.Option()
        opt_webm.key = "webm"
        opt_webm.text = "WebM"
        opt_avi = ft.dropdown.Option()
        opt_avi.key = "avi"
        opt_avi.text = "AVI"
        opt_m4v = ft.dropdown.Option()
        opt_m4v.key = "m4v"
        opt_m4v.text = "M4V"
        opt_ts = ft.dropdown.Option()
        opt_ts.key = "ts"
        opt_ts.text = "MPEG-TS"
        opt_flv = ft.dropdown.Option()
        opt_flv.key = "flv"
        opt_flv.text = "FLV"
        self.export_format_dropdown.options = [opt_mkv, opt_mp4, opt_mov, opt_webm, opt_avi, opt_m4v, opt_ts, opt_flv]
        self.export_format_dropdown.value = "mkv"

        self.burn_subs_check = ft.Checkbox(label="Burn subs into MP4/MOV/etc", value=False)

        self.send_editor_btn = ft.Button()
        self.send_editor_btn.content = "Send to Editor"
        self.send_editor_btn.icon = ft.Icons.OPEN_IN_NEW
        self.send_editor_btn.on_click = self._on_send_to_editor
        self.send_editor_btn.disabled = True

        self.editor_dropdown = ft.Dropdown(label="Open editor", width=170, text_size=12)
        self.editor_dropdown.options = []

        self.add_queue_btn = ft.Button()
        self.add_queue_btn.content = "Add to Queue"
        self.add_queue_btn.icon = ft.Icons.PLAYLIST_ADD
        self.add_queue_btn.on_click = self._on_add_to_queue

        self.process_queue_btn = ft.Button()
        self.process_queue_btn.content = "Process Queue"
        self.process_queue_btn.icon = ft.Icons.QUEUE_PLAY_NEXT
        self.process_queue_btn.on_click = self._on_process_queue

        self.clear_queue_btn = ft.Button()
        self.clear_queue_btn.content = "Clear Queue"
        self.clear_queue_btn.on_click = self._on_clear_queue

        self.queue_status = ft.Text("Queue: empty", size=11, color=COLOR_TEXT_MUTED)

        self.export_quality_dropdown = ft.Dropdown(label="Export quality", width=160, text_size=12)
        q_copy = ft.dropdown.Option()
        q_copy.key = "copy"
        q_copy.text = "Copy (fast)"
        q_high = ft.dropdown.Option()
        q_high.key = "high"
        q_high.text = "High quality"
        q_med = ft.dropdown.Option()
        q_med.key = "medium"
        q_med.text = "Medium"
        q_small = ft.dropdown.Option()
        q_small.key = "small"
        q_small.text = "Small file"
        self.export_quality_dropdown.options = [q_copy, q_high, q_med, q_small]
        self.export_quality_dropdown.value = "copy"

        self.delete_btn = ft.Button()
        self.delete_btn.content = "Delete Selected"
        self.delete_btn.icon = ft.Icons.DELETE_OUTLINE
        self.delete_btn.on_click = self._on_delete_selected
        self.delete_btn.disabled = True

        self.undo_btn = ft.Button()
        self.undo_btn.content = "Undo Delete"
        self.undo_btn.icon = ft.Icons.UNDO
        self.undo_btn.on_click = self._on_undo_delete
        self.undo_btn.disabled = True

        self.move_up_btn = ft.Button()
        self.move_up_btn.content = "Move Up"
        self.move_up_btn.icon = ft.Icons.ARROW_UPWARD
        self.move_up_btn.on_click = self._on_move_up
        self.move_up_btn.disabled = True

        self.move_down_btn = ft.Button()
        self.move_down_btn.content = "Move Down"
        self.move_down_btn.icon = ft.Icons.ARROW_DOWNWARD
        self.move_down_btn.on_click = self._on_move_down
        self.move_down_btn.disabled = True

        self.merge_btn = ft.Button()
        self.merge_btn.content = "Merge Selected"
        self.merge_btn.icon = ft.Icons.MERGE_TYPE
        self.merge_btn.on_click = self._on_merge_selected
        self.merge_btn.disabled = True

        self.trim_btn = ft.Button()
        self.trim_btn.content = "Apply Trim"
        self.trim_btn.icon = ft.Icons.CONTENT_CUT
        self.trim_btn.on_click = self._on_apply_trim
        self.trim_btn.disabled = True

        self.select_btn = ft.Button()
        self.select_btn.content = "Select Video"
        self.select_btn.icon = ft.Icons.VIDEO_FILE
        self.select_btn.on_click = self._on_select_video

        self.save_project_btn = ft.Button()
        self.save_project_btn.content = "Save Project"
        self.save_project_btn.icon = ft.Icons.SAVE
        self.save_project_btn.on_click = self._on_save_project

        self.load_project_btn = ft.Button()
        self.load_project_btn.content = "Load Project"
        self.load_project_btn.icon = ft.Icons.FOLDER_OPEN
        self.load_project_btn.on_click = self._on_load_project

        self._apply_button_styles()

        self.page.on_close = self._on_app_close
        self._on_interval_change(None)
        self._refresh_preset_dropdown()
        self._refresh_rule_dropdown()

    def _style_primary(self, btn: ft.Button) -> None:
        btn.bgcolor = COLOR_ACCENT
        btn.color = COLOR_TEXT
        btn.style = ft.ButtonStyle(
            text_style=ft.TextStyle(size=12),
            padding=8,
        )

    def _style_secondary(self, btn: ft.Button) -> None:
        btn.bgcolor = COLOR_SURFACE
        btn.color = COLOR_TEXT
        btn.style = ft.ButtonStyle(
            text_style=ft.TextStyle(size=12),
            padding=8,
        )

    def _apply_button_styles(self) -> None:
        primary = [
            self.select_btn,
            self.process_btn,
            self.download_clip_btn,
            self.download_batch_btn,
            self.export_editor_btn,
            self.send_editor_btn,
            self.process_queue_btn,
        ]
        secondary = [
            self.apply_preset_btn,
            self.save_preset_btn,
            self.save_project_btn,
            self.load_project_btn,
            self.extract_track_btn,
            self.apply_tracks_all_btn,
            self.load_source_btn,
            self.apply_rule_btn,
            self.apply_rule_all_btn,
            self.save_rule_btn,
            self.add_queue_btn,
            self.clear_queue_btn,
            self.delete_btn,
            self.undo_btn,
            self.move_up_btn,
            self.move_down_btn,
            self.merge_btn,
            self.trim_btn,
        ]
        for btn in primary:
            self._style_primary(btn)
        for btn in secondary:
            self._style_secondary(btn)

    def build(self) -> ft.Control:
        source_split_section = ft.Column(
            [
                ft.Text("Source & Split", size=13, weight=ft.FontWeight.W_600, color=COLOR_TEXT),
                ft.Text("Video", size=11, weight=ft.FontWeight.W_500, color=COLOR_TEXT_MUTED),
                ft.Row(
                    [self.select_btn],
                    spacing=8,
                    wrap=True
                ),
                self.video_label,
                ft.Row(
                    [self.save_project_btn, self.load_project_btn],
                    spacing=8,
                    wrap=True
                ),
                ft.Divider(height=10, color=COLOR_BORDER),
                ft.Text("Timing", size=11, weight=ft.FontWeight.W_500, color=COLOR_TEXT_MUTED),
                ft.Row(
                    [
                        self.interval_field,
                        self.interval_minutes_label,
                        self.start_offset_field,
                        self.end_offset_field,
                    ],
                    spacing=8,
                    wrap=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER
                ),
                ft.Row(
                    [self.prefix_field, self.process_btn],
                    spacing=8,
                    wrap=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER
                ),
                self.progress,
                self.status_text,
                ft.Divider(height=10, color=COLOR_BORDER),
                ft.Text("Presets", size=11, weight=ft.FontWeight.W_500, color=COLOR_TEXT_MUTED),
                ft.Row(
                    [self.preset_dropdown, self.apply_preset_btn],
                    spacing=8,
                    wrap=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER
                ),
                ft.Row(
                    [self.preset_name_field, self.save_preset_btn],
                    spacing=8,
                    wrap=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER
                ),
            ],
            spacing=6,
            scroll=ft.ScrollMode.AUTO,
            expand=True
        )

        preview_section = ft.Column(
            [
                ft.Text("Preview", size=13, weight=ft.FontWeight.W_600, color=COLOR_TEXT),
                self.preview_container,
            ],
            spacing=6,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            expand=True
        )

        self.close_clip_info_btn = ft.IconButton(
            icon=ft.Icons.CLOSE,
            icon_size=16,
            icon_color=COLOR_TEXT_MUTED,
            tooltip="Hide clip info",
            on_click=self._on_close_clip_info
        )
        self.close_clip_settings_btn = ft.IconButton(
            icon=ft.Icons.CLOSE,
            icon_size=16,
            icon_color=COLOR_TEXT_MUTED,
            tooltip="Hide clip settings",
            on_click=self._on_close_clip_settings
        )

        clip_info_section = ft.Column(
            [
                ft.Row(
                    [
                        ft.Text("Clip Info", size=13, weight=ft.FontWeight.W_600, color=COLOR_TEXT),
                        self.load_source_btn,
                        ft.Container(expand=True),
                        self.close_clip_info_btn,
                    ],
                    spacing=8,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER
                ),
                self.clip_info_text,
                ft.Divider(height=10, color=COLOR_BORDER),
                ft.Text("Tracks", size=11, weight=ft.FontWeight.W_500, color=COLOR_TEXT_MUTED),
                self.track_dropdown,
                self.track_clip_switch,
                ft.Row(
                    [self.extract_track_btn],
                    spacing=8,
                    wrap=True
                ),
                ft.Divider(height=10, color=COLOR_BORDER),
                ft.Text("Batch tracks", size=11, weight=ft.FontWeight.W_500, color=COLOR_TEXT_MUTED),
                self.track_all_switch,
                ft.Row(
                    [self.apply_tracks_all_btn],
                    spacing=8,
                    wrap=True
                ),
                ft.Divider(height=10, color=COLOR_BORDER),
                ft.Text("Track export rules", size=11, weight=ft.FontWeight.W_500, color=COLOR_TEXT_MUTED),
                self.rule_dropdown,
                ft.Row(
                    [self.apply_rule_btn, self.apply_rule_all_btn],
                    spacing=8,
                    wrap=True
                ),
                ft.Row(
                    [self.rule_name_field, self.save_rule_btn],
                    spacing=8,
                    wrap=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER
                ),
            ],
            spacing=6,
            scroll=ft.ScrollMode.AUTO,
            expand=True
        )

        clips_section = ft.Column(
            [
                ft.Text(
                    "Generated Clips (check to include in batch)",
                    size=13,
                    weight=ft.FontWeight.W_600,
                    color=COLOR_TEXT
                ),
                ft.Container(
                    content=self.clip_list_view,
                    border=ft.Border.all(1, COLOR_BORDER),
                    border_radius=6,
                    height=200,
                    expand=True,
                    bgcolor=COLOR_SURFACE
                ),
            ],
            spacing=6,
            expand=True
        )

        clip_settings_section = ft.Column(
            [
                ft.Row(
                    [
                        ft.Text("Clip Settings", size=13, weight=ft.FontWeight.W_600, color=COLOR_TEXT, expand=True),
                        self.close_clip_settings_btn,
                    ],
                    vertical_alignment=ft.CrossAxisAlignment.CENTER
                ),
                ft.Text("Export", size=11, weight=ft.FontWeight.W_500, color=COLOR_TEXT_MUTED),
                ft.Row(
                    [
                        self.download_clip_btn,
                        self.download_batch_btn,
                        self.export_editor_btn,
                    ],
                    spacing=8,
                    wrap=True
                ),
                ft.Row(
                    [
                        self.export_format_dropdown,
                        self.export_quality_dropdown,
                        self.burn_subs_check,
                    ],
                    spacing=8,
                    wrap=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER
                ),
                ft.Divider(height=10, color=COLOR_BORDER),
                ft.Text("Editor", size=11, weight=ft.FontWeight.W_500, color=COLOR_TEXT_MUTED),
                ft.Row(
                    [self.editor_dropdown, self.send_editor_btn],
                    spacing=8,
                    wrap=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER
                ),
                ft.Divider(height=10, color=COLOR_BORDER),
                ft.Text("Queue", size=11, weight=ft.FontWeight.W_500, color=COLOR_TEXT_MUTED),
                ft.Row(
                    [
                        self.add_queue_btn,
                        self.process_queue_btn,
                        self.clear_queue_btn,
                    ],
                    spacing=8,
                    wrap=True
                ),
                self.queue_status,
                ft.Divider(height=10, color=COLOR_BORDER),
                ft.Text("Order & edit", size=11, weight=ft.FontWeight.W_500, color=COLOR_TEXT_MUTED),
                ft.Row(
                    [
                        self.move_up_btn,
                        self.move_down_btn,
                        self.merge_btn,
                        self.delete_btn,
                        self.undo_btn,
                    ],
                    spacing=8,
                    wrap=True
                ),
                ft.Row(
                    [
                        self.trim_start_field,
                        self.trim_duration_field,
                        self.trim_btn,
                    ],
                    spacing=8,
                    wrap=True,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER
                ),
            ],
            spacing=6,
            scroll=ft.ScrollMode.AUTO,
            expand=True
        )

        samples_dir = Path(__file__).resolve().parent.parent / "samples"
        sample_files = [
            ("intro template", samples_dir / "intro template.mp4"),
            ("outro template", samples_dir / "outro template.mp4"),
            ("intro&outro template", samples_dir / "intro&outro template.mp4"),
            ("landscape", samples_dir / "30 min - 4K Drone Aerial Footage - Relax Video with Soothing Music - Charming Ukrainian Rivers.mp4"),
            ("relaxing apex", samples_dir / "apex-but-it-s-relaxing-4k-ytmp4.savetube.vip.mp4")
        ]
        sample_tiles = []
        for label, path in sample_files:
            if not path.exists():
                continue

            async def _click(e, p=path):
                await self._on_sample_video(p)

            sample_tiles.append(
                ft.ListTile(
                    title=ft.Text(label, size=12, color=COLOR_TEXT),
                    leading=ft.Icon(ft.Icons.MOVIE_OUTLINED, color=COLOR_ACCENT, size=18),
                    dense=True,
                    on_click=_click,
                )
            )

        sample_videos_section = ft.Column(
            [
                ft.Text("Sample Videos", size=13, weight=ft.FontWeight.W_600, color=COLOR_TEXT),
                ft.Text("Click to load a demo clip", size=11, color=COLOR_TEXT_MUTED),
                ft.Container(
                    content=ft.Column(sample_tiles, spacing=2),
                    border=ft.Border.all(1, COLOR_BORDER),
                    border_radius=6,
                    bgcolor=COLOR_SURFACE,
                    padding=4,
                ),
            ],
            spacing=6,
        )

        self.clips_panel = ft.Container(
            content=clips_section,
            visible=False,
            expand=True,
            padding=ft.Padding.only(top=12)
        )
        self.clip_info_panel = ft.Container(
            content=clip_info_section,
            visible=False,
            expand=True,
            padding=ft.Padding.only(left=4, bottom=8)
        )
        self.clip_settings_panel = ft.Container(
            content=clip_settings_section,
            visible=False,
            expand=True,
            padding=ft.Padding.only(top=12)
        )
        self.left_settings_divider = ft.Divider(height=16, color=COLOR_BORDER, visible=False)
        self.center_clips_divider = ft.Divider(height=16, color=COLOR_BORDER, visible=False)
        self.right_samples_divider = ft.Divider(height=16, color=COLOR_BORDER)

        left_column = ft.Column(
            [
                source_split_section,
                self.left_settings_divider,
                self.clip_settings_panel,
            ],
            spacing=12,
            expand=True
        )

        center_column = ft.Column(
            [
                preview_section,
                self.center_clips_divider,
                self.clips_panel,
            ],
            spacing=12,
            expand=True
        )

        right_column = ft.Column(
            [
                self.clip_info_panel,
                self.right_samples_divider,
                sample_videos_section,
            ],
            spacing=12,
            expand=True
        )

        return ft.Container(
            content=ft.Row(
                [
                    ft.Container(
                        content=left_column,
                        expand=3,
                        padding=10,
                        bgcolor=COLOR_BG
                    ),
                    ft.VerticalDivider(width=1, color=COLOR_BORDER),
                    ft.Container(
                        content=center_column,
                        expand=4,
                        padding=10,
                        bgcolor=COLOR_BG
                    ),
                    ft.VerticalDivider(width=1, color=COLOR_BORDER),
                    ft.Container(
                        content=right_column,
                        expand=2,
                        padding=10,
                        bgcolor=COLOR_BG
                    ),
                ],
                expand=True,
                spacing=4,
                vertical_alignment=ft.CrossAxisAlignment.START
            ),
            expand=True,
            padding=8,
            bgcolor=COLOR_BG
        )

    def _on_interval_change(self, e) -> None:
        try:
            seconds = float(self.interval_field.value or 0)
            minutes = seconds / 60.0
            self.interval_minutes_label.value = f"= {minutes:.2f} min"
        except ValueError:
            self.interval_minutes_label.value = "= ?"
        if self.page:
            self.page.update()

    def _update_panel_visibility(self) -> None:
        has_clips = len(self.clips) > 0
        has_checked = len(self.selected_set) > 0
        show_info = (
            self.clip_info_panel.visible
            if hasattr(self, "clip_info_panel")
            else False
        )
        if hasattr(self, "clips_panel"):
            self.clips_panel.visible = has_clips
            self.center_clips_divider.visible = has_clips
        if hasattr(self, "clip_settings_panel"):
            if has_checked:
                self.clip_settings_panel.visible = True
                self.left_settings_divider.visible = True
            elif not has_checked and self.clip_settings_panel.visible:
                pass
        if self.page:
            self.page.update()

    def _on_close_clip_info(self, e) -> None:
        if hasattr(self, "clip_info_panel"):
            self.clip_info_panel.visible = False
            self.page.update()

    def _on_close_clip_settings(self, e) -> None:
        if hasattr(self, "clip_settings_panel"):
            self.clip_settings_panel.visible = False
            self.left_settings_divider.visible = False
            self.page.update()

    def _show_clip_info_panel(self) -> None:
        if hasattr(self, "clip_info_panel"):
            self.clip_info_panel.visible = True

    def _show_clip_settings_panel(self) -> None:
        if hasattr(self, "clip_settings_panel"):
            self.clip_settings_panel.visible = True
            self.left_settings_divider.visible = True

    def _hide_secondary_panels(self) -> None:
        if hasattr(self, "clips_panel"):
            self.clips_panel.visible = False
            self.center_clips_divider.visible = False
        if hasattr(self, "clip_info_panel"):
            self.clip_info_panel.visible = False
        if hasattr(self, "clip_settings_panel"):
            self.clip_settings_panel.visible = False
            self.left_settings_divider.visible = False

    def _sync_clips_from_groups(self) -> None:
        flat: List[Path] = []
        for g in self.clip_groups:
            flat.extend(g.get("clips") or [])
        self.clips = flat

    def _session_dirs(self) -> List[Path]:
        dirs: List[Path] = []
        for g in self.clip_groups:
            sd = g.get("session_dir")
            if sd and sd not in dirs:
                dirs.append(sd)
        if self.session_dir and self.session_dir not in dirs:
            dirs.append(self.session_dir)
        return dirs

    def _cleanup_all_sessions(self) -> None:
        for sd in self._session_dirs():
            try:
                cleanup_session(sd)
            except Exception:
                pass
        self.session_dir = None

    def _remove_group_for_source(self, source: Path) -> None:
        kept = []
        for g in self.clip_groups:
            if g.get("source") == source:
                sd = g.get("session_dir")
                if sd and sd != self.session_dir:
                    try:
                        cleanup_session(sd)
                    except Exception:
                        pass
            else:
                kept.append(g)
        self.clip_groups = kept

    def _add_clip_group(self, source: Path, session_dir: Path, clips: List[Path]) -> None:
        self._remove_group_for_source(source)
        self.clip_groups.append({
            "source": source,
            "session_dir": session_dir,
            "clips": list(clips),
            "expanded": True,
        })
        self.session_dir = session_dir
        self._sync_clips_from_groups()

    def _group_for_clip(self, clip: Path) -> Optional[dict]:
        for g in self.clip_groups:
            if clip in (g.get("clips") or []):
                return g
        return None

    def _on_toggle_group(self, index: int) -> None:
        if 0 <= index < len(self.clip_groups):
            g = self.clip_groups[index]
            g["expanded"] = not bool(g.get("expanded", True))
            self._refresh_clip_list()

    def _refresh_clip_list(self) -> None:
        self._sync_clips_from_groups()
        populate_clip_list(
            self.clip_list_view,
            self.clips,
            self._on_clip_selected,
            selected=self.selected_clip,
            selected_set=self.selected_set,
            on_toggle_select=self._on_toggle_select,
            groups=self.clip_groups,
            on_toggle_group=self._on_toggle_group,
        )
        self.delete_btn.disabled = len(self.selected_set) == 0
        self.download_batch_btn.disabled = len(self.selected_set) == 0 and len(self.clips) == 0
        self.export_editor_btn.disabled = len(self.clips) == 0
        self.send_editor_btn.disabled = len(self.clips) == 0
        self.undo_btn.disabled = len(self.deleted_stack) == 0
        self.merge_btn.disabled = len(self.selected_set) < 2
        has_sel = self.selected_clip is not None and self.selected_clip in self.clips
        self.move_up_btn.disabled = not has_sel
        self.move_down_btn.disabled = not has_sel
        self.trim_btn.disabled = not has_sel
        if hasattr(self, "clips_panel"):
            has_clips = len(self.clips) > 0
            self.clips_panel.visible = has_clips
            self.center_clips_divider.visible = has_clips
        if hasattr(self, "clip_settings_panel") and len(self.selected_set) > 0:
            self._show_clip_settings_panel()
        self.page.update()

    def _on_toggle_select(self, clip: Path) -> None:
        if clip in self.selected_set:
            self.selected_set.discard(clip)
        else:
            self.selected_set.add(clip)
        self.delete_btn.disabled = len(self.selected_set) == 0
        self.download_batch_btn.disabled = len(self.selected_set) == 0
        self.merge_btn.disabled = len(self.selected_set) < 2
        if len(self.selected_set) > 0:
            self._show_clip_settings_panel()
        else:
            self._on_close_clip_settings(None)
        self.page.update()

    async def _on_select_video(self, e) -> None:
        files = await self.file_picker.pick_files(
            allow_multiple=False,
            allowed_extensions=["mp4", "mov", "mkv", "avi", "webm"]
        )
        if files and len(files) > 0 and files[0].path:
            await self._load_video_from_path(Path(files[0].path))

    async def _on_sample_video(self, path: Path) -> None:
        if path.exists():
            await self._load_video_from_path(path)

    async def _load_video_from_path(self, path: Path) -> None:
        self._load_gen += 1
        load_id = self._load_gen

        self.select_btn.disabled = True
        self.progress.visible = True
        self.progress.value = 0.15
        self.status_text.value = "Loading video..."
        self.page.update()

        self.selected_clip = None
        self._current_tracks = []
        self._active_source = None
        self.download_clip_btn.disabled = True
        self.delete_btn.disabled = len(self.selected_set) == 0
        self.merge_btn.disabled = len(self.selected_set) < 2
        self.move_up_btn.disabled = True
        self.move_down_btn.disabled = True
        self.trim_btn.disabled = True
        self.track_dropdown.options = []
        self.track_dropdown.value = None
        self.extract_track_btn.disabled = True
        self.track_clip_switch.disabled = True
        self.clip_info_text.value = "Loading new video..."
        if hasattr(self, "clip_info_panel"):
            self.clip_info_panel.visible = False
        self._refresh_clip_list()

        self.video_path = path
        self.video_label.value = path.name
        self.process_btn.disabled = False
        self._active_source = path
        self.progress.value = 0.35
        self.status_text.value = "Reading tracks..."
        self.page.update()

        try:
            if load_id != self._load_gen:
                return

            self._current_tracks = await asyncio.to_thread(list_tracks, path)
            if load_id != self._load_gen:
                return

            audio = [t for t in self._current_tracks if t["type"] == "audio"]
            subs = [t for t in self._current_tracks if t["type"] == "subtitle"]
            self.clip_info_text.value = (
                f"ORIGINAL: {path.name}\n"
                f"Audio: {len(audio)} | Subtitles: {len(subs)}\n"
                "Process the video to work with clips."
            )
            self._refresh_track_labels()
            self.progress.value = 0.65
            self.status_text.value = "Loading preview..."
            self.page.update()

            async with self._preview_lock:
                if load_id != self._load_gen:
                    return
                await self._load_preview_with_tracks(path)

            if load_id != self._load_gen:
                return

            self.download_clip_btn.disabled = False
            self.progress.value = 1.0
            self.status_text.value = "Video loaded."
        except Exception as ex:
            if load_id == self._load_gen:
                self.clip_info_text.value = f"ORIGINAL: {path.name}\n({ex})"
                self.status_text.value = f"Load error: {str(ex)}"
        finally:
            if load_id == self._load_gen:
                self.select_btn.disabled = False
                self.progress.visible = False
                self.page.update()

    async def _on_clip_selected(self, clip: Path) -> None:
        async with self._preview_lock:
            self.selected_clip = clip
            self._active_source = clip
            self.download_clip_btn.disabled = False
            self._show_clip_info_panel()
            try:
                duration = get_video_duration(clip)
                size_mb = get_file_size_mb(clip)
                self._current_tracks = list_tracks(clip)
                audio = [t for t in self._current_tracks if t["type"] == "audio"]
                subs = [t for t in self._current_tracks if t["type"] == "subtitle"]
                disabled = self._disabled_for(clip)
                self.clip_info_text.value = (
                    f"Name: {clip.name}\n"
                    f"Duration: {duration:.1f}s ({duration/60:.2f} min)\n"
                    f"Size: {size_mb} MB\n"
                    f"Audio: {len(audio)} | Subtitles: {len(subs)} | Disabled: {len(disabled)}"
                )
                if not self.trim_duration_field.value:
                    self.trim_duration_field.value = f"{duration:.1f}"
                self._refresh_track_labels()
                await self._load_preview_with_tracks(clip)
            except Exception:
                self.clip_info_text.value = f"Name: {clip.name}\n(Track info unavailable)"
                self.track_dropdown.options = []
                self.extract_track_btn.disabled = True
                self.track_clip_switch.disabled = True
            self._refresh_clip_list()

    def _parse_float(self, field: ft.TextField, default: float = 0.0) -> float:
        try:
            return float(field.value or default)
        except ValueError:
            return default

    async def _on_process(self, e) -> None:
        if self._processing:
            return
        if not self.video_path or not self.video_path.exists():
            self.status_text.value = "Please select a valid video file first."
            self.page.update()
            return

        interval = self._parse_float(self.interval_field, DEFAULT_INTERVAL)
        start_offset = self._parse_float(self.start_offset_field, 0.0)
        end_offset = self._parse_float(self.end_offset_field, 0.0)
        prefix = (self.prefix_field.value or "clip").strip() or "clip"

        if interval <= 0:
            self.status_text.value = "Interval must be greater than 0."
            self.page.update()
            return

        self._processing = True
        self.process_btn.disabled = True
        self.select_btn.disabled = True
        self.download_clip_btn.disabled = True
        self.download_batch_btn.disabled = True
        self.export_editor_btn.disabled = True
        self.delete_btn.disabled = True
        self.progress.visible = True
        self.progress.value = 0
        self.status_text.value = "Processing... 0%"
        self.page.update()

        try:
            await clear_preview(self.preview)
        except Exception:
            pass
        self.page.update()
        session_dir = create_session_dir()
        self.session_dir = session_dir
        self.selected_clip = None

        result_holder: dict = {"clips": [], "error": None}
        video_path = self.video_path

        def worker():
            try:
                clips = split_video(
                    video_path=video_path,
                    output_dir=session_dir,
                    interval=interval,
                    start_offset=start_offset,
                    end_offset=end_offset,
                    prefix=prefix,
                    progress_callback=None
                )
                result_holder["clips"] = clips
            except Exception as ex:
                result_holder["error"] = str(ex)

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()

        while thread.is_alive():
            await asyncio.sleep(0.2)
            current = self.progress.value or 0
            if current < 0.9:
                self.progress.value = min(0.9, current + 0.05)
                self.status_text.value = f"Processing... {int(self.progress.value * 100)}%"
                self.page.update()

        if result_holder["error"]:
            self.status_text.value = f"Error: {result_holder['error']}"
            try:
                cleanup_session(session_dir)
            except Exception:
                pass
        else:
            new_clips = result_holder["clips"]
            if video_path:
                src_disabled = set(self._disabled_for(video_path))
                for clip in new_clips:
                    self.disabled_tracks[self._source_key(clip)] = set(src_disabled)
            self._add_clip_group(video_path, session_dir, new_clips)
            self.selected_set = {c for c in self.selected_set if c in self.clips}
            self.progress.value = 1.0
            self.status_text.value = (
                f"Done. {len(new_clips)} clip(s) for {video_path.name}. "
                f"Total {len(self.clips)} across {len(self.clip_groups)} source(s)."
            )
            self._refresh_clip_list()
            self.page.update()

        self.progress.visible = False
        self.process_btn.disabled = False
        self.select_btn.disabled = False
        self._processing = False
        self.page.update()

    def _on_app_close(self, e) -> None:
        self._processing = False
        try:
            self.preview.playlist = []
        except Exception:
            pass
        self._cleanup_all_sessions()
        self.clip_groups = []
        self.clips = []
