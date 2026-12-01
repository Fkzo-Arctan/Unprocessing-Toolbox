import traceback
from importlib import import_module, metadata
from pkgutil import iter_modules

from qgis.core import Qgis, QgsMessageLog, QgsProject

from . import games
from .sdk import ENTRY_POINT_GROUP, SDK_VERSION, GameContext, GameSpec


def report_error(message):
    QgsMessageLog.logMessage(message + '\n' + traceback.format_exc(), 'UNPROCESSING', Qgis.MessageLevel.Critical)


class GameManager:
    def __init__(self, iface):
        self.games = {}
        self.session = None
        self.closed = False
        self.context = GameContext(iface, QgsProject.instance(), self.launch, self.stopped,
                                   lambda: self.session is not None)

    def discover(self):
        for module in iter_modules(games.__path__, games.__name__ + '.'):
            if module.ispkg:
                self._discover_one(module.name, lambda: import_module(module.name).create_game)
        try:
            entries = metadata.entry_points(group=ENTRY_POINT_GROUP)
        except Exception:
            report_error('Lecture des points d’entrée de jeux.')
            return
        for entry in sorted(entries, key=lambda item: (item.name, item.value)):
            self._discover_one(entry.value, entry.load)

    def _discover_one(self, origin, load_factory):
        try:
            spec = load_factory()(self.context)
            if not isinstance(spec, GameSpec) or spec.api_version != SDK_VERSION:
                raise ValueError(f'Le jeu doit utiliser la version {SDK_VERSION} du Game SDK.')
            if not spec.id or spec.id in self.games:
                raise ValueError(f'Identifiant de jeu absent ou déjà utilisé ({spec.id!r}).')
            self.games[spec.id] = spec
        except Exception:
            report_error(f'Chargement du jeu {origin}.')

    def cancel_pending(self):
        for spec in self.games.values():
            if spec.cancel_pending is not None:
                try:
                    spec.cancel_pending()
                except Exception:
                    report_error(f'Annulation de la préparation de {spec.title}.')

    def launch(self, session):
        if self.closed or self.session is not None:
            raise RuntimeError('Le lanceur est fermé ou une session est déjà active.')
        self.cancel_pending()
        self.session = session
        try:
            session.start()
        except Exception:
            self.stop()
            raise

    def stopped(self, session):
        if self.session is session:
            self.session = None

    def stop(self):
        session = self.session
        if session is not None:
            try:
                session.stop()
            except Exception:
                report_error('Fermeture de la session de jeu.')
            finally:
                self.stopped(session)

    def close(self):
        self.closed = True
        self.cancel_pending()
        self.stop()
