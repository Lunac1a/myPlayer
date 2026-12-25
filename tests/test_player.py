import asyncio
import json
import sys
import tempfile
import unittest
from dataclasses import replace
from datetime import timedelta, datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, Mock, patch

from PyQt6.QtCore import QRectF, QSettings, Qt
from PyQt6.QtGui import QColor, QImage, QPainter
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from media.artwork import online_art
from media.model import APPLE, NETEASE, QQ, Track, choose, source_name, window_track
from media.monitor import Monitor
from UI.playerUI import MusicPlayerUI, DEFAULT_ART
from UI.painting import label, sleeve, timecode

SONG = Track(APPLE, "晚风航线", "Mira Sora", playing=True, duration=232, position=84)
VIDEO = Track("哔哩哔哩", "测试视频", playing=False)


class SelectionTests(unittest.TestCase):
    def test_apple_and_video(self):
        self.assertEqual(source_name("AppleInc.AppleMusicWin_nzyj5cx40ttqa!App"), APPLE)
        self.assertEqual(source_name("AppleMusic.exe"), APPLE)
        self.assertIsNone(choose([]))
        self.assertEqual(choose([VIDEO, SONG]), SONG)
        paused = replace(SONG, playing=False)
        self.assertEqual(choose([VIDEO, paused], SONG), paused)
        self.assertEqual(choose([VIDEO, paused]), paused)
        playing = replace(VIDEO, playing=True)
        self.assertEqual(choose([playing, paused], paused), playing)
        self.assertEqual(choose([playing, SONG], SONG), playing)
        self.assertEqual(choose([VIDEO, paused], playing), VIDEO)
        self.assertEqual(choose([paused], VIDEO), paused)

    def test_title_fallback(self):
        self.assertIsNone(window_track(APPLE, "Apple Music"))
        self.assertIsNone(window_track(QQ, "QQ音乐"))
        self.assertIsNone(window_track(NETEASE, "网易云音乐"))
        title = window_track(NETEASE, "A-B - C-D - 网易云音乐")
        self.assertEqual(title, Track(NETEASE, "A-B", "C-D"))
        self.assertEqual(choose([title, SONG]), SONG)

    def test_time(self):
        with patch("media.model.perf_counter", return_value=50):
            self.assertEqual(replace(SONG, sampled=40).elapsed(), 94)
            self.assertEqual(replace(SONG, sampled=40, playing=False).elapsed(), 84)
            self.assertEqual(replace(SONG, sampled=40, position=230).elapsed(), 232)
        self.assertEqual(timecode(3662), "1:01:02")


class ArtworkTests(unittest.TestCase):
    @staticmethod
    def image():
        response = MagicMock()
        response.__enter__.return_value.iter_content.return_value = [b"ab", b"cd"]
        return response

    @patch("media.artwork.requests.get")
    def test_qq_matches_full_title_and_artist(self, get):
        track = Track(QQ, "A - B", "C")
        song = {"songname": track.title, "singer": [{"name": "C"}], "albummid": "ok"}
        songs = [dict(song, singer=[{"name": "D"}], albummid="wrong"),
                 dict(song, songname="A", albummid="other"), dict(song, albummid=""), song]
        text = json.dumps({"data": {"song": {"list": songs}}})
        for body in (text, f"callback({text})"):
            get.side_effect = [Mock(text=body), self.image()]
            self.assertEqual(online_art(track), b"abcd")
            self.assertEqual(get.call_args_list[-2].kwargs["params"]["w"], "A - B C")
            self.assertTrue(get.call_args.args[0].endswith("M000ok_1.jpg"))

    @patch("media.artwork.requests.get")
    def test_netease_search_and_legacy_response(self, get):
        search = Mock()
        search.json.return_value = {"result": {"songs": [{"id": 42}]}}
        legacy = Mock(text="search_tab_song::42::")
        legacy.json.side_effect = ValueError
        detail = Mock()
        song = {"name": "A - B", "artists": [{"name": "C"}], "album": {"picUrl": "http://example.org/a"}}
        detail.json.return_value = {"songs": [song]}
        for result in (search, legacy):
            get.side_effect = [result, detail, self.image()]
            self.assertEqual(online_art(Track(NETEASE, "A - B", "C")), b"abcd")
            self.assertEqual(get.call_args_list[-2].kwargs["params"], {"ids": "[42]"})
            self.assertEqual(get.call_args.args[0], "https://example.org/a?param=500y500")
        get.side_effect = [search, detail]
        self.assertIsNone(online_art(Track(NETEASE, "A - B", "D")))
        get.side_effect = [search, detail, self.image()]
        with patch("media.artwork.MAX_ART", 3):
            self.assertIsNone(online_art(Track(NETEASE, "A - B", "C")))


class MonitorTests(unittest.IsolatedAsyncioTestCase):
    @patch("media.artwork.online_art", return_value=b"fallback")
    async def test_only_lookup_missing_qq_and_netease_art(self, lookup):
        worker = Monitor()
        source = SimpleNamespace(cover=AsyncMock(return_value=None))
        for track in (SONG, VIDEO, Track(QQ, "A", " ")):
            self.assertFalse(await worker.load_art(source, track))
        source.cover.return_value = b"native"
        self.assertTrue(await worker.load_art(source, replace(SONG, source=QQ)))
        lookup.assert_not_called()
        source.cover.return_value = None
        for name in (QQ, NETEASE):
            track = replace(SONG, source=name)
            self.assertTrue(await worker.load_art(source, track))
            lookup.assert_called_with(track)

    @unittest.skipUnless(sys.platform == "win32", "Windows session adapter")
    async def test_apple_joins_switches_then_leaves(self):
        from media.windows import WindowsSource, Status

        def session(app, title, artist, state):
            info = SimpleNamespace(playback_status=state, playback_rate=1)
            props = SimpleNamespace(title=title, artist=artist, album_title="",
                                    album_artist="", subtitle="", thumbnail=None)
            timeline = SimpleNamespace(start_time=timedelta(), end_time=timedelta(seconds=232),
                                       position=timedelta(seconds=42),
                                       last_updated_time=datetime.now(timezone.utc) - timedelta(seconds=1))
            return SimpleNamespace(source_app_user_model_id=app, get_playback_info=lambda: info,
                                   try_get_media_properties_async=AsyncMock(return_value=props),
                                   get_timeline_properties=lambda: timeline)

        apple = session("AppleInc.AppleMusicWin_nzyj5cx40ttqa!App", SONG.title, SONG.artist, Status.PLAYING)
        video = session("com.bilibili.bilibiliPC", VIDEO.title, "", Status.PAUSED)
        sessions = []
        source = WindowsSource()
        source.manager = SimpleNamespace(get_current_session=lambda: video, get_sessions=lambda: sessions)
        with patch("media.windows.window_tracks", return_value=[]):
            self.assertIsNone(choose(await source.scan()))
            sessions.extend([video, apple])
            selected = choose(await source.scan())
            self.assertEqual(selected.key, SONG.key)
            self.assertAlmostEqual(selected.position, 43, delta=1)
            apple.try_get_media_properties_async.return_value.title = "新曲目"
            second = choose(await source.scan(), selected)
            self.assertEqual(second.title, "新曲目")
            apple.get_playback_info().playback_status = Status.PAUSED
            paused = choose(await source.scan(), second)
            self.assertEqual(paused.key, second.key)
            self.assertEqual(paused.elapsed(), 42)
            video.get_playback_info().playback_status = Status.PLAYING
            self.assertEqual(choose(await source.scan(), paused).source, VIDEO.source)
            sessions.remove(apple)
            self.assertEqual(len(await source.scan()), 1)

    async def test_media_appears_after_launch_and_changes(self):
        worker = Monitor()
        sequence = iter([[], [VIDEO, SONG], [replace(SONG, title="下一首")], [VIDEO], []])
        titles = []
        class Source:
            warning = ""

            async def scan(self):
                rows = next(sequence)
                if len(titles) == 4:
                    worker.stopping.set()
                return rows

            async def cover(self, track):
                return b"art"

        worker.changed.connect(lambda t, _: titles.append(t.title if t else None))
        sleep = asyncio.sleep
        with patch("media.monitor.asyncio.sleep", new=lambda _: sleep(0)):
            await worker.watch(Source())
        self.assertEqual(titles, [None, SONG.title, "下一首", VIDEO.title, None])


class WidgetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.cfg = QSettings(str(self.folder / "ui.ini"), QSettings.Format.IniFormat)
        self.w = MusicPlayerUI(self.cfg)
        self.w.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.w.menu.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        self.w.show()
        self.addCleanup(self.w.close)

    def click(self, button):
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        self.app.processEvents()

    def test_buttons_and_menu(self):
        w = self.w
        self.assertTrue(w.menu.windowFlags() & Qt.WindowType.NoDropShadowWindowHint)
        self.assertFalse(w.art.isNull())
        self.click(w.pin_button)
        self.assertFalse(w.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        self.click(w.more_button)
        self.assertTrue(w.menu.isVisible())
        self.assertTrue(w.menu.rows["vinyl"].isChecked())
        self.assertEqual([row.text() for row in w.menu.rows.values()],
                         ["黑胶唱片", "浅色玻璃", "透明字幕", "退出"])
        self.click(w.menu.rows["glass"])
        self.assertFalse(w.menu.isVisible())
        self.assertEqual(w.style_name, "glass")
        self.click(w.more_button)
        self.click(w.menu.rows["overlay"])
        self.assertEqual(w.style_name, "overlay")
        restored = MusicPlayerUI(self.cfg)
        self.assertEqual(restored.style_name, "overlay")
        self.assertFalse(restored.pinned)
        restored.close()
        w.menu.open()
        self.click(w.menu.rows["quit"])
        self.assertFalse(w.isVisible())

    def test_follows_display_and_stops_for_static_content(self):
        w = self.w
        w.show_track(SONG)
        with patch.object(w, "screen") as screen, patch("UI.playerUI.perf_counter", return_value=20):
            for rate in (60, 144, 180, 240, 0):
                screen.return_value.refreshRate.return_value = rate
                w.timer.stop()
                w.next_frame = 20
                w.schedule_frame()
                self.assertTrue(w.timer.isActive())
                self.assertAlmostEqual(w.next_frame, 20 + 1 / (rate or 60))
        w.show_track(replace(SONG, playing=False))
        w.grab()
        self.assertFalse(w.timer.isActive())
        w.show_track(replace(SONG, playing=False, title="长标题" * 12))
        w.grab()
        self.assertTrue(w.timer.isActive())
        w.show_track(None)
        self.assertFalse(w.timer.isActive())

    def test_high_refresh_marquee_has_subpixel_motion(self):
        frames = []
        for frame in range(7):
            img = QImage(200, 50, QImage.Format.Format_ARGB32)
            img.fill(Qt.GlobalColor.black)
            painter = QPainter(img)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            label(painter, "Long track name " * 3, 0, 25, 200, 24, QColor("white"),
                  scroll=2 + frame/180)
            painter.end()
            frames.append(img)
        self.assertTrue(all(a != b for a,b in zip(frames, frames[1:])))

    def test_cover_stays_in_sync_during_switches(self):
        w = self.w
        w.show_track(SONG)
        next_song = replace(SONG, title="新曲目")
        w.show_track(next_song)
        w.show_art(SONG.key, DEFAULT_ART.read_bytes())
        self.assertIs(w.art, w.default_art)
        w.show_art(next_song.key, DEFAULT_ART.read_bytes())
        self.assertIsNot(w.art, w.default_art)
        w.show_track(VIDEO)
        self.assertIs(w.art, w.default_art)
        w.show_track(None)
        self.assertIs(w.art, w.default_art)

    def test_cover_downsampling_filters_fine_lines(self):
        # One-pixel stripes should average to grey, not produce moire.
        source = QImage(1200, 1200, QImage.Format.Format_RGB32)
        source.fill(Qt.GlobalColor.white)
        stripes = QPainter(source)
        for x in range(0, 1200, 2):
            stripes.drawLine(x, 0, x, 1199)
        stripes.end()
        for side in (140, 108, 98):
            for scale in (1, 1.25, 2):
                with self.subTest(side=side, scale=scale):
                    px = round(side*scale)
                    image = QImage(px, px, QImage.Format.Format_ARGB32_Premultiplied)
                    image.setDevicePixelRatio(scale)
                    image.fill(Qt.GlobalColor.transparent)
                    p = QPainter(image)
                    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
                    sleeve(p, source, QRectF(0, 0, side, side), 12)
                    p.end()
                    row = [image.pixelColor(i, px//2).red() for i in range(3, px-3)]
                    self.assertLess(max(abs(v - 128) for v in row), 32)
                    self.assertEqual(image.pixelColor(0, 0).alpha(), 0)
                    self.assertTrue(any(0 < image.pixelColor(i, i).alpha() < 255 for i in range(20)))


if __name__ == "__main__":
    unittest.main()
