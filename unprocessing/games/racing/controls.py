from qgis.PyQt.QtCore import Qt

K = Qt.Key
KEYS = {K.Key_Z: 'up', K.Key_W: 'up', K.Key_Up: 'up', K.Key_S: 'down', K.Key_Down: 'down',
        K.Key_Q: 'left', K.Key_A: 'left', K.Key_Left: 'left', K.Key_D: 'right', K.Key_Right: 'right',
        K.Key_Space: 'drift', K.Key_Escape: 'pause', K.Key_R: 'reset', K.Key_C: 'camera', K.Key_F: 'follow',
        K.Key_I: 'wireframe', K.Key_H: 'controls', K.Key_M: 'music'}
ALWAYS = ('pause', 'camera', 'follow', 'wireframe', 'controls', 'music')
COMMANDS = ('reset',)
