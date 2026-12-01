from qgis.PyQt.QtCore import QObject, QEvent, Qt
from qgis.PyQt.QtWidgets import QApplication


class InputRouter(QObject):
    def __init__(self, targets, action, parent=None, *, keys, commands=(), always=(), enabled=lambda obj: True):
        super().__init__(parent)
        self.targets = targets
        self.action = action
        self.keys = keys
        self.always = frozenset(always)
        self.commands = self.always.union(commands)
        self.enabled = enabled
        self.pressed = set()
        self.installed = False
    def install(self):
        QApplication.instance().installEventFilter(self)
        self.installed = True
    def stop(self):
        if self.installed:
            QApplication.instance().removeEventFilter(self)
            self.installed = False
        self.pressed.clear()
    def active(self, name):
        return any(self.keys.get(k) == name for k in self.pressed)
    def eventFilter(self, obj, event):
        kind = event.type()
        if kind == QEvent.Type.ApplicationDeactivate:
            self.pressed.clear()
        if obj not in self.targets:
            return False
        if kind in (QEvent.Type.FocusOut, QEvent.Type.Hide, QEvent.Type.WindowDeactivate):
            self.pressed.clear()
        if kind not in (QEvent.Type.KeyPress, QEvent.Type.KeyRelease, QEvent.Type.ShortcutOverride):
            return False
        key = event.key()
        name = self.keys.get(key)
        if kind == QEvent.Type.KeyRelease and key in self.pressed and not event.isAutoRepeat():
            self.pressed.discard(key)
            event.accept()
            return True
        if not self.enabled(obj) and name not in self.always:
            return False
        if not name or event.modifiers() & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.MetaModifier):
            return False
        if kind == QEvent.Type.ShortcutOverride:
            event.accept()
            return True
        event.accept()
        if kind == QEvent.Type.KeyPress:
            if not event.isAutoRepeat():
                self.pressed.add(key)
                if name in self.commands:
                    self.action(name)
        elif not event.isAutoRepeat():
            self.pressed.discard(key)
        return True
