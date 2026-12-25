from html import escape
from pathlib import Path
from time import perf_counter

from PyQt6.QtCore import QPoint, QRectF, QSettings, Qt, QTimer
from PyQt6.QtGui import QColor, QGuiApplication, QIcon, QImage, QPainter, QPixmap
from PyQt6.QtWidgets import QWidget

from .controls import Button, StyleMenu, STYLES
from .painting import equalizer, label, panel, progress, sleeve, timecode, tint, vinyl

SIZES = {"vinyl": (476, 170), "glass": (430, 136), "overlay": (459, 122)}
HEADER = {"vinyl": 28, "glass": 26, "overlay": 27}
DEFAULT_ART = Path(__file__).with_name("sunset.png")


class MusicPlayerUI(QWidget):
    def __init__(self, settings=None):
        super().__init__()
        self.settings = settings or QSettings()
        self.style_name = self.settings.value("style", "vinyl")
        if self.style_name not in STYLES:
            self.style_name = "vinyl"
        self.pinned = self.settings.value("pinned", True, type=bool)
        self.setWindowTitle("My Player")
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, self.pinned)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.default_art = QImage(str(DEFAULT_ART))
        self.setWindowIcon(QIcon(QPixmap.fromImage(self.default_art)))
        self.art = self.default_art
        self.accent = QColor("#ff9e82")
        self.track = None
        self.warning = ""
        self.drag_pos = None
        self.started = perf_counter()
        self.angle = 0
        self.last_tick = self.started
        self.menu = StyleMenu(self)
        self.pin_button = Button(self, "pin", "窗口置顶")
        self.pin_button.setChecked(self.pinned)
        self.pin_button.setToolTip("取消置顶" if self.pinned else "窗口置顶")
        self.pin_button.clicked.connect(self.toggle_pin)
        self.more_button = Button(self, "more", "更多")
        self.more_button.clicked.connect(self.menu.open)
        self.resize_card()
        self.move(self.settings.value("position", QPoint(300, 300), type=QPoint))
        self.keep_visible()
        self.timer = QTimer(self)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.tick)
        self.next_frame = 0.0
        self.scrolling = False
        self.background_key = None
        self.setToolTip("拖动移动 · 右键切换样式")

    def schedule_frame(self):
        if self.timer.isActive() or self.isMinimized() or not self.isVisible():
            return
        # On Windows a QWidget's native requestUpdate can run at the system
        # timer's cadence instead of the monitor's. Keep fractional deadlines:
        # at 180 Hz, a fixed 5 or 6 ms interval would drift to 200 or 167 fps.
        rate = self.screen().refreshRate()
        period = 1 / (rate if rate > 0 else 60)
        now = perf_counter()
        self.next_frame += period
        if self.next_frame <= now or self.next_frame > now + 2 * period:
            self.next_frame = now + period
        self.timer.start(max(1, round((self.next_frame - now) * 1000)))

    def tick(self):
        now = perf_counter()
        if self.track and self.track.playing:
            self.angle = (self.angle + (now-self.last_tick)*20) % 360
        self.last_tick = now
        if self.track and self.isVisible() and not self.isMinimized():
            if self.track.playing or self.scrolling:
                self.schedule_frame()
            self.update()

    def keep_visible(self):
        screen = QGuiApplication.screenAt(self.frameGeometry().center()) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        self.move(max(area.left(), min(self.x(), area.right()-self.width()+1)),
                  max(area.top(), min(self.y(), area.bottom()-self.height()+1)))

    def resize_card(self):
        width, height = SIZES[self.style_name]
        self.setFixedSize(width+20, height+20)
        y = HEADER[self.style_name] - 4
        self.pin_button.move(width-64, y)
        self.more_button.move(width-32, y)
        self.update_tools()
        self.keep_visible()

    def update_tools(self):
        show = self.style_name != "overlay" or self.underMouse() or self.menu.isVisible()
        for button in (self.pin_button, self.more_button):
            button.setVisible(show)
            button.update()

    def enterEvent(self, event):
        super().enterEvent(event)
        self.update_tools()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.update_tools()

    def show_track(self, track, warning=""):
        if track == self.track and warning == self.warning:
            return
        if not self.track or not self.track.playing:
            self.last_tick = perf_counter()
        changed = ((self.track and self.track.key) != (track and track.key))
        self.track, self.warning = track, warning
        if changed:
            self.art = self.default_art
            self.accent = QColor("#ff9e82")
            self.started = perf_counter()
            self.angle = 0
        if track:
            info = " · ".join(filter(None, [track.source, track.title, track.artist, track.album]))
            self.setAccessibleName(info)
            self.setToolTip(f"<p>{escape(info)}<br>右键切换样式</p>")
        else:
            self.setAccessibleName(warning or "等待播放")
            self.setToolTip("拖动移动 · 右键切换样式")
        if not track or not track.playing:
            self.timer.stop()
        if not self.timer.isActive():
            self.update()

    def show_art(self, key, data):
        if self.track and self.track.key == key:
            image = QImage.fromData(data)
            if not image.isNull():
                self.art = image
                self.accent = tint(image)
                self.update()

    def set_style(self, name):
        self.style_name = name
        self.settings.setValue("style", name)
        self.resize_card()
        self.update()

    def toggle_pin(self, checked):
        self.pinned = checked
        self.settings.setValue("pinned", checked)
        self.pin_button.setToolTip("取消置顶" if checked else "窗口置顶")
        pos = self.pos()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, checked)
        self.move(pos)
        self.show()

    def contextMenuEvent(self, event):
        self.menu.open()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.drag_pos = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event):
        if self.drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag_pos)

    def mouseReleaseEvent(self, event):
        self.drag_pos = None
        self.settings.setValue("position", self.pos())

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        p.translate(10, 10)
        self.scrolling = self.draw(p)
        p.end()
        if self.track and (self.track.playing or self.scrolling):
            self.schedule_frame()

    def colors(self):
        if self.style_name == "glass":
            return QColor("#112047"), QColor("#3d5278"), QColor("#3059db")
        if self.style_name == "overlay":
            return QColor("#fffafa"), QColor("#edf2ff"), QColor("#85f7c2")
        return QColor("#fff9f7"), QColor("#d1c4ca"), self.accent

    def draw_background(self, p, cover, accent):
        # The cover can be several megapixels. Scale it once per layout/DPI
        # change rather than resampling it on each frame of the record.
        dpr = self.devicePixelRatioF()
        key = (self.style_name, self.art.cacheKey(), dpr)
        if self.background_key != key:
            self.background_key = key
            self.background = QPixmap(self.size() * dpr)
            self.background.setDevicePixelRatio(dpr)
            self.background.fill(Qt.GlobalColor.transparent)
            bg = QPainter(self.background)
            bg.setRenderHints(p.renderHints())
            bg.translate(10, 10)
            width, height = SIZES[self.style_name]
            if self.style_name == "overlay":
                # A near-transparent fill keeps empty areas draggable.
                bg.fillRect(QRectF(0, 0, width, height), QColor(0, 0, 0, 1))
            else:
                panel(bg, QRectF(0, 0, width, height), self.style_name == "glass", accent)
            inset = (height-cover)/2
            sleeve(bg, self.art, QRectF(inset, inset, cover, cover), 12)
            bg.end()
        p.drawPixmap(-10, -10, self.background)

    def draw(self, p):
        t = self.track
        light = self.style_name == "glass"
        overlay = self.style_name == "overlay"
        width = SIZES[self.style_name][0]
        clock = perf_counter() - self.started
        main, sub, accent = self.colors()
        y = HEADER[self.style_name]
        if light:
            x, title_y, artist_y, bar_y, cover = 140, 56, 81, 111, 108
        elif overlay:
            x, title_y, artist_y, bar_y, cover = 131, 61, 75, 96, 98
        else:
            x, title_y, artist_y, bar_y, cover = 224, 69, 99, 137, 140
        self.draw_background(p, cover, accent)
        if self.style_name == "vinyl":
            p.save()
            p.setClipRect(QRectF(155, 15, 52, 140))
            vinyl(p, 137, 85, 67, accent, self.angle)
            p.restore()
        w = width - x - 18
        paused = t and t.playing is False
        equalizer(p, x, y, sub if paused else accent, clock if t and t.playing else None)
        source = t.source if t else "My Player"
        label(p, source + (" · 已暂停" if paused else ""), x+22, y, w-88,
              13, sub if paused else accent, True, overlay)
        title = t.title if t else "等待播放"
        artist = (t.artist or t.album) if t else (self.warning or "播放音乐或视频后自动显示")
        if overlay and t:
            meta = f"{title}  /  {artist}" if artist else title
            scrolling = label(p, meta, x, title_y if t.duration else 75, w, 21, main, True, True, clock)
        elif t and not t.duration:
            title_y += 8
            artist_y += 12
        if not overlay or not t:
            if overlay:
                title_y = 51
            scrolling = label(p, title, x, title_y if artist else (title_y+artist_y)/2,
                              w, 21 if light or overlay else 24, main, True, overlay, clock)
            scrolling |= label(p, artist, x, artist_y, w, 16 if t and not light else 14,
                               sub, shadow=overlay, scroll=clock)
        base = QColor("#a8bce6" if light else "#93a2b8" if overlay else "#695964")
        if t and t.duration:
            elapsed = t.elapsed()
            gap = 53 if t.duration >= 3600 else 35
            label(p, timecode(elapsed), x, bar_y, gap, 12, sub, shadow=overlay)
            progress(p, x+gap, bar_y, w-gap*2, elapsed/t.duration, accent, base, light)
            label(p, timecode(t.duration), x+w-gap, bar_y, gap, 12, sub, shadow=overlay, right=True)
        elif not t:
            label(p, "点击右上角 ··· 切换样式", x, bar_y, w, 12, accent, shadow=overlay)
        return scrolling
