"""Serves the pictures of the user's 8BitDo program to QML as image://pad8/...

  photo/<name>          a controller photo, cropped to the controller itself
  icon/<name>/<rrggbb>  a white icon repainted in a theme colour
"""
from PySide6.QtCore import QRectF, QSize
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtQuick import QQuickImageProvider

from vendors.eightbitdo import art

# part of each photo the controller fills: x, y, width, height
_FRAMES = {
    'front': (.0021, .05, .9979, .9081), 'front_mm': (.0021, .05, .9979, .9068),
    'front_xt': (0, .003, 1, .9941), 'front_lt': (0, .0459, 1, .9108),
    'back': (0, .05, 1, .9054), 'back_mm': (0, .0486, 1, .9081),
    'back_xt': (.0021, .0404, .9958, .9057), 'back_lt': (0, .0459, .9979, .9108),
    'top': (.0031, .0714, .9969, .7196), 'top_mm': (.0042, .075, .9958, .7125),
    'top_xt': (0, .005, 1, .995), 'top_lt': (0, .2143, 1, .7143),
}


def _trimmed(image):
    """Without the empty margin the original leaves around its tab icons."""
    points = [(x, y) for y in range(image.height()) for x in range(image.width())
              if image.pixelColor(x, y).alpha() > 40]
    if not points:
        return image
    xs, ys = zip(*points)
    side = max(max(xs) - min(xs), max(ys) - min(ys)) + 1
    return image.copy((min(xs) + max(xs) + 1 - side) // 2, (min(ys) + max(ys) + 1 - side) // 2, side, side)


class ArtProvider(QQuickImageProvider):
    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)

    def requestImage(self, name, size, requested):
        kind, _, rest = name.partition('/')
        rest, _, colour = rest.partition('/')
        image = QImage(art.path_of(rest))
        if image.isNull():
            image = QImage(QSize(1, 1), QImage.Format.Format_ARGB32_Premultiplied)
            image.fill(0)
        image = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        if kind == 'photo' and rest in _FRAMES:
            x, y, w, h = _FRAMES[rest]
            image = image.copy(QRectF(x * image.width(), y * image.height(),
                                      w * image.width(), h * image.height()).toRect())
        elif kind == 'icon':
            if rest.startswith('tab_'):
                image = _trimmed(image)
            painter = QPainter(image)
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
            painter.fillRect(image.rect(), QColor('#' + colour))
            painter.end()
        size.setWidth(image.width())
        size.setHeight(image.height())
        return image
