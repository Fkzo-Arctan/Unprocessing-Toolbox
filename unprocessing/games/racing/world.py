import math
import random
from bisect import bisect_right

from qgis.core import Qgis, QgsFillSymbol, QgsGeometry, QgsPointXY, QgsRectangle, QgsRuleBasedRenderer, QgsSpatialIndex

from ...core.layers import LayerSet, lift, line_z, memory_layer, polygon
from ...core.mesh import block, loft, ring, surface
from . import storage
from .generator import axis_geom, bounds
from .physics import angle_delta
from .profile import SHOULDER, elevation_plane
from .track import rotate_xy
from .vehicle import MAP_PARTS, VehicleModel, box

PALETTES = {
    'Arcade': dict(ground='#508463', road='#303b4f', curb='#f7eddb', curb_red='#ce483e',
                   shoulder='#426750', marks='#f2e9d8', edge='#e2e8de', pads='#047e77',
                   arrows='#c5ffe1', trees='#316549', trees_alt='#407f55', trunks='#71513e',
                   buildings='#8dabb0', kart='#e84837', wheels='#1c242c', finish='#fff9eb'),
    'Neon': dict(ground='#30344d', road='#363950', curb='#cca6f3', curb_red='#953bce',
                 shoulder='#442d62', marks='#e5c4ff', edge='#e7e0fa', pads='#177d7d',
                 arrows='#7dffdb', trees='#355889', trees_alt='#416d8a', trunks='#625a86',
                 buildings='#646092', kart='#ff4fa6', wheels='#131724', finish='#ffe9ff'),
    'Cartographique': dict(ground='#a6b492', road='#797d78', curb='#f1eddf', curb_red='#ac634f',
                          shoulder='#8a9b79', marks='#eae7dd', edge='#f2eee4', pads='#417f72',
                          arrows='#d7eee4', trees='#527b60', trees_alt='#65936b', trunks='#9b7958',
                          buildings='#b3a78e', kart='#da553a', wheels='#303538', finish='#fffdf8'),
}

for colors in PALETTES.values():
    colors.update(boundary='#8da975', axis='#f0b765', barriers='#9baaaa', checkpoints='#ffba36', spawn='#ffffff',
                  floor='#252a34', metal='#a7b3b7', seat='#20232f', stripe='#f4edcf',
                  finish_dark='#1d2534', gantry='#304253', panel='#297d80', lamps='#fbbb50',
                  deck='#566778', rails='#d5dad6', piers='#7a8a8f')

SPECS = {
    'boundary': ('Emprise', 0, 0, False),
    'ground': ('Terrain', 0, 0, False),
    'curb': ('Accotements et vibreurs', .065, 0, False),
    'deck': ('Tabliers', -.32, .35, False),
    'rails': ('Garde-corps', .065, .74, False),
    'piers': ('Piles', 0, 0, False),
    'road': ('Piste', .09, 0, False),
    'marks': ('Marquage', .12, 0, False),
    'pads': ('Zones turbo', .145, 0, False),
    'finish': ('Damier départ / arrivée', .16, 0, False),
    'trunks': ('Troncs', 0, 1.45, False),
    'trees': ('Cimes', 1.2, 3.8, False),
    'buildings': ('Stands', 0, 3.2, False),
    'barriers': ('Glissières', .025, .48, False),
    'gantry': ('Portique départ / arrivée', 0, 0, False),
    'axis': ('Axe du circuit', 0, 0, True),
    'checkpoints': ('Secteurs', 0, 0, True),
    'spawn': ('Départ', .15, 0, False),
}

PAINT = {
    'curb': ('curb', 'curb_red', 'shoulder'),
    'marks': ('marks', 'edge'),
    'pads': ('pads', 'arrows'),
    'finish': ('finish', 'finish_dark'),
    'trees': ('trees', 'trees_alt'),
    'gantry': ('gantry', 'panel', 'lamps'),
}

COLLISION_MARGIN = .66
BRIDGE_LAYERS = ('deck', 'rails', 'piers')


class World:
    def __init__(self, project, group, data, kart):
        self.data = data
        self.track, self.grid = data['track'], data['grid']
        self.crs, self.boundary = data['crs'], data['boundary']
        self.extent = self.boundary.boundingBox()
        self.set = LayerSet(project, group, self.crs, data['path'], self.layer_folders(group), data.get('layers'),
                            prefix='gp_', style_description='QGrandPrix')
        self.palette = 'Arcade'
        self.detailed = not data['existing'] or data.get('design', 1) >= 2
        self.profiled = data.get('design', 1) >= 3
        self.deck = data.get('deck')
        self.has_bridges = bool(data.get('profile', {}).get('bridge_count'))
        self.guardrails = QgsGeometry()
        self.centerline = axis_geom(self.track.points)
        self.road = self.centerline.buffer(self.track.half_width, 8)
        self.clearance = self.boundary.buffer(-COLLISION_MARGIN, 8)
        if self.clearance.isEmpty():
            self.clearance = self.boundary
        base = self.grid.values[0][0]
        self.flat = all(z == base for row in self.grid.values for z in row)
        if data['existing']:
            for key in SPECS:
                if key == 'gantry' and not self.detailed:
                    continue
                if key in BRIDGE_LAYERS and not self.has_bridges:
                    continue
                self.load(key)
        else:
            self.build()
            storage.save(data)
        for key in ('axis', 'boundary', 'checkpoints', 'spawn'):
            if key in self.set.added:
                group.findLayer(self.set.layers[key].id()).setItemVisibilityChecked(False)
        self.refresh_queries()
        self.vehicle = VehicleModel(self.crs, self.grid, kart, height=self.rolling_height if self.profiled else None)
        self.kart_layer, self.kart_ids = memory_layer('QGrandPrix · Kart du joueur', self.crs,
                                                       self.vehicle.footprint(kart))
        self.style_kart(PALETTES[self.palette])

    @staticmethod
    def layer_folders(group):
        if group.parent() is None or group.children():
            return {}
        sections = (
            ('Piste', ('curb', 'road', 'finish', 'marks', 'pads', 'gantry', *BRIDGE_LAYERS)),
            ('Décor', ('trunks', 'trees', 'buildings', 'barriers')),
            ('Relief et repères', ('ground', 'boundary', 'axis', 'checkpoints', 'spawn')),
        )
        folders = {}
        for title, keys in sections:
            folder = group.addGroup(title)
            folders.update(dict.fromkeys(keys, folder))
        return folders

    def spec(self, key):
        name, offset, height, line = SPECS[key]
        if key == 'trees' and self.detailed:
            offset = height = 0.
        return name, offset, height, line

    def paint(self, key, palette):
        if self.detailed and key in PAINT:
            return {part: palette[part] for part in PAINT[key]}
        return None

    def add(self, key, geometries):
        name, offset, height, line = self.spec(key)
        colors = PALETTES[self.palette]
        return self.set.create(key, 'GP · ' + name, geometries, colors[key], offset, height, line,
                               self.paint(key, colors))

    def load(self, key):
        name, offset, height, line = self.spec(key)
        colors = PALETTES[self.palette]
        return self.set.load(key, 'GP · ' + name, colors[key], offset, height, line, self.paint(key, colors))

    def drape(self, geom, elevation=None):

        if geom.isEmpty():
            return []
        height = elevation.height if elevation is not None else self.grid.height
        if self.flat and elevation is None:
            return [lift(geom, height)]
        engine = QgsGeometry.createGeometryEngine(geom.constGet())
        engine.prepareGeometry()
        parts = []
        for i, j in self.grid.indices(bounds(geom)):
            for points in self.grid.triangles(i, j):
                triangle = polygon(points)
                if not engine.intersects(triangle.constGet()):
                    continue
                part = geom.intersection(triangle)
                if not part.isEmpty() and part.area() > 1e-8:
                    geom_z = lift(part, height)
                    if not geom_z.isEmpty():
                        parts.append(geom_z)
        return parts

    def painted_surfaces(self, key, pieces):
        self.add(key, ((part, paint) for geom, paint in pieces for part in self.drape(geom, self.deck)))

    def build(self):
        track = self.track
        half = track.half_width
        height = (self.deck or self.grid).height
        self.add('boundary', [lift(self.boundary, self.grid.height)])
        self.add('ground', self.drape(self.boundary))
        if self.has_bridges:
            self.build_bridges()
        self.paint_track()
        self.add('road', self.drape(self.road, self.deck))

        self.build_markings()
        self.build_scenery()
        self.add('axis', [line_z(track.points, height)])
        self.add('checkpoints', [
            line_z([rotate_xy(*track.sample(s), 0., -half), rotate_xy(*track.sample(s), 0., half)], height)
            for s in (0., track.length/4, track.length/2, 3*track.length/4)
        ])
        self.add('spawn', self.drape(box(*track.sample(0.), 2., 1.2), self.deck))

    def paint_track(self):
        track = self.track
        half = track.half_width
        kerb_outer = self.centerline.buffer(half + .63, 8)
        kerbs = kerb_outer.difference(self.road)
        shoulder = self.centerline.buffer(half + SHOULDER, 8).difference(kerb_outer).intersection(self.boundary)
        stripes = []
        spacing = max(4.5, track.length/240)
        for index in range(math.floor(track.length / spacing)):
            s0 = index*spacing
            stations = (s0, s0 + .25*spacing, s0 + .50*spacing)
            for side in (-1, 1):
                shape = polygon([
                    rotate_xy(*track.sample(station), 0., side * width)
                    for width, chainages in ((half-.25, stations), (half+1., reversed(stations)))
                    for station in chainages
                ])
                piece = kerbs.intersection(shape if shape.isGeosValid() else shape.makeValid())
                if piece.area() > .001:
                    stripes.append(piece)
        red = QgsGeometry.unaryUnion(stripes) if stripes else QgsGeometry()
        light = kerbs.difference(red) if stripes else kerbs
        self.painted_surfaces('curb', [(shoulder, 'shoulder'), (light, 'curb'), (red, 'curb_red')])

    def build_markings(self):
        track = self.track
        half = track.half_width
        inner = self.centerline.buffer(max(.8, half-.13), 8)
        edge = self.road.difference(inner)
        dashes = [(box(*track.sample(s), 2.45, .16), 'marks') for s in range(10, int(track.length)-5, 9)]
        self.painted_surfaces('marks', [(edge, 'edge'), *dashes])

        pads = []
        for station in track.boosts:
            x, y, angle = track.sample(station)
            pad = box(x, y, angle, 4.7, half*1.33).intersection(self.road)
            arrowheads = []
            for shift in (-1., .85):
                points = [(-.62, -.9), (.37, 0.), (-.62, .9), (-.95, .63),
                          (-.26, 0.), (-.95, -.63)]
                arrowheads.append(polygon([rotate_xy(x, y, angle, u + shift, v) for u, v in points]))
            arrows = QgsGeometry.unaryUnion(arrowheads).intersection(pad)
            pads.extend(((pad.difference(arrows), 'pads'), (arrows, 'arrows')))
        self.painted_surfaces('pads', pads)

        x, y, angle = track.sample(0.)
        columns = max(4, round(2*half/.80))
        cell = 2*half/columns
        checkers = []
        for row in range(2):
            for col in range(columns):
                xx, yy = rotate_xy(x, y, angle, (row-.5)*.8, (col-(columns-1)/2)*cell)
                tile = box(xx, yy, angle, .8, cell).intersection(self.road)
                checkers.append((tile, 'finish_dark' if (row + col) % 2 else 'finish'))
        self.painted_surfaces('finish', checkers)

    def span_axis(self, start, length):
        track = self.track
        if length >= track.length - 1e-7:
            return self.centerline
        end = start + length
        stations = track.cumulative[:-1]
        stops = [station for station in stations[bisect_right(stations, start):] if station < end]
        if end > track.length:
            stops.extend(station + track.length for station in stations if station + track.length < end)
        return axis_geom([track.sample(s)[:2] for s in (start, *stops, end)])

    def build_bridges(self):
        half = self.track.half_width
        corridors, rails, piers = [], [], []
        outside = self.centerline.buffer(half + 1.09, 8)
        buffer = (8, Qgis.EndCapStyle.Flat, Qgis.JoinStyle.Round, 2.)
        for start, length in self.data['spans']:
            arc = self.span_axis(start, length)
            corridors.append(arc.buffer(half + SHOULDER, *buffer))
            rails.append(arc.buffer(half + 1.38, *buffer).difference(arc.buffer(half + 1.12, *buffer)))
            count = max(1, round(length / 14.))
            for i in range(count):
                x, y, _ = self.track.sample(start + (i+.5)*length/count)
                base = min(self.grid.height(x+dx, y+dy) for dx in (-.6, .6) for dy in (-.6, .6)) - .25
                top = self.deck.height(x, y) - .21
                if top - self.grid.height(x, y) > .65:
                    piers.append(surface(loft(ring(x, y, base, .64, .64),
                                              ring(x, y, top, .49, .49))))
        corridor = self.centerline.buffer(half + SHOULDER, 8).intersection(self.boundary)
        slab = QgsGeometry.unaryUnion(corridors).intersection(corridor)
        self.guardrails = QgsGeometry.unaryUnion(rails).intersection(slab).difference(outside)
        self.add('deck', self.drape(slab, self.deck))
        self.add('rails', self.drape(self.guardrails, self.deck))
        self.add('piers', piers)

    def build_scenery(self):
        track, height = self.track, self.grid.height
        half = track.half_width
        rng = random.Random(self.data['seed'])
        trees, trunks, buildings, blocked = [], [], [], []
        xmin, ymin, xmax, ymax = bounds(self.boundary)
        if self.data['trees']:
            for _ in range(320):
                if len(trees) >= 40:
                    break
                x, y = rng.uniform(xmin, xmax), rng.uniform(ymin, ymax)
                size = rng.uniform(1.35, 2.45)
                footprint = box(x, y, 0., 2.25*size, 2.25*size)
                if (not self.boundary.contains(footprint) or track.nearest(x, y)[1] < half+6
                        or any(geom.intersects(footprint) for geom in blocked)):
                    continue
                blocked.append(footprint)
                z = height(x, y)
                side_count = rng.choice((5, 6, 7))
                phase = rng.uniform(0., math.tau)
                canopy = loft(
                    ring(x, y, z+1.30, .58*size, .57*size, side_count, phase),
                    ring(x, y, z+2.1, size, .87*size, side_count, phase),
                    ring(x+.14, y-.13, z+1.95*size+1.25, .26*size, .24*size, side_count, phase),
                )
                trees.append((surface(canopy), rng.choice(('trees', 'trees_alt'))))
                trunks.append(lift(box(x, y, phase, .46, .46), height))
        self.add('trunks', trunks)
        self.add('trees', trees)

        if self.data['buildings']:
            for _ in range(170):
                if len(buildings) >= 4:
                    break
                x, y = rng.uniform(xmin, xmax), rng.uniform(ymin, ymax)
                station, distance = track.nearest(x, y)
                footprint = box(x, y, track.sample(station)[2], 8.5, 4.1)
                if (not self.boundary.contains(footprint) or distance < half+9
                        or any(geom.intersects(footprint) for geom in blocked)):
                    continue
                blocked.append(footprint)
                buildings.append(lift(footprint, height))
        self.add('buildings', buildings)

        barriers = []
        if self.data['barriers']:
            spacing = max(3.75, track.length/240)
            for index in range(3, math.floor(track.length/spacing)-3):
                station = index*spacing
                turn = angle_delta(track.sample(station-5.)[2], track.sample(station+5.)[2])
                if abs(turn) < .24:
                    continue
                x, y, angle = track.sample(station)
                xx, yy = rotate_xy(x, y, angle, 0., math.copysign(half+1.26, -turn))
                guard = box(xx, yy, angle, min(3.25, spacing-.28), .27)
                if (self.boundary.contains(guard) and not guard.intersects(self.road)
                        and (self.guardrails.isEmpty() or self.guardrails.distance(guard) > .4)):
                    barriers.extend(self.drape(guard, self.deck))
        self.add('barriers', barriers)
        self.add('gantry', self.gantry())

    def gantry(self):
        track, height = self.track, (self.deck or self.grid).height
        x, y, angle = track.sample(0.)
        lateral = track.half_width + .88
        post_positions = [rotate_xy(x, y, angle, 0., side*lateral) for side in (-1, 1)]
        if any(not self.boundary.contains(box(xx, yy, angle, .60, .60)) for xx, yy in post_positions):
            return []
        bases = [height(xx, yy) for xx, yy in post_positions]
        top = max(bases) + 5.2

        def project(u, v, z):
            xx, yy = rotate_xy(x, y, angle, u, v)
            return xx, yy, z

        posts = []
        for v, base in zip((-lateral, lateral), bases):
            posts += block(0., v, base, .38, .36, top-base)
        posts += block(0., 0., top-.08, .36, 2*lateral+.40, .52)
        panel = block(-.19, 0., top+.02, .10, 2*lateral*.72, .29)
        lamps = [
            face
            for v in (-.35, 0., .35)
            for face in block(-.25, v, top+.085, .06, .17, .16)
        ]
        return [(surface(faces, project), paint)
                for faces, paint in ((posts, 'gantry'), (panel, 'panel'), (lamps, 'lamps'))]

    def refresh_queries(self):
        indexes = {}
        self.collision_layers = ['barriers', 'buildings', 'trunks']
        if self.has_bridges:
            self.collision_layers.append('rails')
        keys = ['road', 'curb', 'pads', *self.collision_layers]
        for key in keys:
            layer = self.set.layers[key]
            features = list(layer.getFeatures())
            geoms = {feature.id(): feature.geometry() for feature in features}
            index = QgsSpatialIndex()
            for feature in features:
                index.addFeature(feature)
            indexes[key] = index, geoms
        self.query = indexes
        self.surface_planes = {}
        if self.profiled:
            for key in ('road', 'curb'):
                planes = {}
                for fid, geom in indexes[key][1].items():
                    if geom.isEmpty():
                        continue
                    parts = geom.asGeometryCollection() if geom.isMultipart() else [geom]
                    planes[fid] = [(part, plane) for part in parts if (plane := elevation_plane(part))]
                self.surface_planes[key] = planes

    def rolling_height(self, x, y):
        if not self.profiled:
            return self.grid.height(x, y)
        point = QgsGeometry.fromPointXY(QgsPointXY(x, y))
        bounds = point.boundingBox()
        heights = []
        for key, planes in self.surface_planes.items():
            index, _ = self.query[key]
            offset = SPECS[key][1]
            for fid in index.intersects(bounds):
                for part, (px, py, z, dx, dy) in planes.get(fid, ()):
                    if part.intersects(point):
                        heights.append(z + (x-px)*dx + (y-py)*dy + offset)
        return max(heights) if heights else self.grid.height(x, y)

    def hit(self, key, x, y):
        point = QgsGeometry.fromPointXY(QgsPointXY(x, y))
        index, geoms = self.query[key]
        return any(geoms[fid].intersects(point) for fid in index.intersects(point.boundingBox()))

    def on_road(self, x, y):
        return self.hit('road', x, y)

    def on_pad(self, x, y):
        return self.hit('pads', x, y)

    def on_shoulder(self, x, y):
        return self.hit('curb', x, y)

    def allowed(self, x, y):
        point = QgsGeometry.fromPointXY(QgsPointXY(x, y))
        if not self.clearance.contains(point):
            return False
        radius = COLLISION_MARGIN
        window = QgsRectangle(x-radius, y-radius, x+radius, y+radius)
        for key in self.collision_layers:
            index, geoms = self.query[key]
            if any(0. <= geoms[fid].distance(point) <= radius for fid in index.intersects(window)):
                return False
        return True

    def style_kart(self, colors):
        layer = self.kart_layer
        root = QgsRuleBasedRenderer.Rule(None)
        for object_id, (key, name) in enumerate(MAP_PARTS, 1):
            expression = f'"object_id" = {object_id}'
            fill = QgsFillSymbol.createSimple({'color': colors[key], 'outline_style': 'no'})
            root.appendChild(QgsRuleBasedRenderer.Rule(fill, filterExp=expression, label=name))
        layer.setRenderer(QgsRuleBasedRenderer(root))
        layer.triggerRepaint()
        self.vehicle.style(colors)

    def move(self, kart):
        footprint = self.vehicle.footprint(kart)
        if not self.kart_layer.dataProvider().changeGeometryValues(dict(zip(self.kart_ids, footprint))):
            raise RuntimeError('Impossible de déplacer l’empreinte du kart.')
        self.kart_layer.updateExtents(True)
        return footprint

    def change_palette(self, name):
        colors = PALETTES[name]
        for key in self.set.layers:
            self.set.style(key, colors[key], self.paint(key, colors))
        self.style_kart(colors)
        self.palette = name
