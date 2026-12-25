import asyncio
import logging
from datetime import datetime, timezone
from time import perf_counter

import psutil
import win32gui
import win32process
from winrt.windows.media.control import (
    GlobalSystemMediaTransportControlsSessionManager as Manager,
    GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status,
)
from winrt.windows.storage.streams import DataReader

from .model import APPLE, NETEASE, QQ, MAX_ART, Track, source_name, window_track


def window_tracks(exclude):
    apps = {"cloudmusic.exe": NETEASE, "qqmusic.exe": QQ, "applemusic.exe": APPLE}
    pids = {p.pid: apps[name] for p in psutil.process_iter(["name"])
            if (name := (p.info["name"] or "").lower()) in apps and apps[name] not in exclude}
    found = {}

    def visit(hwnd, _):
        try:
            if win32gui.IsWindowVisible(hwnd):
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                if source := pids.get(pid):
                    track = window_track(source, win32gui.GetWindowText(hwnd))
                    if track and (source not in found or track.artist):
                        found[source] = track
        except win32gui.error:  # A window can disappear mid-enumeration.
            pass
        return True

    if pids:
        win32gui.EnumWindows(visit, None)
    return list(found.values())


def timeline(session, info):
    try:
        t = session.get_timeline_properties()
        duration = (t.end_time - t.start_time).total_seconds()
        if not 0 < duration < 86400:
            return 0, 0, 1
        position = (t.position - t.start_time).total_seconds()
        rate = info.playback_rate or 1
        if info.playback_status == Status.PLAYING:
            age = (datetime.now(timezone.utc) - t.last_updated_time).total_seconds()
            if 0 < age < duration:
                position += age * rate
        return duration, position, rate
    except (AttributeError, OSError, OverflowError, ValueError):
        return 0, 0, 1


async def thumbnail(reference):
    with await reference.open_read_async() as stream:
        if not 0 < stream.size <= MAX_ART:
            return None
        with DataReader(stream) as reader:
            size = await reader.load_async(stream.size)
            data = bytearray(size)
            reader.read_bytes(data)
            return bytes(data)


class WindowsSource:
    warning = ""

    def __init__(self):
        self.manager = None
        self.targets = {}
        self.retry_at = 0

    async def read(self, session):
        info = session.get_playback_info()
        if not info or info.playback_status not in (Status.PLAYING, Status.PAUSED):
            return
        props = await asyncio.wait_for(session.try_get_media_properties_async(), 1.5)
        if not props or not props.title.strip():
            return
        playing = info.playback_status == Status.PLAYING
        track = Track(source_name(session.source_app_user_model_id), props.title.strip(),
                      props.artist or props.album_artist or props.subtitle, props.album_title,
                      playing, *timeline(session, info), perf_counter())
        return track, props.thumbnail

    async def scan(self):
        self.targets.clear()
        if perf_counter() >= self.retry_at:
            try:
                if self.manager is None:
                    self.manager = await asyncio.wait_for(Manager.request_async(), 2)
                current = self.manager.get_current_session()
                sessions = list(self.manager.get_sessions())
                if current:
                    sessions.sort(key=lambda s: s.source_app_user_model_id != current.source_app_user_model_id)
                rows = await asyncio.gather(*(self.read(s) for s in sessions), return_exceptions=True)
                self.warning = ""
                for row in rows:
                    if isinstance(row, Exception):
                        logging.debug("Session unavailable: %s", row)
                    elif row:
                        track, art = row
                        self.targets.setdefault(track, art)
            except (OSError, TimeoutError, RuntimeError) as exc:
                logging.debug("System media unavailable: %s", exc)
                self.warning = "无法访问系统媒体，正在重试"
                self.manager = None
                self.retry_at = perf_counter() + 10
        tracks = list(self.targets)
        return tracks + window_tracks({t.source for t in tracks})

    async def cover(self, track):
        if art := self.targets.get(track):
            return await asyncio.wait_for(thumbnail(art), 3)
