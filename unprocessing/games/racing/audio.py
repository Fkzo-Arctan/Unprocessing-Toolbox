from pathlib import Path

from qgis.core import QgsSettings
from qgis.PyQt.QtCore import QUrl
from qgis.PyQt.QtWidgets import QApplication

from .physics import TURBO_SPEED

class RaceAudio:
    def __init__(self, parent):
        self.engine_on = QgsSettings().value('unprocessing/audio/engine', True, type=bool)
        self.music_on = QgsSettings().value('unprocessing/audio/music', True, type=bool)
        self.start_on = QgsSettings().value('unprocessing/audio/start', True, type=bool)
        self.effects = []
        self.cues = {}
        self.ready = False
        try:
            from qgis.PyQt.QtMultimedia import QSoundEffect
            try:
                from qgis.PyQt.QtMultimedia import QMediaDevices
                device = QMediaDevices.defaultAudioOutput()
            except ImportError:
                from qgis.PyQt.QtMultimedia import QAudioDeviceInfo
                device = QAudioDeviceInfo.defaultOutputDevice()
            if device.isNull():
                return
            loops = getattr(QSoundEffect, 'Infinite', None)
            if loops is None:
                loops = QSoundEffect.Loop.Infinite.value
            folder = Path(__file__).resolve().parent / 'assets' / 'audio'
            for name in ('moteur-bas.wav', 'moteur-haut.wav', 'tour-de-piste.wav'):
                effect = QSoundEffect(parent)
                effect.setLoopCount(loops)
                effect.setVolume(0.)
                effect.setSource(QUrl.fromLocalFile(str(folder / name)))
                self.effects.append(effect)
            for name in ('count', 'go'):
                cue = QSoundEffect(parent)
                cue.setLoopCount(1)
                cue.setVolume(.38)
                cue.setSource(QUrl.fromLocalFile(str(folder / f'depart-{name}.wav')))
                self.cues[name] = cue
            self.ready = True
        except (ImportError, OSError, RuntimeError, TypeError, AttributeError):
            self.stop()

    def set_enabled(self, name, value):
        setattr(self, name + '_on', value)
        QgsSettings().setValue('unprocessing/audio/' + name, value)
        if not value:
            outputs = {'engine': self.effects[:2], 'music': self.effects[2:], 'start': self.cues.values()}
            for effect in outputs[name]:
                effect.stop()

    def play_start(self, go=False):
        if not self.start_on:
            return
        cue = self.cues.get('go' if go else 'count')
        if cue is not None and cue.isLoaded():
            cue.stop()
            cue.play()
        else:
            QApplication.beep()

    def update(self, racing, speed):
        if not self.ready:
            return
        high = min(1., abs(speed)/TURBO_SPEED)
        levels = ((1.-high)*.24, high*.30, .18)
        enabled = (self.engine_on, self.engine_on, self.music_on)
        for effect, level, on in zip(self.effects, levels, enabled):
            if racing and on and level > .002:
                effect.setVolume(level)
                if effect.isLoaded() and not effect.isPlaying():
                    effect.play()
            elif effect.isPlaying():
                effect.stop()

    def stop(self):
        for effect in (*self.effects, *self.cues.values()):
            effect.stop()
