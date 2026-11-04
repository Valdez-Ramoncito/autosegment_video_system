import asyncio
from pathlib import Path
from typing import List, Optional, Set

import flet as ft

from config import DEFAULT_INTERVAL
from core import manifest as manifest_mod
from core import presets as presets_mod
from core.track_tools import list_tracks


class ProjectHandlers:
    page: ft.Page
    progress: ft.ProgressBar
    status_text: ft.Text
    interval_field: ft.TextField
    start_offset_field: ft.TextField
    end_offset_field: ft.TextField
    prefix_field: ft.TextField
    preset_dropdown: ft.Dropdown
    preset_name_field: ft.TextField
    video_path: Optional[Path]
    video_label: ft.Text
    process_btn: ft.Button
    clips: List[Path]
    selected_set: Set[Path]
    deleted_stack: List[Path]
    selected_clip: Optional[Path]
    disabled_tracks: dict
    session_dir: Optional[Path]
    _active_source: Optional[Path]
    _current_tracks: list
    _processing: bool
    file_picker: ft.FilePicker
    save_picker: ft.FilePicker
    select_btn: ft.Button
    load_project_btn: ft.Button
    download_clip_btn: ft.Button

    def _parse_float(self, field: ft.TextField, default: float = 0.0) -> float:
        try:
            return float(field.value or default)
        except ValueError:
            return default

    def _on_interval_change(self, e) -> None:
        return

    def _refresh_clip_list(self) -> None:
        return

    async def _on_clip_selected(self, clip: Path) -> None:
        return

    def _refresh_track_labels(self) -> None:
        return

    async def _load_preview_with_tracks(self, source: Path) -> None:
        return

    def _refresh_preset_dropdown(self) -> None:
        presets = presets_mod.list_presets()
        options = []
        for p in presets:
            opt = ft.dropdown.Option()
            opt.key = p["name"]
            opt.text = p["name"]
            options.append(opt)
        self.preset_dropdown.options = options
        if options:
            if not self.preset_dropdown.value or self.preset_dropdown.value not in [o.key for o in options]:
                self.preset_dropdown.value = options[0].key
        else:
            self.preset_dropdown.value = None
        if self.page:
            self.page.update()

    def _on_apply_preset(self, e) -> None:
        name = self.preset_dropdown.value
        if not name:
            self.status_text.value = "Choose a preset first."
            self.page.update()
            return
        preset = presets_mod.get_preset(name)
        if not preset:
            self.status_text.value = f"Preset not found: {name}"
            self.page.update()
            return
        self.interval_field.value = str(preset.get("interval", DEFAULT_INTERVAL))
        self.start_offset_field.value = str(preset.get("start_offset", 0))
        self.end_offset_field.value = str(preset.get("end_offset", 0))
        self.prefix_field.value = str(preset.get("prefix") or "clip")
        self._on_interval_change(None)
        self.status_text.value = f"Preset applied: {name}"
        self.page.update()

    def _on_save_preset(self, e) -> None:
        name = (self.preset_name_field.value or "").strip()
        if not name:
            self.status_text.value = "Enter a name for the new preset."
            self.page.update()
            return
        try:
            presets_mod.save_user_preset(
                name=name,
                interval=self._parse_float(self.interval_field, DEFAULT_INTERVAL),
                start_offset=self._parse_float(self.start_offset_field, 0.0),
                end_offset=self._parse_float(self.end_offset_field, 0.0),
                prefix=(self.prefix_field.value or "clip").strip() or "clip"
            )
            self._refresh_preset_dropdown()
            self.preset_dropdown.value = name
            self.preset_name_field.value = ""
            self.status_text.value = f"Preset saved: {name}"
        except Exception as ex:
            self.status_text.value = f"Save preset error: {str(ex)}"
        self.page.update()

    async def _on_save_project(self, e) -> None:
        if not self.video_path and not self.clips:
            self.status_text.value = "Nothing to save. Select a video or process clips first."
            self.page.update()
            return
        path = await self.save_picker.save_file(
            dialog_title="Save project as",
            file_name="project.json",
            allowed_extensions=["json"]
        )
        if not path:
            return
        try:
            self.progress.visible = True
            self.progress.value = 0.3
            self.status_text.value = "Saving project..."
            self.page.update()
            data = manifest_mod.build_manifest(
                source_video=self.video_path,
                interval=self._parse_float(self.interval_field, DEFAULT_INTERVAL),
                start_offset=self._parse_float(self.start_offset_field, 0.0),
                end_offset=self._parse_float(self.end_offset_field, 0.0),
                prefix=(self.prefix_field.value or "clip").strip() or "clip",
                clips=list(self.clips),
                selected_set=set(self.selected_set),
                disabled_tracks=self.disabled_tracks
            )
            manifest_mod.save_manifest(data, Path(path))
            self.progress.value = 1.0
            note = ""
            if self.session_dir and self.clips:
                note = " Export clips before closing if you need them after restart."
            self.status_text.value = f"Project saved: {Path(path).name}.{note}"
        except Exception as ex:
            self.status_text.value = f"Save project error: {str(ex)}"
        finally:
            self.progress.visible = False
            self.page.update()

    async def _on_load_project(self, e) -> None:
        if self._processing:
            self.status_text.value = "Wait for processing to finish before loading a project."
            self.page.update()
            return
        files = await self.file_picker.pick_files(
            allow_multiple=False,
            allowed_extensions=["json"]
        )
        if not files or not files[0].path:
            return
        try:
            self.progress.visible = True
            self.progress.value = 0.2
            self.status_text.value = "Loading project..."
            self.select_btn.disabled = True
            self.load_project_btn.disabled = True
            self.page.update()
            raw = manifest_mod.load_manifest(Path(files[0].path))
            applied = manifest_mod.apply_manifest(raw)
            self.interval_field.value = str(applied["interval"])
            self.start_offset_field.value = str(applied["start_offset"])
            self.end_offset_field.value = str(applied["end_offset"])
            self.prefix_field.value = applied["prefix"]
            self._on_interval_change(None)
            self.video_path = applied["source_video"]
            if self.video_path:
                self.video_label.value = self.video_path.name
                self.process_btn.disabled = False
            else:
                self.video_label.value = "No video selected (path missing on disk)"
                self.process_btn.disabled = True
            self.clips = list(applied["clips"])
            self.selected_set = set(applied["selected_set"])
            self.deleted_stack.clear()
            self.selected_clip = None
            self.disabled_tracks = dict(applied["disabled_tracks"])
            if self.clips:
                parent = self.clips[0].parent
                self.session_dir = parent
            self.progress.value = 0.6
            self.page.update()
            self._refresh_clip_list()
            notes = []
            if applied["missing_source"]:
                notes.append("source video not found")
            if applied["missing_clip_count"]:
                notes.append(f"{applied['missing_clip_count']} clip(s) missing")
            if self.clips:
                await self._on_clip_selected(self.clips[0])
            elif self.video_path and self.video_path.exists():
                self._active_source = self.video_path
                try:
                    self._current_tracks = await asyncio.to_thread(list_tracks, self.video_path)
                    self._refresh_track_labels()
                    await self._load_preview_with_tracks(self.video_path)
                    self.download_clip_btn.disabled = False
                except Exception:
                    pass
            self.progress.value = 1.0
            extra = f" ({', '.join(notes)})" if notes else ""
            self.status_text.value = (
                f"Project loaded: {len(self.clips)} clip(s){extra}"
            )
        except Exception as ex:
            self.status_text.value = f"Load project error: {str(ex)}"
        finally:
            self.select_btn.disabled = False
            self.load_project_btn.disabled = False
            self.progress.visible = False
            self.page.update()
