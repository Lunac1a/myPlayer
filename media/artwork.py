"""Cover fallback for QQ Music and NetEase when native artwork is missing."""
import json
import re

import requests

from .model import MAX_ART, NETEASE, QQ, Track

USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/139.0.0.0 Safari/537.36")


def _matches(track, title, artists):
    names = " / ".join(a.get("name", "") for a in artists)
    return (title.strip().casefold() == track.title.strip().casefold()
            and track.artist.casefold() in names.casefold())


def _qq_url(track):
    response = requests.get(
        "https://c.y.qq.com/soso/fcgi-bin/client_search_cp",
        params={"w": f"{track.title} {track.artist}", "p": 1, "n": 5, "cr": 1},
        headers={"User-Agent": USER_AGENT, "Referer": "https://y.qq.com/portal/search.html"},
        timeout=5)
    response.raise_for_status()
    text = response.text.strip()
    if text.startswith("callback(") and text.endswith(")"):
        text = text[9:-1]
    songs = json.loads(text).get("data", {}).get("song", {}).get("list", [])
    for song in songs:
        album = song.get("albummid")
        if album and _matches(track, song.get("songname", ""), song.get("singer", [])):
            return f"https://y.qq.com/music/photo_new/T002R300x300M000{album}_1.jpg"


def _netease_url(track):
    headers = {"User-Agent": USER_AGENT, "Referer": "https://music.163.com/"}
    search = requests.get(
        "https://music.163.com/api/search/get/web",
        params={"s": f"{track.title} {track.artist}", "type": 1, "limit": 1,
                "offset": 0, "csrf_token": ""}, headers=headers, timeout=10)
    search.raise_for_status()
    try:
        songs = search.json().get("result", {}).get("songs", [])
    except ValueError:
        songs = []
    if songs:
        song_id = songs[0]["id"]
    else:
        match = re.search(r"search_tab_song::(\d+)::", search.text)
        if not match:
            return
        song_id = match[1]

    detail = requests.get("https://music.163.com/api/song/detail",
                          params={"ids": f"[{song_id}]"}, headers=headers, timeout=10)
    detail.raise_for_status()
    songs = detail.json().get("songs", [])
    if not songs:
        return
    song = songs[0]
    url = song.get("album", {}).get("picUrl")
    if url and _matches(track, song.get("name", ""), song.get("artists", [])):
        return f"{url}?param=500y500"


def online_art(track: Track) -> bytes | None:
    lookup = {QQ: _qq_url, NETEASE: _netease_url}[track.source]
    url = lookup(track)
    if not url:
        return None
    if url.startswith("http://"):
        url = "https://" + url[7:]
    if not url.startswith("https://"):
        return None
    with requests.get(url, stream=True, timeout=4) as response:
        response.raise_for_status()
        data = bytearray()
        for chunk in response.iter_content(65536):
            data.extend(chunk)
            if len(data) > MAX_ART:
                return None
        return bytes(data)
