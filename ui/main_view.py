import asyncio
import flet as ft
from pathlib import Path
from typing import List, Optional, Set
import threading

from config import DEFAULT_INTERVAL, OUTPUT_PREFIX
from core.video_splitter import split_video
from core.video_info import get_video_duration
from core.track_tools import list_tracks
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
        self.selected_clip: Optional[Path] = None
        self.selected_set: Set[Path] = set()
        self.deleted_stack: List[Path] = []
        self.disabled_tracks: dict = {}
        self._preview_lock = asyncio.Lock()
        self._processing = False
        self._active_source: Optional[Path] = None

        self.file_picker = ft.FilePicker()
        self.save_picker = ft.FilePicker()

        self.interval_field = ft.TextField(label="Interval (seconds)", width=150)
        self.interval_field.value = str(DEFAULT_INTERVAL)
        self.interval_field.keyboard_type = ft.KeyboardType.NUMBER
        self.interval_field.on_change = self._on_interval_change

        self.interval_minutes_label = ft.Text("= 0.50 min", size=12, color="#666666")

        self.start_offset_field = ft.TextField(label="Start offset (s)", width=130)
        self.start_offset_field.value = "0"
        self.start_offset_field.keyboard_type = ft.KeyboardType.NUMBER

        self.end_offset_field = ft.TextField(label="End offset (s)", width=130)
        self.end_offset_field.value = "0"
        self.end_offset_field.keyboard_type = ft.KeyboardType.NUMBER

        self.prefix_field = ft.TextField(label="Clip name prefix", width=140)
        self.prefix_field.value = OUTPUT_PREFIX.rstrip("_")

        self.preset_dropdown = ft.Dropdown(label="Preset", width=180)
        self.preset_dropdown.options = []

        self.apply_preset_btn = ft.Button()
        self.apply_preset_btn.content = "Apply Preset"
        self.apply_preset_btn.on_click = self._on_apply_preset

        self.save_preset_btn = ft.Button()
        self.save_preset_btn.content = "Save as Preset"
        self.save_preset_btn.on_click = self._on_save_preset

        self.preset_name_field = ft.TextField(label="New preset name", width=160)
        self.preset_name_field.value = ""

        self.trim_start_field = ft.TextField(label="Trim start (s)", width=120)
        self.trim_start_field.value = "0"
        self.trim_start_field.keyboard_type = ft.KeyboardType.NUMBER

        self.trim_duration_field = ft.TextField(label="Trim duration (s)", width=130)
        self.trim_duration_field.value = ""
        self.trim_duration_field.keyboard_type = ft.KeyboardType.NUMBER

        self.video_label = ft.Text(
            "No video selected",
            size=13,
            color="#666666",
            overflow=ft.TextOverflow.ELLIPSIS,
            max_lines=1,
            expand=True
        )
        self.status_text = ft.Text("", size=12, color="#444444")

        self.progress = create_progress_bar()
        self.preview = create_preview_player()
        self.preview_container = ft.Container(
            content=self.preview,
            border=ft.Border.all(1, "#dddddd"),
            border_radius=6,
            padding=4
        )
        self.clip_list_view = create_clip_list(self._on_clip_selected)

        self.clip_info_text = ft.Text(
            "Select a clip to see details",
            size=12,
            color="#666666"
        )
        self.track_dropdown = ft.Dropdown(label="Track", width=280)
        self.track_dropdown.options = []

        self.extract_track_btn = ft.Button()
        self.extract_track_btn.content = "Extract Track"
        self.extract_track_btn.icon = ft.Icons.FILE_DOWNLOAD_OUTLINED
        self.extract_track_btn.on_click = self._on_extract_track
        self.extract_track_btn.disabled = True

        self.toggle_track_btn = ft.Button()
        self.toggle_track_btn.content = "Toggle Off/On"
        self.toggle_track_btn.icon = ft.Icons.TOGGLE_ON
        self.toggle_track_btn.on_click = self._on_toggle_track
        self.toggle_track_btn.disabled = True

        self.apply_tracks_all_btn = ft.Button()
        self.apply_tracks_all_btn.content = "Apply to all clips"
        self.apply_tracks_all_btn.on_click = self._on_apply_tracks_all

        self.reset_tracks_btn = ft.Button()
        self.reset_tracks_btn.content = "Enable all tracks"
        self.reset_tracks_btn.on_click = self._on_reset_tracks

        self.disable_all_tracks_btn = ft.Button()
        self.disable_all_tracks_btn.content = "Disable all tracks"
        self.disable_all_tracks_btn.on_click = self._on_disable_all_tracks

        self.load_source_btn = ft.Button()
        self.load_source_btn.content = "Load original video"
        self.load_source_btn.icon = ft.Icons.VIDEO_FILE
        self.load_source_btn.on_click = self._on_load_source

        self.rule_dropdown = ft.Dropdown(label="Track export rule", width=220)
        self.rule_dropdown.options = []

        self.apply_rule_btn = ft.Button()
        self.apply_rule_btn.content = "Apply Rule"
        self.apply_rule_btn.on_click = self._on_apply_rule

        self.apply_rule_all_btn = ft.Button()
        self.apply_rule_all_btn.content = "Apply Rule to All"
        self.apply_rule_all_btn.on_click = self._on_apply_rule_all

        self.rule_name_field = ft.TextField(label="New rule name", width=160)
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

        self.export_format_dropdown = ft.Dropdown(label="Export format", width=120)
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
        self.export_format_dropdown.options = [opt_mkv, opt_mp4, opt_mov, opt_webm]
        self.export_format_dropdown.value = "mkv"

        self.export_quality_dropdown = ft.Dropdown(label="Export quality", width=200)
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

        self.page.on_close = self._on_app_close
        self._on_interval_change(None)
        self._refresh_preset_dropdown()
        self._refresh_rule_dropdown()

    def build(self) -> ft.Control:
        controls_row = ft.Row(
            [
                self.interval_field,
                self.interval_minutes_label,
                self.start_offset_field,
                self.end_offset_field,
                self.prefix_field,
                self.process_btn
            ],
            spacing=10,
            wrap=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER
        )

        preset_row = ft.Row(
            [
                self.preset_dropdown,
                self.apply_preset_btn,
                self.preset_name_field,
                self.save_preset_btn
            ],
            spacing=10,
            wrap=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER
        )

        action_row = ft.Row(
            [
                self.download_clip_btn,
                self.download_batch_btn,
                self.export_editor_btn,
                self.delete_btn,
                self.undo_btn
            ],
            spacing=10,
            wrap=True
        )

        export_opts_row = ft.Row(
            [
                self.export_format_dropdown,
                self.export_quality_dropdown
            ],
            spacing=10,
            wrap=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER
        )

        reorder_row = ft.Row(
            [
                self.move_up_btn,
                self.move_down_btn,
                self.merge_btn
            ],
            spacing=10,
            wrap=True
        )

        trim_row = ft.Row(
            [
                self.trim_start_field,
                self.trim_duration_field,
                self.trim_btn
            ],
            spacing=10,
            wrap=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER
        )

        left_panel = ft.Column(
            [
                ft.Text("Source Video", size=14, weight=ft.FontWeight.W_600),
                ft.Row(
                    [self.select_btn, self.video_label],
                    spacing=12,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER
                ),
                ft.Row(
                    [self.save_project_btn, self.load_project_btn],
                    spacing=10,
                    wrap=True
                ),
                ft.Divider(height=10),
                ft.Text("Split Settings", size=14, weight=ft.FontWeight.W_600),
                controls_row,
                preset_row,
                self.progress,
                self.status_text,
                ft.Divider(height=10),
                ft.Text("Generated Clips (check to include in batch)", size=14, weight=ft.FontWeight.W_600),
                ft.Container(
                    content=self.clip_list_view,
                    border=ft.Border.all(1, "#dddddd"),
                    border_radius=6,
                    height=200,
                    expand=False
                ),
                action_row,
                export_opts_row,
                reorder_row,
                ft.Text("Trim selected clip", size=13, weight=ft.FontWeight.W_500),
                trim_row
            ],
            spacing=6,
            expand=True
        )
        left_panel.scroll = ft.ScrollMode.AUTO

        right_panel = ft.Column(spacing=6)
        right_panel.scroll = ft.ScrollMode.AUTO
        right_panel.controls = [
            ft.Text("Preview", size=14, weight=ft.FontWeight.W_600),
            self.preview_container,
            ft.Divider(height=10),
            ft.Text("Clip Info", size=14, weight=ft.FontWeight.W_600),
            self.clip_info_text,
            self.track_dropdown,
            ft.Row(
                [self.extract_track_btn, self.toggle_track_btn],
                spacing=8,
                wrap=True
            ),
            ft.Row(
                [
                    self.apply_tracks_all_btn,
                    self.reset_tracks_btn,
                    self.disable_all_tracks_btn,
                    self.load_source_btn
                ],
                spacing=8,
                wrap=True
            ),
            ft.Text("Track export rules", size=13, weight=ft.FontWeight.W_500),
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
            )
        ]

        return ft.Container(
            content=ft.Row(
                [
                    ft.Container(content=left_panel, expand=3, padding=12),
                    ft.VerticalDivider(width=1),
                    ft.Container(content=right_panel, expand=2, padding=12)
                ],
                expand=True,
                vertical_alignment=ft.CrossAxisAlignment.START
            ),
            expand=True,
            padding=8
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

    def _refresh_clip_list(self) -> None:
        populate_clip_list(
            self.clip_list_view,
            self.clips,
            self._on_clip_selected,
            selected=self.selected_clip,
            selected_set=self.selected_set,
            on_toggle_select=self._on_toggle_select
        )
        self.delete_btn.disabled = len(self.selected_set) == 0
        self.download_batch_btn.disabled = len(self.selected_set) == 0 and len(self.clips) == 0
        self.export_editor_btn.disabled = len(self.clips) == 0
        self.undo_btn.disabled = len(self.deleted_stack) == 0
        self.merge_btn.disabled = len(self.selected_set) < 2
        has_sel = self.selected_clip is not None and self.selected_clip in self.clips
        self.move_up_btn.disabled = not has_sel
        self.move_down_btn.disabled = not has_sel
        self.trim_btn.disabled = not has_sel
        self.page.update()

    def _on_toggle_select(self, clip: Path) -> None:
        if clip in self.selected_set:
            self.selected_set.discard(clip)
        else:
            self.selected_set.add(clip)
        self.delete_btn.disabled = len(self.selected_set) == 0
        self.download_batch_btn.disabled = len(self.selected_set) == 0
        self.merge_btn.disabled = len(self.selected_set) < 2
        self.page.update()

    async def _on_select_video(self, e) -> None:
        files = await self.file_picker.pick_files(
            allow_multiple=False,
            allowed_extensions=["mp4", "mov", "mkv", "avi", "webm"]
        )
        if files and len(files) > 0 and files[0].path:
            await clear_preview(self.preview)
            self.page.update()
            old_session = self.session_dir
            self.session_dir = None
            self.clips = []
            self.selected_set.clear()
            self.deleted_stack.clear()
            self.selected_clip = None
            self.disabled_tracks = {}
            self._current_tracks = []
            self._active_source = None
            self.download_clip_btn.disabled = True
            self.download_batch_btn.disabled = True
            self.export_editor_btn.disabled = True
            self.delete_btn.disabled = True
            self.undo_btn.disabled = True
            self.merge_btn.disabled = True
            self.move_up_btn.disabled = True
            self.move_down_btn.disabled = True
            self.trim_btn.disabled = True
            self.track_dropdown.options = []
            self.track_dropdown.value = None
            self.extract_track_btn.disabled = True
            self.toggle_track_btn.disabled = True
            self.clip_info_text.value = "Loading new video..."
            if old_session:
                cleanup_session(old_session)
            self._refresh_clip_list()
            self.page.update()
            await asyncio.sleep(0.05)

            self.video_path = Path(files[0].path)
            self.video_label.value = self.video_path.name
            self.process_btn.disabled = False
            self._active_source = self.video_path
            self.select_btn.disabled = True
            self.progress.visible = True
            self.progress.value = 0.2
            self.status_text.value = "Loading video..."
            self.page.update()
            try:
                self.progress.value = 0.4
                self.page.update()
                self._current_tracks = await asyncio.to_thread(list_tracks, self.video_path)
                audio = [t for t in self._current_tracks if t["type"] == "audio"]
                subs = [t for t in self._current_tracks if t["type"] == "subtitle"]
                self.clip_info_text.value = (
                    f"ORIGINAL: {self.video_path.name}\n"
                    f"Audio: {len(audio)} | Subtitles: {len(subs)}\n"
                    "Process the video to work with clips."
                )
                self._refresh_track_labels()
                self.progress.value = 0.7
                self.status_text.value = "Loading preview..."
                self.page.update()
                await self._load_preview_with_tracks(self.video_path)
                self.download_clip_btn.disabled = False
                self.progress.value = 1.0
                self.status_text.value = "Video loaded."
            except Exception as ex:
                self.clip_info_text.value = f"ORIGINAL: {self.video_path.name}\n({ex})"
                self.status_text.value = f"Load error: {str(ex)}"
            finally:
                self.select_btn.disabled = False
                self.progress.visible = False
                self.page.update()

    async def _on_clip_selected(self, clip: Path) -> None:
        async with self._preview_lock:
            self.selected_clip = clip
            self._active_source = clip
            self.download_clip_btn.disabled = False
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
                self.toggle_track_btn.disabled = True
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
        old_session = self.session_dir
        self.session_dir = create_session_dir()
        self.clips = []
        self.selected_set.clear()
        self.deleted_stack.clear()
        self.selected_clip = None
        if old_session:
            cleanup_session(old_session)

        result_holder: dict = {"clips": [], "error": None}
        video_path = self.video_path
        session_dir = self.session_dir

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
            self.clips = []
        else:
            self.clips = result_holder["clips"]
            self.selected_set = set(self.clips)
            if self.video_path:
                src_disabled = set(self._disabled_for(self.video_path))
                for clip in self.clips:
                    self.disabled_tracks[self._source_key(clip)] = set(src_disabled)
            self.progress.value = 1.0
            self.status_text.value = f"Done. {len(self.clips)} clip(s) created."
            self._refresh_clip_list()
            self.page.update()
            if self.clips:
                await asyncio.sleep(0.1)
                await self._on_clip_selected(self.clips[0])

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
        if self.session_dir:
            try:
                cleanup_session(self.session_dir)
            except Exception:
                pass
            self.session_dir = None
