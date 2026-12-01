from dataclasses import dataclass
import math

from qgis._3d import QgsRuleBased3DRenderer
from qgis.core import QgsGeometry
from qgis.PyQt.QtGui import QMatrix4x4

from ...core.layers import lift, memory_layer, polygon, polygon_symbol
from ...core.mesh import block, cylinder_y, loft, ring, surface
from ...core.scene_layers import scene_renderer
from .track import rotate_xy

AXLES = (-.94, .94)
SIDES = (-.82, .82)
WHEEL_RADIUS = .34


def box(x, y, angle, length, width):
    return polygon([
        rotate_xy(x, y, angle, u * length, v * width)
        for u, v in ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5))
    ])


BODY = ((-1.22, -.57), (.13, -.64), (.9, -.48), (1.45, -.31),
        (1.55, .0), (1.45, .31), (.9, .48), (.13, .64), (-1.22, .57))

MAP_PARTS = (
    ('kart', 'Carrosserie'),
    ('wheels', 'Roues'),
    ('seat', 'Pilote'),
    ('stripe', 'Bande'),
)


@dataclass(frozen=True)
class Pose:
    x: float
    y: float
    z: float
    heading: float
    pitch: float = 0.
    roll: float = 0.

    def rotation(self):
        matrix = QMatrix4x4()
        matrix.rotate(math.degrees(self.heading), 0., 0., 1.)
        matrix.rotate(-math.degrees(self.pitch), 0., 1., 0.)
        matrix.rotate(math.degrees(self.roll), 1., 0., 0.)
        return matrix


class VehicleModel:


    def __init__(self, crs, grid, kart, *, height=None):
        self.grid = grid
        self.height = height or grid.height
        self.absolute_contact = height is not None
        self.anchor = Pose(kart.x, kart.y, self.height(kart.x, kart.y) + (.01 if height else .09), 0.)
        self.parts = self._parts()
        self.layer, self.ids = memory_layer('Grand Prix · maillage du kart', crs,
                                            self.geometries(self.anchor, True))

    @staticmethod
    def _parts():
        chassis = block(-.1, 0., .19, 2.64, 1.13, .14)
        chassis += block(1.38, 0., .18, .19, 1.43, .12)
        chassis += block(-1.35, 0., .18, .21, 1.43, .12)
        body = loft(tuple((x, y, .30) for x, y in BODY),
                    tuple((x*.92, y*.91, .48 - .055*x) for x, y in BODY))
        for v in (-.57, .57):
            body += block(-.13, v, .25, 1.33, .24, .26)
        wheels = []
        hubs = []
        for u in AXLES:
            for v in SIDES:
                wheels += cylinder_y(u, v, WHEEL_RADIUS, WHEEL_RADIUS, .31)
                hubs += cylinder_y(u, v + math.copysign(.157, v), WHEEL_RADIUS, .156, .022, 8)
        seat = block(-.36, 0., .41, .67, .46, .10)
        seat += block(-.62, 0., .42, .16, .45, .49)

        seat += loft(ring(-.31, 0., .47, .28, .23), ring(-.38, 0., .90, .22, .23))
        seat += block(.10, 0., .68, .10, .45, .10)
        helmet = loft(ring(-.32, 0., .87, .18, .17),
                      ring(-.32, 0., 1.02, .25, .22),
                      ring(-.33, 0., 1.19, .16, .14))
        visor = block(-.095, 0., .992, .055, .30, .11)
        motor = block(-.99, 0., .40, .49, .49, .25)
        motor += block(-.96, 0., .65, .34, .65, .08)
        stripe = loft(((.48, -.10, .456), (1.35, -.10, .404),
                       (1.35, .10, .404), (.48, .10, .456)),
                      ((.48, -.10, .473), (1.35, -.10, .421),
                       (1.35, .10, .421), (.48, .10, .473)))
        return (
            ('floor', 'Châssis', chassis),
            ('kart', 'Carrosserie', body),
            ('wheels', 'Pneus', wheels),
            ('metal', 'Jantes et moteur', hubs + motor),
            ('seat', 'Habitacle', seat + visor),
            ('stripe', 'Bande et casque', stripe + helmet),
        )

    def pose(self, kart, on_road=True):
        heights = [
            self.height(*rotate_xy(kart.x, kart.y, kart.heading, u, v))
            for u in AXLES for v in SIDES
        ]
        rear_right, rear_left, front_right, front_left = heights
        pitch = math.atan2((front_right + front_left - rear_right - rear_left)/2,
                           AXLES[1] - AXLES[0])
        roll = math.atan2((rear_left + front_left - rear_right - front_right)/2,
                          SIDES[1] - SIDES[0])
        clearance = .01 if self.absolute_contact else (.10 if on_road else .025)
        return Pose(kart.x, kart.y, sum(heights)/4 + clearance,
                    kart.heading, pitch, roll)

    def geometries(self, pose, level=False):
        if level:
            def map_point(x, y, z):
                return x+pose.x, y+pose.y, z+pose.z
        else:
            matrix = pose.rotation()
            row_x, row_y, row_z = (matrix.row(index) for index in range(3))
            a, b, c = row_x.x(), row_x.y(), row_x.z()
            d, e, f = row_y.x(), row_y.y(), row_y.z()
            g, h, i = row_z.x(), row_z.y(), row_z.z()

            def map_point(x, y, z):
                return (pose.x + a*x + b*y + c*z, pose.y + d*x + e*y + f*z,
                        pose.z + g*x + h*y + i*z)
        return [surface(faces, map_point) for _, _, faces in self.parts]

    def move_geometry(self, pose):
        values = dict(zip(self.ids, self.geometries(pose)))
        if not self.layer.dataProvider().changeGeometryValues(values):
            raise RuntimeError('Impossible de déplacer le maillage du kart.')
        self.layer.updateExtents(True)

    def style(self, colors, wireframe=False):
        root = QgsRuleBased3DRenderer.Rule(None)
        for object_id, (key, label, _) in enumerate(self.parts, 1):
            rule = QgsRuleBased3DRenderer.Rule(polygon_symbol(colors[key], 0., 0.))
            rule.setFilterExpression(f'"object_id" = {object_id}')
            rule.setDescription(label)
            root.appendChild(rule)
        renderer = QgsRuleBased3DRenderer(root)
        renderer.setLayer(self.layer)
        tiling = renderer.tilingSettings()
        if hasattr(tiling, 'setZoomLevelsCount'):
            tiling.setZoomLevelsCount(1)
            renderer.setTilingSettings(tiling)
        if wireframe:
            renderer = scene_renderer(renderer, wireframe=True)
            renderer.setLayer(self.layer)
        self.layer.setRenderer3D(renderer)

    def footprint(self, kart):
        x, y, angle = kart.x, kart.y, kart.heading
        body = polygon([rotate_xy(x, y, angle, u, v) for u, v in BODY])
        wheels = QgsGeometry.collectGeometry([
            box(*rotate_xy(x, y, angle, u, v), angle, 2*WHEEL_RADIUS, .31)
            for u in AXLES for v in SIDES
        ])
        seat = box(*rotate_xy(x, y, angle, -.25, 0.), angle, .59, .48)
        stripe = box(*rotate_xy(x, y, angle, .92, 0.), angle, .87, .20)
        return [lift(part, self.grid.height) for part in (body, wheels, seat, stripe)]
