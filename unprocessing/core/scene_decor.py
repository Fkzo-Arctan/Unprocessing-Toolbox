from qgis._3d import QgsLine3DSymbol, QgsPoint3DSymbol, QgsPolygon3DSymbol, QgsVectorLayer3DRenderer
from qgis.core import Qgis, QgsVectorLayer, QgsWkbTypes

from .layers import phong_material
from .scene_layers import bind_vector_renderer, source_colors


DECOR_KEY = 'unprocessing/decor3D'


def default_renderer(layer):
    kind = layer.geometryType()
    has_z = QgsWkbTypes.hasZ(layer.wkbType())
    if kind == Qgis.GeometryType.Point:
        symbol = QgsPoint3DSymbol()
        symbol.setDefaultPropertiesFromLayer(layer)
        symbol.setShape(Qgis.Point3DShape.Sphere)
        symbol.setShapeProperties({'radius': 1.15})
        transform = symbol.transform()
        transform.translate(0., 1.15, 0.)
        symbol.setTransform(transform)
    elif kind == Qgis.GeometryType.Line:
        symbol = QgsLine3DSymbol()
        symbol.setDefaultPropertiesFromLayer(layer)
        symbol.setRenderAsSimpleLines(False)
        symbol.setWidth(.32)
        symbol.setOffset(symbol.offset() + .04)
    elif kind == Qgis.GeometryType.Polygon:
        symbol = QgsPolygon3DSymbol()
        symbol.setDefaultPropertiesFromLayer(layer)
        if not has_z and not symbol.extrusionHeight():
            symbol.setExtrusionHeight(1.8)
    else:
        return None

    if has_z and symbol.altitudeClamping() == Qgis.AltitudeClamping.Terrain:
        symbol.setAltitudeClamping(Qgis.AltitudeClamping.Absolute)
    colors = source_colors(layer)
    symbol.setMaterialSettings(phong_material(next(iter(colors.values()), '#6b916f')))
    renderer = QgsVectorLayer3DRenderer(symbol)
    renderer.setLayer(layer)
    return renderer


def prepare_decorations(group, visible, excluded):
    if group.parent() is None:
        return []
    children = {node.layerId() for node in group.findLayers() if node.isVisible()}
    decorations = [layer for layer in visible if layer.id() in children and layer.id() not in excluded]
    for layer in decorations:
        bind_vector_renderer(layer)
        if (not isinstance(layer, QgsVectorLayer) or not layer.isSpatial()
                or layer.customProperty(DECOR_KEY, False)):
            continue
        renderer = None if layer.renderer3D() is not None else default_renderer(layer)
        layer.setCustomProperty(DECOR_KEY, True)
        if renderer is not None:
            layer.setRenderer3D(renderer)
    return [layer for layer in decorations if layer.renderer3D() is not None]
