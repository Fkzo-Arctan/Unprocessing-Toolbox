from dataclasses import dataclass
import math

from qgis._3d import QgsPoint3DSymbol
from qgis.core import (
    Qgis, QgsAbstract3DSymbol, QgsCoordinateTransform, QgsCsException, QgsExpression, QgsExpressionContext,
    QgsExpressionContextUtils, QgsFeatureRequest, QgsGeometry, QgsPalLayerSettings, QgsPointXY,
    QgsRuleBasedLabeling, QgsStringUtils, QgsVariantUtils, QgsVectorLayer, QgsWkbTypes,
)
from .scene_layers import symbol_rules
from .scene_terrain import terrain_dem


LABEL_SOURCE_KEY = 'unprocessing/labelSource3D'
LABEL_VIEW_KEY = 'unprocessing/floatingLabels3D'


class TerrainHeights:
    def __init__(self, settings, project):
        native = settings.terrainSettings()
        self.scale = native.verticalScale() if native is not None else 1.
        self.provider = self.transform = None
        self.heights = {}
        dem = terrain_dem(native) if settings.terrainRenderingEnabled() else None
        if dem is not None:
            self.provider = dem.dataProvider()
            self.transform = QgsCoordinateTransform(settings.crs(), dem.crs(), project)

    def at(self, x, y):
        if self.provider is None:
            return 0.
        key = round(x, 2), round(y, 2)
        if key not in self.heights:
            try:
                point = self.transform.transform(QgsPointXY(x, y))
                height, valid = self.provider.sample(point, 1)
            except QgsCsException:
                height, valid = 0., False
            self.heights[key] = height if valid and math.isfinite(height) else 0.
        return self.heights[key]


@dataclass
class LabelAnchor:
    x: float
    y: float
    top: float
    text: str
    format: object
    priority: int
    overlap: bool
    limit: int | None
    rule: tuple[str, str]


def label_layers(layers):
    return [layer for layer in layers
            if isinstance(layer, QgsVectorLayer) and layer.isSpatial() and layer.labelsEnabled() and layer.labeling()]


def expression_for(text, context):
    if not text:
        return None
    expression = QgsExpression(text)
    expression.prepare(context)
    return expression


def within_scale(scale, minimum, maximum):
    return (not minimum or scale <= minimum) and (not maximum or scale >= maximum)


class LabelRule:
    def __init__(self, context, settings=None, rule=None):
        self.filter = None
        self.children = ()
        self.otherwise = False
        self.active = True
        self.minimum = self.maximum = 0
        self.key = rule.ruleKey() if rule is not None else ''
        if rule is not None:
            settings = rule.settings()
            self.otherwise = rule.isElse()
            self.active = rule.active()
            self.minimum, self.maximum = rule.minimumScale(), rule.maximumScale()
            if not self.otherwise:
                self.filter = expression_for(rule.filterExpression(), context)
            self.children = tuple(LabelRule(context, rule=child) for child in rule.children())
        self.settings = settings
        self.format = settings.format() if settings is not None else None
        self.overlap = False
        self.limit = None
        if settings is not None:
            self.overlap = settings.placementSettings().overlapHandling() != Qgis.LabelOverlapHandling.PreventOverlap
            thinning = settings.thinningSettings()
            if thinning.limitNumberOfLabelsEnabled():
                self.limit = thinning.maximumNumberLabels()
        self.text = (expression_for(settings.fieldName if settings.isExpression else
                                    QgsExpression.quotedColumnRef(settings.fieldName), context)
                     if settings is not None and settings.drawLabels and settings.fieldName else None)

    def matches(self, context, scale):
        return (within_scale(scale, self.minimum, self.maximum) and
                (self.filter is None or bool(self.filter.evaluate(context))))

    def texts(self, context, scale):
        if not self.active:
            return
        settings = self.settings
        if self.text is not None and (not settings.scaleVisibility or
                                      within_scale(scale, settings.minimumScale, settings.maximumScale)):
            properties = settings.dataDefinedProperties()
            shown, _ = properties.valueAsBool(QgsPalLayerSettings.Property.Show, context, True)
            if shown:
                text = self.text.evaluate(context)
                if text is not None and not QgsVariantUtils.isNull(text) and str(text).strip():
                    text = str(text)
                    if settings.wrapChar:
                        text = text.replace(settings.wrapChar, '\n')
                    if settings.autoWrapLength:
                        text = QgsStringUtils.wordWrap(text, settings.autoWrapLength, settings.useMaxLineLengthForAutoWrap)
                    yield self, text
        matched = False
        for child in self.children:
            if not child.otherwise and child.matches(context, scale):
                matched = True
                yield from child.texts(context, scale)
        if not matched:
            for child in self.children:
                if child.otherwise and child.matches(context, scale):
                    yield from child.texts(context, scale)

    def styling(self, context):
        style = self.format
        if style.dataDefinedProperties().hasActiveProperties():
            style = type(style)(style)
            style.updateDataDefinedProperties(context)
        return style

    def allows_overlap(self, context):
        properties = self.settings.dataDefinedProperties()
        always_show, _ = properties.valueAsBool(QgsPalLayerSettings.Property.AlwaysShow, context, False)
        return always_show or self.overlap


def point_symbol_top(symbol):
    shape = symbol.shape()
    kinds = Qgis.Point3DShape
    if shape == kinds.Billboard:
        return symbol.billboardHeight()
    bounds = {
        kinds.Sphere: ('radius', 'radius', 'radius'),
        kinds.Cylinder: ('radius', 'length', 'radius'),
        kinds.Cone: ('bottomRadius', 'length', 'bottomRadius'),
        kinds.Cube: ('size', 'size', 'size'),
        kinds.Torus: ('radius', 'minorRadius', 'radius'),
        kinds.Plane: ('size', None, 'size'),
    }.get(shape)
    matrix = symbol.transform()
    if bounds is None:
        return matrix.column(3).z()
    rx, ry, rz = (float(symbol.shapeProperty(key) or 0.) if key else 0. for key in bounds)
    if shape in (kinds.Cylinder, kinds.Cone, kinds.Cube, kinds.Plane):
        ry /= 2.
    if shape in (kinds.Cube, kinds.Plane):
        rx, rz = rx / 2., rz / 2.

    up = matrix.row(2)
    if shape == kinds.Sphere:
        radius = rx * math.sqrt(up.x()**2 + up.y()**2 + up.z()**2)
    else:
        radius = abs(up.x())*rx + abs(up.y())*rz + abs(up.z())*ry
    return up.w() + radius


def feature_top(geometry, xy, symbol, terrain, context):
    clamping = symbol.altitudeClamping() if symbol is not None else Qgis.AltitudeClamping.Relative
    use_terrain = clamping != Qgis.AltitudeClamping.Absolute
    use_z = clamping != Qgis.AltitudeClamping.Terrain and QgsWkbTypes.hasZ(geometry.wkbType())
    if isinstance(symbol, QgsPoint3DSymbol):
        bounds = geometry.boundingBox3D()
        top = bounds.zMaximum() if use_z else 0.
        return (top + (terrain.at(*xy) if use_terrain else 0.)) * terrain.scale + point_symbol_top(symbol)

    offset = symbol.offset() if symbol is not None else 0.
    extrusion = symbol.extrusionHeight() if symbol is not None else 0.
    if symbol is not None:
        properties = symbol.dataDefinedProperties()
        offset, _ = properties.valueAsDouble(QgsAbstract3DSymbol.PropertyHeight, context, offset)
        extrusion, _ = properties.valueAsDouble(QgsAbstract3DSymbol.PropertyExtrusionHeight, context, extrusion)
    bind_vertex = symbol is not None and symbol.altitudeBinding() == Qgis.AltitudeBinding.Vertex
    if use_terrain and bind_vertex:
        top = max((terrain.at(p.x(), p.y()) + (p.z() if use_z and math.isfinite(p.z()) else 0.)
                   for p in geometry.vertices()), default=0.)
    else:
        top = geometry.boundingBox3D().zMaximum() if use_z else 0.
        if use_terrain:
            top += terrain.at(*xy)
    return top * terrain.scale + offset + max(0., extrusion)


def scene_anchors(layer, filter_text, extent, crs, project, terrain, scale):
    if layer.hasScaleBasedVisibility() and not layer.isInScaleRange(scale):
        return []
    context = QgsExpressionContext()
    context.appendScopes(QgsExpressionContextUtils.globalProjectLayerScopes(layer))
    context.setFields(layer.fields())
    labeling = layer.labeling()
    if isinstance(labeling, QgsRuleBasedLabeling):
        rules = LabelRule(context, rule=labeling.rootRule())
    else:
        rules = LabelRule(context, labeling.settings())
    to_scene = QgsCoordinateTransform(layer.crs(), crs, project)
    request = QgsFeatureRequest()
    try:
        request.setFilterRect(to_scene.transformBoundingBox(extent, Qgis.TransformDirection.Reverse))
    except QgsCsException:
        return []
    if filter_text:
        request.setFilterExpression(filter_text)
    symbols = [(expression_for(condition if condition != 'ELSE' else '', context), symbol)
               for condition, symbol in symbol_rules(layer.renderer3D()) if symbol is not None]
    anchors = []
    surfaces = {}
    for feature in layer.getFeatures(request):
        context.setFeature(feature)
        texts = list(rules.texts(context, scale))
        if not texts or not feature.hasGeometry():
            continue
        geometry = QgsGeometry(feature.geometry())
        try:
            if not to_scene.isShortCircuited():
                geometry.transform(to_scene)
        except QgsCsException:
            continue
        box = geometry.boundingBox()
        if not box.isFinite():
            continue
        faces = (QgsWkbTypes.hasZ(geometry.wkbType()) and geometry.type() == Qgis.GeometryType.Polygon
                 and geometry.constGet().nCoordinates() == 4)
        center = box.center()
        if geometry.type() == Qgis.GeometryType.Polygon and not faces:
            point = geometry.pointOnSurface()
            if not point.isEmpty():
                center = point.asPoint()
        xy = center.x(), center.y()
        eligible = [symbol for condition, symbol in symbols if condition is None or condition.evaluate(context)]
        height = max((feature_top(geometry, xy, symbol, terrain, context) for symbol in eligible or (None,)))
        if not math.isfinite(height):
            continue

        for rule, text in texts:
            anchor = LabelAnchor(*xy, height, text, rule.styling(context), rule.settings.priority,
                                 rule.allows_overlap(context), rule.limit, (layer.id(), rule.key))
            if not faces:
                anchors.append(anchor)
                continue
            components = surfaces.setdefault((rule, text), [])
            bounds_xy = box.buffered(.002)
            for other_box, other_anchor in tuple(components):
                if bounds_xy.intersects(other_box):
                    bounds_xy.combineExtentWith(other_box)
                    anchor.top = max(anchor.top, other_anchor.top)
                    components.remove((other_box, other_anchor))
            anchor.x, anchor.y = bounds_xy.center().x(), bounds_xy.center().y()
            components.append((bounds_xy, anchor))
    for components in surfaces.values():
        anchors.extend(anchor for _, anchor in components)
    return anchors
