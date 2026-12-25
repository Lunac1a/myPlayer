"""Paint small scalable buttons and the theme-aware popover."""
from functools import lru_cache

from PyQt6.QtCore import QPoint, QRectF, Qt
from PyQt6.QtGui import QColor, QGuiApplication, QPainter, QPen
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QAbstractButton, QWidget

from .painting import label

STYLES = {"vinyl": "黑胶唱片", "glass": "浅色玻璃", "overlay": "透明字幕"}
PATHS = {
    "pin": "M6 3h12v3l-2 1v6l3 2v2H5v-2l3-2V7L6 6ZM12 17v5",
    "more": "M4 12h.1M12 12h.1M20 12h.1",
    "vinyl": "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0ZM5 11a7 7 0 0 1 5-6",
    "glass": "M5 4h14q3 0 3 3v10q0 3-3 3H5q-3 0-3-3V7q0-3 3-3ZM6 8h4v8H6ZM14 10h4m-4 4h3",
    "overlay": "M3 6H1v12h2M21 6h2v12h-2M6 10h12M6 14h8",
    "check": "M4 12l5 5 11-11",
    "quit": "M10 4H5q-2 0-2 2v12q0 2 2 2h5M10 12h11m-4-4 4 4-4 4",
}


@lru_cache(maxsize=48)
def icon(key, color, filled=False):
    fill = color if filled else "none"
    stroke = 4 if key == "more" else 1.8
    transform = 'transform="rotate(29 12 12)"' if key == "pin" else ""
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
           f'<path d="{PATHS[key]}" stroke="{color}" stroke-width="{stroke}" '
           f'stroke-linecap="round" stroke-linejoin="round" fill="{fill}" {transform}/></svg>')
    return QSvgRenderer(svg.encode())


class Button(QAbstractButton):
    def __init__(self, parent, key, text):
        super().__init__(parent)
        self.key = key
        self.tool = key in ("pin", "more")
        self.setText(text)
        self.setAccessibleName(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        if self.tool:
            self.setFixedSize(28, 28)
            self.setToolTip(text)
        else:
            self.setFixedSize(183, 33)
        self.setCheckable(key == "pin" or key in STYLES)

    def paintEvent(self, event):
        player = self.parent() if self.tool else self.parent().parent()
        main, sub, accent = player.colors()
        active = self.isChecked()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        hover = self.underMouse() or self.hasFocus() or self.isDown()
        if self.key == "more" and player.menu.isVisible():
            hover = True
        if hover or (active and not self.tool):
            bg = QColor(accent if active else main)
            bg.setAlpha(44 if active else 24)
            p.setBrush(bg)
            p.drawRoundedRect(QRectF(self.rect()), 8, 8)
        if self.tool:
            color = accent if active else (main if hover else sub)
            if player.style_name == "overlay":
                icon(self.key, "#18202c", active).render(p, QRectF(5, 6, 18, 18))
            icon(self.key, color.name(), active).render(p, QRectF(5, 5, 18, 18))
        else:
            color = accent if active else main
            icon(self.key, color.name()).render(p, QRectF(10, 8.5, 16, 16))
            label(p, self.text(), 36, 16.5, 108, 13, color, active)
            if active:
                icon("check", accent.name()).render(p, QRectF(156, 8.5, 16, 16))
        p.end()


class StyleMenu(QWidget):
    def __init__(self, player):
        # Windows otherwise casts a second rectangular shadow around the
        # transparent margins of the rounded popup.
        super().__init__(player, Qt.WindowType.Popup | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoMouseReplay)
        self.rows = {}
        y = 42
        for key, text in {**STYLES, "quit": "退出"}.items():
            if key == "quit":
                self.divider_y = y + 6
                y += 13
            button = Button(self, key, text)
            button.move(17, y)
            y += button.height()
            self.rows[key] = button
            button.clicked.connect(lambda _, k=key: self.select(k))
        self.setFixedSize(217, y + 17)

    def select(self, key):
        player = self.parent()
        self.hide()
        if key in STYLES:
            player.set_style(key)
        else:
            player.close()

    def reposition(self):
        card = self.parent().frameGeometry()
        screen = QGuiApplication.screenAt(card.center()) or self.parent().screen()
        area = screen.availableGeometry()
        x = card.right() - self.width() + 1
        y = card.bottom() - 12
        if y + self.height() > area.bottom():
            y = card.top() - self.height() + 13
        self.move(QPoint(max(area.left(), min(x, area.right()-self.width()+1)), max(area.top(), y)))

    def open(self):
        for name in STYLES:
            self.rows[name].setChecked(name == self.parent().style_name)
        self.reposition()
        self.show()
        self.parent().more_button.update()

    def hideEvent(self, event):
        super().hideEvent(event)
        self.parent().update_tools()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if not self.rect().contains(event.pos()):
            self.hide()

    def background(self):
        return QColor({"glass": "#f3f7ff", "vinyl": "#29252e", "overlay": "#1b2836"}[self.parent().style_name])

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        rect = QRectF(self.rect()).adjusted(10, 10, -10, -10)
        for i in range(8, 0, -1):
            p.setBrush(QColor(10, 8, 20, 1+(8-i)*2))
            p.drawRoundedRect(rect.adjusted(-i, -i+1, i, i+1), 15+i, 15+i)
        p.setBrush(self.background())
        p.setPen(QPen(QColor(160, 160, 180, 64), 1))
        p.drawRoundedRect(rect, 15, 15)
        p.drawLine(25, self.divider_y, 192, self.divider_y)
        label(p, "显示样式", 27, 29, 140, 11, self.parent().colors()[1])
        p.end()
