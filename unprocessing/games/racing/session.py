import math
import time
import traceback
from pathlib import Path
from qgis.core import (
    Qgis, QgsCoordinateTransform, QgsCsException, QgsMessageLog, QgsPointXY, QgsProject,
    QgsRasterLayer, QgsVectorLayer,
)
from qgis.PyQt import sip
from qgis.PyQt.QtCore import Qt, QObject, QTimer
from qgis.PyQt.QtWidgets import (
    QCheckBox, QComboBox, QDockWidget, QHBoxLayout, QLabel, QMessageBox,
    QProgressBar, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
    QDialog, QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
)
from ...core.loop import GameLoop
from ...core.input import InputRouter
from ...core.scene_labels import LABEL_SOURCE_KEY
from ...core.scene_layers import scene_renderer

from .audio import RaceAudio
from .controls import ALWAYS, COMMANDS, KEYS
from .map_marker import KartMarker
from .physics import Kart, Race, RETURN_DELAY, angle_delta
from .records import LapRecords
from .start_lights import StartLights
from .start_overlay import StartOverlay
from .view import NativeView, FREE_CAMERA
from .view_relief import GROUND_TEXTURE_KEY
from .world import World, PALETTES

class GrandPrix(QObject):
    def __init__(self,iface,on_stop,data):
        super().__init__(iface.mainWindow())
        self.iface,self.on_stop=iface,on_stop
        self.data=data
        self.project=QgsProject.instance(); self.main=iface.mapCanvas()
        self.group=self.world=self.view=self.hud=self.router=self.loop=None
        self.stopping=False; self.paused=False; self.camera=0
        self.keep_view = False
        self.render_acc=0.; self.camera_acc=0.; self.hud_acc=0.; self.render_hz=0
        self._connections = []
        self._watchers = {}
        self._styles_to_check = set()
        self.force_camera = True
        self.marker = self.audio = self.to_project = None
        self.start_lights = StartLights()
        self.start_overlay = None
        self._scene_timer = QTimer(self)
        self._scene_timer.setSingleShot(True)
        self._scene_timer.timeout.connect(self.sync_scene)
        self._projection_timer = QTimer(self)
        self._projection_timer.setSingleShot(True)
        self._projection_timer.timeout.connect(self.reproject)
        self.map_acc=0.; self.fps=0.; self.refresh_count=0; self.refresh_clock=time.monotonic()
        self.map_follow = False
        self.last_map_pose = None
        self.scene_ready_for = 0.
        self.step_count = self.map_count = self.camera_count = self.skipped_count = self.transform_count = 0
        self.step_total = self.step_max = 0.
        self.diagnostic_text = ''

    def start(self):
        crs = self.data['crs']
        root = self.project.layerTreeRoot()
        circuit_path = self.data['path']
        self.group = self.data.get('group')
        new_group = self.group is None
        if new_group:
            self.group = root.insertGroup(0, 'QGrandPrix · ' + Path(circuit_path).stem)
            self.group.setCustomProperty('unprocessing/path', circuit_path)
        self.track = self.data['track']
        self.records = LapRecords(self.data)
        self.race = Race(self.track, self.records.best)
        bridge = self.iface.layerTreeCanvasBridge()
        auto_setup = bridge.autoSetupOnFirstLayer()
        bridge.setAutoSetupOnFirstLayer(False)
        try:
            self.world = World(self.project, self.group, self.data, self.race.kart)
            self.ground_height = self.world.grid.height if self.world.profiled else None
            self.previous_kart = self.race.kart
            if new_group and root.hasCustomLayerOrder():
                layers = [node.layer() for node in self.group.findLayers() if node.layer()]
                root.setCustomLayerOrder(layers + [layer for layer in root.customLayerOrder() if layer not in layers])
        finally:
            try:
                bridge.setCanvasLayers()
            finally:
                bridge.setAutoSetupOnFirstLayer(auto_setup)
        self.update_project_transform()
        if self.to_project is not None:
            try:
                self.main.setExtent(self.to_project.transformBoundingBox(self.world.extent))
                self.main.refresh()
            except QgsCsException:
                pass
        self.marker = KartMarker(self.main, crs, PALETTES[self.world.palette])
        self.draw_marker()
        self.view = NativeView(self.iface, self.world, crs)
        self.audio = RaceAudio(self)
        self.start_overlay = StartOverlay(self.view.canvas, self)
        self._make_hud()
        self.router = InputRouter(
            [self.view.canvas, self.main, self.main.viewport()], self.action, self,
            keys=KEYS, commands=COMMANDS, always=ALWAYS,
            enabled=lambda obj: not self.paused and not (self.camera == FREE_CAMERA and obj == self.view.canvas),
        )
        self.router.install()
        self.loop = GameLoop(self, self.step, self.render, self.failed)
        self._connect(root.visibilityChanged, self.queue_scene)
        self._connect(root.layerOrderChanged, self.queue_scene)
        self._connect(root.addedChildren, self.queue_scene)
        self._connect(root.removedChildren, self.queue_scene)
        self._connect(self.main.layersChanged, self.queue_scene)
        self._connect(self.main.temporalRangeChanged, self.queue_scene)
        self._connect(self.view.settings.terrainSettingsChanged, self.terrain_changed)
        self._connect(self.project.layersAdded, self.layers_added)
        self._connect(self.project.layersWillBeRemoved, self.layers_removing)
        self._connect(self.project.cleared, self.project_cleared)
        self._connect(self.project.crsChanged, self.queue_projection)
        self._connect(self.main.destinationCrsChanged, self.queue_projection)
        self._connect(self.project.transformContextChanged, self.queue_projection)
        self._connect(self.view.canvas.destroyed, self.view_destroyed)
        scene = self.view.canvas.scene()
        if scene is not None:
            self._connect(scene.fpsCountChanged, self.fps_changed)
        self._connect(self.hud.visibilityChanged, self.hud_visibility)
        self.layers_added(self.project.mapLayers().values())
        self.view.follow(self.race.kart, self.camera, self.world.rolling_height, ground=self.ground_height)
        self.update_hud()
        self.loop.start()
        self.keep_view = True
        self.iface.messageBar().pushMessage(
            'QGrandPrix', 'Clique dans la vue 3D et accélère pour lancer le départ.',
            level=Qgis.MessageLevel.Info, duration=6,
        )

    def show(self):
        if self.hud is not None:
            self.hud.show()
            self.hud.raise_()

    def _connect(self,signal,slot):
        signal.connect(slot); self._connections.append((signal,slot))
    def _make_hud(self):
        self.hud = QDockWidget('QGrandPrix', self.iface.mainWindow())
        self.hud.setObjectName('UnprocessingGrandPrixControls')
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(5)

        dashboard = QWidget()
        dashboard.setObjectName('GrandPrixDashboard')
        dashboard.setStyleSheet(
            'QWidget#GrandPrixDashboard {background: #223141; border-radius: 6px;}'
            'QWidget#GrandPrixDashboard QLabel {color: #f0f3f5;}'
        )
        instruments = QHBoxLayout(dashboard)
        instruments.setContentsMargins(12, 4, 12, 4)
        self.speed = QLabel()
        self.speed.setMinimumWidth(118)
        self.speed.setStyleSheet('font-size: 19px; font-weight: bold;')
        instruments.addWidget(self.speed)

        self.stats = QLabel()
        self.stats.setMinimumWidth(175)
        instruments.addWidget(self.stats)
        self.sectors = QProgressBar()
        self.sectors.setRange(0, 4)
        self.sectors.setTextVisible(False)
        self.sectors.setFixedSize(72, 7)
        self.sectors.setAccessibleName('Secteurs validés dans le tour')
        self.sectors.setStyleSheet('QProgressBar {background:#394b5e; border:0;}'
                                   'QProgressBar::chunk {background:#5ad4a9;}')
        instruments.addWidget(self.sectors)
        instruments.addStretch()
        self.times = QLabel()
        instruments.addWidget(self.times)
        layout.addWidget(dashboard)

        controls = QHBoxLayout()
        layout.addLayout(controls)
        self.pause_btn = QPushButton('Pause')
        self.pause_btn.clicked.connect(lambda: self.action('pause'))
        controls.addWidget(self.pause_btn)
        for label, slot in (('Relancer', self.restart), ('Replacer', lambda: self.action('reset'))):
            button = QPushButton(label)
            button.clicked.connect(slot)
            controls.addWidget(button)
        self.camera_box = QComboBox()
        self.camera_box.addItems(['Poursuite', 'Haute · nord', 'Haute · kart', 'Cockpit', 'Capot', 'Libre QGIS'])
        self.camera_box.setAccessibleName('Caméra de course')
        self.camera_box.currentIndexChanged.connect(self.change_camera)
        controls.addWidget(self.camera_box)
        self.follow_button = QPushButton('Suivi 2D')
        self.follow_button.setCheckable(True)
        self.follow_button.toggled.connect(lambda checked: setattr(self, 'map_follow', checked))
        controls.addWidget(self.follow_button)
        records_button = QPushButton('Records')
        records_button.clicked.connect(self.show_records)
        controls.addWidget(records_button)
        controls.addStretch()
        settings = QPushButton('Réglages')
        settings.setCheckable(True)
        controls.addWidget(settings)
        exit_button = QPushButton('Quitter la course')
        exit_button.clicked.connect(lambda: self.stop())
        controls.addWidget(exit_button)

        details = QWidget()
        performance = QHBoxLayout()
        performance.setContentsMargins(0, 0, 0, 0)
        self.palette = QComboBox()
        self.palette.addItems(list(PALETTES))
        self.palette.setAccessibleName('Palette du circuit')
        self.palette.currentTextChanged.connect(self.change_palette)
        performance.addWidget(self.palette)
        styles = QPushButton('Enregistrer les styles')
        styles.clicked.connect(self.save_styles)
        performance.addWidget(styles)
        circuit_dem = QPushButton('MNT du circuit')
        circuit_dem.setToolTip('Rétablit le relief du circuit pour le décor en altitude relative.')
        circuit_dem.setEnabled(self.view.terrain.dem_settings_class is not None)
        circuit_dem.clicked.connect(self.restore_circuit_dem)
        performance.addWidget(circuit_dem)
        focus_decor = QPushButton('Cadrer le décor')
        focus_decor.setToolTip('Centre la caméra libre sur la couche de décor sélectionnée dans QGIS.')
        focus_decor.clicked.connect(self.focus_decoration)
        performance.addWidget(focus_decor)
        performance.addWidget(QLabel('Cible 3D'))
        self.frequency = QComboBox()
        self.frequency.addItem('Auto', 0)
        for hz in (10, 20, 30, 40, 50, 60, 90, 120):
            self.frequency.addItem(f'{hz} Hz', hz)
        self.frequency.addItem('Chaque cycle', -1)
        self.frequency.currentIndexChanged.connect(lambda _: setattr(self, 'render_hz', self.frequency.currentData()))
        performance.addWidget(self.frequency)
        compatible = QCheckBox('Compatibilité 3D')
        compatible.setToolTip('Force les mises à jour par couche QGIS.')
        compatible.toggled.connect(self.set_compatibility)
        performance.addWidget(compatible)
        self.backend = QLabel()
        performance.addWidget(self.backend)
        performance.addStretch()
        self.telemetry = QLabel()
        self.telemetry.setWordWrap(True)
        details_layout = QVBoxLayout()
        details_layout.setContentsMargins(0, 0, 0, 0)
        details_layout.addLayout(performance)
        details_layout.addWidget(self.telemetry)
        details.setLayout(details_layout)
        details.hide()
        settings.toggled.connect(details.setVisible)
        layout.addWidget(details)

        display = QHBoxLayout()
        self.wireframe = QCheckBox('Filaire')
        self.wireframe.setToolTip('Contours des polygones 3D. I pour basculer pendant la course.')
        self.wireframe.toggled.connect(self.set_wireframe)
        display.addWidget(self.wireframe)
        self.raster_box = QCheckBox('Placage raster')
        self.raster_box.setChecked(self.view.terrain.enabled)
        self.raster_box.setEnabled(self.view.terrain.supported)
        self.raster_box.toggled.connect(self.set_raster_drape)
        display.addWidget(self.raster_box)
        self.labels_box = QCheckBox('Étiquettes flottantes')
        self.labels_box.setToolTip('Affiche les étiquettes QGIS au-dessus des objets.')
        self.labels_box.setChecked(self.view.labels_enabled)
        self.labels_box.setEnabled(self.view.labels.supported)
        self.labels_box.toggled.connect(self.set_labels)
        display.addWidget(self.labels_box)
        for label, key in (('Moteur', 'engine'), ('Musique', 'music'), ('Bips du départ', 'start')):
            checkbox = QCheckBox(label)
            checkbox.setChecked(getattr(self.audio, key + '_on'))
            checkbox.setEnabled(self.audio.ready or key == 'start')
            if not self.audio.ready and key != 'start':
                checkbox.setToolTip('Sortie audio Qt Multimedia indisponible.')
            checkbox.toggled.connect(lambda enabled, channel=key: self.audio.set_enabled(channel, enabled))
            display.addWidget(checkbox)
            if key == 'music':
                self.music_box = checkbox
        display.addStretch()
        shortkeys = QPushButton('Commandes')
        shortkeys.clicked.connect(self.show_controls)
        display.addWidget(shortkeys)
        layout.addLayout(display)
        keyboard = QLabel('ZQSD / flèches · Espace déraper · C caméra · R replacer · Échap pause · I filaire')
        keyboard.setWordWrap(True)
        layout.addWidget(keyboard)
        layout.addStretch()
        panel.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)
        self.hud.setWidget(panel)
        self.iface.addDockWidget(Qt.DockWidgetArea.BottomDockWidgetArea, self.hud)
        self.hud.show()
        self.iface.mainWindow().resizeDocks([self.hud], [panel.sizeHint().height()], Qt.Orientation.Vertical)

    def set_compatibility(self, enabled):
        vehicle = self.view.vehicle
        vehicle.detach()
        vehicle.compatibility = enabled
        self.scene_ready_for = 0.
        self.view.sync_layers(self.world)

    def set_raster_drape(self, enabled):
        self.view.set_raster_drape(enabled)
        self.queue_scene()

    def terrain_changed(self):
        if not self.stopping:
            self.view.terrain_changed()
            self.queue_scene()

    def restore_circuit_dem(self):
        try:
            self.view.restore_circuit_dem()
            self.queue_scene()
        except (RuntimeError, OSError) as exc:
            self.iface.messageBar().pushWarning('QGrandPrix', str(exc))

    def focus_decoration(self):
        layer = self.iface.activeLayer()
        distance = self.view.focus_decoration(layer)
        if distance is None:
            text = 'Sélectionne une couche de décor cochée dans le groupe du circuit.'
        else:
            self.camera_box.setCurrentIndex(FREE_CAMERA)
            text = ''
            if distance >= 1.:
                location = f'{distance/1000:.1f}'.replace('.', ',') + ' km' if distance >= 1000. else f'{distance:.0f} m'
                text = f'{layer.name()} se trouve à {location} de l’emprise du circuit.'
            if layer.id() in self.view.display.file_z:
                text = f'{text} Hors emprise du MNT, les hauteurs du fichier servent à l’aperçu 3D.'.strip()
        if text:
            self.iface.messageBar().pushInfo('QGrandPrix', text)

    def set_labels(self, enabled):
        self.view.set_labels(enabled)
        self.queue_scene()

    def set_wireframe(self, enabled):
        self.view.vehicle.detach()
        self.view.display.toggle_wireframe(enabled)
        self.world.vehicle.style(PALETTES[self.world.palette], wireframe=enabled)
        self.sync_scene()

    def action(self, name):
        if self.stopping:
            return
        if name == 'pause':
            self.paused = not self.paused
            if not self.paused:
                self.world.refresh_queries()
            self.router.pressed.clear()
            self.update_hud()
        elif name == 'reset':
            self.race.respawn()
            self.previous_kart = self.race.kart
            self.loop.acc = 0.
            self.last_map_pose = None
            self.render_acc = self.camera_acc = 1.
            self.force_camera = True
        elif name == 'camera':
            self.camera_box.setCurrentIndex((self.camera+1) % self.camera_box.count())
        elif name == 'follow':
            self.follow_button.toggle()
        elif name == 'wireframe':
            self.wireframe.toggle()
        elif name == 'controls':
            self.show_controls()
        elif name == 'music' and self.music_box.isEnabled():
            self.music_box.toggle()

    def show_controls(self):
        self.pause_for_dialog()
        QMessageBox.information(
            self.hud, 'Commandes de QGrandPrix',
            chr(10).join((
                'Z / W / ↑  Accélérer', 'S / ↓  Freiner ou reculer', 'Q / A / ← et D / →  Tourner',
                'Espace  Déraper', 'C  Caméra', 'R  Dernier secteur', 'Échap  Pause',
                'F  Suivi 2D', 'I  Filaire', 'M  Musique', 'H  Cette aide',
            )),
        )

    def pause_for_dialog(self):
        if not self.paused and self.router is not None:
            self.action('pause')

    def show_records(self):
        self.pause_for_dialog()
        dialog = QDialog(self.hud)
        dialog.setWindowTitle('Records de QGrandPrix')
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel(Path(self.data['path']).stem))
        if self.records.times:
            table = QTableWidget(len(self.records.times), 2)
            table.setHorizontalHeaderLabels(['Rang', 'Temps au tour'])
            table.verticalHeader().hide()
            table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
            table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
            for row, seconds in enumerate(self.records.times):
                table.setItem(row, 0, QTableWidgetItem(str(row+1)))
                table.setItem(row, 1, QTableWidgetItem(f'{seconds:.3f} s'))
            layout.addWidget(table)
        else:
            layout.addWidget(QLabel('Aucun tour validé sur ce circuit.'))
        close = QPushButton('Fermer')
        close.clicked.connect(dialog.accept)
        layout.addWidget(close)
        dialog.resize(350, min(440, 130 + len(self.records.times)*30))
        dialog.exec()

    def change_camera(self,index):
        if self.router: self.router.pressed.clear()
        self.camera=index; self.camera_acc=1.; self.force_camera=True
    def change_palette(self,name):
        if self.stopping: return
        try:
            self.view.vehicle.detach()
            self.world.change_palette(name)
            if self.view.display.wireframe:
                self.world.vehicle.style(PALETTES[name], wireframe=True)
            self.marker.set_colors(PALETTES[name])
            self.sync_scene()
        except Exception as exc:
            self.failed(exc)
    def save_styles(self):
        try:
            self.sync_scene()
            for key, layer in self.world.set.layers.items():
                colors, opacity = self.view.display.overrides.get(layer.id(), (None, None))
                if layer.renderer3D() and (colors or opacity is not None):
                    renderer = scene_renderer(layer.renderer3D(), colors, opacity)
                    renderer.setLayer(layer)
                    layer.setRenderer3D(renderer)
                self.world.set.save_style(key)
            self.iface.messageBar().pushMessage(
                'QGrandPrix', 'Styles du circuit enregistrés dans le GeoPackage.',
                level=Qgis.MessageLevel.Success, duration=4,
            )
        except Exception as exc:
            QMessageBox.warning(self.iface.mainWindow(), 'QGrandPrix', str(exc))

    def restart(self):
        self.world.refresh_queries(); self.race.reset(); self.previous_kart = self.race.kart; self.loop.acc = 0.; self.paused=False; self.router.pressed.clear(); self.last_map_pose=None
        self.start_lights.reset()
        self.render_acc=self.camera_acc=1.; self.force_camera=True; self.update_hud()
    def step(self,dt):
        if self.paused or self.stopping: return
        r = self.router
        signal = self.start_lights.advance(dt, r.active('up'))
        if signal is not None:
            if signal:
                go = self.start_lights.ready
                self.audio.play_start(go)
                if go:
                    self.race.started = True
            self.update_hud()
        if not self.start_lights.ready:
            return
        started = time.perf_counter()
        k = self.race.kart
        self.previous_kart = Kart(k.x, k.y, k.heading, k.speed)
        laps_before = self.race.laps
        self.race.step(dt, r.active('up'), r.active('down'), int(r.active('left'))-int(r.active('right')),
                       r.active('drift'), self.world.on_road, self.world.on_pad, self.world.allowed,
                       shoulder=self.world.on_shoulder)
        if self.race.kart is not k:
            self.previous_kart = self.race.kart
            self.force_camera = True
        cost = time.perf_counter() - started
        self.step_count += 1
        self.step_total += cost
        self.step_max = max(self.step_max, cost)
        if self.race.laps > laps_before:
            self.records.add(self.race.last_lap)
    def render(self, elapsed):
        if self.stopping:
            return
        if self.view.settings.crs() != self.world.crs:
            self.queue_projection()
            return
        self.render_acc += elapsed
        self.camera_acc += elapsed
        self.hud_acc += elapsed
        self.map_acc += elapsed
        current = self.race.kart
        old = self.previous_kart
        alpha = 1. if self.paused else min(1., self.loop.acc * 60.)
        delta = (current.heading - old.heading + math.pi) % math.tau - math.pi
        kart = Kart(old.x + alpha * (current.x - old.x), old.y + alpha * (current.y - old.y),
                    old.heading + alpha * delta, old.speed + alpha * (current.speed - old.speed))

        if self.map_acc >= 1/15:
            self.map_acc %= 1/15
            pose = kart.x, kart.y, kart.heading
            if pose != self.last_map_pose:
                footprint = self.world.move(kart)
                try:
                    self.marker.draw(footprint, self.to_project is not None and self.group.isVisible())
                except QgsCsException:
                    self.marker.draw(footprint, False)
                self.last_map_pose = pose
                self.map_count += 1
                if self.map_follow and self.to_project is not None:
                    try:
                        self.main.setCenter(self.to_project.transform(QgsPointXY(kart.x, kart.y)))
                        self.main.refresh()
                    except QgsCsException:
                        self.follow_button.setChecked(False)

        vehicle = self.view.vehicle
        auto_hz = 60. if vehicle.direct else max(12., min(30., self.fps or 20.))
        rate = self.render_hz or auto_hz
        interval = 0. if rate < 0 else 1. / rate
        if not vehicle.direct:
            if self.view.pending():
                self.scene_ready_for = 0.
            else:
                self.scene_ready_for += elapsed
        frame_interval = 1. / max(15., min(120., self.fps or 60.))
        if vehicle.awaiting_rebind and self.scene_ready_for >= frame_interval:

            vehicle.rebind()
            self.scene_ready_for = 0.
        if self.render_acc >= interval and not vehicle.awaiting_rebind:
            self.render_acc = self.render_acc % interval if interval else 0.
            pose = self.world.vehicle.pose(kart, self.race.on_road)
            if vehicle.needs_update(pose):
                if vehicle.direct or self.scene_ready_for >= frame_interval:
                    result = vehicle.move(pose)
                    if result == 'direct':
                        self.transform_count += 1
                    elif result == 'rebuild':
                        self.refresh_count += 1
                        self.scene_ready_for = 0.
                else:
                    self.skipped_count += 1

        if self.camera_acc >= 1/45:
            elapsed_camera = self.camera_acc
            self.camera_acc %= 1/45
            if self.force_camera or (not self.paused and self.camera != FREE_CAMERA):
                look_ahead = None
                if self.camera == 0 and self.race.on_road and kart.speed > 1.:
                    _, _, track_heading = self.track.sample(self.race.last_s)
                    if abs(angle_delta(kart.heading, track_heading)) < .72:
                        look_ahead = self.track.sample(self.race.last_s + 7. + .29*kart.speed)[:2]
                if self.view.follow(kart, self.camera, self.world.rolling_height,
                                    elapsed_camera, self.force_camera, look_ahead, self.ground_height):
                    self.camera_count += 1
                self.force_camera = False
            self.view.labels.render()
        if self.hud_acc >= .15:
            self.hud_acc %= .15
            self.update_hud()

    def update_hud(self):
        race = self.race
        kart = race.kart
        if race.finished:
            state = 'Arrivée'
        elif self.paused:
            state = 'Pause'
        elif self.start_lights.cue:
            state = self.start_lights.cue
        elif not self.start_lights.ready:
            state = 'Accélère pour le départ'
        elif race.recovery:
            state = 'Replacé au dernier secteur'
        elif race.impact:
            state = 'Choc'
        elif not race.on_course:
            state = f'Hors piste · retour {max(0., RETURN_DELAY-race.off_track):.1f} s'
        elif race.boost and race.on_road:
            state = 'Turbo'
        elif not race.on_road:
            state = 'Accotement'
        else:
            state = 'En course' if race.started else 'Prêt'
        best = f'{race.best:.2f} s' if race.best else '—'
        self.speed.setText(f'{abs(kart.speed)*3.6:.0f} km/h')
        self.stats.setText(f'Tour {min(race.laps+1, race.lap_count)} / {race.lap_count}  ·  {state}')
        self.sectors.setValue(4 if race.finished else race.sector)
        self.times.setText(f'Course {race.elapsed:.1f} s     Tour {race.lap_time:.1f} s     Record {best}')
        self.pause_btn.setText('Reprendre' if self.paused else 'Pause')
        if self.start_overlay:
            self.start_overlay.show('' if self.paused else self.start_lights.cue)
        if self.audio:
            self.audio.update(race.started and not self.paused and not race.finished, kart.speed)
        self.backend.setText('Qt3D direct' if self.view.vehicle.direct else 'Couche QGIS')

        now = time.monotonic()
        duration = now - self.refresh_clock
        if duration >= 1.:
            average = 1000 * self.step_total / max(1, self.step_count)
            self.diagnostic_text = (
                f'FPS {self.fps:.0f} · Physique {self.step_count/duration:.0f} Hz '
                f'({average:.2f} / {1000*self.step_max:.2f} ms moy./max) · '
                f'Carte {self.map_count/duration:.0f} Hz · Transf. {self.transform_count/duration:.0f}/s · '
                f'Reconstr. {self.refresh_count/duration:.0f}/s · Caméra {self.camera_count/duration:.0f} Hz · '
                f'Jobs {self.view.pending()} · Reportées {self.skipped_count}'
            )
            self.refresh_clock = now
            self.step_count = self.map_count = self.refresh_count = self.camera_count = self.skipped_count = self.transform_count = 0
            self.step_total = self.step_max = 0.
        self.telemetry.setText(f'{self.track.length:.0f} m · {self.data["source"]} · {self.diagnostic_text}')

    def fps_changed(self,fps):
        self.fps=fps
    def queue_scene(self, *args):
        if not self.stopping and self.view and self.view.canvas:
            self._scene_timer.start(0)

    def sync_scene(self):
        if self.stopping or not self.view or not self.view.canvas:
            return
        pending = self._styles_to_check
        self._styles_to_check = set()
        for layer_id in pending:
            layer = self.project.mapLayer(layer_id)
            if layer is not None and layer_id not in self.view.display.blocked:
                if isinstance(layer, QgsRasterLayer):
                    self.view.terrain.invalidate()
                else:
                    if layer == self.world.set.layers['ground']:
                        self.view.terrain.invalidate()
                    self.view.display.observe(layer, persistent=layer_id in self.world.set.ids)
        self.view.sync_layers(self.world)
        self.draw_marker()

    def layers_added(self, layers):
        for layer in layers:
            layer_id = layer.id()
            if (layer_id in self._watchers or layer.customProperty(GROUND_TEXTURE_KEY, False)
                    or layer.customProperty(LABEL_SOURCE_KEY, '')):
                continue
            self.view.display.blocked.discard(layer_id)
            self.view.display.observe(layer, baseline=True, persistent=layer_id in self.world.set.ids)
            connections = []
            signals = [layer.renderer3DChanged, layer.styleChanged, layer.rendererChanged, layer.opacityChanged]
            if isinstance(layer, QgsVectorLayer):
                signals.extend((layer.layerModified, layer.repaintRequested, layer.subsetStringChanged,
                                layer.afterCommitChanges, layer.dataSourceChanged))
            for signal in signals:
                slot = lambda *args, key=layer_id: self.queue_style(key)
                signal.connect(slot)
                connections.append((signal, slot))
            self._watchers[layer_id] = connections
        self.queue_scene()

    def queue_style(self, layer_id):
        if not self.stopping and self.view:
            self._styles_to_check.add(layer_id)
            self.view.display.dirty.add(layer_id)
            self.queue_scene()

    @staticmethod
    def disconnect(connections):
        for signal, slot in connections:
            try:
                signal.disconnect(slot)
            except (TypeError, RuntimeError):
                pass

    def layers_removing(self, items):
        if self.stopping or not self.view or not self.view.canvas:
            return
        ids = {layer if isinstance(layer, str) else layer.id() for layer in items}
        for layer_id in ids:
            self.disconnect(self._watchers.pop(layer_id, []))
        self.view.display.forget(ids)
        self.view.labels.invalidate()
        sources = (self.view.terrain.dem, self.view.terrain.background)
        if ids.intersection(self.world.set.ids) or any(layer is not None and layer.id() in ids for layer in sources):
            self.keep_view = False
            self.loop.stop()
            self.view.detach_layers()
            QTimer.singleShot(0, self.stop)
        else:

            self._scene_timer.stop()
            self.sync_scene()

    def project_cleared(self):
        if not self.stopping:
            self.keep_view = False
            self.loop.stop()
            QTimer.singleShot(0, self.stop)

    def queue_projection(self, *args):
        if not self.stopping:
            self._projection_timer.start(0)

    def update_project_transform(self):
        destination = self.main.mapSettings().destinationCrs()
        self.to_project = (QgsCoordinateTransform(self.data['crs'], destination, self.project)
                           if destination.isValid() else None)

    def draw_marker(self):
        if self.marker and not sip.isdeleted(self.group):
            footprint = self.world.vehicle.footprint(self.race.kart)
            try:
                self.marker.draw(footprint, self.to_project is not None and self.group.isVisible())
            except QgsCsException:
                self.marker.draw(footprint, False)

    def reproject(self):
        if self.stopping or not self.view or not self.view.canvas:
            return
        self.update_project_transform()
        self.view.restore_crs(self.world)
        self.draw_marker()
        self.sync_scene()
        self.force_camera = True

    def view_destroyed(self, *args):
        if self.view:
            self.view.canvas = None
        if not self.stopping:
            self.loop.stop()
            QTimer.singleShot(0, self.stop)

    def hud_visibility(self,visible):
        if not visible and not self.stopping:

            self.paused=True
            if self.router: self.router.pressed.clear()
    def failed(self,exc):
        QgsMessageLog.logMessage(traceback.format_exc(), 'UNPROCESSING',Qgis.MessageLevel.Critical)
        self.stop()
        QMessageBox.warning(self.iface.mainWindow(),'UNPROCESSING',f'Course interrompue. {exc}\nConsulte le journal UNPROCESSING.')
    def stop(self):
        if self.stopping:
            return
        self.stopping = True
        self._scene_timer.stop()
        self._projection_timer.stop()
        if self.loop:
            self.loop.stop()
        if self.router:
            self.router.stop()
        if self.audio:
            self.audio.stop()
        if self.start_overlay:
            self.start_overlay.stop()
        self.disconnect(self._connections)
        self._connections.clear()
        for connections in self._watchers.values():
            self.disconnect(connections)
        self._watchers.clear()
        if self.view:
            self.view.labels.stop()
            for layer_id in self.world.set.ids:
                layer = self.project.mapLayer(layer_id)
                if layer is not None and layer_id not in self.view.display.blocked:
                    self.view.display.observe(layer, persistent=True)
            try:
                if self.keep_view:
                    self.view.hand_over(self.world)
                elif self.view.canvas is not None:
                    self.view.close()
            except Exception:
                QgsMessageLog.logMessage(traceback.format_exc(), 'UNPROCESSING', Qgis.MessageLevel.Warning)
        if self.marker:
            self.marker.close()
        if self.hud:
            self.iface.removeDockWidget(self.hud)
            self.hud.deleteLater()
            self.hud = None
        self.on_stop(self)
        self.deleteLater()
