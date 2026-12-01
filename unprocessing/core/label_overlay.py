import math

from qgis.core import Qgis, QgsMapToPixel, QgsRectangle, QgsRenderContext, QgsTextRenderer, QgsVector3D
from qgis.PyQt import sip
from qgis.PyQt.QtCore import QEvent, QPoint, QRect, QRectF, Qt
from qgis.PyQt.QtGui import QBitmap, QImage, QPainter, QRegion, QVector4D, QWindow
from qgis.PyQt.QtWidgets import QWidget

from .scene_labels import TerrainHeights, label_layers, scene_anchors


def native_camera(canvas):

    scene = canvas.scene()
    group = scene.parent() if scene is not None else None
    root = group.parent() if group is not None else None
    if root is not None:
        return next((child for child in root.children() if child.inherits('Qt3DRender::QCamera')), None)
    return None


def project_anchor(settings, matrix, width, height, x, y, z):
    p = settings.mapToWorldCoordinates(QgsVector3D(x, y, z))
    p = matrix * QVector4D(p.x(), p.y(), p.z(), 1.)
    w = p.w()
    if w <= 0. or abs(p.x()) > w or abs(p.y()) > w or abs(p.z()) > w:
        return None
    return (p.x()/w + 1.) * width/2., (1. - p.y()/w) * height/2., p.z()/w


class LabelWindow(QWidget):
    def __init__(self, canvas):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowDoesNotAcceptFocus | Qt.WindowType.WindowTransparentForInput)
        self.canvas = canvas
        self.host = None
        self.active = True
        self.items = []
        self.masks = {}
        self.setObjectName('UnprocessingLabels3D')
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.winId()
        canvas.installEventFilter(self)

    def bind_host(self):
        host = self.canvas
        while isinstance(host.parent(), QWindow):
            host = host.parent()
        if host is self.host:
            return
        if self.host is not None and not sip.isdeleted(self.host) and self.host is not self.canvas:
            self.host.removeEventFilter(self)
        self.host = host
        self.active = True
        self.windowHandle().setTransientParent(host)
        if host is not self.canvas:
            host.installEventFilter(self)

    def place(self):
        if not self.items or sip.isdeleted(self.canvas) or not self.canvas.isVisible():
            self.hide()
            return
        self.bind_host()
        if not self.active:
            self.hide()
            return
        rect = QRect(self.canvas.mapToGlobal(QPoint()), self.canvas.size())
        if self.geometry() != rect:
            self.setGeometry(rect)
        self.show()

    def set_items(self, items):
        self.items = items
        if not items:
            self.hide()
            return
        region = QRegion()
        masks = {}
        for rect, image in items:
            key = image.cacheKey()
            mask = self.masks.get(key)
            if mask is None:
                alpha = image if image.size() == rect.size() else image.scaled(rect.size())
                mask = QRegion(QBitmap.fromImage(alpha.createAlphaMask()))
            masks[key] = mask
            region |= mask.translated(rect.topLeft())
        self.masks = masks
        self.setMask(region)
        self.place()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        for rect, image in self.items:
            painter.drawImage(rect.topLeft(), image)
        painter.end()

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind in (QEvent.Type.Move, QEvent.Type.Resize, QEvent.Type.Show):
            self.place()
        elif kind in (QEvent.Type.Hide, QEvent.Type.Close):
            self.hide()
        elif kind == QEvent.Type.WindowDeactivate and watched is self.host:
            self.active = False
            self.hide()
        elif kind == QEvent.Type.WindowActivate and watched is self.host:
            self.active = True
            self.place()
        return False

    def stop(self):
        for window in (self.canvas, self.host):
            if window is not None and not sip.isdeleted(window):
                window.removeEventFilter(self)
        self.hide()
        self.deleteLater()


class FloatingLabels:
    def __init__(self, canvas, project):
        self.canvas = canvas
        self.settings = canvas.mapSettings()
        self.controller = canvas.cameraController()
        self.project = project
        self.camera = native_camera(canvas)
        self.window = None
        self.sources = {}
        self.anchors = {}
        self.glyphs = {}
        self.zone = None
        self.unit_bucket = None
        self.pose = None
        self.terrain = None

    @property
    def supported(self):
        return self.camera is not None

    def sync(self, layers, filters, dirty, enabled):
        current = {layer.id(): (layer, filters.get(layer.id(), '')) for layer in label_layers(layers)} if enabled else {}
        changed = (set(current) ^ set(self.sources)) | (set(current) & dirty)
        changed.update(key for key, source in current.items() if self.sources.get(key) != source)
        self.sources = current
        if changed:
            for key in changed:
                self.anchors.pop(key, None)
            self.glyphs.clear()
            self.pose = None
        if not current and self.window is not None:
            self.window.set_items([])

    def invalidate(self):
        self.anchors.clear()
        self.glyphs.clear()
        self.terrain = None
        self.pose = None

    def render(self):
        if not self.sources or not self.supported or not self.canvas.isVisible():
            return
        width, height = self.canvas.width(), self.canvas.height()
        if min(width, height) < 1:
            return
        view = self.camera.property('viewMatrix')
        projection = self.camera.property('projectionMatrix')
        origin = self.settings.origin()
        pose = view, projection, origin, width, height, self.canvas.devicePixelRatio()
        if pose == self.pose:
            return
        self.pose = pose
        distance = self.controller.distance()
        orthographic = abs(projection.row(3).w()) > .5
        magnification = abs(projection.row(1).y()) * height
        if not math.isfinite(magnification) or magnification <= 0.:
            return
        unit = 2. * (1. if orthographic else distance) / magnification
        centre = self.controller.lookingAtMapPoint()
        x, y = centre.x(), centre.y()
        radius = max(160., distance * 3.)
        zone = QgsRectangle(x-radius, y-radius, x+radius, y+radius)
        unit_bucket = round(math.log2(max(1.e-6, unit)) * 6), self.canvas.devicePixelRatio()
        if (self.zone is None or not self.zone.contains(zone.buffered(-radius/3.))
                or self.unit_bucket != unit_bucket):
            self.zone = zone
            self.unit_bucket = unit_bucket
            self.anchors.clear()
            self.glyphs.clear()
        if self.terrain is None:
            self.terrain = TerrainHeights(self.settings, self.project)
        if self.window is None:
            self.window = LabelWindow(self.canvas)

        dpi = self.window.logicalDpiX()
        for key, (layer, expression) in self.sources.items():
            if key not in self.anchors:
                self.anchors[key] = scene_anchors(layer, expression, self.zone, self.settings.crs(),
                                                  self.project, self.terrain, unit*dpi/.0254)
        matrix = projection * view
        projected = []
        for anchors in self.anchors.values():
            for anchor in anchors:
                point = project_anchor(self.settings, matrix, width, height, anchor.x, anchor.y, anchor.top + .55)
                if point is not None:
                    projected.append((point[2], point[0], point[1], anchor))
        projected.sort(key=lambda item: (-item[3].priority, item[0]))

        visible = []
        occupied = QRegion()
        counts = {}
        viewport = QRect(0, 0, width, height)
        for _, px, py, anchor in projected:
            count = counts.get(anchor.rule, 0)
            if anchor.limit is not None and count >= anchor.limit:
                continue
            key = anchor.text, id(anchor.format)
            image = self.glyphs.get(key)
            if image is None:
                image = self.glyph(anchor, unit, dpi)
                self.glyphs[key] = image
            if image.isNull():
                continue
            dpr = image.devicePixelRatio()
            w, h = round(image.width()/dpr), round(image.height()/dpr)
            rect = QRect(round(px - w/2.), round(py - h + 3.), w, h)
            bounds = rect.adjusted(3, 3, -3, -3)
            if viewport.contains(rect) and (anchor.overlap or not occupied.intersects(bounds)):
                visible.append((rect, image))
                occupied |= QRegion(bounds)
                counts[anchor.rule] = count + 1
        self.window.set_items(visible[::-1])

    def glyph(self, anchor, unit, dpi):
        context = QgsRenderContext()
        context.setScaleFactor(dpi/25.4)
        context.setMapToPixel(QgsMapToPixel(unit))
        context.setRendererScale(unit*dpi/.0254)
        context.setUseAdvancedEffects(True)
        context.setTransformContext(self.project.transformContext())
        context.setPathResolver(self.project.pathResolver())
        lines = anchor.text.splitlines()
        fmt = anchor.format
        mode = Qgis.TextLayoutMode.Rectangle
        w = math.ceil(QgsTextRenderer.textWidth(context, fmt, lines))
        h = math.ceil(QgsTextRenderer.textHeight(context, fmt, lines, mode))
        if not (0 < w < self.canvas.width() and 0 < h < self.canvas.height()):
            return QImage()
        padding = 6
        dpr = self.window.devicePixelRatioF()
        image = QImage(math.ceil((w+padding*2)*dpr), math.ceil((h+padding*2)*dpr),
                       QImage.Format.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(dpr)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        context.setPainter(painter)
        QgsTextRenderer.drawText(QRectF(padding, padding, w, h), 0.,
                                 Qgis.TextHorizontalAlignment.Center, lines, context, fmt)
        painter.end()
        return image

    def stop(self):
        if self.window is not None:
            self.window.stop()
            self.window = None
        self.sources.clear()
        self.invalidate()
