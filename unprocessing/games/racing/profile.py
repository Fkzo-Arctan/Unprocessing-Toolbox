import math
from itertools import groupby

from qgis.core import QgsGeometry, QgsRectangle

from ...core.terrain import Grid
from .track import rotate_xy


MAX_GRADE = .12
SHOULDER = 1.45
BRIDGE_CLEARANCE = 1.0
TERRAIN_CLEARANCE = .16


def raise_profile(values, max_step):

    heights = list(values)
    for i in range(1, len(heights)):
        heights[i] = max(heights[i], heights[i-1] - max_step)
    for i in range(len(heights)-2, -1, -1):
        heights[i] = max(heights[i], heights[i+1] - max_step)
    return heights


def terrain_cost(track, terrain):

    interval = max(2.5, min(5., terrain.dx, terrain.dy))
    count = max(12, math.ceil(track.length / interval))
    step = track.length / count
    cross_sections = []
    for i in range(count):
        pose = track.sample(i*step)
        cross_sections.append([terrain.height(*rotate_xy(*pose, 0., offset * track.half_width))
                               for offset in (-1., 0., 1.)])
    required = [max(section) for section in cross_sections]
    fitted = raise_profile(required * 3, MAX_GRADE * step)[count:2*count]
    excess = 0.
    for i, (height, section) in enumerate(zip(fitted, cross_sections)):
        previous = cross_sections[i-1]
        excess += height - sum(section)/3
        excess += sum(max(0., abs(z-old) - MAX_GRADE*step)
                      for z, old in zip(section, previous)) / 3
    return excess / count


def carriageway(terrain, corridor):

    engine = QgsGeometry.createGeometryEngine(corridor.constGet())
    engine.prepareGeometry()
    extent = corridor.boundingBox()
    nx, ny = terrain.nx + 1, terrain.ny + 1
    minimum = [[-math.inf] * nx for _ in range(ny)]
    cells = []
    for i, j in terrain.indices((extent.xMinimum(), extent.yMinimum(), extent.xMaximum(), extent.yMaximum())):
        x, y = terrain.x+i*terrain.dx, terrain.y+j*terrain.dy
        cell = QgsGeometry.fromRect(QgsRectangle(x, y, x+terrain.dx, y+terrain.dy))
        if not engine.intersects(cell.constGet()):
            continue
        cells.append((i, j))
        highest = max(
            max(row[max(0, i-1):min(nx, i+3)])
            for row in terrain.values[max(0, j-1):min(ny, j+3)]
        )
        for line in minimum[j:j+2]:
            line[i] = max(line[i], highest + TERRAIN_CLEARANCE)
            line[i+1] = max(line[i+1], highest + TERRAIN_CLEARANCE)

    rate = MAX_GRADE / math.sqrt(2)
    rows = [raise_profile(row, rate*terrain.dx) for row in minimum]
    columns = [raise_profile(column, rate*terrain.dy) for column in zip(*rows)]
    values = list(zip(*columns))


    horizontal = [[(row[max(i-1, 0)] + 2*row[i] + row[min(i+1, nx-1)])/4
                   for i in range(nx)] for row in values]
    smoothed = [[(horizontal[max(j-1, 0)][i] + 2*row[i] + horizontal[min(j+1, ny-1)][i])/4
                 for i in range(nx)] for j, row in enumerate(horizontal)]
    lift = max(0., max(needed - z for lower, row in zip(minimum, smoothed) for needed, z in zip(lower, row)))
    output = [[height + lift for height in row] for row in smoothed]

    max_grade = 0.
    for i, j in cells:
        a, b = output[j][i:i+2]
        c, d = output[j+1][i:i+2]
        max_grade = max(max_grade, math.hypot((b-a)/terrain.dx, (d-b)/terrain.dy),
                        math.hypot((d-c)/terrain.dx, (c-a)/terrain.dy))
    return Grid(terrain.x, terrain.y, terrain.dx, terrain.dy, output), max_grade


def bridge_spans(track, ground, deck):

    count = max(12, math.ceil(track.length / 2.5))
    step = track.length / count
    raised = []
    for i in range(count):
        pose = track.sample((i+.5)*step)
        positions = [rotate_xy(*pose, 0., offset) for offset in
                     (-track.half_width-1.1, 0., track.half_width+1.1)]
        raised.append(any(deck.height(*point) - ground.height(*point) >= BRIDGE_CLEARANCE
                          for point in positions))
    extended = [raised[i-1] or raised[i] or raised[(i+1) % count] for i in range(count)]
    if all(extended):
        return [(0., track.length)]
    start = extended.index(False)
    spans = []
    for elevated, indices in groupby(range(start+1, start+count), lambda i: extended[i % count]):
        if elevated:
            indices = list(indices)
            spans.append(((indices[0] % count)*step, len(indices)*step))
    return spans


def elevation_plane(geometry):

    origin, *outline = geometry.vertices()
    x, y, z = origin.x(), origin.y(), origin.z()
    if not math.isfinite(z):
        return None
    along = next((point for point in outline if math.hypot(point.x()-x, point.y()-y) > 1e-7), None)
    if along is None:
        return None
    dx, dy, dz = along.x()-x, along.y()-y, along.z()-z
    for point in outline:
        ex, ey, ez = point.x()-x, point.y()-y, point.z()-z
        determinant = dx*ey - dy*ex
        if abs(determinant) > 1e-9:
            return x, y, z, (dz*ey - dy*ez)/determinant, (dx*ez - dz*ex)/determinant
    return None
