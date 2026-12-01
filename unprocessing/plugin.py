from pathlib import Path

from qgis.core import QgsSettings
from qgis.PyQt.QtGui import QIcon
try:
    from qgis.PyQt.QtGui import QAction
except ImportError:
    from qgis.PyQt.QtWidgets import QAction
from qgis.PyQt.QtWidgets import QComboBox, QDialog, QFormLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout

from .game_manager import GameManager, report_error


class Unprocessing:
    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.manager = GameManager(iface)

    @property
    def session(self):
        return self.manager.session

    def initGui(self):
        self.manager.discover()
        icon = QIcon(str(Path(__file__).parent / 'assets' / 'icon.svg'))
        self.action = QAction(icon, 'UNPROCESSING — Gaming Toolbox', self.iface.mainWindow())
        self.action.triggered.connect(self.launcher)
        self.iface.addPluginToMenu('&UNPROCESSING', self.action)
        self.iface.addToolBarIcon(self.action)

    def launcher(self):
        if self.session is not None:
            self.session.show()
            return
        self.manager.cancel_pending()
        if not self.manager.games:
            QMessageBox.information(self.iface.mainWindow(), 'UNPROCESSING', 'Aucun jeu chargé. Consulte le journal UNPROCESSING.')
            return
        dialog = QDialog(self.iface.mainWindow())
        dialog.setWindowTitle('UNPROCESSING')
        dialog.setMinimumWidth(410)
        layout = QVBoxLayout(dialog)
        title = QLabel('Choisir un jeu')
        title.setStyleSheet('font-size: 22px; font-weight: bold;')
        layout.addWidget(title)
        games = QComboBox()
        for game in self.manager.games.values():
            games.addItem(game.title, game.id)
        settings = QgsSettings()
        previous = games.findData(settings.value('unprocessing/selected_game', '', type=str))
        if previous >= 0:
            games.setCurrentIndex(previous)
        form = QFormLayout()
        form.addRow('Jeu', games)
        layout.addLayout(form)

        description = QLabel()
        description.setWordWrap(True)
        layout.addWidget(description)
        actions = QVBoxLayout()
        layout.addLayout(actions)

        def activate(run):
            settings.setValue('unprocessing/selected_game', games.currentData())
            dialog.accept()
            try:
                run()
            except Exception as exc:
                report_error('Lancement du jeu.')
                QMessageBox.warning(self.iface.mainWindow(), 'UNPROCESSING', str(exc))

        def show_actions():
            while actions.count():
                actions.takeAt(0).widget().deleteLater()
            game = self.manager.games[games.currentData()]
            description.setText(game.description)
            for position, action in enumerate(game.actions):
                button = QPushButton(action.label)
                if position == 0:
                    button.setMinimumHeight(40)
                    button.setDefault(True)
                button.clicked.connect(lambda checked=False, run=action.run: activate(run))
                actions.addWidget(button)

        games.currentIndexChanged.connect(show_actions)
        show_actions()
        dialog.exec()

    def unload(self):
        self.manager.close()
        if self.action is not None:
            self.iface.removePluginMenu('&UNPROCESSING', self.action)
            self.iface.removeToolBarIcon(self.action)
            self.action.deleteLater()
            self.action = None
