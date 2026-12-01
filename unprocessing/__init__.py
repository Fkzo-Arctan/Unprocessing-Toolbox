def classFactory(iface):
    from .plugin import Unprocessing
    return Unprocessing(iface)
