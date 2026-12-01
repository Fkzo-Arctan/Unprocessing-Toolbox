from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from qgis.core import QgsApplication, QgsRasterLayer, QgsVectorLayer

from ...core.scene_terrain import write_grid


RELIEF_KEY = 'unprocessing/viewRelief'
GROUND_TEXTURE_KEY = 'unprocessing/viewGroundTexture'


def project_relief(world):
    circuit = Path(world.data['path']).resolve()
    identity = world.data.get('record_id') or str(circuit)
    payload = json.dumps([identity, world.grid.dump()], separators=(',', ':'))
    fingerprint = sha256(payload.encode()).hexdigest()[:14]
    filename = f'{circuit.stem}.relief-3d-{fingerprint}.tif'
    project = world.set.project
    for layer in project.mapLayers().values():
        if (isinstance(layer, QgsRasterLayer) and layer.isValid()
                and layer.customProperty(RELIEF_KEY, '') == filename):
            return layer

    profile = Path(QgsApplication.qgisSettingsDirPath()) / 'unprocessing' / 'reliefs'
    for directory in (circuit.parent, profile):
        try:
            path = directory / filename
            if not path.exists():
                directory.mkdir(parents=True, exist_ok=True)
                with TemporaryDirectory(dir=directory) as folder:
                    temporary = Path(folder) / filename
                    write_grid(str(temporary), world.grid, world.crs)
                    temporary.replace(path)
            source = QgsRasterLayer(str(path), 'GP · MNT de la vue 3D', 'gdal')
            if source.isValid():
                break
        except (OSError, RuntimeError):
            continue
    else:
        raise RuntimeError('Impossible de conserver le MNT de la vue 3D.')

    source.setCustomProperty(RELIEF_KEY, filename)
    project.addMapLayer(source, False)
    ground = project.layerTreeRoot().findLayer(world.set.layers['ground'].id())
    (ground.parent() if ground is not None else world.set.group).addLayer(source).setItemVisibilityChecked(False)
    return source


def ground_texture(project, ground):

    root = project.layerTreeRoot()
    source = next((layer for layer in project.mapLayers().values()
                   if isinstance(layer, QgsVectorLayer) and layer.isValid() and layer.source() == ground.source()
                   and layer.customProperty(GROUND_TEXTURE_KEY, False)), None)
    if source is None:

        options = QgsVectorLayer.LayerOptions(project.transformContext())
        options.loadDefaultStyle = False
        source = QgsVectorLayer(ground.source(), 'GP · Fond de la vue 3D', ground.providerType(), options)
        if not source.isValid():
            raise RuntimeError('Impossible de préparer la symbologie du terrain GP.')
        source.setCustomProperty(GROUND_TEXTURE_KEY, True)
        project.addMapLayer(source, False)
        ground_node = root.findLayer(ground.id())
        (ground_node.parent() if ground_node is not None else root).addLayer(source).setItemVisibilityChecked(False)
    if root.hasCustomLayerOrder() and source not in root.customLayerOrder():
        root.setCustomLayerOrder([*root.customLayerOrder(), source])
    if source.renderer3D() is not None:
        source.setRenderer3D(None)
    if ground.renderer() is not None:
        source.setRenderer(ground.renderer().clone())
    source.setOpacity(ground.opacity())
    return source
