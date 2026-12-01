import json
import os
import sqlite3
from contextlib import closing
from pathlib import Path

from qgis.core import QgsGeometry, QgsProviderRegistry, QgsVectorLayer

from ...core.scene_labels import LABEL_SOURCE_KEY
from ...core.terrain import Grid
from .track import Track
from .view_relief import GROUND_TEXTURE_KEY


def save(data):
    payload = {key: data[key] for key in ('seed', 'source', 'trees', 'buildings', 'barriers')}
    payload.update(schema=2, design=data.get('design', 2), record_id=data.get('record_id'),
                   grid=data['grid'].dump(), width=data['track'].half_width*2)
    if 'profile' in data:
        payload['profile'] = data['profile']
    with closing(sqlite3.connect(data['path'], timeout=10)) as db, db:
        db.execute('CREATE TABLE gp_metadata (id INTEGER PRIMARY KEY, manifest TEXT NOT NULL)')
        db.execute('INSERT INTO gp_metadata VALUES (1,?)',(json.dumps(payload,separators=(',',':')),))
        db.execute("INSERT INTO gpkg_contents (table_name,data_type,identifier,description) VALUES ('gp_metadata','attributes','gp_metadata','UNPROCESSING Grand Prix manifest')")


def path_key(path):
    return os.path.normcase(os.path.realpath(path))


def manifest(path):
    with closing(sqlite3.connect(Path(path).as_uri() + '?mode=ro', uri=True)) as db:
        row = db.execute('SELECT manifest FROM gp_metadata WHERE id=1').fetchone()
    data = json.loads(row[0]) if row else {}
    if not isinstance(data, dict) or data.get('schema') != 2:
        raise ValueError('Format de circuit QGrandPrix non reconnu.')
    return data


def loaded_layers(project, preferred=None, group=None):

    root = project.layerTreeRoot()
    nodes = root.findLayers()
    if group is not None and group != root:
        nodes = group.findLayers() + nodes
    registry = QgsProviderRegistry.instance()
    found = {}
    for node in nodes:
        layer = node.layer()
        if not isinstance(layer, QgsVectorLayer) or not layer.isValid() or layer.providerType() != 'ogr':
            continue
        if layer.customProperty(GROUND_TEXTURE_KEY, False) or layer.customProperty(LABEL_SOURCE_KEY, ''):
            continue
        uri = registry.decodeUri('ogr', layer.source())
        path, table = uri.get('path'), uri.get('layerName') or ''
        if not path or not path.lower().endswith('.gpkg') or not table.startswith('gp_'):
            continue
        path = Path(path)
        if not path.is_absolute():
            path = Path(project.absolutePath() or os.getcwd()) / path
        circuit = found.setdefault(path_key(path), {})
        key = table[3:]
        if layer == preferred or key not in circuit:
            circuit[key] = layer
    return found


def project_circuits(project, preferred=None):
    paths = []
    for path, layers in loaded_layers(project, preferred).items():
        try:
            manifest(path)
        except (sqlite3.Error, ValueError, OSError):
            continue
        paths.append((path, preferred is not None and preferred in layers.values()))
    return sorted(paths, key=lambda item: Path(item[0]).name.casefold())


def circuit_group(project, path, layers):
    root = project.layerTreeRoot()
    for group in root.findGroups():
        saved_path = group.customProperty('unprocessing/path', '')
        if saved_path and path_key(saved_path) == path_key(path):
            return group
    parents = set()
    for key in ('road', 'axis', 'boundary'):
        if key in layers:
            node = root.findLayer(layers[key].id())
            if node is not None:

                parents.add(node.parent())
    return parents.pop() if len(parents) == 1 else root


def load(path, project=None, preferred=None):
    path = str(Path(path).resolve())
    data = manifest(path)
    group = None
    layers = {}
    if project is not None:
        layers = loaded_layers(project, preferred).get(path_key(path), {})
        group = circuit_group(project, path, layers)
        if layers and group != project.layerTreeRoot():
            layers = loaded_layers(project, preferred, group).get(path_key(path), {})
        if not layers and group == project.layerTreeRoot():
            group = None
    boundary_layer = layers.get('boundary') or QgsVectorLayer(path+'|layername=gp_boundary', 'boundary', 'ogr')
    axis_layer = layers.get('axis') or QgsVectorLayer(path+'|layername=gp_axis', 'axis', 'ogr')
    if not boundary_layer.isValid() or not axis_layer.isValid():
        raise ValueError('Il manque l’emprise ou l’axe du circuit dans le GeoPackage.')
    areas = [f.geometry() for f in boundary_layer.getFeatures() if f.hasGeometry()]
    axes = [f.geometry() for f in axis_layer.getFeatures() if f.hasGeometry()]
    boundary = QgsGeometry.unaryUnion(areas) if len(areas) > 1 else (areas[0] if areas else QgsGeometry())
    if boundary.isEmpty() or len(axes) != 1 or axes[0].isMultipart():
        raise ValueError('Le circuit doit contenir une emprise et un seul axe fermé.')
    points = [(point.x(), point.y()) for point in axes[0].vertices()]
    try:
        track = Track(points, data['width']/2)
    except ValueError as exc:
        raise ValueError('L’axe du circuit doit former une boucle fermée.') from exc
    data.update(path=path, crs=boundary_layer.crs(), boundary=boundary, track=track,
                grid=Grid.load(data['grid']), existing=True, layers=layers, group=group)
    return data
