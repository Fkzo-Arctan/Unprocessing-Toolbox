import math
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from qgis._3d import QgsVectorLayer3DRenderer

from qgis.core import (
    Qgis, QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsDateTimeRange, QgsFeature,
    QgsFeatureRequest, QgsFillSymbol, QgsGeometry, QgsPalLayerSettings, QgsPointXY, QgsProject, QgsRasterLayer,
    QgsRectangle, QgsSingleSymbolRenderer, QgsVectorLayer, QgsVectorLayerSimpleLabeling,
)
from qgis.PyQt.QtCore import QDateTime, QEvent, QObject, Qt
from qgis.PyQt.QtGui import QColor, QKeyEvent

from unprocessing.core.input import InputRouter
from unprocessing.games.racing.view import NativeView, FREE_CAMERA
from unprocessing.core.layers import polygon_symbol
from unprocessing.core.scene_decor import prepare_decorations
from unprocessing.core.scene_labels import scene_anchors
from unprocessing.core.scene_layers import (
    SceneLayers, bind_vector_renderer, material_colors, scene_renderer, source_colors, symbol_rules,
)
from unprocessing.core.scene_terrain import write_grid
from unprocessing.core.scene_temporal import temporal_filter
from unprocessing.core.terrain import Grid
from unprocessing.game_manager import GameManager
from unprocessing.games.racing.controls import ALWAYS, COMMANDS, KEYS
from unprocessing.games.racing.records import LapRecords
from unprocessing.games.racing.generator import axis_geom, generate_track, prepare
from unprocessing.games.racing.physics import Kart, Race, TOP_SPEED
from unprocessing.games.racing.profile import MAX_GRADE, terrain_cost
from unprocessing.games.racing.storage import load, project_circuits
from unprocessing.games.racing.view_relief import ground_texture, project_relief
from unprocessing.games.racing.world import World


class Integration(unittest.TestCase):
    def setUp(self):
        self.project = QgsProject.instance()
        self.lambert = QgsCoordinateReferenceSystem('EPSG:2154')
        self.area = QgsGeometry.fromWkt(
            'POLYGON ((700000 6600000, 700235 6600000, 700235 6600060, '
            '700151 6600060, 700151 6600160, 700020 6600160, 700000 6600000))'
        )

    def tearDown(self):
        self.project.clear()

    def prepare(self, path, epsg, relief=0, dem=None):
        target = QgsCoordinateReferenceSystem(epsg)
        self.project.setCrs(target)
        area = QgsGeometry(self.area)
        area.transform(QgsCoordinateTransform(self.lambert, target, self.project))
        data = prepare(self.project, area, target, path, 8, 42, 'Technical',
                       dem, 1, 5, 80, relief, False, False, False)
        road = axis_geom(data['track'].points).buffer(data['track'].half_width, 8)
        self.assertTrue(data['boundary'].contains(road))
        self.assertEqual(self.project.crs(), target)
        return data

    def test_irregular_polygon_in_five_project_crs(self):
        lengths = []
        for crs in ('EPSG:2154', 'EPSG:4326', 'EPSG:3857', 'EPSG:32631', 'EPSG:2227'):
            with self.subTest(crs=crs):
                lengths.append(self.prepare('unused.gpkg', crs)['track'].length)
        self.assertLess(max(lengths) - min(lengths), .2)

    def test_raster_in_different_crs(self):
        from osgeo import gdal, osr
        from qgis.core import QgsRasterLayer
        with tempfile.TemporaryDirectory() as folder:
            filename = str(Path(folder) / 'dem.tif')
            raster = gdal.GetDriverByName('GTiff').Create(filename, 80, 80, 1, gdal.GDT_Float32)
            raster.SetGeoTransform((699900, 5, 0, 6600280, 0, -5))
            spatial_ref = osr.SpatialReference()
            spatial_ref.ImportFromEPSG(2154)
            raster.SetProjection(spatial_ref.ExportToWkt())
            raster.GetRasterBand(1).Fill(127.5)
            raster = None
            dem = QgsRasterLayer(filename, 'Test DEM')
            self.assertTrue(dem.isValid())
            data = self.prepare('unused.gpkg', 'EPSG:4326', dem=dem)
            self.assertAlmostEqual(data['grid'].height(0, 0), 127.5)

    def test_geopackage_round_trip_and_kart_ids(self):
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / 'grand-prix.gpkg')
            data = self.prepare(path, 'EPSG:4326', relief=4)
            group = self.project.layerTreeRoot().insertGroup(0, 'Grand Prix')
            group.setCustomProperty('unprocessing/session', 'test')
            kart = Race(data['track']).kart
            world = World(self.project, group, data, kart)
            layer = world.kart_layer
            self.assertIsNone(self.project.mapLayer(layer.id()))
            ids = {feature.id() for feature in layer.getFeatures()}
            self.assertEqual(len(ids), 4)
            wheel = next(f for f in layer.getFeatures() if f['object_id'] == 2)
            self.assertEqual(wheel.geometry().constGet().numGeometries(), 4)
            self.assertIsNone(layer.renderer3D())
            mesh = world.vehicle.layer
            self.assertIsNone(self.project.mapLayer(mesh.id()))
            self.assertTrue(mesh.renderer3D())
            self.assertEqual(mesh.featureCount(), 6)
            self.assertEqual(
                {f['paint'] for f in world.set.layers['curb'].getFeatures()},
                {'curb', 'curb_red', 'shoulder'},
            )
            kart.x += 1
            world.move(kart)
            self.assertEqual({feature.id() for feature in layer.getFeatures()}, ids)
            loaded = load(path)
            reopened = World(self.project, group, loaded, kart)
            self.assertEqual(loaded['design'], 3)
            self.assertEqual(loaded['record_id'], data['record_id'])
            self.assertAlmostEqual(loaded['track'].length, data['track'].length)
            self.assertEqual(loaded['grid'].dump(), data['grid'].dump())
            self.assertEqual(reopened.set.layers['road'].id(), world.set.layers['road'].id())
            terrain = world.set.layers['ground']
            self.assertIs(project_relief(reopened), project_relief(world))
            self.assertTrue(terrain.renderer3D())
            base = ground_texture(self.project, terrain)
            self.assertIsNone(base.renderer3D())
            self.assertIs(base, ground_texture(self.project, reopened.set.layers['ground']))
            self.assertFalse(self.project.layerTreeRoot().findLayer(base.id()).isVisible())
            self.assertEqual(base.renderer().symbol().color(), terrain.renderer().symbol().color())
            self.assertIs(load(path, self.project)['layers']['ground'], terrain)
            self.project.clear()
            del world, reopened, layer

    def test_rough_surface_is_clear_of_the_dsm_and_drivable(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            bbox = (700000., 6600000., 700270., 6600190.)
            area = QgsGeometry.fromRect(QgsRectangle(*bbox))
            dsm = Grid.generate(bbox, 2., lambda x, y: 120. + .018*(y-bbox[1])
                                - (24. if 700122 < x < 700152 else 0.)
                                + (18. if 700196 < x < 700224 and y > 6600070 else 0.))
            write_grid(str(folder / 'mns.tif'), dsm, self.lambert)
            raster = QgsRasterLayer(str(folder / 'mns.tif'), 'MNS avec ravin et bâtiment')
            self.assertTrue(raster.isValid())
            self.project.setCrs(self.lambert)
            data = prepare(self.project, area, self.lambert, str(folder / 'circuit.gpkg'), 8, 42,
                           'Technical', raster, 1, 2, 0, 0, False, False, False)
            track, ground = data['track'], data['grid']
            original = generate_track(data['boundary'], 8, 42, 'Technical')
            self.assertLess(terrain_cost(track, ground), terrain_cost(original, ground))
            self.assertGreaterEqual(track.length, .57 * original.length)
            self.assertGreater(data['profile']['bridge_length'], 15.)
            self.assertLessEqual(data['profile']['grade'], MAX_GRADE + 1e-8)
            self.assertGreater(max(map(max, ground.values)) - min(map(min, ground.values)), 40.)
            group = self.project.layerTreeRoot().addGroup('Circuit')
            world = World(self.project, group, data, Race(track).kart)
            for key in ('deck', 'rails', 'piers'):
                self.assertGreater(world.set.layers[key].featureCount(), 0)
            raised = 0
            for i in range(math.ceil(track.length)):
                kart = Kart(*track.sample(i))
                x, y = kart.x, kart.y
                self.assertTrue(world.allowed(x, y), i)
                self.assertAlmostEqual(world.rolling_height(x, y), data['deck'].height(x, y) + .09, places=5)
                pose = world.vehicle.pose(kart)
                self.assertGreaterEqual(pose.z, ground.height(x, y) + .02)
                raised += pose.z > ground.height(x, y) + 2.
            self.assertGreater(raised, 10)
            for feature in world.set.layers['road'].getFeatures():
                for vertex in feature.geometry().vertices():
                    self.assertGreaterEqual(vertex.z() + 1e-7, ground.height(vertex.x(), vertex.y()) + .16)
            railing = next(world.set.layers['rails'].getFeatures()).geometry().pointOnSurface().asPoint()
            station, _ = track.nearest(railing.x(), railing.y())
            x, y, _ = track.sample(station)
            heading = math.atan2(railing.y()-y, railing.x()-x)
            race = Race(track)
            race.kart = Kart(x, y, heading, TOP_SPEED, heading)
            for _ in range(40):
                race.step(1/60, 1, 0, 0, False, world.on_road, world.on_pad, world.allowed, shoulder=world.on_shoulder)
                self.assertTrue(world.allowed(race.kart.x, race.kart.y))
                if race.impact:
                    break
            self.assertGreater(race.impact, 0.)
            self.assertLess(race.kart.speed, 0.)
            self.project.clear()

    def test_reuses_reorganized_layers_and_live_geometry(self):
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / 'parcours.gpkg')
            data = self.prepare(path, 'EPSG:2154', relief=4)
            root = self.project.layerTreeRoot()
            group = root.addGroup('Parcours')
            group.setCustomProperty('unprocessing/path', str(Path(folder)) + '/./parcours.gpkg')
            track = data['track']
            world = World(self.project, group, data, Race(track).kart)
            road, axis = (world.set.layers[key] for key in ('road', 'axis'))
            road.setName('Route retouchée')
            road.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'color': '#cc4e97'})))
            node = root.findLayer(road.id())
            folder_node = root.addGroup('Mes couches')
            folder_node.addChildNode(node.clone())
            node.parent().removeChildNode(node)
            loaded_node = folder_node.findLayer(road.id())
            loaded_node.setItemVisibilityChecked(False)
            retained = set(self.project.mapLayers())
            self.assertTrue(axis.startEditing())
            feature = next(axis.getFeatures())
            geometry = feature.geometry()
            geometry.translate(.2, 0.)
            self.assertTrue(axis.changeGeometry(feature.id(), geometry))

            x, y, _ = track.sample(5.)
            point = QgsGeometry.fromPointXY(QgsPointXY(x, y))
            patch = next(f for f in road.getFeatures() if f.geometry().contains(point))
            geometry = patch.geometry()
            geometry.translate(0., 0., 1.5)
            self.assertTrue(road.startEditing())
            self.assertTrue(road.changeGeometry(patch.id(), geometry))

            self.assertEqual(project_circuits(self.project, road), [(path, True)])
            for _ in range(2):
                loaded = load(path, self.project, road)
                self.assertEqual(loaded['group'], group)
                self.assertAlmostEqual(loaded['track'].points[0][0], track.points[0][0] + .2)
                reopened = World(self.project, group, loaded, Race(loaded['track']).kart)
                self.assertIs(reopened.set.layers['road'], road)
                self.assertEqual(road.renderer().symbol().color().name(), '#cc4e97')
                self.assertFalse(loaded_node.isVisible())
                self.assertEqual(set(self.project.mapLayers()), retained)
                self.assertAlmostEqual(reopened.rolling_height(x, y), world.rolling_height(x, y) + 1.5)
            self.assertTrue(road.rollBack())
            self.assertTrue(axis.rollBack())
            self.project.clear()

    def test_sdk_loads_and_runs_an_independent_package(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            info = path / 'repere_demo-1.0.dist-info'
            info.mkdir()
            (info / 'METADATA').write_text('Metadata-Version: 2.1\nName: repere-demo\nVersion: 1.0\n')
            (info / 'entry_points.txt').write_text('[unprocessing.games]\nrepere = repere_demo:game\n')
            (path / 'repere_demo.py').write_text(
                'from unprocessing.sdk import GameAction, GameSpec\n'
                'def game(context):\n'
                '    class Session:\n'
                '        def start(self): self.started = True\n'
                '        def show(self): self.shown = True\n'
                '        def stop(self): context.stopped(self)\n'
                '    return GameSpec("repere", "Repère", "Jeu externe",\n'
                '                    (GameAction("Jouer", lambda: context.launch(Session())),))\n',
                encoding='utf-8',
            )
            sys.path.insert(0, folder)
            manager = GameManager(None)
            try:
                manager.discover()
                self.assertIn('grand_prix', manager.games)
                manager.games['repere'].actions[0].run()
                self.assertTrue(manager.session.started)
                manager.session.show()
                self.assertTrue(manager.session.shown)
                manager.session.stop()
                self.assertIsNone(manager.session)
                manager.games['repere'].actions[0].run()
            finally:
                manager.close()
                sys.path.remove(folder)
                sys.modules.pop('repere_demo', None)
            self.assertIsNone(manager.session)

    def test_scene_colour_opacity_and_edges_preserve_native_style(self):
        from qgis._3d import QgsVectorLayer3DRenderer
        from qgis.core import QgsCategorizedSymbolRenderer, QgsFillSymbol, QgsRendererCategory, QgsVectorLayer

        layer = QgsVectorLayer('MultiPolygonZ?field=teinte:integer', 'Décor', 'memory')
        material = polygon_symbol('#317440', .25, 2.)
        renderer = QgsVectorLayer3DRenderer(material)
        renderer.setLayer(layer)
        layer.setRenderer3D(renderer)
        fill = QgsFillSymbol()
        fill.setColor(QColor('#b3349a'))
        layer.setRenderer(QgsCategorizedSymbolRenderer('teinte', [QgsRendererCategory(1, fill, 'A')]))
        overrides = scene_renderer(layer.renderer3D(), source_colors(layer), .52, wireframe=True)
        self.assertIn(('#b3349a', .52), material_colors(overrides).values())
        self.assertEqual(material_colors(layer.renderer3D()), {'': ('#317440', 1.)})
        new_symbols = [symbol for _, symbol in symbol_rules(overrides)]
        self.assertTrue(all(symbol.edgesEnabled() and symbol.renderedFacade()==0 for symbol in new_symbols))
        self.assertTrue(all(symbol.extrusionHeight() == 2. for symbol in new_symbols))

    def test_decoration_keeps_native_style_with_labels_and_a_temporal_filter(self):
        root = self.project.layerTreeRoot()
        group = root.addGroup('Circuit')
        layer = QgsVectorLayer('Point?field=name:string&field=moment:datetime', 'Arbres', 'memory')
        layer.setCrs(self.lambert)
        first = QDateTime.fromString('2026-03-01T10:00:00Z', Qt.DateFormat.ISODate)
        second = first.addSecs(1)
        features = []
        for index, timestamp in enumerate((first, second)):
            feature = QgsFeature(layer.fields())
            feature.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(700000. + 2*index, 6600010.)))
            feature.setAttributes([str(index), timestamp])
            features.append(feature)
        self.assertTrue(layer.dataProvider().addFeatures(features)[0])
        self.project.addMapLayer(layer, False)
        node = group.addLayer(layer)
        self.assertEqual(prepare_decorations(group, [layer], ()), [layer])
        original = layer.renderer3D()
        self.assertIsNotNone(original)
        self.assertEqual(prepare_decorations(group, [layer], ()), [layer])
        self.assertIs(layer.renderer3D(), original)
        outside = root.addLayer(layer)
        node.setItemVisibilityChecked(False)
        self.assertTrue(outside.isVisible())
        self.assertEqual(prepare_decorations(group, [layer], ()), [])
        node.setItemVisibilityChecked(True)
        labeling = QgsPalLayerSettings()
        labeling.fieldName = 'name'
        placement = labeling.placementSettings()
        placement.setOverlapHandling(Qgis.LabelOverlapHandling.AllowOverlapAtNoCost)
        labeling.setPlacementSettings(placement)
        thinning = labeling.thinningSettings()
        thinning.setLimitNumberLabelsEnabled(True)
        thinning.setMaximumNumberLabels(1)
        labeling.setThinningSettings(thinning)
        layer.setLabeling(QgsVectorLayerSimpleLabeling(labeling))
        layer.setLabelsEnabled(True)
        properties = layer.temporalProperties()
        properties.setIsActive(True)
        properties.setMode(Qgis.VectorTemporalMode.FeatureDateTimeInstantFromField)
        properties.setStartField('moment')
        expr = temporal_filter(layer, QgsDateTimeRange(first, second, True, False))
        self.assertIn('moment', expr)
        self.assertEqual([f['name'] for f in layer.getFeatures(QgsFeatureRequest().setFilterExpression(expr))], ['0'])

        styles = SceneLayers(self.project)
        filters = {layer.id(): expr}
        rendered, = styles.prepare([layer], filters)
        self.assertEqual(rendered.renderer3D().rootRule().filterExpression(), expr)
        self.assertIs(layer.renderer3D(), original)

        terrain = SimpleNamespace(scale=1., at=lambda x, y: 140.6)
        limits = QgsRectangle(699990., 6600000., 700020., 6600020.)
        anchor, = scene_anchors(layer, expr, limits, self.lambert, self.project, terrain, 1000)
        self.assertEqual((anchor.text, anchor.x, anchor.y), ('0', 700000., 6600010.))
        self.assertGreater(anchor.top, 140.6)
        self.assertTrue(anchor.overlap)
        self.assertEqual(anchor.limit, 1)

    def test_imported_3d_renderer_and_relative_label_anchor(self):
        layer = QgsVectorLayer('PolygonZ?crs=epsg:2154&field=name:string', 'Placette', 'memory')
        symbol = polygon_symbol('#50863b', 0., 0.)
        symbol.setAltitudeClamping(Qgis.AltitudeClamping.Relative)
        layer.setRenderer3D(QgsVectorLayer3DRenderer(symbol))
        bare = layer.renderer3D()
        self.assertIsNone(bare.layer())
        bind_vector_renderer(layer)
        bound = layer.renderer3D()
        self.assertEqual(bound.layer(), layer)
        self.assertEqual(material_colors(bound)[''][0], '#50863b')
        bind_vector_renderer(layer)
        self.assertIs(layer.renderer3D(), bound)
        scene = SceneLayers(self.project)
        preview, = scene.prepare([layer], file_z={layer.id()})
        self.assertIsNot(preview, layer)
        self.assertEqual(next(symbol_rules(preview.renderer3D()))[1].altitudeClamping(), Qgis.AltitudeClamping.Absolute)
        self.assertEqual(next(symbol_rules(layer.renderer3D()))[1].altitudeClamping(), Qgis.AltitudeClamping.Relative)
        self.assertEqual(scene.prepare([layer], file_z={layer.id()}), [preview])
        self.assertEqual(scene.prepare([layer]), [layer])
        settings = QgsPalLayerSettings()
        settings.fieldName = 'name'
        layer.setLabeling(QgsVectorLayerSimpleLabeling(settings))
        layer.setLabelsEnabled(True)
        for wkt in ('POLYGON Z ((700000 6600000 5, 700004 6600000 5, 700002 6600002 8, 700000 6600000 5))',
                    'POLYGON Z ((700000 6600000 5, 700002 6600002 8, 700001 6600001 12, 700000 6600000 5))'):
            feature = QgsFeature(layer.fields())
            feature.setGeometry(QgsGeometry.fromWkt(wkt))
            feature.setAttributes(['Arbre'])
            self.assertTrue(layer.dataProvider().addFeatures([feature])[0])
        extent = QgsRectangle(699999., 6599999., 700008., 6600008.)
        for base in (140.6, 0.):
            flat = SimpleNamespace(scale=1., at=lambda x, y: base)
            anchor, = scene_anchors(layer, '', extent, self.lambert, self.project, flat, 1000)
            self.assertEqual((anchor.x, anchor.y, anchor.text), (700002., 6600001., 'Arbre'))
            self.assertAlmostEqual(anchor.top, base + 12.)

    def test_grid_written_at_sample_centres(self):
        from qgis.core import QgsPointXY, QgsRasterLayer
        with tempfile.TemporaryDirectory() as folder:
            filename = str(Path(folder) / 'grid.tif')
            grid = Grid.generate((0, 0, 10, 10), 5, lambda x, y: 120+x+3*y)
            write_grid(filename, grid, self.lambert)
            layer = QgsRasterLayer(filename, 'MNT temporaire', 'gdal')
            self.assertTrue(layer.isValid())
            for x, y in ((0, 0), (5, 5), (10, 10)):
                height, valid = layer.dataProvider().sample(QgsPointXY(x, y), 1)
                self.assertTrue(valid)
                self.assertEqual(height, grid.height(x, y))

    def test_best_laps_survive_a_circuit_move(self):
        from uuid import uuid4

        identity = uuid4().hex
        records = LapRecords({'path': '/tmp/original.gpkg', 'record_id': identity})
        self.addCleanup(records.settings.remove, records.key)
        for seconds in (*range(20, 33), 19., float('nan'), -5.):
            records.add(seconds)
        reopened = LapRecords({'path': '/tmp/elsewhere.gpkg', 'record_id': identity})
        self.assertEqual(reopened.times, [19, *range(20, 29)])

    def test_chase_camera_is_behind_and_looks_ahead(self):
        class Controller:
            def setLookingAtMapPoint(self, point, distance, pitch, yaw):
                self.pose = point, distance, pitch, yaw

        view = NativeView.__new__(NativeView)
        view.controller = Controller()
        view.camera_pose = None
        for direction in (0., math.pi/2, math.pi, -math.pi/2):
            kart = Kart(31, -8, direction)
            view.follow(kart, 0, lambda x, y: 120, snap=True)
            aim, distance, pitch, yaw = view.controller.pose
            forward = math.cos(direction), math.sin(direction)
            horizontal = distance * math.sin(math.radians(pitch))
            offset = horizontal * math.sin(math.radians(yaw)), -horizontal * math.cos(math.radians(yaw))
            self.assertAlmostEqual((aim.x() - kart.x)*forward[0] + (aim.y() - kart.y)*forward[1], 7.)
            eye_x, eye_y = aim.x() + offset[0], aim.y() + offset[1]
            self.assertAlmostEqual((eye_x - kart.x)*forward[0] + (eye_y - kart.y)*forward[1], -8.)
        old_pose = view.controller.pose
        view.follow(kart, FREE_CAMERA, lambda x, y: 120)
        self.assertEqual(view.controller.pose, old_pose)

    def test_chase_camera_clears_terrain_behind_the_kart(self):
        class Controller:
            def setLookingAtMapPoint(self, point, distance, pitch, yaw):
                self.pose = point, distance, pitch, yaw

        view = NativeView.__new__(NativeView)
        view.controller = Controller()
        view.camera_pose = None

        def hillside(x, y):
            return 8. if x < -5. else 0.

        view.follow(Kart(0, 0, 0, 10), 0, hillside, snap=True)
        target, distance, pitch, yaw = view.controller.pose
        eye_elevation = target.z() + distance*math.cos(math.radians(pitch))
        self.assertGreaterEqual(eye_elevation, 9.84)
        self.assertGreater(target.x(), 8.)

    def test_keyboard_shortcut_ownership_and_free_mode(self):
        drive = QObject()
        unrelated = QObject()
        enabled = True
        actions = []
        router = InputRouter([drive], actions.append, keys=KEYS, commands=COMMANDS, always=ALWAYS,
                             enabled=lambda _: enabled)
        router.install()
        press = QEvent.Type.KeyPress
        release = QEvent.Type.KeyRelease
        override = QEvent.Type.ShortcutOverride

        def send(target, kind, key, modifier=Qt.KeyboardModifier.NoModifier):
            event = QKeyEvent(kind, key, modifier)
            handled = router.eventFilter(target, event)
            return handled, event.isAccepted()

        try:
            self.assertEqual(send(drive, override, Qt.Key.Key_Up), (True, True))
            self.assertTrue(send(drive, press, Qt.Key.Key_Up)[0])
            self.assertTrue(send(drive, press, Qt.Key.Key_Z)[0])
            self.assertTrue(send(drive, release, Qt.Key.Key_Z, Qt.KeyboardModifier.ControlModifier)[0])
            self.assertTrue(router.active('up'))
            router.eventFilter(drive, QEvent(QEvent.Type.FocusOut))
            self.assertFalse(router.active('up'))
            self.assertFalse(send(unrelated, press, Qt.Key.Key_Up)[0])
            enabled = False
            self.assertFalse(send(drive, press, Qt.Key.Key_Up)[0])
            self.assertTrue(send(drive, press, Qt.Key.Key_C)[0])
            self.assertEqual(actions, ['camera'])
        finally:
            router.stop()


if __name__ == '__main__':
    app = QgsApplication([], False)
    app.initQgis()
    from qgis._3d import Qgs3D
    Qgs3D.initialize()
    unittest.main()
