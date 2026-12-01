import os
import traceback
from pathlib import Path

from qgis.core import QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsGeometry, QgsMessageLog, Qgis
from qgis.gui import QgsRubberBand
from qgis.PyQt.QtCore import Qt, QTimer
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import QApplication, QFileDialog, QInputDialog, QMessageBox

from ...sdk import GameAction, GameSpec
from .generator import axis_geom, prepare
from .setup import PolygonTool, RectangleTool, Setup
from .storage import load, project_circuits


def create_game(context):
    racing = RacingGame(context)
    return GameSpec(
        'grand_prix', 'QGrandPrix', 'Course de kart sur des circuits géoréférencés',
        (
            GameAction('Jouer la démonstration', racing.open_demo),
            GameAction('Créer un circuit', racing.configure),
            GameAction('Reprendre un circuit du projet', racing.resume_circuit),
            GameAction('Ouvrir un circuit GeoPackage', racing.open_circuit),
        ),
        cancel_pending=racing.cancel_selection,
    )


class RacingGame:
    def __init__(self, context):
        self.context = context
        self.iface = context.iface
        self.project = context.project
        self.tool = None
        self.previous_tool = None
        self.pending = None

    def launch(self, data):
        from .session import GrandPrix

        self.context.launch(GrandPrix(self.iface, self.context.stopped, data))

    def open_demo(self):
        folder = Path(QgsApplication.qgisSettingsDirPath()) / 'unprocessing'
        legacy = folder / 'QGrandPrix-demo-0.5.gpkg'
        path = legacy if legacy.exists() else folder / 'QGrandPrix-demo.gpkg'
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            folder.mkdir(parents=True, exist_ok=True)
            if path.exists():
                data = load(path, self.project, self.iface.activeLayer())
            else:
                outline = QgsGeometry.fromWkt(
                    'POLYGON ((700000 6600000, 700262 6600000, 700291 6600093, '
                    '700251 6600168, 700044 6600180, 700000 6600000))'
                )
                data = prepare(
                    self.project, outline, QgsCoordinateReferenceSystem('EPSG:2154'),
                    path=str(path), width=8.5, seed=42, complexity='Technical',
                    dem=None, band=1, step=4., flat=2., relief=3.5,
                    trees=True, buildings=True, barriers=True,
                )
            self.launch(data)
        except Exception as exc:
            self.warn(str(exc), log=True)
        finally:
            QApplication.restoreOverrideCursor()

    def configure(self):
        dialog = Setup(self.iface)
        if not dialog.exec():
            return
        options = dialog.options()
        if dialog.area.currentData() == 'selected':
            geometry, crs = dialog.selection()
            self.generate(geometry, crs, options)
            return
        canvas = self.iface.mapCanvas()
        self.previous_tool = canvas.mapTool()

        def complete(geometry, crs):
            self.cancel_selection()
            request = geometry, crs, options
            self.pending = request

            def generate_pending():
                if self.pending is request:
                    self.pending = None
                    self.generate(*request)

            QTimer.singleShot(0, generate_pending)

        polygon = dialog.area.currentData() == 'polygon'
        tool_class = PolygonTool if polygon else RectangleTool
        self.tool = tool_class(canvas, complete, self.cancel_selection)
        canvas.setMapTool(self.tool)
        hint = ('Clic gauche pour placer un sommet, clic droit pour fermer, Retour arrière pour corriger.'
                if polygon else 'Trace un rectangle sur la carte. Échap ou clic droit annulent.')
        self.iface.messageBar().pushMessage('QGrandPrix', hint, level=Qgis.MessageLevel.Info, duration=15)

    def cancel_selection(self):
        self.pending = None
        if self.tool is None:
            return
        tool, self.tool = self.tool, None
        canvas = self.iface.mapCanvas()
        if canvas.mapTool() == tool:
            if self.previous_tool is not None:
                canvas.setMapTool(self.previous_tool)
            else:
                canvas.unsetMapTool(tool)
        tool.dispose()
        tool.deleteLater()
        self.previous_tool = None

    def generate(self, geometry, crs, options):
        if self.context.is_running():
            return
        try:
            while not self.context.is_running():
                if os.path.exists(options['path']):
                    self.warn('Le fichier existe déjà. Choisis un nouveau chemin.')
                    return
                QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
                try:
                    data = prepare(self.project, geometry, crs, **options)
                finally:
                    QApplication.restoreOverrideCursor()
                decision = self.preview(data)
                if decision == 'create':
                    if os.path.exists(options['path']):
                        self.warn('Le fichier existe déjà. Choisis un nouveau chemin.')
                        return
                    self.launch(data)
                    return
                if decision != 'regenerate':
                    return
                seed, ok = QInputDialog.getInt(self.iface.mainWindow(), 'QGrandPrix',
                                               'Nouvelle graine', options['seed'], 0, 2147483647)
                if not ok:
                    return
                options['seed'] = seed
        except Exception as exc:
            self.warn(str(exc), log=True)

    def preview(self, data):
        canvas = self.iface.mapCanvas()
        transform = QgsCoordinateTransform(data['crs'], canvas.mapSettings().destinationCrs(), self.project)
        road = axis_geom(data['track'].points).buffer(data['track'].half_width, 8)
        road.transform(transform)
        band = QgsRubberBand(canvas, Qgis.GeometryType.Polygon)
        band.setColor(QColor(21, 179, 156, 190))
        band.setToGeometry(road, None)
        try:
            dialog = QMessageBox(self.iface.mainWindow())
            dialog.setWindowTitle('QGrandPrix')
            dialog.setText(f"Créer ce circuit de {data['track'].length:.0f} m ?")
            profile = data.get('profile')
            if profile:
                dialog.setInformativeText(
                    f"Pente maximale {100*profile['grade']:.0f} % · {profile['bridge_length']:.0f} m en ouvrage"
                )
            create = dialog.addButton('Créer', QMessageBox.ButtonRole.AcceptRole)
            regenerate = dialog.addButton('Changer la graine', QMessageBox.ButtonRole.ActionRole)
            dialog.addButton(QMessageBox.StandardButton.Cancel)
            dialog.setDefaultButton(create)
            dialog.exec()
            return {create: 'create', regenerate: 'regenerate'}.get(dialog.clickedButton())
        finally:
            canvas.scene().removeItem(band)

    def open_circuit(self):
        path, _ = QFileDialog.getOpenFileName(self.iface.mainWindow(), 'Ouvrir un circuit', '', 'GeoPackage (*.gpkg)')
        if path:
            self.play_circuit(path)

    def resume_circuit(self):
        circuits = project_circuits(self.project, self.iface.activeLayer())
        if not circuits:
            self.warn('Aucun circuit QGrandPrix trouvé dans les couches du projet.')
            return
        if len(circuits) == 1:
            self.play_circuit(circuits[0][0])
            return
        choices = {f'{Path(path).stem} — {Path(path).parent}': path for path, _ in circuits}
        selected = next((i for i, (_, active) in enumerate(circuits) if active), 0)
        label, ok = QInputDialog.getItem(self.iface.mainWindow(), 'QGrandPrix', 'Circuit à reprendre',
                                         list(choices), selected, False)
        if ok:
            self.play_circuit(choices[label])

    def play_circuit(self, path):
        if self.context.is_running():
            return
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            self.launch(load(path, self.project, self.iface.activeLayer()))
        except Exception as exc:
            self.warn(str(exc), log=True)
        finally:
            QApplication.restoreOverrideCursor()

    def warn(self, message, log=False):
        if log:
            QgsMessageLog.logMessage(traceback.format_exc(), 'UNPROCESSING', Qgis.MessageLevel.Critical)
        QMessageBox.warning(self.iface.mainWindow(), 'QGrandPrix', message)
