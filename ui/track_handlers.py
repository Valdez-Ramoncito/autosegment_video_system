import asyncio
from pathlib import Path
from typing import List, Optional, Set

import flet as ft
import flet_video as ftv

from core.track_tools import extract_track, list_tracks, subtitle_extension, audio_extension
from core.video_info import get_video_duration
from core import batch_rules as batch_rules_mod
from utils.file_utils import get_file_size_mb
from ui.preview_player import load_clip, clear_preview
from ui import track_actions


class TrackHandlers:
    disabled_tracks: dict
    _current_tracks: list
    _active_source: Optional[Path]
    selected_clip: Optional[Path]
    video_path: Optional[Path]
    clips: List[Path]
    session_dir: Optional[Path]
    page: ft.Page
    preview: ftv.Video
    track_dropdown: ft.Dropdown
    extract_track_btn: ft.Button
    track_clip_switch: ft.Switch
    track_all_switch: ft.Switch
    progress: ft.ProgressBar
    status_text: ft.Text
    clip_info_text: ft.Text
    download_clip_btn: ft.Button
    save_picker: ft.FilePicker
    _processing: bool
    rule_dropdown: ft.Dropdown
    rule_name_field: ft.TextField

    def _source_key(self, path: Path) -> str:
        return track_actions.source_key(path)

    def _disabled_for(self, path: Path) -> set:
        return track_actions.disabled_for(self.disabled_tracks, path)

    def _set_track_switches(self, clip_on=None, all_on=None) -> None:
        self._updating_track_switches = True
        try:
            if clip_on is not None:
                self.track_clip_switch.value = clip_on
            if all_on is not None:
                self.track_all_switch.value = all_on
        finally:
            self._updating_track_switches = False

    def _on_track_dropdown_change(self, e) -> None:
        source = self._active_source or self.selected_clip or self.video_path
        if not source or not self.track_dropdown.value:
            return
        disabled = self._disabled_for(source)
        try:
            idx = int(self.track_dropdown.value)
            self._set_track_switches(clip_on=(idx not in disabled))
        except ValueError:
            self._set_track_switches(clip_on=True)
        if self.page:
            self.page.update()

    def _refresh_track_labels(self) -> None:
        source = self._active_source
        if not source:
            return
        disabled = self._disabled_for(source)
        options = []
        for t in self._current_tracks:
            if t["type"] not in ("audio", "subtitle"):
                continue
            state = "OFF" if t["index"] in disabled else "ON"
            label = f"[{state}] [{t['type']}] #{t['index']} {t['codec']}"
            if t.get("language"):
                label += f" ({t['language']})"
            opt = ft.dropdown.Option()
            opt.key = str(t["index"])
            opt.text = label
            options.append(opt)
        self.track_dropdown.options = options
        if options:
            if not self.track_dropdown.value or self.track_dropdown.value not in [o.key for o in options]:
                self.track_dropdown.value = options[0].key
        else:
            self.track_dropdown.value = None
        self.extract_track_btn.disabled = len(options) == 0
        self.track_clip_switch.disabled = len(options) == 0
        clip_on = True
        if options and self.track_dropdown.value:
            try:
                idx = int(self.track_dropdown.value)
                clip_on = idx not in disabled
            except ValueError:
                clip_on = True
        self._set_track_switches(clip_on=clip_on)
        self.page.update()

    def _export_with_track_settings(self, source: Path, dest: Path) -> None:
        track_actions.export_with_track_settings(source, dest, self.disabled_tracks)

    async def _load_preview_with_tracks(self, source: Path) -> None:
        try:
            out = await asyncio.to_thread(
                track_actions.build_preview_file,
                source,
                self.disabled_tracks,
                self.session_dir
            )
            if self.session_dir is None and out != source:
                self.session_dir = out.parent
            await load_clip(self.preview, out)
            self.page.update()
        except Exception:
            try:
                await load_clip(self.preview, source)
            except Exception:
                pass
            self.page.update()

    async def _run_track_action(self, message: str, action) -> None:
        self.progress.visible = True
        self.progress.value = 0.2
        self.status_text.value = message
        self.page.update()
        try:
            self.progress.value = 0.5
            self.page.update()
            await action()
            self.progress.value = 1.0
            self.page.update()
        except Exception as ex:
            self.status_text.value = f"Track action error: {str(ex)}"
        finally:
            self.progress.visible = False
            self.page.update()

    async def _on_extract_track(self, e) -> None:
        source = self._active_source or self.selected_clip or self.video_path
        if not source or not self.track_dropdown.value:
            return
        idx = int(self.track_dropdown.value)
        track = next((t for t in self._current_tracks if t["index"] == idx), None)
        if not track:
            return
        if track["type"] == "audio":
            ext = audio_extension(track.get("codec", ""))
        else:
            ext = subtitle_extension(track.get("codec", ""))
        default_name = f"{source.stem}_track{idx}.{ext}"
        path = await self.save_picker.save_file(
            dialog_title="Extract track as",
            file_name=default_name,
            allowed_extensions=[ext, "mkv", "mp4", "m4a", "aac", "ass", "srt", "sup", "vtt"]
        )
        if path:
            try:
                self.progress.visible = True
                self.progress.value = 0.3
                self.status_text.value = "Extracting track..."
                self.page.update()
                await asyncio.to_thread(extract_track, source, idx, Path(path))
                self.progress.value = 1.0
                self.status_text.value = f"Track extracted: {Path(path).name}"
            except Exception as ex:
                self.status_text.value = f"Extract error: {str(ex)}"
            finally:
                self.progress.visible = False
                self.page.update()

    async def _on_track_clip_switch(self, e) -> None:
        if getattr(self, "_updating_track_switches", False):
            return
        source = self._active_source or self.selected_clip or self.video_path
        if not source or not self.track_dropdown.value:
            return
        idx = int(self.track_dropdown.value)
        disabled = self._disabled_for(source)
        want_on = bool(self.track_clip_switch.value)
        if want_on:
            disabled.discard(idx)
            msg = f"Enabling track #{idx}..."
            done = f"Track #{idx} enabled (preview + download)"
        else:
            disabled.add(idx)
            msg = f"Disabling track #{idx}..."
            done = f"Track #{idx} disabled (preview + download)"

        async def action():
            self._refresh_track_labels()
            await self._load_preview_with_tracks(source)
            self.status_text.value = done

        await self._run_track_action(msg, action)

    async def _on_track_all_switch(self, e) -> None:
        if getattr(self, "_updating_track_switches", False):
            return
        if bool(self.track_all_switch.value):
            await self._on_reset_tracks(e)
        else:
            await self._on_disable_all_tracks(e)

    async def _on_apply_tracks_all(self, e) -> None:
        source = self._active_source or self.selected_clip or self.video_path
        if not source:
            self.status_text.value = "Select a video or clip first."
            self.page.update()
            return

        async def action():
            template = set(self._disabled_for(source))
            if self.video_path:
                self.disabled_tracks[self._source_key(self.video_path)] = set(template)
            for clip in self.clips:
                self.disabled_tracks[self._source_key(clip)] = set(template)
            self._refresh_track_labels()
            await self._load_preview_with_tracks(source)
            self.status_text.value = f"Track settings applied to source + {len(self.clips)} clip(s)."

        await self._run_track_action("Applying track settings...", action)

    async def _on_reset_tracks(self, e) -> None:
        source = self._active_source or self.selected_clip or self.video_path

        async def action():
            if source:
                self.disabled_tracks[self._source_key(source)] = set()
            if self.video_path:
                self.disabled_tracks[self._source_key(self.video_path)] = set()
            for clip in self.clips:
                self.disabled_tracks[self._source_key(clip)] = set()
            self._refresh_track_labels()
            self._set_track_switches(all_on=True)
            if source:
                await self._load_preview_with_tracks(source)
            self.status_text.value = "All tracks enabled on source and clips."

        await self._run_track_action("Enabling all tracks...", action)

    async def _on_disable_all_tracks(self, e) -> None:
        source = self._active_source or self.selected_clip or self.video_path
        if not source:
            return

        async def action():
            all_idx = {
                t["index"] for t in self._current_tracks
                if t["type"] in ("audio", "subtitle")
            }
            if source:
                self.disabled_tracks[self._source_key(source)] = set(all_idx)
            if self.video_path:
                self.disabled_tracks[self._source_key(self.video_path)] = set(all_idx)
            for clip in self.clips:
                self.disabled_tracks[self._source_key(clip)] = set(all_idx)
            self._refresh_track_labels()
            self._set_track_switches(all_on=False)
            await self._load_preview_with_tracks(source)
            self.status_text.value = (
                f"All audio/subtitle tracks disabled on source + {len(self.clips)} clip(s)."
            )

        await self._run_track_action("Disabling all tracks...", action)

    async def _on_load_source(self, e) -> None:
        if not self.video_path or not self.video_path.exists():
            self.status_text.value = "No original video selected."
            self.page.update()
            return
        self._active_source = self.video_path
        self.selected_clip = None
        try:
            self.progress.visible = True
            self.progress.value = 0.3
            self.status_text.value = "Loading original video..."
            self.page.update()
            self._current_tracks = await asyncio.to_thread(list_tracks, self.video_path)
            duration = await asyncio.to_thread(get_video_duration, self.video_path)
            size_mb = get_file_size_mb(self.video_path)
            audio = [t for t in self._current_tracks if t["type"] == "audio"]
            subs = [t for t in self._current_tracks if t["type"] == "subtitle"]
            self.clip_info_text.value = (
                f"ORIGINAL: {self.video_path.name}\n"
                f"Duration: {duration:.1f}s ({duration/60:.2f} min)\n"
                f"Size: {size_mb} MB\n"
                f"Audio: {len(audio)} | Subtitles: {len(subs)}"
            )
            self._refresh_track_labels()
            await self._load_preview_with_tracks(self.video_path)
            self.download_clip_btn.disabled = False
            self.status_text.value = "Original video loaded."
        except Exception as ex:
            self.clip_info_text.value = f"ORIGINAL: {self.video_path.name}\n({ex})"
            self.status_text.value = f"Load error: {str(ex)}"
        finally:
            self.progress.visible = False
            self.page.update()

    def _refresh_rule_dropdown(self) -> None:
        rules = batch_rules_mod.list_rules()
        options = []
        for r in rules:
            opt = ft.dropdown.Option()
            opt.key = r["name"]
            opt.text = r["name"]
            options.append(opt)
        self.rule_dropdown.options = options
        if options:
            if not self.rule_dropdown.value or self.rule_dropdown.value not in [o.key for o in options]:
                self.rule_dropdown.value = options[0].key
        else:
            self.rule_dropdown.value = None
        if self.page:
            self.page.update()

    def _on_save_rule(self, e) -> None:
        name = (self.rule_name_field.value or "").strip()
        source = self._active_source or self.selected_clip or self.video_path
        if not source:
            self.status_text.value = "Select a video or clip first."
            self.page.update()
            return
        disabled = self._disabled_for(source)
        try:
            batch_rules_mod.save_rule_from_tracks(name, self._current_tracks, set(disabled))
            self._refresh_rule_dropdown()
            self.rule_dropdown.value = name
            self.rule_name_field.value = ""
            self.status_text.value = f"Rule saved: {name} ({len(disabled)} track condition(s))"
        except Exception as ex:
            self.status_text.value = f"Save rule error: {str(ex)}"
        self.page.update()

    async def _on_apply_rule(self, e) -> None:
        name = self.rule_dropdown.value
        source = self._active_source or self.selected_clip or self.video_path
        if not name:
            self.status_text.value = "Choose a track export rule first."
            self.page.update()
            return
        if not source:
            self.status_text.value = "Select a video or clip first."
            self.page.update()
            return
        rule = batch_rules_mod.get_rule(name)
        if not rule:
            self.status_text.value = f"Rule not found: {name}"
            self.page.update()
            return

        async def action():
            matched = batch_rules_mod.match_disabled_indexes(self._current_tracks, rule)
            self.disabled_tracks[self._source_key(source)] = set(matched)
            self._refresh_track_labels()
            await self._load_preview_with_tracks(source)
            self.status_text.value = f"Rule '{name}' applied: {len(matched)} track(s) off."

        await self._run_track_action(f"Applying rule '{name}'...", action)

    async def _on_apply_rule_all(self, e) -> None:
        name = self.rule_dropdown.value
        if not name:
            self.status_text.value = "Choose a track export rule first."
            self.page.update()
            return
        rule = batch_rules_mod.get_rule(name)
        if not rule:
            self.status_text.value = f"Rule not found: {name}"
            self.page.update()
            return

        async def action():
            targets: List[Path] = []
            if self.video_path:
                targets.append(self.video_path)
            targets.extend(self.clips)
            total_matched = 0
            for path in targets:
                if not path.exists():
                    continue
                tracks = await asyncio.to_thread(list_tracks, path)
                matched = batch_rules_mod.match_disabled_indexes(tracks, rule)
                self.disabled_tracks[self._source_key(path)] = set(matched)
                total_matched += len(matched)
            source = self._active_source or self.selected_clip or self.video_path
            if source:
                self._refresh_track_labels()
                await self._load_preview_with_tracks(source)
            self.status_text.value = (
                f"Rule '{name}' applied to {len(targets)} item(s)."
            )

        await self._run_track_action(f"Applying rule '{name}' to all...", action)
