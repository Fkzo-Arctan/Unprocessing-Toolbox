from qgis.PyQt import sip
from qgis.PyQt.QtCore import QEvent, QObject, QPoint, Qt
from qgis.PyQt.QtGui import QWindow
from qgis.PyQt.QtWidgets import QLabel


class StartOverlay(QObject):
    def __init__(self, canvas, parent):
        super().__init__(parent)
        self.canvas = canvas
        self.label = QLabel(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                            | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.WindowTransparentForInput)
        self.label.setObjectName('GrandPrixStartOverlay')
        self.label.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.label.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.label.winId()
        self.host = None
        self.canvas.installEventFilter(self)
        self.bind_host()

    def bind_host(self):
        host = self.canvas
        while isinstance(host.parent(), QWindow):
            host = host.parent()
        if host is self.host:
            return
        if self.host is not None and not sip.isdeleted(self.host) and self.host is not self.canvas:
            self.host.removeEventFilter(self)
        self.host = host
        self.label.windowHandle().setTransientParent(host)
        if host is not self.canvas:
            host.installEventFilter(self)

    def show(self, text):
        if self.label.text() == text:
            return
        self.label.setText(text)
        if not text:
            self.label.hide()
            return
        self.bind_host()
        accent = '#73f2aa' if text == 'START !' else '#ffd08a'
        self.label.setStyleSheet(
            'QLabel {background: rgba(15, 27, 38, 218); border-radius: 20px; '
            f'color: {accent}; padding: 5px 35px; font-size: 64px; font-weight: 800;}}'
        )
        self.label.adjustSize()
        self.reposition()

    def reposition(self):
        if sip.isdeleted(self.canvas) or not self.label.text() or not self.canvas.isVisible():
            self.label.hide()
            return
        point = QPoint(self.canvas.width()//2, round(self.canvas.height()*.39))
        centre = self.canvas.mapToGlobal(point)
        self.label.move(centre.x()-self.label.width()//2, centre.y()-self.label.height()//2)
        self.label.show()

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind in (QEvent.Type.Move, QEvent.Type.Resize, QEvent.Type.Show):
            self.reposition()
        elif kind in (QEvent.Type.Hide, QEvent.Type.Close, QEvent.Type.WindowDeactivate):
            self.label.hide()
        elif kind == QEvent.Type.WindowActivate:
            self.reposition()
        return False

    def stop(self):
        for window in (self.canvas, self.host):
            if window is not None and not sip.isdeleted(window):
                window.removeEventFilter(self)
        self.label.hide()
        self.label.deleteLater()
