"""Keep native session objects on one worker thread. Only values cross into Qt."""
import asyncio
import logging
import sys
import threading

from PyQt6.QtCore import QObject, pyqtSignal

from .model import NETEASE, QQ, choose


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
            if not data and track.artist.strip() and track.source in (QQ, NETEASE):
                from .artwork import online_art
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
