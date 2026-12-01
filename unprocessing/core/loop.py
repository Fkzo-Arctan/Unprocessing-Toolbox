import time
from qgis.PyQt.QtCore import QTimer, Qt

class GameLoop:
    def __init__(self, parent, step, render, error):
        self.step, self.render, self.error = step, render, error
        self.timer = QTimer(parent)
        self.timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.timer.setInterval(8)
        self.timer.timeout.connect(self.tick)
        self.last = self.acc = 0.0
    def start(self):
        self.last = time.monotonic()
        self.acc = 0.0
        self.timer.start()
    def stop(self):
        self.timer.stop()
    def tick(self):
        try:
            now = time.monotonic()
            elapsed = min(.15, now - self.last)
            self.last = now
            self.acc += elapsed
            while self.acc >= 1/60:
                self.step(1/60)
                self.acc -= 1/60
            self.render(elapsed)
        except Exception as exc:
            self.stop()
            self.error(exc)
