import os
from qgis.core import QgsProject,QgsGeometry,QgsWkbTypes,QgsRasterLayer,QgsVectorLayer,QgsRectangle
from qgis.gui import QgsMapTool,QgsRubberBand
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import (QDialog,QFormLayout,QComboBox,QSpinBox,QDoubleSpinBox,QCheckBox,QPushButton,QFileDialog,QDialogButtonBox,QLineEdit,QHBoxLayout,QWidget,QMessageBox,QLabel)

class RectangleTool(QgsMapTool):
    def __init__(self,canvas,complete,cancel):
        super().__init__(canvas); self.canvas=canvas; self.complete=complete; self.cancel=cancel; self.start=None
        self.band=QgsRubberBand(canvas,QgsWkbTypes.PolygonGeometry); self.band.setColor(QColor(246,180,30,200)); self.band.setFillColor(QColor(246,180,30,45)); self.band.setWidth(2)
    def canvasPressEvent(self,event):
        if event.button()==Qt.MouseButton.LeftButton:self.start=event.mapPoint()
    def rect(self,end):
        return QgsRectangle(self.start,end)
    def canvasMoveEvent(self,event):
        if self.start:self.band.setToGeometry(QgsGeometry.fromRect(self.rect(event.mapPoint())),None)
    def canvasReleaseEvent(self,event):
        if event.button()==Qt.MouseButton.RightButton:self.cancel();return
        if self.start is None:return
        r=self.rect(event.mapPoint()); self.start=None
        if r.width()>0 and r.height()>0:self.complete(QgsGeometry.fromRect(r),self.canvas.mapSettings().destinationCrs())
    def keyPressEvent(self,event):
        if event.key()==Qt.Key.Key_Escape:self.cancel()
    def deactivate(self):
        self.start = None
        self.band.reset(QgsWkbTypes.PolygonGeometry)
        super().deactivate()

    def dispose(self):
        self.band.reset(QgsWkbTypes.PolygonGeometry); self.canvas.scene().removeItem(self.band); self.band=None

class PolygonTool(RectangleTool):
    def __init__(self, canvas, complete, cancel):
        super().__init__(canvas, complete, cancel)
        self.vertices = []

    def deactivate(self):
        self.vertices.clear()
        super().deactivate()

    def canvasPressEvent(self, event):
        pass

    def draw(self, vertices):
        self.band.reset(QgsWkbTypes.PolygonGeometry)
        for point in vertices:
            self.band.addPoint(point, False)
        if vertices:
            self.band.updatePosition()
            self.band.show()

    def canvasMoveEvent(self, event):
        if self.vertices:
            self.draw(self.vertices + [event.mapPoint()])

    def canvasReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            point = event.mapPoint()
            if point not in self.vertices:
                self.vertices.append(point)
            self.draw(self.vertices)
        elif event.button() == Qt.MouseButton.RightButton and len(self.vertices) >= 3:
            geometry = QgsGeometry.fromPolygonXY([self.vertices + self.vertices[:1]])
            if geometry.isGeosValid() and geometry.area() > 0:
                self.complete(geometry, self.canvas.mapSettings().destinationCrs())
            else:
                QMessageBox.warning(self.canvas, 'UNPROCESSING', 'Le polygone se croise ou son aire est nulle. Retour arrière retire un sommet.')

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Backspace and self.vertices:
            self.vertices.pop()
            self.draw(self.vertices)
        else:
            super().keyPressEvent(event)


class Setup(QDialog):
    def __init__(self,iface):
        super().__init__(iface.mainWindow()); self.setWindowTitle('Grand Prix · Créer un circuit'); self.project=QgsProject.instance(); self.iface=iface
        f=QFormLayout(self); self.area=QComboBox(); self.area.addItem('Dessiner un polygone','polygon'); self.area.addItem('Dessiner un rectangle','draw')
        active=iface.activeLayer()
        if isinstance(active,QgsVectorLayer) and active.geometryType()==QgsWkbTypes.PolygonGeometry and active.selectedFeatureCount():self.area.addItem(f'Polygones sélectionnés · {active.name()}','selected')
        self.active=active; f.addRow('Emprise',self.area)
        self.dem=QComboBox(); self.dem.addItem('Terrain plat ou synthétique',None)
        for l in self.project.mapLayers().values():
            if isinstance(l,QgsRasterLayer) and l.isValid() and l.bandCount()>0:self.dem.addItem(l.name(),l.id())
        f.addRow('Source d’altitude',self.dem)
        self.band=QSpinBox(); self.band.setRange(1,1); f.addRow('Bande du MNT',self.band)
        self.flat=QDoubleSpinBox(); self.flat.setRange(-1000,9000); self.flat.setSuffix(' m'); f.addRow('Altitude de base',self.flat)
        self.relief=QDoubleSpinBox(); self.relief.setRange(0,40); self.relief.setSuffix(' m'); f.addRow('Amplitude du relief synthétique',self.relief)
        self.step=QDoubleSpinBox(); self.step.setRange(.5,25); self.step.setValue(2); self.step.setSuffix(' m'); f.addRow('Pas cible du terrain',self.step)
        self.width=QDoubleSpinBox(); self.width.setRange(4,15); self.width.setValue(8); self.width.setSuffix(' m'); f.addRow('Largeur de piste',self.width)
        self.complexity = QComboBox()
        for label, key in (
            ('Simple', 'Simple'), ('Technique', 'Technical'), ('Extrême', 'Extreme'),
            ('Sinueux', 'Winding'), ('Épingles', 'Hairpins'), ('Aléatoire', 'Random')
        ):
            self.complexity.addItem(label, key)
        self.complexity.setCurrentIndex(1)
        f.addRow('Tracé', self.complexity)
        self.seed=QSpinBox(); self.seed.setRange(0,2147483647); self.seed.setValue(42); f.addRow('Graine',self.seed)
        self.trees=QCheckBox(); self.trees.setChecked(True); f.addRow('Arbres',self.trees)
        self.buildings=QCheckBox(); self.buildings.setChecked(True); f.addRow('Stands',self.buildings)
        self.barriers=QCheckBox(); self.barriers.setChecked(True); f.addRow('Glissières',self.barriers)
        w=QWidget(); h=QHBoxLayout(w); h.setContentsMargins(0,0,0,0); self.path=QLineEdit(); h.addWidget(self.path); b=QPushButton('Parcourir…'); b.clicked.connect(self.browse); h.addWidget(b); f.addRow('Nouveau GeoPackage',w)
        f.addRow(QLabel('Le MNT doit fournir des altitudes en mètres sur tout le rectangle englobant.'))
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel); buttons.accepted.connect(self.validate); buttons.rejected.connect(self.reject); f.addRow(buttons)
        self.dem.currentIndexChanged.connect(self.dem_changed); self.dem_changed()
    def browse(self):
        path,_=QFileDialog.getSaveFileName(self,'Nouveau circuit',self.path.text() or os.path.expanduser('~/GrandPrix.gpkg'),'GeoPackage (*.gpkg)')
        if path:self.path.setText(path)
    def dem_changed(self,*args):
        layer=self.project.mapLayer(self.dem.currentData()) if self.dem.currentData() else None
        self.band.setMaximum(layer.bandCount() if layer else 1); self.band.setEnabled(bool(layer)); self.flat.setEnabled(not layer); self.relief.setEnabled(not layer)
    def validate(self):
        p=self.path.text().strip()
        if not p: QMessageBox.warning(self,'UNPROCESSING','Choisis un nouveau GeoPackage.');return
        if not p.lower().endswith('.gpkg'):p+='.gpkg'
        p=os.path.abspath(p)
        if os.path.exists(p) or not os.path.isdir(os.path.dirname(p)) or '|' in p:
            QMessageBox.warning(self,'UNPROCESSING','Choisis un fichier encore inexistant dans un dossier existant.');return
        self.path.setText(p); self.accept()
    def options(self):
        return dict(path=self.path.text(),width=self.width.value(),seed=self.seed.value(),complexity=self.complexity.currentData(),dem=self.project.mapLayer(self.dem.currentData()) if self.dem.currentData() else None,band=self.band.value(),step=self.step.value(),flat=self.flat.value(),relief=self.relief.value(),trees=self.trees.isChecked(),buildings=self.buildings.isChecked(),barriers=self.barriers.isChecked())
    def selection(self):
        return QgsGeometry.unaryUnion([f.geometry() for f in self.active.selectedFeatures()]),self.active.crs()
