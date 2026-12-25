from dataclasses import dataclass
from time import perf_counter

APPLE = "Apple Music"
QQ = "QQ音乐"
NETEASE = "网易云音乐"
MAX_ART = 8 * 1024 * 1024


@dataclass(frozen=True)
class Track:
    source: str
    title: str
    artist: str = ""
    album: str = ""
    playing: bool | None = None  # Window titles don't tell us playback state.
    duration: float = 0
    position: float = 0
    rate: float = 1
    sampled: float = 0

    @property
    def key(self):
        return self.source, self.title, self.artist, self.album

    def elapsed(self):
        advance = (perf_counter() - self.sampled) * self.rate if self.playing and self.sampled else 0
        return min(self.duration, max(0, self.position + advance))


def choose(tracks, previous=None):
    # The system's current session comes first, but may be a paused video.
    for track in tracks:
        if track.playing:
            return track
    for track in tracks:
        if track.playing is None:
            return track
    if previous:
        for track in tracks:
            if track.key == previous.key:
                return track
    return max(tracks, key=lambda t: (bool(t.duration), bool(t.artist)), default=None)


def source_name(app_id):
    name = app_id.replace("\\", "/").split("/")[-1]
    for marker, label in (
        ("applemusic", APPLE), ("qqmusic", QQ), ("cloudmusic", NETEASE),
        ("netease", NETEASE), ("spotify", "Spotify"), ("bilibili", "哔哩哔哩"),
        ("msedge", "Edge"), ("chrome", "Chrome"), ("firefox", "Firefox"),
        ("zunemusic", "媒体播放器"), ("itunes", "iTunes"),
    ):
        if marker in name.casefold():
            return label
    return name.split("_")[0].removesuffix(".exe") or "系统媒体"


def window_track(source, caption):
    text = caption.strip()
    names = {QQ: ("QQ音乐", "QQMusic"), NETEASE: ("网易云音乐", "NetEase Cloud Music"),
             APPLE: ("Apple Music", "Apple Music 预览版")}[source]
    for label in names:
        text = text.removesuffix(" - " + label).strip()
    if not text or text in names:
        return None
    title, _, artist = text.partition(" - ")
    if title.strip() and title.strip() not in names and (artist or source != APPLE):
        return Track(source, title.strip(), artist.strip())
