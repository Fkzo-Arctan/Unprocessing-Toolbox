from dataclasses import replace
from math import hypot

from qgis.core import Qgis, QgsVector3D
from qgis.PyQt import sip
from qgis.PyQt.QtGui import QMatrix4x4, QVector3D, QVector4D


class VehicleScene:
    def __init__(self, scene, settings, model):
        self.scene = scene
        self.settings = settings
        self.model = model
        self.anchor = model.anchor
        self.transform = None
        self.last_pose = None
        self.last_origin = None
        self.anchor_geometry = True
        self.compatibility = False
        self.visible = False
        self.local_chunk_bounds = Qgis.QGIS_VERSION_INT >= 40000

    @property
    def direct(self):
        return self.transform is not None and not sip.isdeleted(self.transform)

    @property
    def awaiting_rebind(self):
        return self.visible and self.transform is not None and sip.isdeleted(self.transform)

    def rebind(self):
        layer = self.model.layer
        layers = [item for item in self.settings.layers() if item != layer]
        self.detach()
        self.sync_layers(layers, True)

    def sync_layers(self, layers, visible):
        layer = self.model.layer
        already_attached = layer in self.settings.layers()
        if not visible:
            self.settings.setLayers(layers)
            self.visible = False
            self.transform = self.last_pose = None
            return
        if already_attached:
            self.visible = True
            self.settings.setLayers([*layers, layer])
            return

        self.transform = self.last_pose = None
        self.visible = True
        if not self.compatibility and not self.anchor_geometry:
            self.model.move_geometry(self.anchor)
            self.anchor_geometry = True
        before = None
        if not self.compatibility:
            self.settings.setLayers(layers)
            before = set(self.scene.children())
        self.settings.setLayers([*layers, layer])
        if before is not None:
            self._bind(before)
        self.last_origin = None

    def _bind(self, previous_children):
        new_entities = [
            child for child in self.scene.children()
            if child not in previous_children
            and child.metaObject().className() == 'QgsRuleBasedChunkedEntity'
        ]
        if len(new_entities) != 1:
            return

        transforms = []
        for child in new_entities[0].children():
            meta = child.metaObject()
            if meta.className() != 'Qt3DCore::QTransform':
                continue
            index = meta.indexOfProperty('matrix')
            if index >= 0 and meta.property(index).isWritable():
                transforms.append(child)
        if len(transforms) != 1:
            return
        value = transforms[0].property('matrix')
        if not isinstance(value, QMatrix4x4) or not value.isIdentity():
            return


        origin = self.settings.origin()
        axes = QMatrix4x4()
        zero = self.settings.mapToWorldCoordinates(origin).toVector3D()
        x, y, z = origin.x(), origin.y(), origin.z()
        for index, (dx, dy, dz) in enumerate(((1, 0, 0), (0, 1, 0), (0, 0, 1))):
            unit = self.settings.mapToWorldCoordinates(QgsVector3D(x+dx, y+dy, z+dz)).toVector3D() - zero
            axes.setColumn(index, QVector4D(unit, 0.))
        inverse, invertible = axes.inverted()
        if invertible:
            self.axes, self.inverse_axes = axes, inverse
            self.transform = transforms[0]

    def needs_update(self, pose):
        if not self.visible:
            return False
        origin = self.settings.origin()
        origin_key = origin.x(), origin.y(), origin.z()
        return pose != self.last_pose or (self.direct and origin_key != self.last_origin)

    def move(self, pose):
        if self.direct:
            if self.local_chunk_bounds and not self.near_anchor(pose):
                self.reanchor(pose)
                if self.direct and self._move_transform(pose):
                    self.last_pose = pose
                return 'rebuild'
            if self._move_transform(pose):
                self.last_pose = pose
                return 'direct'
            self.transform = None
            self.last_pose = None
            return None

        self.model.move_geometry(pose)
        self.anchor_geometry = pose == self.anchor
        self.model.layer.trigger3DUpdate()
        self.last_pose = pose
        return 'rebuild'

    def near_anchor(self, pose):
        anchor = self.anchor
        return hypot(pose.x-anchor.x, pose.y-anchor.y) <= 4.5 and abs(pose.z-anchor.z) <= 1.25

    def reanchor(self, pose):

        layer = self.model.layer
        layers = [item for item in self.settings.layers() if item != layer]
        self.detach()
        self.anchor = replace(pose, heading=0., pitch=0., roll=0.)
        self.model.move_geometry(self.anchor)
        self.anchor_geometry = True
        self.sync_layers(layers, True)

    def _move_transform(self, pose):
        settings = self.settings
        anchor = self.anchor
        anchor_in_world = settings.mapToWorldCoordinates(QgsVector3D(anchor.x, anchor.y, anchor.z))
        current_in_world = settings.mapToWorldCoordinates(QgsVector3D(pose.x, pose.y, pose.z))
        translation = QMatrix4x4()
        translation.translate(current_in_world.toVector3D())
        pivot = QMatrix4x4()
        pivot.translate(QVector3D(-anchor_in_world.x(), -anchor_in_world.y(), -anchor_in_world.z()))
        matrix = translation * self.axes * pose.rotation() * self.inverse_axes * pivot
        try:
            if not self.transform.setProperty('matrix', matrix):
                return False
        except RuntimeError:
            return False
        origin = settings.origin()
        self.last_origin = origin.x(), origin.y(), origin.z()
        return True

    def detach(self):
        self.visible = False
        self.transform = self.last_pose = None
        layer = self.model.layer
        self.settings.setLayers([item for item in self.settings.layers() if item != layer])
