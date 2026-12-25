import asyncio
import re
from time import perf_counter

from .model import APPLE, MAX_ART, QQ, Track, window_track

MUSIC = 'tell application id "com.apple.Music"\n'
STATUS = """
if player state is stopped then return ""
set song to current track
return (name of song) & tab & (artist of song) & tab & (album of song) & tab & ¬
    (player state as text) & tab & (duration of song as text) & tab & (player position as text)
"""
QQ_SCRIPT = """
if application "QQMusic" is not running then return ""
tell application "System Events" to tell process "QQMusic"
    if not (exists window 1) then return ""
    tell window 1 to return (value of static text 1) & " - " & (value of static text 2)
end tell
"""


async def script(code):
    proc = await asyncio.create_subprocess_exec(
        "/usr/bin/osascript", "-e", code,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        out, err = await asyncio.wait_for(proc.communicate(), 5)
    except (TimeoutError, asyncio.CancelledError):
        if proc.returncode is None:
            proc.kill()
        await proc.wait()
        raise
    if proc.returncode:
        raise OSError(err.decode(errors="replace"))
    return out.decode().rstrip("\r\n")


async def music(code):
    return await script('if application id "com.apple.Music" is not running then return ""\n'
                        + MUSIC + code + "\nend tell")


class MacSource:
    warning = ""

    async def scan(self):
        tracks = []
        self.warning = ""
        try:
            row = await music(STATUS)
            if row:
                title, artist, album, state, duration, position = row.split("\t")
                tracks.append(Track(APPLE, title, artist, album, state == "playing",
                                    float(duration.replace(",", ".")), float(position.replace(",", ".")),
                                    1, perf_counter()))
        except (OSError, TimeoutError, ValueError):
            self.warning = "请允许 My Player 自动化访问“音乐”"
        try:
            row = await script(QQ_SCRIPT)
            if row and (track := window_track(QQ, row)):
                tracks.append(track)
        except (OSError, TimeoutError):
            pass  # QQMusic may not be installed or accessible.
        return tracks

    async def cover(self, track):
        if track.source == APPLE:
            raw = await music('return raw data of artwork 1 of current track')
            match = re.fullmatch(r"«data ....([\dA-Fa-f]+)»", raw)
            if match and len(match[1]) <= MAX_ART * 2:
                return bytes.fromhex(match[1])
