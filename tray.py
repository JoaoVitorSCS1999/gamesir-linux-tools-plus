"""System tray icon (battery list) and the single-instance guard that goes with it.

QML decides what to list and in which language; Tray only draws it. An app that
can live in the tray without a window also needs Instance: starting Deadband again
must bring the hidden window back, not open a second app on the same controller.
"""
import json
import os

from PySide6.QtCore import QObject, QRectF, Qt, Property, Signal, Slot
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

LOW = 15


def battery_icon(level, charging):
    """The top bar's battery drawing, in colours that read on light and dark menus."""
    pix = QPixmap(48, 48)
    pix.fill(Qt.GlobalColor.transparent)
    color = QColor('#2FBF71' if charging else '#E08A1E' if level <= LOW else '#8A919E')
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(color, 3))
    p.drawRoundedRect(QRectF(3, 13, 37, 22), 5, 5)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(color)
    p.drawRoundedRect(QRectF(41, 19, 4, 10), 2, 2)
    p.drawRect(QRectF(8, 18, 27 * max(4, min(100, level)) / 100, 12))
    p.end()
    return QIcon(pix)


def _logo(assets):
    """White glyph for GNOME's always-dark bar, the coloured icon elsewhere."""
    if 'GNOME' not in os.environ.get('XDG_CURRENT_DESKTOP', '').upper():
        return QIcon(os.path.join(assets, 'icon.png'))
    glyph = QPixmap(os.path.join(assets, 'glyph-pad.png'))
    pix = QPixmap(64, 64)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    glyph = glyph.scaled(62, 62, Qt.AspectRatioMode.KeepAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
    p.drawPixmap((64 - glyph.width()) // 2, (64 - glyph.height()) // 2, glyph)
    p.end()
    return QIcon(pix)


class Tray(QObject):
    openRequested = Signal(str)       # device key, '' = just show the window
    quitRequested = Signal()

    def __init__(self, assets, parent=None):
        super().__init__(parent)
        self._shown = None
        self._menu = QMenu()
        self._icon = QSystemTrayIcon(_logo(assets), self)
        self._icon.setContextMenu(self._menu)
        self._icon.activated.connect(self._activated)
        self._icon.show()

    @Slot(result=bool)
    def available(self):
        """Is there a tray to come back from? Without one, closing must quit."""
        return self._icon.isVisible() and QSystemTrayIcon.isSystemTrayAvailable()

    @Slot(str)
    def update(self, content):
        """JSON {'devices': [{'key', 'name', 'battery', 'charging', 'note'}],
        'empty', 'open', 'quit'}; battery -1 = unknown, shown as `note`."""
        if content == self._shown:
            return
        self._shown = content
        data = json.loads(content)
        self._menu.clear()
        lines = []
        for d in data['devices']:
            level = int(d['battery'])
            text = d['name'] + ' — ' + (f"{level}%" + (' ⚡' if d['charging'] else '')
                                        if level >= 0 else d['note'])
            lines.append(text)
            action = self._menu.addAction(text.replace('&', '&&'))
            if level >= 0:
                action.setIcon(battery_icon(level, d['charging']))
                action.setIconVisibleInMenu(True)
            action.triggered.connect(lambda _=False, key=d['key']: self.openRequested.emit(key))
        if not lines:
            self._menu.addAction(data['empty']).setEnabled(False)
        self._menu.addSeparator()
        self._menu.addAction(data['open']).triggered.connect(lambda: self.openRequested.emit(''))
        self._menu.addAction(data['quit']).triggered.connect(self.quitRequested)
        self._icon.setToolTip('\n'.join(['Deadband', *(lines or [data['empty']])]))

    def _activated(self, reason):
        if reason in (QSystemTrayIcon.ActivationReason.Trigger,
                      QSystemTrayIcon.ActivationReason.DoubleClick):
            self.openRequested.emit('')


class Instance(QObject):
    """One Deadband per user. claim() is False when another one is running; that one
    is then asked to show its window."""
    showRequested = Signal()

    def __init__(self, name=None, parent=None):
        super().__init__(parent)
        self._name = name or f'deadband-{os.getuid()}'
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._accept)

    def claim(self):
        socket = QLocalSocket()
        socket.connectToServer(self._name)
        if socket.waitForConnected(500):
            # Wayland lets a window take focus only with the launcher's token
            socket.write(os.environ.get('XDG_ACTIVATION_TOKEN', '').encode() + b'\n')
            socket.waitForBytesWritten(500)
            socket.disconnectFromServer()
            return False
        QLocalServer.removeServer(self._name)      # left behind by a crash
        self._server.listen(self._name)
        return True

    def release(self):
        """Let a successor start while this process is still shutting down."""
        self._server.close()

    def _accept(self):
        while (socket := self._server.nextPendingConnection()) is not None:
            socket.readyRead.connect(lambda s=socket: self._show(s))
            socket.disconnected.connect(socket.deleteLater)
            if socket.canReadLine():
                self._show(socket)

    def _show(self, socket):
        if socket.canReadLine():
            token = bytes(socket.readLine().data()).decode(errors='replace').strip()
            if token:
                os.environ['XDG_ACTIVATION_TOKEN'] = token     # Qt reads it on activate
            self.showRequested.emit()
