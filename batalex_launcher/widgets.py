"""Apple TV style widgets: parallax tiles and horizontally scrolling rows.

Reference metrics (Apple HIG / tvOS icon specs):
  * unfocused icon 300x180 (5:3), focused 370x222  -> focus zoom ~1.233
  * continuous ("squircle") corners, subtle top gloss
  * 90pt side safe-area margins at 1080p
  * focus = scale spring + soft shadow + pointer parallax tilt
"""
from __future__ import annotations

import math

from PySide6.QtCore import (
    Property,
    QEasingCurve,
    QPointF,
    QPropertyAnimation,
    QRectF,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QTransform,
)
from PySide6.QtWidgets import (
    QGraphicsDropShadowEffect,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from .config import Appearance, AppItem


def pick_font_family() -> str:
    """First nice sans-serif family available on this system."""
    from PySide6.QtGui import QFontDatabase

    families = set(QFontDatabase.families())
    for want in (
        "SF Pro Display",
        "SF Pro Text",
        "Inter",
        "Noto Sans",
        "Ubuntu",
        "Cantarell",
        "Liberation Sans",
        "DejaVu Sans",
    ):
        if want in families:
            return want
    return ""


def cover_source(pm: QPixmap, target: QRectF) -> QRectF:
    """Source rect of ``pm`` that cover-crops it into ``target``."""
    sw, sh = pm.width(), pm.height()
    scale = max(target.width() / sw, target.height() / sh)
    dw, dh = target.width() / scale, target.height() / scale
    return QRectF((sw - dw) / 2.0, (sh - dh) / 2.0, dw, dh)


def squircle_path(rect: QRectF, exponent: float = 4.6, segments: int = 96) -> QPainterPath:
    """Continuous-corner ("squircle") path, like tvOS icon masks."""
    a, b = rect.width() / 2.0, rect.height() / 2.0
    cx, cy = rect.center().x(), rect.center().y()
    power = 2.0 / exponent
    path = QPainterPath()
    for i in range(segments + 1):
        t = 2.0 * math.pi * i / segments
        ct, st = math.cos(t), math.sin(t)
        x = a * math.copysign(abs(ct) ** power, ct)
        y = b * math.copysign(abs(st) ** power, st)
        if i == 0:
            path.moveTo(cx + x, cy + y)
        else:
            path.lineTo(cx + x, cy + y)
    path.closeSubpath()
    return path


class Tile(QWidget):
    """One app: a squircle-rectangular icon with a label underneath.

    The widget is larger than the visible icon so the focus zoom, parallax
    tilt and drop shadow can overflow without being clipped; rows position
    tiles so these transparent margins overlap (as on tvOS). Mouse events
    are handled by the row, not the tile.
    """

    def __init__(self, item: AppItem, appearance: Appearance, parent: QWidget | None = None):
        super().__init__(parent)
        self.item = item
        self._a = appearance
        z = appearance.focus_zoom
        self.pad_x = appearance.tile_width * (z - 1) / 2.0 + 14
        self.pad_y = appearance.tile_height * (z - 1) / 2.0 + 14
        self.label_h = 40
        self.setFixedSize(
            int(appearance.tile_width + 2 * self.pad_x),
            int(appearance.tile_height + 2 * self.pad_y + self.label_h),
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        self._zoom = 1.0
        self._press = 1.0
        self._focused = False
        self._tilt_x = 0.0  # current, degrees (around X axis: up/down)
        self._tilt_y = 0.0  # current, degrees (around Y axis: left/right)
        self._tilt_tx = 0.0  # targets
        self._tilt_ty = 0.0

        self._shadow = QGraphicsDropShadowEffect(self)
        self._shadow.setOffset(0, 8)
        self._shadow.setBlurRadius(22)
        self._shadow.setColor(QColor(0, 0, 0, 140))
        self.setGraphicsEffect(self._shadow)

        self._pixmap: QPixmap | None = None
        if item.icon is not None:
            pm = QPixmap(str(item.icon))
            if not pm.isNull():
                self._pixmap = pm

        self._zoom_anim = QPropertyAnimation(self, b"zoom", self)
        self._zoom_anim.setDuration(230)
        self._zoom_anim.setEasingCurve(self._spring_curve())
        self._shadow_anim = QPropertyAnimation(self._shadow, b"blurRadius", self)
        self._shadow_anim.setDuration(230)
        self._shadow_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._press_anim = QPropertyAnimation(self, b"pressScale", self)
        self._press_anim.setDuration(110)
        self._press_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

        self._tilt_timer = QTimer(self)
        self._tilt_timer.setInterval(16)
        self._tilt_timer.timeout.connect(self._ease_tilt)

    # -------------------------------------------------------------- #
    def getZoom(self) -> float:
        return self._zoom

    def setZoom(self, value: float) -> None:
        self._zoom = value
        self.update()

    zoom = Property(float, getZoom, setZoom)

    def getPressScale(self) -> float:
        return self._press

    def setPressScale(self, value: float) -> None:
        self._press = value
        self.update()

    pressScale = Property(float, getPressScale, setPressScale)

    @staticmethod
    def _spring_curve() -> QEasingCurve:
        curve = QEasingCurve(QEasingCurve.Type.OutBack)
        curve.setOvershoot(0.9)
        return curve

    # -------------------------------------------------------------- #
    def set_focused(self, focused: bool) -> None:
        if self._focused == focused:
            return
        self._focused = focused
        self._zoom_anim.stop()
        self._zoom_anim.setStartValue(self._zoom)
        self._zoom_anim.setEndValue(self._a.focus_zoom if focused else 1.0)
        # Springy pop on focus, plain ease on release.
        self._zoom_anim.setEasingCurve(
            self._spring_curve() if focused else QEasingCurve(QEasingCurve.Type.OutCubic)
        )
        self._zoom_anim.start()
        self._shadow_anim.stop()
        self._shadow_anim.setStartValue(self._shadow.blurRadius())
        self._shadow_anim.setEndValue(60.0 if focused else 22.0)
        self._shadow_anim.start()
        self._shadow.setOffset(0, 22 if focused else 8)
        # tvOS focus is scale + soft black shadow (no colored glow).
        self._shadow.setColor(QColor(0, 0, 0, 175 if focused else 140))
        if not focused:
            self.set_tilt(0.0, 0.0)
        if focused:
            self.raise_()
        self.update()

    def set_tilt(self, tx: float, ty: float) -> None:
        """Target tilt in degrees; eased towards at 60 Hz."""
        self._tilt_tx = max(-1.0, min(1.0, tx)) * self._a.focus_tilt
        self._tilt_ty = max(-1.0, min(1.0, ty)) * self._a.focus_tilt
        if not self._tilt_timer.isActive():
            self._tilt_timer.start()

    def _ease_tilt(self) -> None:
        done = True
        for cur, tgt, attr in (
            (self._tilt_x, self._tilt_tx, "_tilt_x"),
            (self._tilt_y, self._tilt_ty, "_tilt_y"),
        ):
            new = cur + (tgt - cur) * 0.22
            if abs(tgt - new) > 0.015:
                done = False
            else:
                new = tgt
            setattr(self, attr, new)
        self.update()
        if done:
            self._tilt_timer.stop()

    def press(self) -> None:
        self._press_anim.stop()
        self._press_anim.setStartValue(self._press)
        self._press_anim.setEndValue(0.94)
        self._press_anim.start()
        QTimer.singleShot(120, self._release)

    def _release(self) -> None:
        self._press_anim.stop()
        self._press_anim.setStartValue(self._press)
        self._press_anim.setEndValue(1.0)
        self._press_anim.start()

    # -------------------------------------------------------------- #
    def image_rect(self) -> QRectF:
        tw, th = self._a.tile_width, self._a.tile_height
        cx = self.width() / 2.0
        cy = self.pad_y + th / 2.0
        return QRectF(cx - tw / 2.0, cy - th / 2.0, tw, th)

    def _shape(self, rect: QRectF) -> QPainterPath:
        if self._a.corner_style == "squircle":
            return squircle_path(rect)
        path = QPainterPath()
        r = self._a.tile_radius
        path.addRoundedRect(rect, r, r)
        return path

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        rect = self.image_rect()
        center = rect.center()
        scale = self._zoom * self._press

        # Apple TV parallax: rotate slightly around the icon center and let
        # the artwork drift a little in the opposite direction.
        p.translate(center)
        transform = QTransform()
        transform.rotate(self._tilt_y, Qt.Axis.YAxis)
        transform.rotate(self._tilt_x, Qt.Axis.XAxis)
        p.setTransform(transform, True)
        p.scale(scale, scale)
        p.translate(-center)

        shape = self._shape(rect)
        if self._pixmap is not None:
            p.setClipPath(shape)
            drift_x = -self._tilt_y * 1.6
            drift_y = self._tilt_x * 1.6
            art = rect.adjusted(-10, -10, 10, 10)
            art.translate(drift_x, drift_y)
            p.drawPixmap(art, self._pixmap, cover_source(self._pixmap, art))
            p.setClipping(False)
        else:
            grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
            grad.setColorAt(0.0, QColor(self._a.accent))
            grad.setColorAt(1.0, QColor(self._a.background).lighter(175))
            p.fillPath(shape, grad)
            font = QFont(self._a.font_family)
            font.setPixelSize(int(rect.height() * 0.44))
            font.setWeight(QFont.Weight.DemiBold)
            p.setFont(font)
            p.setPen(QColor(255, 255, 255, 215))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, self.item.name[:1].upper())

        # Gloss + hairline inner stroke (clipped to the squircle).
        p.setClipPath(shape)
        gloss = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        gloss.setColorAt(0.0, QColor(255, 255, 255, 26 if self._focused else 16))
        gloss.setColorAt(0.45, QColor(255, 255, 255, 0))
        p.fillRect(rect, gloss)
        p.setClipping(False)
        p.setPen(QPen(QColor(255, 255, 255, 34 if self._focused else 20), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(shape)

        p.resetTransform()

        label_rect = QRectF(0.0, self.height() - self.label_h, self.width(), self.label_h)
        font = QFont(self._a.font_family)
        font.setPixelSize(self._a.tile_label_size)
        font.setWeight(QFont.Weight.DemiBold if self._focused else QFont.Weight.Normal)
        p.setFont(font)
        p.setPen(QColor(self._a.text if self._focused else self._a.text_dim))
        p.drawText(
            label_rect,
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter,
            self.item.name,
        )
        p.end()


class _RowContainer(QWidget):
    """Holds tiles at manual positions (overlapping transparent margins)
    and translates pointer movement into row focus + parallax tilt."""

    def __init__(self, row: "TileRow"):
        super().__init__()
        self._row = row
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

    def mouseMoveEvent(self, event) -> None:
        self._row.pointer_at(event.position().x(), event.position().y())

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._row.pointer_press(event.position().x())

    def leaveEvent(self, event) -> None:
        self._row.pointer_leave()
        super().leaveEvent(event)


class TileRow(QWidget):
    """A labelled horizontal row of tiles with smooth scrolling."""

    activated = Signal(int)  # tile index

    def __init__(
        self,
        title: str,
        items: list[AppItem],
        appearance: Appearance,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self._a = appearance
        self.tiles: list[Tile] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(appearance.side_margin, 0, appearance.side_margin, 0)
        layout.setSpacing(14 if title else 0)

        self.title_label = QLabel(title)
        title_font = QFont(appearance.font_family)
        title_font.setPixelSize(appearance.row_label_size)
        title_font.setWeight(QFont.Weight.DemiBold)
        self.title_label.setFont(title_font)
        self.title_label.setStyleSheet(
            f"color: {appearance.text}; background: transparent;"
        )
        self.title_label.setVisible(bool(title))
        layout.addWidget(self.title_label)

        self.scroll = QScrollArea()
        self.scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scroll.setWidgetResizable(False)
        self.scroll.viewport().setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.scroll.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        self.container = _RowContainer(self)
        self.scroll.setWidget(self.container)

        # Geometry: visual tiles are tile_w x tile_h with tile_gap between
        # them; each tile widget carries transparent margins for zoom/shadow.
        sample = Tile(items[0], appearance)
        self.pad_x = sample.pad_x
        self.pad_y = sample.pad_y
        sample.deleteLater()
        self.pitch = appearance.tile_width + appearance.tile_gap
        tile_widget_w = appearance.tile_width + 2 * self.pad_x
        tile_widget_h = appearance.tile_height + 2 * self.pad_y + 40

        for i, item in enumerate(items):
            tile = Tile(item, appearance, self.container)
            tile.move(int(i * self.pitch - self.pad_x + 20), 0)
            tile.show()
            self.tiles.append(tile)

        content_w = int((len(items) - 1) * self.pitch + appearance.tile_width + 2 * self.pad_x + 40)
        self.container.setFixedSize(content_w, int(tile_widget_h) + 16)
        self.scroll.setFixedHeight(int(tile_widget_h) + 16)
        layout.addWidget(self.scroll)

        self._current = 0
        self._scroll_anim = QPropertyAnimation(
            self.scroll.horizontalScrollBar(), b"value", self
        )
        self._scroll_anim.setDuration(260)
        self._scroll_anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    # -------------------------------------------------------------- #
    def count(self) -> int:
        return len(self.tiles)

    def current(self) -> int:
        return self._current

    def set_current(self, index: int, animate: bool = True) -> None:
        if not self.tiles:
            return
        index = max(0, min(index, len(self.tiles) - 1))
        if index == self._current and self.tiles[index]._focused:
            return
        self.tiles[self._current].set_focused(False)
        self._current = index
        self.tiles[index].set_focused(True)
        self._scroll_to(index, animate)

    def _scroll_to(self, index: int, animate: bool) -> None:
        target = index * self.pitch + self._a.tile_width / 2.0 + 20 - self.scroll.viewport().width() / 2.0
        bar = self.scroll.horizontalScrollBar()
        target = max(bar.minimum(), min(int(target), bar.maximum()))
        self._scroll_anim.stop()
        if not animate:
            bar.setValue(target)
            return
        self._scroll_anim.setStartValue(bar.value())
        self._scroll_anim.setEndValue(target)
        self._scroll_anim.start()

    # -------------------------------------------------------------- #
    def _index_at(self, x: float) -> int:
        idx = int(round((x - 20 - self._a.tile_width / 2.0) / self.pitch))
        return max(0, min(idx, len(self.tiles) - 1))

    def pointer_at(self, x: float, y: float) -> None:
        if not self.tiles:
            return
        idx = self._index_at(x)
        self.set_current(idx)
        # Parallax: tilt the focused tile towards the pointer.
        tile = self.tiles[idx]
        center_x = idx * self.pitch + 20 + self._a.tile_width / 2.0
        rel_x = (x - center_x) / (self._a.tile_width / 2.0)
        rel_y = (y - (self.pad_y + self._a.tile_height / 2.0)) / (self._a.tile_height / 2.0)
        tile.set_tilt(-rel_y, rel_x)

    def pointer_press(self, x: float) -> None:
        if not self.tiles:
            return
        idx = self._index_at(x)
        self.set_current(idx)
        self.tiles[idx].press()
        self.activated.emit(idx)

    def pointer_leave(self) -> None:
        if self.tiles:
            self.tiles[self._current].set_tilt(0.0, 0.0)

    def wheelEvent(self, event) -> None:
        bar = self.scroll.horizontalScrollBar()
        bar.setValue(bar.value() + int(event.angleDelta().y() * 1.5))
        event.accept()
