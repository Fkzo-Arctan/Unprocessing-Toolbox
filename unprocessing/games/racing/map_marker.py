from qgis.core import Qgis
from qgis.gui import QgsRubberBand
from qgis.PyQt import sip
from qgis.PyQt.QtGui import QColor


class KartMarker:
    parts = ('kart', 'wheels', 'seat', 'stripe')

    def __init__(self, canvas, crs, colors):
        self.crs = crs
        self.bands = [QgsRubberBand(canvas, Qgis.GeometryType.Polygon) for _ in self.parts]
        for band in self.bands:
            band.setWidth(1)
            band.setZValue(100)
        self.set_colors(colors)

    def set_colors(self, colors):
        for part, band in zip(self.parts, self.bands):
            band.setColor(QColor('#202632'))
            band.setFillColor(QColor(colors[part]))

    def draw(self, footprint, visible):
        for band, geom in zip(self.bands, footprint):
            if visible:
                band.setToGeometry(geom, self.crs)
            band.setVisible(visible)

    def close(self):
        for band in self.bands:
            if not sip.isdeleted(band):
                band.hide()
                scene = band.scene()
                if scene is not None:
                    scene.removeItem(band)
                sip.delete(band)
        self.bands.clear()
