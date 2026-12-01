import math

from qgis.core import QgsGeometry, QgsLineString, QgsMultiPolygon, QgsPoint, QgsPolygon


def loft(*rings):

    faces = [rings[0][::-1], rings[-1]]
    for lower, upper in zip(rings, rings[1:]):
        for i in range(len(lower)):
            j = (i + 1) % len(lower)
            faces.append((lower[i], lower[j], upper[j]))
            faces.append((lower[i], upper[j], upper[i]))
    return faces


def ring(x, y, z, rx, ry, sides=8, phase=0.):
    return tuple(
        (x + rx * math.cos(phase + math.tau*i/sides),
         y + ry * math.sin(phase + math.tau*i/sides), z)
        for i in range(sides)
    )


def block(x, y, z, length, width, height):
    outline = [(-length/2, -width/2), (length/2, -width/2),
               (length/2, width/2), (-length/2, width/2)]
    return loft(tuple((x+u, y+v, z) for u, v in outline),
                tuple((x+u, y+v, z+height) for u, v in outline))


def cylinder_y(x, y, z, radius, width, sides=12):
    circles = [
        tuple((x + radius*math.cos(math.tau*i/sides), y+side,
               z + radius*math.sin(math.tau*i/sides)) for i in range(sides))
        for side in (-width/2, width/2)
    ]
    lower, upper = circles
    faces = [lower, upper[::-1]]
    for i in range(sides):
        j = (i + 1) % sides
        faces.append((lower[i], upper[i], upper[j], lower[j]))
    return faces


def surface(faces, map_point=lambda x, y, z: (x, y, z)):
    parts = QgsMultiPolygon()
    for face in faces:
        points = [QgsPoint(*map_point(*vertex)) for vertex in face]
        part = QgsPolygon()
        part.setExteriorRing(QgsLineString(points + points[:1]))
        parts.addGeometry(part)
    return QgsGeometry(parts)
