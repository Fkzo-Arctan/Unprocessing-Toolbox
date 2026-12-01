from qgis.core import (Qgis,QgsVectorLayer,QgsFeature,QgsGeometry,QgsPointXY,QgsPoint,QgsLineString,QgsPolygon,
                       QgsFillSymbol,QgsLineSymbol,QgsExpression,QgsRuleBasedRenderer,QgsSingleSymbolRenderer,QgsVectorFileWriter,QgsWkbTypes)
from qgis.PyQt.QtGui import QColor
from qgis._3d import QgsPolygon3DSymbol,QgsPhongMaterialSettings,QgsRuleBased3DRenderer,QgsVectorLayer3DRenderer

def polygon(points):
    ring=[QgsPointXY(*p) for p in points]
    if ring[0]!=ring[-1]: ring.append(ring[0])
    return QgsGeometry.fromPolygonXY([ring])

def multi(geom):
    g=QgsGeometry(geom)
    if not g.isMultipart(): g.convertToMultiType()
    return g

def polygons(g):
    if g.isEmpty(): return []
    if g.type()==QgsWkbTypes.PolygonGeometry:
        return g.asMultiPolygon() if g.isMultipart() else [g.asPolygon()]
    return [p for child in g.asGeometryCollection() for p in polygons(child)] if g.isMultipart() else []

def lift(g,height):

    parts=[]
    for rings in polygons(g.forcePolygonCounterClockwise()):
        if not rings or len(rings[0])<4: continue
        p=QgsPolygon()
        for i,ring in enumerate(rings):
            line=QgsLineString([QgsPoint(v.x(),v.y(),height(v.x(),v.y())) for v in ring])
            if i==0: p.setExteriorRing(line)
            else: p.addInteriorRing(line)
        parts.append(QgsGeometry(p))
    return multi(QgsGeometry.collectGeometry(parts)) if parts else QgsGeometry()

def line_z(points,height):
    return QgsGeometry(QgsLineString([QgsPoint(x,y,height(x,y)) for x,y in points]))

def memory_layer(name, crs, geoms, line=False, classified=False):
    uri = ('LineStringZ' if line else 'MultiPolygonZ') + '?field=object_id:integer'
    if classified:
        uri += '&field=paint:string'
    layer = QgsVectorLayer(uri, name, 'memory')
    layer.setCrs(crs)
    if not layer.isValid():
        raise RuntimeError('Invalid layer: ' + name)
    features = []
    for object_id, item in enumerate(geoms, 1):
        geom, attributes = item if classified else (item, None)
        if geom.isEmpty():
            continue
        feature = QgsFeature(layer.fields())
        feature.setAttributes([object_id, attributes] if classified else [object_id])
        feature.setGeometry(geom if line else multi(geom))
        features.append(feature)
    ok, added = layer.dataProvider().addFeatures(features)
    if not ok:
        raise RuntimeError('Cannot create features: ' + name)
    layer.updateExtents()
    return layer, [feature.id() for feature in added]


class LayerSet:
    def __init__(self, project, group, crs, path, folders=None, existing=None, *, prefix='', style_description=''):
        self.project, self.group, self.crs, self.path = project, group, crs, path
        self.folders = folders or {}
        self.existing = existing or {}
        self.added = []
        self.prefix = prefix
        self.style_description = style_description
        self.layers, self.ids, self.styles = {}, [], {}

    def attach(self, key, layer, offset, height, line):
        self.layers[key] = layer
        self.ids.append(layer.id())
        self.styles[key] = offset, height, line
        self.added.append(key)
        layer.setCustomProperty('unprocessing/key', key)
        self.project.addMapLayer(layer, False)
        self.folders.get(key, self.group).insertLayer(0, layer)

    def create(self, key, name, geoms, color, z=0., height=0., line=False, paint=None):
        import os

        layer, _ = memory_layer(name, self.crs, geoms, line, paint is not None)
        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = 'GPKG'
        options.layerName = self.prefix + key
        options.actionOnExistingFile = (QgsVectorFileWriter.CreateOrOverwriteLayer if os.path.exists(self.path)
                                        else QgsVectorFileWriter.CreateOrOverwriteFile)
        result = QgsVectorFileWriter.writeAsVectorFormatV3(layer, self.path, self.project.transformContext(), options)
        if result[0] != QgsVectorFileWriter.NoError:
            raise RuntimeError(str(result))
        layer = QgsVectorLayer(self.path + '|layername=' + options.layerName, name, 'ogr')
        if not layer.isValid():
            raise RuntimeError('Couche GeoPackage illisible. ' + key)
        self.attach(key, layer, z, height, line)
        self.style(key, color, paint)
        self.save_style(key)
        return layer

    def load(self, key, name, color, z, height, line, paint=None):
        uri = self.path + '|layername=' + self.prefix + key
        existing = self.existing.get(key) or next((node.layer() for node in self.group.findLayers()
                                                   if node.layer() and node.layer().source() == uri), None)
        if existing is not None:
            self.layers[key] = existing
            self.ids.append(existing.id())
            self.styles[key] = z, height, line
            return existing
        layer = QgsVectorLayer(uri, name, 'ogr')
        if not layer.isValid():
            raise RuntimeError('Couche GeoPackage manquante. ' + key)
        self.attach(key, layer, z, height, line)
        if not line and not layer.renderer3D() and not layer.loadDefaultStyle()[1]:
            self.style(key, color, paint)
        return layer

    def save_style(self, key):
        error = self.layers[key].saveStyleToDatabase('UNPROCESSING', self.style_description, True, '')
        if error:
            raise RuntimeError('Enregistrement du style. ' + str(error))

    def style(self, key, color, paint=None):
        layer = self.layers[key]
        z, h, line = self.styles[key]
        if paint and layer.fields().indexOf('paint') >= 0:
            self.style_paint(layer, paint, z, h)
            return
        sym=QgsLineSymbol.createSimple({'line_color':color,'line_width':'0.45','line_style':'dash'}) if line else QgsFillSymbol.createSimple({'color':color,'outline_style':'no'})
        layer.setRenderer(QgsSingleSymbolRenderer(sym))
        if not line:
            symbol = polygon_symbol(color, z, h)
            renderer=QgsVectorLayer3DRenderer(symbol); renderer.setLayer(layer); layer.setRenderer3D(renderer)
        layer.triggerRepaint()
    @staticmethod
    def style_paint(layer, paint, offset, height):
        root_2d = QgsRuleBasedRenderer.Rule(None)
        root_3d = QgsRuleBased3DRenderer.Rule(None)
        for label, color in paint.items():
            condition = f'"paint" = {QgsExpression.quotedValue(label)}'
            symbol = QgsFillSymbol.createSimple({'color': color, 'outline_style': 'no'})
            root_2d.appendChild(QgsRuleBasedRenderer.Rule(symbol, filterExp=condition, label=label))
            rule = QgsRuleBased3DRenderer.Rule(polygon_symbol(color, offset, height))
            rule.setFilterExpression(condition)
            rule.setDescription(label)
            root_3d.appendChild(rule)
        renderer = QgsRuleBased3DRenderer(root_3d)
        renderer.setLayer(layer)
        layer.setRenderer(QgsRuleBasedRenderer(root_2d))
        layer.setRenderer3D(renderer)
        layer.triggerRepaint()


def phong_material(color):
    material = QgsPhongMaterialSettings()
    material.setDiffuse(QColor(color))
    material.setAmbient(QColor(color).darker(140))
    material.setSpecular(QColor('#000000'))
    return material


def polygon_symbol(color, offset, extrusion):
    symbol = QgsPolygon3DSymbol()
    symbol.setAltitudeClamping(Qgis.AltitudeClamping.Absolute)
    symbol.setAltitudeBinding(Qgis.AltitudeBinding.Vertex)
    symbol.setAddBackFaces(False)
    symbol.setOffset(offset)
    symbol.setExtrusionHeight(extrusion)
    symbol.setMaterialSettings(phong_material(color))
    return symbol
