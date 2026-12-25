"""Shared, device-independent drawing primitives for the three display styles."""
import math
from functools import lru_cache
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import (QColor, QConicalGradient, QFont, QFontMetricsF, QImage, QPainter,
                         QPainterPath, QPen, QLinearGradient)


def timecode(value):
    minutes, sec = divmod(int(value), 60)
    if minutes >= 60:
        return f"{minutes // 60}:{minutes % 60:02}:{sec:02}"
    return f"{minutes}:{sec:02}"


def tint(image):
    # Prefer a saturated highlight to the grey/brown produced by averaging a cover.
    small = image.scaled(10, 10, Qt.AspectRatioMode.IgnoreAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
    colors = [small.pixelColor(x, y) for x in range(10) for y in range(10)]
    best = max(colors, key=lambda c: c.saturationF()*c.valueF()*c.alphaF())
    if best.saturation() < 40:
        return QColor("#f9b292")
    return QColor.fromHsv(best.hue(), min(112, best.saturation()), 255)


def sleeve(p, image, rect, radius):
    # Filter the whole source area per output pixel before painting. A single
    # bilinear draw from a large cover can skip most of its fine detail.
    w, h = image.width(), image.height()
    size = min(w, h)
    if w != h:
        image = image.copy((w-size)//2, (h-size)//2, size, size)
    pixels = max(1, round(rect.width() * p.device().devicePixelRatioF()))
    thumb = image.scaled(pixels, pixels, Qt.AspectRatioMode.IgnoreAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
    p.save()
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    p.setClipPath(path)
    p.drawImage(rect, thumb)
    p.restore()
    p.setPen(QPen(QColor(255, 255, 255, 55), 1))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(path)


def vinyl(p, x, y, size, color, angle):
    p.save()
    p.translate(x, y)
    p.rotate(angle)
    image = _disc(size, color.name(), p.device().devicePixelRatioF())
    p.drawImage(QPointF(-size-1, -size-1), image)
    p.restore()


@lru_cache(maxsize=2)
def _disc(size, color, dpr):
    side = 2*(size+1)
    image = _surface(side, side, dpr)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.translate(size+1, size+1)
    sheen = QConicalGradient(0, 0, 22)
    for start in (0, .5):
        for delta, value in [(0, "#100f14"), (.09, "#534952"), (.104, "#81747a"),
                             (.135, "#3d373e"), (.24, "#101014"), (.37, "#29252a")]:
            sheen.setColorAt(start+delta, QColor(value))
    sheen.setColorAt(1, QColor("#100f14"))
    p.setPen(QPen(QColor(255, 240, 230, 98), 1))
    p.setBrush(sheen)
    p.drawEllipse(QPointF(), size, size)
    p.setBrush(Qt.BrushStyle.NoBrush)
    for i in range(23, int(size)):
        p.setPen(QPen(QColor(0, 0, 0, 115 if i % 7 == 0 else 56), .5))
        p.drawEllipse(QPointF(), i, i)
    p.setBrush(QColor(color))
    p.drawEllipse(QPointF(), 21, 21)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(20, 15, 20))
    p.drawEllipse(QPointF(), 3, 3)
    p.end()
    return image


def equalizer(p, x, y, color, phase):
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)
    for i, h in enumerate((6, 12, 8, 10)):
        if phase is not None:
            h = 8 + 4.5 * math.sin(phase*5 + i*2.1)
        p.drawRoundedRect(QRectF(x + i*4, y-h/2, 2.5, h), 1.25, 1.25)


def progress(p, x, y, width, ratio, color, base, wave):
    p.setPen(Qt.PenStyle.NoPen)
    if wave:
        count = int(width/4)
        for i in range(count):
            h = 3 + 10*abs(math.sin(i*.42)*math.cos(i*.13)) + 3*math.sin(i*1.8)**2
            p.setBrush(color if i < ratio*count else base)
            p.drawRoundedRect(QRectF(x+4*i, y-h/2, 2.45, h), 1.2, 1.2)
    else:
        p.setBrush(base)
        p.drawRoundedRect(QRectF(x, y-1.7, width, 3.4), 1.7, 1.7)
        if ratio > 0:
            p.setBrush(color)
            p.drawRoundedRect(QRectF(x, y-1.7, width*ratio, 3.4), 1.7, 1.7)


def _surface(width, height, dpr):
    image = QImage(math.ceil(width*dpr), math.ceil(height*dpr), QImage.Format.Format_ARGB32_Premultiplied)
    image.setDevicePixelRatio(dpr)
    image.fill(Qt.GlobalColor.transparent)
    return image


@lru_cache(maxsize=16)
def _font(size, bold):
    font = QFont()
    font.setFamilies(["Segoe UI", "Microsoft YaHei UI", "PingFang SC"])
    font.setPixelSize(size)
    font.setWeight(QFont.Weight.Bold if bold else QFont.Weight.Normal)
    return font, QFontMetricsF(font)


@lru_cache(maxsize=12)
def _text_strip(text, size, bold, color, shadow, dpr):
    # Moving a raster strip with smooth sampling allows subpixel scrolling.
    # Caching also avoids rebuilding glyph outlines on every overlay frame.
    font, fm = _font(size, bold)
    image = _surface(fm.horizontalAdvance(text)+6, 2*size, dpr)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setFont(font)
    point = QPointF(3, size+(fm.ascent()-fm.descent())/2)
    if shadow:
        path = QPainterPath()
        path.addText(point, font, text)
        p.setPen(QPen(QColor(10, 15, 29, 135), 2.5))
        p.setBrush(QColor(10, 15, 29, 150))
        p.drawPath(path)
    p.setPen(QColor(color))
    p.drawText(point, text)
    p.end()
    return image


def label(p, text, x, center, width, size, color, bold=False, shadow=False, scroll=None, right=False):
    font, fm = _font(size, bold)
    text = " ".join(text.splitlines())
    extra = fm.horizontalAdvance(text) - width
    shift = 0
    if extra > 0:
        if scroll is None:
            text = fm.elidedText(text, Qt.TextElideMode.ElideRight, int(width))
        else:
            shift = min(extra, max(0, (scroll % (extra/30+4)-2)*30))
    elif right:
        shift = extra
    p.save()
    p.setClipRect(QRectF(x-1, center-size, width+3, size*2))
    moving = extra > 0 and scroll is not None
    # Qt's 1:1 image path rounds the position to a whole pixel. At
    # 30 px/s that would repeat each frame six times on a 180 Hz screen.
    dpr = p.device().devicePixelRatioF() * (2 if moving else 1)
    if (shadow or moving) and (extra+width+6)*dpr <= 16384:
        image = _text_strip(text, size, bold, color.name(), shadow, dpr)
        p.drawImage(QRectF(x-shift-3, center-size, image.width()/dpr, image.height()/dpr), image)
    else:
        p.setFont(font)
        if shadow:
            p.setPen(QColor("#141625"))
            p.drawText(QPointF(x-shift, center+1+(fm.ascent()-fm.descent())/2), text)
        p.setPen(color)
        p.drawText(QPointF(x-shift, center+(fm.ascent()-fm.descent())/2), text)
    p.restore()
    return moving


def panel(p, rect, light, accent):
    p.setPen(Qt.PenStyle.NoPen)
    for i in range(8, 0, -1):
        p.setBrush(QColor(9, 10, 25, 4 + (8-i)*2))
        p.drawRoundedRect(rect.adjusted(-i, -i+2, i, i+2), 20+i, 20+i)
    gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
    if light:
        gradient.setColorAt(0, QColor(252, 254, 255, 244))
        gradient.setColorAt(1, QColor(219, 234, 255, 228))
    else:
        gradient.setColorAt(0, QColor.fromHsv(accent.hue(), 93, 90, 252))
        gradient.setColorAt(.54, QColor(43, 34, 44, 250))
        gradient.setColorAt(1, QColor(27, 24, 34, 248))
    p.setBrush(gradient)
    p.setPen(QPen(QColor(255, 255, 255, 195 if light else 58), 1))
    p.drawRoundedRect(rect, 20, 20)
