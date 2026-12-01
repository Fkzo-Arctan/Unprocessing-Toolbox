from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsGeometry, QgsPointXY

class LocalCRS:
    def __init__(self, project, boundary, source):
        if not project.crs().isValid() or not source.isValid(): raise ValueError('The selected area has no valid CRS.')
        self.project=project
        wgs=QgsCoordinateReferenceSystem('EPSG:4326')
        p=QgsCoordinateTransform(source,wgs,project).transform(boundary.centroid().asPoint())
        self.crs=QgsCoordinateReferenceSystem.fromProj(f'+proj=aeqd +lat_0={p.y():.12f} +lon_0={p.x():.12f} +datum=WGS84 +units=m +no_defs +type=crs')
        if not self.crs.isValid(): raise ValueError('Cannot construct a local metric CRS.')
        self.boundary=QgsGeometry(boundary)
        self.boundary.transform(QgsCoordinateTransform(source,self.crs,project))
        if not self.boundary.isGeosValid(): self.boundary=self.boundary.makeValid()
        if self.boundary.isEmpty() or self.boundary.area()<=0: raise ValueError('Invalid playing area.')
    def to_project(self,x,y):
        p=QgsCoordinateTransform(self.crs,self.project.crs(),self.project).transform(QgsPointXY(x,y))
        return p.x(),p.y()
