"""Keep native session objects on one worker thread. Only values cross into Qt."""
import asyncio
import logging
import sys
import threading

from PyQt6.QtCore import QObject, pyqtSignal

from .model import MAX_ART, NETEASE, QQ, choose


def online_art(track):
    import requests
    if track.source == QQ:
        from request.qqMusic import get_track_info
    else:
        from request.netease import get_track_info
    result = get_track_info(f"{track.title} - {track.artist}")
    if not result or not result.get("cover"):
        return
    if result["title"].strip().casefold() != track.title.strip().casefold():
        return
    if track.artist.casefold() not in result["author"].casefold():
        return
    url = result["cover"].replace("http://", "https://", 1)
    if not url.startswith("https://"):
        return
    with requests.get(url, stream=True, timeout=4) as resp:
        resp.raise_for_status()
        data = bytearray()
        for chunk in resp.iter_content(65536):
            data.extend(chunk)
            if len(data) > MAX_ART:
                return
        return bytes(data)


class Monitor(QObject):
    changed = pyqtSignal(object, str)
    artwork = pyqtSignal(object, bytes)

    def __init__(self):
        super().__init__()
        self.stopping = threading.Event()
        self.thread = threading.Thread(target=self.run, name="media", daemon=True)

    def stop(self):
        self.stopping.set()
        self.thread.join(timeout=1)

    def run(self):
        try:
            if sys.platform == "win32":
                from winrt.runtime import init_apartment, uninit_apartment, ApartmentType
                from .windows import WindowsSource
                init_apartment(ApartmentType.MULTI_THREADED)
                try:
                    asyncio.run(self.watch(WindowsSource()))
                finally:
                    uninit_apartment()
            elif sys.platform == "darwin":
                from .macos import MacSource
                asyncio.run(self.watch(MacSource()))
            else:
                self.changed.emit(None, "暂时仅支持 Windows 和 macOS")
        except Exception:
            logging.exception("Media worker failed")
            self.changed.emit(None, "媒体接口无法加载，请检查依赖")

    async def load_art(self, source, track):
        try:
            data = await source.cover(track)
            if not data and track.artist and track.source in (QQ, NETEASE):
                data = await asyncio.to_thread(online_art, track)
            if data:
                self.artwork.emit(track.key, data)
                return True
        except Exception:
            logging.debug("Artwork unavailable", exc_info=True)
        return False

    async def watch(self, source):
        current = task = None
        attempts = 0
        while not self.stopping.is_set():
            try:
                tracks = await source.scan()
                warning = source.warning
            except Exception:
                logging.exception("Scan failed")
                tracks, warning = [], "读取播放信息失败，正在重试"
            selected = choose(tracks, current)
            self.changed.emit(selected, warning)
            if (selected and selected.key) != (current and current.key):
                if task:
                    task.cancel()
                task, attempts = None, 0
            current = selected
            if current and (not task or (task.done() and attempts < 3 and not task.result())):
                task = asyncio.create_task(self.load_art(source, current))
                attempts += 1
            await asyncio.sleep(.8)
