import asyncio
from pathlib import Path
from typing import List, Optional, Set

import flet as ft
import shutil

from config import DEFAULT_INTERVAL
from core.clip_ops import trim_clip, merge_clips
from core.video_info import get_video_duration
from core.zip_packer import pack_clips
from core.handoff import export_editor_pack
from core.export_convert import export_clip, format_extension
from utils.file_utils import create_session_dir


class ClipOpsHandlers:
    clips: List[Path]
    selected_clip: Optional[Path]
    selected_set: Set[Path]
    deleted_stack: List[Path]
    session_dir: Optional[Path]
    video_path: Optional[Path]
    _active_source: Optional[Path]
    page: ft.Page
    progress: ft.ProgressBar
    status_text: ft.Text
    clip_info_text: ft.Text
    download_clip_btn: ft.Button
    download_batch_btn: ft.Button
    export_editor_btn: ft.Button
    export_format_dropdown: ft.Dropdown
    export_quality_dropdown: ft.Dropdown
    delete_btn: ft.Button
    undo_btn: ft.Button
    move_up_btn: ft.Button
    move_down_btn: ft.Button
    merge_btn: ft.Button
    trim_btn: ft.Button
    trim_start_field: ft.TextField
    trim_duration_field: ft.TextField
    save_picker: ft.FilePicker
    interval_field: ft.TextField
    start_offset_field: ft.TextField
    end_offset_field: ft.TextField
    prefix_field: ft.TextField
    disabled_tracks: dict

    def _refresh_clip_list(self) -> None:
        return

    async def _on_clip_selected(self, clip: Path) -> None:
        return

    def _export_with_track_settings(self, source: Path, dest: Path) -> None:
        return

    def _disabled_for(self, path: Path) -> set:
        return set()

    def _parse_float(self, field: ft.TextField, default: float = 0.0) -> float:
        try:
            return float(field.value or default)
        except ValueError:
            return default

    def _on_move_up(self, e) -> None:
        if not self.selected_clip or self.selected_clip not in self.clips:
            return
        idx = self.clips.index(self.selected_clip)
        if idx <= 0:
            return
        self.clips[idx - 1], self.clips[idx] = self.clips[idx], self.clips[idx - 1]
        self._refresh_clip_list()
        self.status_text.value = f"Moved up: {self.selected_clip.name}"
        self.page.update()

    def _on_move_down(self, e) -> None:
        if not self.selected_clip or self.selected_clip not in self.clips:
            return
        idx = self.clips.index(self.selected_clip)
        if idx >= len(self.clips) - 1:
            return
        self.clips[idx + 1], self.clips[idx] = self.clips[idx], self.clips[idx + 1]
        self._refresh_clip_list()
        self.status_text.value = f"Moved down: {self.selected_clip.name}"
        self.page.update()

    async def _on_merge_selected(self, e) -> None:
        to_merge = [c for c in self.clips if c in self.selected_set]
        if len(to_merge) < 2:
            self.status_text.value = "Select at least 2 clips to merge."
            self.page.update()
            return
        if not self.session_dir:
            self.session_dir = create_session_dir()
        path = await self.save_picker.save_file(
            dialog_title="Save merged clip as",
            file_name="merged.mkv",
            allowed_extensions=["mkv", "mp4"]
        )
        if not path:
            return
        try:
            self.progress.visible = True
            self.progress.value = 0.2
            self.status_text.value = f"Merging {len(to_merge)} clips..."
            self.merge_btn.disabled = True
            self.page.update()
            dest = Path(path)
            await asyncio.to_thread(merge_clips, to_merge, dest)
            self.progress.value = 1.0
            self.status_text.value = f"Merged: {dest.name}"
            sess = self.session_dir
            if sess and (dest.parent == sess or str(dest).startswith(str(sess))):
                self.clips.append(dest)
                self.selected_set.add(dest)
                self._refresh_clip_list()
        except Exception as ex:
            self.status_text.value = f"Merge error: {str(ex)}"
        finally:
            self.merge_btn.disabled = len(self.selected_set) < 2
            self.progress.visible = False
            self.page.update()

    async def _on_apply_trim(self, e) -> None:
        if not self.selected_clip or not self.selected_clip.exists():
            self.status_text.value = "Select a clip first."
            self.page.update()
            return
        start = self._parse_float(self.trim_start_field, 0.0)
        duration = self._parse_float(self.trim_duration_field, 0.0)
        if duration <= 0:
            try:
                full = await asyncio.to_thread(get_video_duration, self.selected_clip)
                duration = max(0.1, full - start)
            except Exception:
                self.status_text.value = "Enter a valid trim duration."
                self.page.update()
                return
        if not self.session_dir:
            self.session_dir = create_session_dir()
        path = await self.save_picker.save_file(
            dialog_title="Save trimmed clip as",
            file_name=f"{self.selected_clip.stem}_trim.mkv",
            allowed_extensions=["mkv", "mp4"]
        )
        if not path:
            return
        try:
            self.progress.visible = True
            self.progress.value = 0.3
            self.status_text.value = "Trimming clip..."
            self.trim_btn.disabled = True
            self.page.update()
            dest = Path(path)
            await asyncio.to_thread(trim_clip, self.selected_clip, dest, start, duration)
            self.progress.value = 1.0
            self.status_text.value = f"Trimmed: {dest.name}"
            sess = self.session_dir
            if sess and (dest.parent == sess or str(dest).startswith(str(sess))):
                self.clips.append(dest)
                self.selected_set.add(dest)
                self._refresh_clip_list()
                await self._on_clip_selected(dest)
        except Exception as ex:
            self.status_text.value = f"Trim error: {str(ex)}"
        finally:
            self.trim_btn.disabled = self.selected_clip is None
            self.progress.visible = False
            self.page.update()

    async def _on_export_editor(self, e) -> None:
        to_export = [c for c in self.clips if c in self.selected_set] if self.selected_set else list(self.clips)
        if not to_export:
            self.status_text.value = "No clips to export. Process a video first."
            self.page.update()
            return
        dest_dir = None
        try:
            if hasattr(self.save_picker, "get_directory_path"):
                dest_dir = await self.save_picker.get_directory_path(
                    dialog_title="Choose folder for editor pack"
                )
        except Exception:
            dest_dir = None
        if not dest_dir:
            marker = await self.save_picker.save_file(
                dialog_title="Save editor pack (choose folder via file name)",
                file_name="handoff.json",
                allowed_extensions=["json"]
            )
            if not marker:
                return
            dest_dir = str(Path(marker).parent / "editor_pack")
        try:
            self.progress.visible = True
            self.progress.value = 0.2
            self.status_text.value = "Exporting editor pack..."
            self.export_editor_btn.disabled = True
            self.page.update()
            settings = {
                "interval": self._parse_float(self.interval_field, DEFAULT_INTERVAL),
                "start_offset": self._parse_float(self.start_offset_field, 0.0),
                "end_offset": self._parse_float(self.end_offset_field, 0.0),
                "prefix": (self.prefix_field.value or "clip").strip() or "clip"
            }
            out = await asyncio.to_thread(
                export_editor_pack,
                Path(dest_dir),
                self.video_path,
                to_export,
                self.disabled_tracks,
                settings,
                True
            )
            self.progress.value = 1.0
            self.status_text.value = (
                f"Editor pack saved: {out} ({len(to_export)} clip(s), handoff.json + media/)"
            )
        except Exception as ex:
            self.status_text.value = f"Editor export error: {str(ex)}"
        finally:
            self.export_editor_btn.disabled = len(self.clips) == 0
            self.progress.visible = False
            self.page.update()

    async def _on_download_batch(self, e) -> None:
        to_pack = list(self.selected_set) if self.selected_set else list(self.clips)
        if not to_pack or not self.session_dir:
            self.status_text.value = "No clips selected for batch."
            self.page.update()
            return

        path = await self.save_picker.save_file(
            dialog_title="Save batch ZIP as",
            file_name="clips_batch.zip",
            allowed_extensions=["zip"]
        )
        if path:
            try:
                self.progress.visible = True
                self.progress.value = 0.05
                fmt = self.export_format_dropdown.value or "mkv"
                quality = self.export_quality_dropdown.value or "copy"
                ext = format_extension(fmt)
                self.status_text.value = f"Exporting batch as {fmt.upper()} ({quality})..."
                self.download_batch_btn.disabled = True
                self.page.update()
                export_dir = self.session_dir / "_export"
                if export_dir.exists():
                    await asyncio.to_thread(shutil.rmtree, export_dir, True)
                export_dir.mkdir(parents=True, exist_ok=True)
                exported = []
                total = len(to_pack)
                for i, clip in enumerate(to_pack):
                    dest = export_dir / f"{clip.stem}.{ext}"
                    disabled = self._disabled_for(clip)
                    await asyncio.to_thread(
                        export_clip,
                        clip,
                        dest,
                        fmt,
                        quality,
                        set(disabled)
                    )
                    exported.append(dest)
                    self.progress.value = 0.05 + 0.7 * ((i + 1) / total)
                    self.status_text.value = f"Exporting {i + 1}/{total}..."
                    self.page.update()
                    await asyncio.sleep(0.02)
                self.status_text.value = "Creating ZIP..."
                self.page.update()
                zip_path = await asyncio.to_thread(pack_clips, exported, self.session_dir)
                self.progress.value = 0.9
                self.page.update()
                await asyncio.to_thread(shutil.copy2, zip_path, path)
                self.progress.value = 1.0
                self.status_text.value = (
                    f"Batch saved: {Path(path).name} ({len(exported)} clips, {fmt}/{quality})"
                )
            except Exception as ex:
                self.status_text.value = f"ZIP error: {str(ex)}"
            finally:
                self.download_batch_btn.disabled = len(self.selected_set) == 0 and len(self.clips) == 0
                self.progress.visible = False
                self.page.update()

    def _on_delete_selected(self, e) -> None:
        if not self.selected_set:
            return
        for clip in list(self.selected_set):
            if clip in self.clips:
                self.clips.remove(clip)
                self.deleted_stack.append(clip)
            self.selected_set.discard(clip)
            if self.selected_clip == clip:
                self.selected_clip = None
                self.download_clip_btn.disabled = True
                self.clip_info_text.value = "Select a clip to see details"
        self._refresh_clip_list()
        self.status_text.value = f"Deleted. Undo available ({len(self.deleted_stack)})."
        self.page.update()

    def _on_undo_delete(self, e) -> None:
        if not self.deleted_stack:
            return
        self.status_text.value = "Restoring..."
        self.page.update()
        clip = self.deleted_stack.pop()
        if clip not in self.clips:
            self.clips.append(clip)
            self.clips.sort(key=lambda p: p.name)
            self.selected_set.add(clip)
        self._refresh_clip_list()
        self.status_text.value = f"Restored {clip.name}"
        self.page.update()

    async def _on_download_clip(self, e) -> None:
        source = self.selected_clip or self._active_source or self.video_path
        if not source or not source.exists():
            self.status_text.value = "No clip or video selected."
            self.page.update()
            return
        fmt = self.export_format_dropdown.value or "mkv"
        quality = self.export_quality_dropdown.value or "copy"
        ext = format_extension(fmt)
        path = await self.save_picker.save_file(
            dialog_title="Save as",
            file_name=f"{source.stem}.{ext}",
            allowed_extensions=["mp4", "mkv", "mov", "webm"]
        )
        if path:
            try:
                self.progress.visible = True
                self.progress.value = 0.2
                self.status_text.value = f"Exporting {fmt.upper()} ({quality})..."
                self.download_clip_btn.disabled = True
                self.page.update()
                await asyncio.sleep(0.05)
                disabled = self._disabled_for(source)
                self.progress.value = 0.4
                self.status_text.value = (
                    f"Writing {fmt.upper()}... "
                    + ("trying fast copy, may encode if needed" if quality == "copy" else "encoding")
                )
                self.page.update()
                await asyncio.to_thread(
                    export_clip,
                    source,
                    Path(path),
                    fmt,
                    quality,
                    set(disabled)
                )
                self.progress.value = 1.0
                extra = f" (excluded {len(disabled)} track(s))" if disabled else ""
                self.status_text.value = f"Saved: {Path(path).name} [{fmt}/{quality}]{extra}"
            except Exception as ex:
                self.status_text.value = f"Save error: {str(ex)}"
            finally:
                self.download_clip_btn.disabled = False
                self.progress.visible = False
                self.page.update()
