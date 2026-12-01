import math
from pathlib import Path

from qgis.core import (
    Qgis, QgsCoordinateTransform, QgsCsException, QgsRasterLayer, QgsRectangle, QgsVector3D, QgsVectorLayer,
)
from qgis.PyQt.QtCore import QTimer
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import QMenu
from qgis.PyQt.QtXml import QDomDocument
from qgis._3d import QgsDirectionalLightSettings

from ...core.scene_decor import prepare_decorations
from ...core.label_overlay import FloatingLabels
from ...core.scene_labels import LABEL_SOURCE_KEY, LABEL_VIEW_KEY, TerrainHeights
from ...core.scene_layers import SceneLayers, bind_vector_renderer, symbol_rules
from ...core.scene_terrain import SceneTerrain
from ...core.scene_temporal import temporal_filter
from .vehicle_scene import VehicleScene
from .view_relief import GROUND_TEXTURE_KEY, RELIEF_KEY, ground_texture, project_relief

FREE_CAMERA = 5
VIEW_KEY = 'unprocessing/nativeView3D'
DRAPE_KEY = 'unprocessing/rasterDrape3D'
MANUAL_TERRAIN_KEY = 'unprocessing/manualTerrain3D'


class NativeView:
    def __init__(self, iface, world, crs):
        self.iface = iface
        self.canvas = self.settings = None
        self.project = world.set.project
        self.boundary = world.set.layers['boundary']
        self.layer_ids = ()
        self.decoration_bounds = {}
        self.created = False
        try:
            self.canvas = self.open_canvas(Path(world.data['path']).stem)
            if self.canvas is None: raise RuntimeError('Native QGIS 3D view unavailable')
            self.settings=self.canvas.mapSettings()
            if self.settings is None: raise RuntimeError('Native 3D view not initialized')
            s = self.settings
            same_crs = s.crs() == crs
            s.setCrs(crs)
            extent = QgsRectangle(s.extent()) if same_crs and not self.created else QgsRectangle(world.extent)
            extent.combineExtentWith(world.extent)
            self.track_extent = QgsRectangle(world.extent)
            self.base_extent = self.auto_extent = QgsRectangle(extent)
            s.setExtent(extent)
            s.setTransformContext(world.set.project.transformContext())
            try:
                s.setViewSyncMode(Qgis.ViewSyncModeFlag(0))
            except (TypeError, AttributeError, ValueError):
                s.setViewSyncMode(Qgis.ViewSyncModeFlags())
            if self.created:
                s.setViewFrustumVisualizationEnabled(False)
                s.setTerrainRenderingEnabled(False)
                s.setBackgroundColor(QColor('#b8dcef'))
                s.setFieldOfView(65.)
                sun = QgsDirectionalLightSettings()
                direction = (-.5, -.4, -1.) if hasattr(self.canvas.cameraController(), 'setLookingAtMapPoint') else (-.5, -1., -.4)
                sun.setDirection(QgsVector3D(*direction))
                sun.setIntensity(.65)
                s.setLightSources([sun])
            s.setIsFpsCounterEnabled(True)
            self.vehicle = VehicleScene(self.canvas.scene(), s, world.vehicle)
            self.display = SceneLayers(self.project)
            self.labels = FloatingLabels(self.canvas, self.project)
            self.set_labels(self.boundary.customProperty(LABEL_VIEW_KEY, False) not in (False, 'false', '0'))
            self.terrain = SceneTerrain(s, self.project, world.grid, self.name, lambda: project_relief(world),
                                        lambda layer: ground_texture(self.project, layer),
                                        self.boundary.customProperty(DRAPE_KEY, True) not in (False, 'false', '0'),
                                        reuse_settings=not self.created,
                                        manual=self.boundary.customProperty(MANUAL_TERRAIN_KEY, False) in (True, 'true', '1'))
            if self.created:
                s.setMapTileResolution(512)
            self.sync_layers(world)
            self.canvas.setProperty(VIEW_KEY, self.name)
            self.boundary.setCustomProperty(VIEW_KEY, self.name)
            self.camera_pose = None
            self.controller=self.canvas.cameraController()
            if self.controller is None: raise RuntimeError('3D camera controller unavailable')
        except Exception:
            self.close(); raise

    def view_actions(self):
        menu = self.iface.mainWindow().findChild(QMenu, 'm3DMapViewsMenu')
        if menu is None:
            return {}
        menu.aboutToShow.emit()
        return {action.text(): action for action in menu.actions() if action.isCheckable()}

    def open_canvas(self, stem):
        actions = self.view_actions()
        name = self.boundary.customProperty(VIEW_KEY, '')
        if name in actions:
            action = actions[name]
            self.name = name
            if action.isChecked():
                canvas = next((item for item in self.iface.mapCanvases3D() if item.property(VIEW_KEY) == name), None)
                if canvas is not None:
                    return canvas

                action.trigger()
                action = self.view_actions().get(name)
            if action is not None and not action.isChecked():
                previous = self.iface.mapCanvases3D()
                action.trigger()
                canvas = next((item for item in self.iface.mapCanvases3D() if item not in previous), None)
                if canvas is not None:
                    return canvas
        base = f'QGrandPrix · {stem}'
        self.name = base
        number = 1
        while self.name in actions:
            number += 1
            self.name = f'{base} ({number})'
        canvas = self.iface.createNewMapCanvas3D(self.name)
        self.created = canvas is not None
        return canvas

    def sync_layers(self, world, *, static=False):
        visible = [layer for layer in self.display.visible()
                   if not any(layer.customProperty(key, '') for key in (RELIEF_KEY, GROUND_TEXTURE_KEY, LABEL_SOURCE_KEY))]
        circuit_ids = set(world.set.ids)
        for layer in visible:
            if layer.id() in circuit_ids:
                bind_vector_renderer(layer)
        decorations = prepare_decorations(world.set.group, visible, circuit_ids)
        self.extend_decor_extent(decorations)
        rasters = [layer for layer in visible if isinstance(layer, QgsRasterLayer)]
        scene_ids = circuit_ids | {layer.id() for layer in decorations}
        visible = [layer for layer in visible if layer.id() in scene_ids]
        map_settings = self.iface.mapCanvas().mapSettings()
        interval = map_settings.temporalRange() if not static and map_settings.isTemporal() else None
        filters = {layer.id(): temporal_filter(layer, interval) for layer in visible}
        visible = [layer for layer in visible if filters[layer.id()] is not None]
        ground = world.set.layers.get('ground')
        relative = any(self.display.needs_terrain(layer) for layer in visible)
        had_terrain = self.terrain.active
        tiled = self.terrain.sync(rasters, ground if ground in visible else None, relative)
        if had_terrain != tiled:
            self.labels.invalidate()
        layers = [layer for layer in visible if layer.renderer3D() is not None and not (tiled and layer == ground)]
        self.layer_ids = tuple(layer.id() for layer in layers)
        if static:
            self.vehicle.detach()
            self.settings.setLayers(layers)
        else:
            self.labels.sync(layers, filters, self.display.dirty, self.labels_enabled)
            dem_extent = self.terrain.dem_extent()
            file_z = set()
            if dem_extent is not None:
                for layer in decorations:
                    bounds = self.decoration_bounds.get(layer.id())
                    if bounds is not None and not dem_extent.intersects(bounds) and any(
                            hasattr(symbol, 'altitudeClamping')
                            and symbol.altitudeClamping() == Qgis.AltitudeClamping.Relative
                            for _, symbol in symbol_rules(layer.renderer3D())):
                        file_z.add(layer.id())
            self.vehicle.sync_layers(self.display.prepare(layers, filters, file_z=file_z), True)

    def extend_decor_extent(self, layers):
        ids = {layer.id() for layer in layers}
        previous = set(self.decoration_bounds)
        changed = (ids - previous) | (ids & self.display.dirty)
        removed = previous - ids
        if not changed and not removed:
            return
        current = self.settings.extent()
        if current != self.auto_extent:
            self.base_extent = QgsRectangle(current)
            self.base_extent.combineExtentWith(self.track_extent)
        for layer_id in removed:
            self.decoration_bounds.pop(layer_id)
        for layer in layers:
            if layer.id() not in changed:
                continue
            self.decoration_bounds[layer.id()] = None
            if not layer.crs().isValid() or layer.extent().isNull():
                continue
            transform = QgsCoordinateTransform(layer.crs(), self.settings.crs(), self.project)
            try:
                box = transform.transformBoundingBox(layer.extent())
            except QgsCsException:
                continue
            if box.isFinite():
                self.decoration_bounds[layer.id()] = box
        extent = QgsRectangle(self.base_extent)
        for box in self.decoration_bounds.values():
            if box is not None and not extent.contains(box):
                extent.combineExtentWith(box.buffered(3.))
        self.auto_extent = extent
        if extent != current:
            self.settings.setExtent(extent)

    def focus_decoration(self, layer):
        bounds = self.decoration_bounds.get(layer.id()) if layer is not None else None
        if bounds is None:
            return None
        center = bounds.center()
        x, y = center.x(), center.y()
        terrain = TerrainHeights(self.settings, self.project)
        floor = terrain.at(x, y)
        z = 0.
        if isinstance(layer, QgsVectorLayer):
            extent = layer.extent3D()
            zmin, zmax = extent.zMinimum(), extent.zMaximum()
            height = (zmin + zmax) / 2. if math.isfinite(zmin + zmax) else 0.
            levels = []
            for _, symbol in symbol_rules(layer.renderer3D()):
                if symbol is None or not hasattr(symbol, 'altitudeClamping'):
                    continue
                mode = symbol.altitudeClamping()
                base = 0. if mode == Qgis.AltitudeClamping.Absolute else floor
                dz = 0. if mode == Qgis.AltitudeClamping.Terrain else height
                offset = symbol.offset() if hasattr(symbol, 'offset') else 0.
                extrusion = symbol.extrusionHeight() if hasattr(symbol, 'extrusionHeight') else 0.
                levels.append((base + dz) * terrain.scale + offset + extrusion / 2.)
            if levels:
                z = max(levels)
        distance = max(18., 1.65 * math.hypot(bounds.width(), bounds.height()))
        self.controller.setLookingAtMapPoint(QgsVector3D(x, y, z), distance, 49., 0.)
        self.canvas.requestActivate()
        course = self.track_extent
        return math.hypot(max(0., bounds.xMinimum()-course.xMaximum(), course.xMinimum()-bounds.xMaximum()),
                          max(0., bounds.yMinimum()-course.yMaximum(), course.yMinimum()-bounds.yMaximum()))

    def set_raster_drape(self, enabled):
        self.boundary.setCustomProperty(DRAPE_KEY, enabled)
        self.terrain.enabled = enabled

    def terrain_changed(self):
        if self.terrain.observe_choice():
            self.boundary.setCustomProperty(MANUAL_TERRAIN_KEY, True)
        self.labels.invalidate()

    def restore_circuit_dem(self):
        self.terrain.use_circuit_dem()
        self.boundary.setCustomProperty(MANUAL_TERRAIN_KEY, False)

    def set_labels(self, enabled):
        self.labels_enabled = enabled
        self.boundary.setCustomProperty(LABEL_VIEW_KEY, enabled)

    def restore_crs(self, world):
        self.labels.invalidate()
        if self.settings.crs() != world.crs:
            self.vehicle.detach()
            self.settings.setCrs(world.crs)
            self.settings.setExtent(world.extent)
            self.base_extent = self.auto_extent = QgsRectangle(world.extent)
            self.decoration_bounds.clear()
            self.camera_pose = None
        self.settings.setTransformContext(self.project.transformContext())

    def pending(self):
        scene=self.canvas.scene() if self.canvas else None
        return scene.totalPendingJobsCount() if scene is not None else 0
    def follow(self, kart, mode, height, elapsed=0, snap=False, look_ahead=None, ground=None):
        if mode == FREE_CAMERA:
            self.camera_pose = None
            return False
        angle = kart.heading
        forward_x, forward_y = math.cos(angle), math.sin(angle)
        back, up, lead = ((8., 4., 7.), (23., 20., 4.), (20., 21., 5.),
                          (.35, 1.05, 12.), (-1.25, .75, 12.))[mode]
        speed = max(0., kart.speed)
        if mode == 0:
            back += .13 * speed
            up += .06 * speed
            lead += .29 * speed
        elif mode in (1, 2):
            lead += .10 * speed

        z = height(kart.x, kart.y)
        target_x = kart.x + lead * forward_x
        target_y = kart.y + lead * forward_y
        if mode == 0 and look_ahead is not None:
            target_x += .38 * (look_ahead[0] - target_x)
            target_y += .38 * (look_ahead[1] - target_y)

        if mode == 1:
            eye_x, eye_y = target_x, target_y - back - lead
        else:
            eye_x, eye_y = kart.x - back*forward_x, kart.y - back*forward_y
        if ground is None:
            target_height = height(target_x, target_y)
            clearance = height
        else:
            target_height = max(z - .12*lead, height(*(look_ahead or (target_x, target_y))))

            def clearance(x, y):
                return max(height(x, y), ground(x, y))

        target_z = target_height + .80 if mode < 3 else z + .66
        eye_z = z + up
        if mode == 0:
            eye_z = max(eye_z, clearance(eye_x, eye_y) + 1.85)
            for share in (.25, .5, .75):
                terrain = clearance(eye_x + share*(target_x-eye_x), eye_y + share*(target_y-eye_y))
                eye_z = max(eye_z, (terrain + .65 - share*target_z)/(1.-share))
        target_z = min(target_z, eye_z - .16)
        dz = eye_z - target_z
        horizontal = math.hypot(target_x-eye_x, target_y-eye_y)
        distance = math.hypot(horizontal, dz)
        pitch = math.degrees(math.atan2(horizontal, dz))
        yaw = math.degrees(math.atan2(target_y-eye_y, target_x-eye_x)) - 90.
        target = (target_x, target_y, target_z, distance, pitch, yaw)
        if self.camera_pose is not None and not snap:
            alpha = -math.expm1(-10. * elapsed)
            old_yaw = self.camera_pose[-1]
            yaw = old_yaw + (yaw - old_yaw + 180.) % 360. - 180.
            target = tuple(a + alpha * (b - a)
                           for a, b in zip(self.camera_pose, (*target[:-1], yaw)))
        if self.camera_pose is not None and all(abs(a - b) < 1e-4 for a, b in zip(self.camera_pose, target)):
            return False
        self.camera_pose = target
        x, y, z, distance, pitch, yaw = target
        point = QgsVector3D(x, y, z)
        if hasattr(self.controller, 'setLookingAtMapPoint'):
            self.controller.setLookingAtMapPoint(point, distance, pitch, yaw)
        else:
            world = self.settings.mapToWorldCoordinates(point)
            self.controller.setLookingAtPoint(world, distance, pitch, yaw)
        return True

    def detach_layers(self):
        if self.canvas is not None and self.settings is not None:
            if hasattr(self, 'vehicle'):
                self.vehicle.detach()
            self.settings.setLayers([])
            self.settings.setTerrainRenderingEnabled(False)

    def hand_over(self, world):
        if self.canvas is None:
            self.repair_closed_view()
            return
        self.sync_layers(world, static=True)

        QTimer.singleShot(0, lambda resources=(self.vehicle, self.display): None)
        self.project.setDirty(True)
        self.canvas = self.settings = self.controller = None

    def repair_closed_view(self):


        if not self.layer_ids:
            return
        manager = self.project.viewsManager()
        doc = QDomDocument()
        root = doc.createElement('qgis')
        doc.appendChild(root)
        views = manager.writeXml(doc)
        view = views.firstChildElement('view')
        while not view.isNull() and view.attribute('name') != self.name:
            view = view.nextSiblingElement('view')
        layers = view.firstChildElement('qgis3d').firstChildElement('terrain').firstChildElement('layers')
        if layers.isNull() or view.attribute('isOpen', '1') != '0':
            return
        while layers.hasChildNodes():
            layers.removeChild(layers.firstChild())
        for layer_id in self.layer_ids:
            if self.project.mapLayer(layer_id) is not None:
                item = doc.createElement('layer')
                item.setAttribute('id', layer_id)
                layers.appendChild(item)
        root.appendChild(views)
        manager.readXml(root, doc)
        manager.views3DListChanged.emit()
        self.project.setDirty(True)

    def close(self):
        if hasattr(self, 'labels'):
            self.labels.stop()
        if self.canvas is not None:
            try:
                self.detach_layers()
                self.iface.closeMapCanvas3D(self.name)
            except RuntimeError:
                pass
            finally:
                self.canvas = self.settings = None
        if self.created:
            self.project.viewsManager().remove3DView(self.name)
