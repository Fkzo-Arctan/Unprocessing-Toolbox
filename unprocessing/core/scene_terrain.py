import math

from qgis.core import QgsCoordinateTransform, QgsCsException, QgsMapThemeCollection
from qgis.PyQt import sip

try:
    from qgis._3d import QgsDemTerrainSettings
except ImportError:
    QgsDemTerrainSettings = None


def terrain_dem(native):
    if QgsDemTerrainSettings is not None and native is not None and native.type() == 'dem':
        layer = sip.cast(native, QgsDemTerrainSettings).layer()
        if layer is not None and layer.isValid():
            return layer
    return None


def write_grid(filename, grid, crs):
    from osgeo import gdal
    import numpy as np

    raster = gdal.GetDriverByName('GTiff').Create(filename, grid.nx+1, grid.ny+1, 1, gdal.GDT_Float32)
    if raster is None:
        raise RuntimeError('Impossible de créer le MNT de la scène.')

    raster.SetGeoTransform((grid.x-grid.dx/2, grid.dx, 0.,
                            grid.y+(grid.ny+.5)*grid.dy, 0., -grid.dy))
    raster.SetProjection(crs.toWkt())
    raster.GetRasterBand(1).WriteArray(np.asarray(grid.values[::-1], dtype=np.float32))
    raster = None


class SceneTerrain:
    def __init__(self, settings, project, grid, name, dem_source, background_source, enabled=True,
                 *, reuse_settings=False, manual=False):
        self.settings = settings
        self.project = project
        self.grid = grid
        self.dem_source = dem_source
        self.background_source = background_source
        self.theme = name + ' · Terrain 3D'
        self.themes = project.mapThemeCollection()
        self.dem = None
        self.background = None
        self.ground_id = None
        self.initialized = False
        self.choice = self.terrain_choice()
        kind, raster_id, offset = self.choice
        self.keep_settings = reuse_settings and (
            (kind == 'flat' and (manual or offset != 0.))
            or (kind == 'dem' and raster_id is not None)
            or kind not in ('flat', 'dem')
        )
        self.received = None
        self.active = False
        self.enabled = enabled
        self.refresh = False
        self.dem_settings_class = QgsDemTerrainSettings


        provider = project.elevationProperties().terrainProvider()
        base = grid.values[0][0]
        self.legacy_flat = (QgsDemTerrainSettings is None and provider is not None
                            and provider.type() == 'flat'
                            and abs(base - provider.offset()) < .0001
                            and all(z == base for row in grid.values for z in row))
        self.supported = QgsDemTerrainSettings is not None or self.legacy_flat

    def terrain_choice(self):
        native = self.settings.terrainSettings()
        kind = native.type() if native is not None else 'flat'
        dem = terrain_dem(native)
        offset = native.elevationOffset() if native is not None and kind == 'flat' else 0.
        return kind, dem.id() if dem is not None else None, offset

    def observe_choice(self):
        choice = self.terrain_choice()
        if choice == self.choice:
            return False
        self.choice = choice
        self.keep_settings = True
        return True

    def dem_extent(self):
        dem = terrain_dem(self.settings.terrainSettings()) if self.active else None
        if dem is not None:
            transform = QgsCoordinateTransform(dem.crs(), self.settings.crs(), self.project)
            try:
                extent = transform.transformBoundingBox(dem.extent())
                if extent.isFinite():
                    return extent
            except QgsCsException:
                pass
        return None

    def use_circuit_dem(self):
        if self.dem_settings_class is None:
            return
        self.dem = self.dem_source()
        config = self.dem_settings_class()
        previous = self.settings.terrainSettings()
        if previous is not None:
            config.copyCommonProperties(previous)
        config.setLayer(self.dem)
        config.setResolution(min(128, max(32, 2**math.ceil(math.log2(max(self.grid.nx, self.grid.ny))))))
        self.choice = 'dem', self.dem.id(), 0.
        self.keep_settings = True
        self.settings.setTerrainSettings(config)

    def _initialize(self):
        if not self.keep_settings:
            self.use_circuit_dem()
        self.settings.setMapThemeCollection(self.themes)
        self.initialized = True

    def sync(self, rasters, ground, required):
        rasters = rasters if self.enabled else []
        if not self.supported or not (rasters or required):
            self.settings.setTerrainRenderingEnabled(False)
            self.active = False
            return False
        if not self.initialized:
            self._initialize()

        layers = rasters
        if not layers and ground is not None:
            if self.ground_id != ground.id() or self.refresh:
                self.background = self.background_source(ground)
                self.ground_id = ground.id()
            layers = [self.background]
        current = tuple(layer.id() for layer in layers)
        if self.received != current or self.refresh:
            root = self.project.layerTreeRoot()
            if root.hasCustomLayerOrder():
                order = root.customLayerOrder()
                missing = [layer for layer in layers if layer not in order]
                if missing:
                    root.setCustomLayerOrder([*order, *missing])
            records = [QgsMapThemeCollection.MapThemeLayerRecord(layer) for layer in layers]
            for record in records:
                record.isVisible = True
                record.usingCurrentStyle = False
            theme = QgsMapThemeCollection.MapThemeRecord()
            theme.setLayerRecords(records)
            if self.themes.hasMapTheme(self.theme):
                self.themes.update(self.theme, theme)
            else:
                self.themes.insert(self.theme, theme)
            self.settings.setTerrainMapTheme('')
            self.received = current
            self.refresh = False
        self.settings.setTerrainMapTheme(self.theme)
        self.settings.setTerrainRenderingEnabled(True)
        self.active = True
        return True

    def invalidate(self):
        self.refresh = True
