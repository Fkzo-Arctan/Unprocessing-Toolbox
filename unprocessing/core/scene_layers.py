import json

from qgis._3d import (
    QgsLine3DSymbol, QgsPhongMaterialSettings, QgsPoint3DSymbol, QgsPolygon3DSymbol,
    QgsRuleBased3DRenderer, QgsVectorLayer3DRenderer,
)
from qgis.core import (
    Qgis, QgsCategorizedSymbolRenderer, QgsExpression, QgsRasterLayer,
    QgsRuleBasedRenderer, QgsSingleSymbolRenderer, QgsVectorLayer,
)
from qgis.PyQt import sip
from qgis.PyQt.QtCore import QTimer
from qgis.PyQt.QtGui import QColor

from .scene_temporal import intersect_filters


RENDERER_TYPES = {'vector': QgsVectorLayer3DRenderer, 'rulebased': QgsRuleBased3DRenderer}
SYMBOL_TYPES = {'polygon': QgsPolygon3DSymbol, 'line': QgsLine3DSymbol, 'point': QgsPoint3DSymbol}
VECTOR_SYMBOLS = tuple(SYMBOL_TYPES.values())
STYLE_STATE = 'unprocessing/sceneStyleV1'


def concrete(item, classes):
    if item is None:
        return None
    cls = classes.get(item.type())
    return sip.cast(item, cls) if cls is not None and not isinstance(item, cls) else item


def bind_vector_renderer(layer):

    if not isinstance(layer, QgsVectorLayer):
        return
    renderer = concrete(layer.renderer3D(), RENDERER_TYPES)
    if isinstance(renderer, (QgsVectorLayer3DRenderer, QgsRuleBased3DRenderer)) and renderer.layer() != layer:
        renderer = renderer.clone()
        renderer.setLayer(layer)
        layer.setRenderer3D(renderer)


def symbol_rules(renderer):
    renderer = concrete(renderer, RENDERER_TYPES)
    if isinstance(renderer, QgsVectorLayer3DRenderer):
        yield '', concrete(renderer.symbol(), SYMBOL_TYPES)
    elif isinstance(renderer, QgsRuleBased3DRenderer):
        rules = [renderer.rootRule()]
        while rules:
            rule = rules.pop()
            symbol = rule.symbol()
            if symbol is not None:
                yield rule.filterExpression(), concrete(symbol, SYMBOL_TYPES)
            rules.extend(rule.children())


def source_colors(layer):
    renderer = layer.renderer()
    if isinstance(renderer, QgsSingleSymbolRenderer):
        return {'': renderer.symbol().color().name()}
    if isinstance(renderer, QgsCategorizedSymbolRenderer):
        field = renderer.classAttribute()
        if layer.fields().indexOf(field) < 0:
            return {}
        colors = {}
        for category in renderer.categories():
            value = category.value()
            values = value if isinstance(value, list) else [value]
            if values:
                condition = ' OR '.join(QgsExpression.createFieldEqualityExpression(field, entry)
                                        for entry in values)
                colors[condition] = category.symbol().color().name()
        return colors
    if isinstance(renderer, QgsRuleBasedRenderer):
        rules = [renderer.rootRule()]
        colors = {}
        while rules:
            rule = rules.pop()
            if rule.symbol() is not None:
                colors[rule.filterExpression()] = rule.symbol().color().name()
            rules.extend(rule.children())
        return colors
    return {}


def material_colors(renderer):
    colors = {}
    for key, symbol in symbol_rules(renderer):
        if isinstance(symbol, VECTOR_SYMBOLS):
            material = concrete(symbol.materialSettings(), {'phong': QgsPhongMaterialSettings})
            if isinstance(material, QgsPhongMaterialSettings):
                colors[key] = (material.diffuse().name(), material.opacity())
    return colors


def scene_renderer(source, colors=None, opacity=None, wireframe=False, temporal='', *, file_z=False):

    renderer = concrete(source, RENDERER_TYPES).clone()
    if isinstance(renderer, QgsVectorLayer3DRenderer) and colors and '' not in colors:
        symbol = concrete(renderer.symbol(), SYMBOL_TYPES)
        if isinstance(symbol, VECTOR_SYMBOLS):
            root = QgsRuleBased3DRenderer.Rule(None)
            for condition in colors:
                rule = QgsRuleBased3DRenderer.Rule(symbol.clone())
                rule.setFilterExpression(condition)
                root.appendChild(rule)
            fallback = QgsRuleBased3DRenderer.Rule(symbol.clone())
            fallback.setIsElse(True)
            root.appendChild(fallback)
            classified = QgsRuleBased3DRenderer(root)
            classified.setTilingSettings(renderer.tilingSettings())
            renderer = classified
    for key, symbol in symbol_rules(renderer):
        if not isinstance(symbol, VECTOR_SYMBOLS):
            continue
        if file_z and symbol.altitudeClamping() == Qgis.AltitudeClamping.Relative:
            symbol.setAltitudeClamping(Qgis.AltitudeClamping.Absolute)
        if wireframe and isinstance(symbol, QgsPolygon3DSymbol):
            symbol.setEdgesEnabled(True)
            symbol.setEdgeWidth(1.)
            symbol.setEdgeColor(QColor('#263847'))
            symbol.setRenderedFacade(0)
        if not colors and opacity is None:
            continue
        material = concrete(symbol.materialSettings(), {'phong': QgsPhongMaterialSettings})
        if not isinstance(material, QgsPhongMaterialSettings):
            continue
        color = (colors or {}).get(key, (colors or {}).get(''))
        if color is not None:
            material.setDiffuse(QColor(color))
            material.setAmbient(QColor(color).darker(140))
        if opacity is not None:
            material.setOpacity(opacity)
        symbol.setMaterialSettings(material.clone())
    if temporal and isinstance(renderer, QgsVectorLayer3DRenderer):
        root = QgsRuleBased3DRenderer.Rule(None)
        root.appendChild(QgsRuleBased3DRenderer.Rule(renderer.symbol().clone()))
        filtered = QgsRuleBased3DRenderer(root)
        filtered.setTilingSettings(renderer.tilingSettings())
        renderer = filtered
    if temporal and isinstance(renderer, QgsRuleBased3DRenderer):
        root = renderer.rootRule()
        root.setFilterExpression(intersect_filters(root.filterExpression(), temporal))
    return renderer


class SceneLayers:
    def __init__(self, project):
        self.project = project
        self.wireframe = False
        self.previous_styles = {}
        self.overrides = {}
        self.clones = {}
        self.filters = {}
        self.file_z = set()
        self.dirty = set()
        self.blocked = set()

    def visible(self):
        root = self.project.layerTreeRoot()
        checked = {node.layerId(): node.layer() for node in root.findLayers() if node.isVisible()}
        ordered = [checked.pop(layer.id()) for layer in root.layerOrder() if layer.id() in checked]
        return [layer for layer in (*ordered, *checked.values())
                if layer is not None and layer.id() not in self.blocked and layer.isValid()]

    def observe(self, layer, baseline=False, persistent=False):
        if isinstance(layer, QgsRasterLayer):
            return True
        if not isinstance(layer, QgsVectorLayer):
            return False
        layer_id = layer.id()
        current = source_colors(layer), layer.opacity(), material_colors(layer.renderer3D())
        previous = self.previous_styles.get(layer_id)
        saved = layer.customProperty(STYLE_STATE, '') if persistent else ''
        if baseline and saved:
            try:
                colors, opacity, material, overrides = json.loads(saved)
                previous = colors, opacity, {key: tuple(value) for key, value in material.items()}
                self.overrides[layer_id] = tuple(overrides)
            except (ValueError, TypeError, AttributeError):
                previous = None
        self.previous_styles[layer_id] = current
        override_colors, override_opacity = self.overrides.get(layer_id, (None, None))
        changed = previous is not None and current != previous
        if changed:
            colors, opacity, material = current
            if material != previous[2]:
                override_colors = override_opacity = None
            else:
                if colors != previous[0]:
                    override_colors = colors or None
                if opacity != previous[1]:
                    override_opacity = opacity
            self.overrides[layer_id] = override_colors, override_opacity
            self.dirty.add(layer_id)
        if persistent and current[2]:
            state = json.dumps((*current, (override_colors, override_opacity)), sort_keys=True, separators=(',', ':'))
            if state != saved:
                layer.setCustomProperty(STYLE_STATE, state)
        return changed

    def forget(self, ids):
        self.blocked.update(ids)
        for layer_id in ids:
            self.previous_styles.pop(layer_id, None)
            self.overrides.pop(layer_id, None)
        self.dirty.update(ids)

    def needs_terrain(self, layer):
        return any(hasattr(symbol, 'altitudeClamping')
                   and symbol.altitudeClamping() != Qgis.AltitudeClamping.Absolute
                   for _, symbol in symbol_rules(layer.renderer3D()) if symbol is not None)

    def prepare(self, layers, filters=None, *, file_z=()):
        filters = filters or {}
        old = self.clones
        self.clones = {}
        render_layers = []
        for layer in layers:
            renderer = layer.renderer3D()
            if renderer is None:
                continue
            render_layers.append(self._scene_layer(layer, renderer, old, filters.get(layer.id(), ''),
                                                  layer.id() in file_z))

        QTimer.singleShot(0, lambda detached=old: None)
        self.dirty.clear()
        self.filters = filters
        self.file_z = set(file_z)
        return render_layers

    def _scene_layer(self, layer, renderer, old, temporal, file_z):
        if not isinstance(layer, QgsVectorLayer):
            return layer
        layer_id = layer.id()
        colors, opacity = self.overrides.get(layer_id, (None, None))
        symbols = [symbol for _, symbol in symbol_rules(renderer)]
        edges = self.wireframe and any(isinstance(symbol, QgsPolygon3DSymbol) for symbol in symbols)
        colors_changed = (colors or opacity is not None) and any(isinstance(symbol, VECTOR_SYMBOLS) for symbol in symbols)
        if not (edges or colors_changed or temporal or file_z):
            return layer
        changed = self.filters.get(layer_id, '') != temporal or (layer_id in self.file_z) != file_z
        clone = old.get(layer_id) if layer_id not in self.dirty and not changed else None
        if clone is None:
            clone = layer.clone()
            if temporal:
                clone.temporalProperties().setIsActive(False)
            cloned_renderer = scene_renderer(renderer, colors, opacity, edges, temporal, file_z=file_z)
            cloned_renderer.setLayer(clone)
            clone.setRenderer3D(cloned_renderer)
        self.clones[layer_id] = clone
        return clone

    def toggle_wireframe(self, value):
        self.wireframe = value
        self.dirty.update(self.clones)
