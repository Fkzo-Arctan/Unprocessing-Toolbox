from qgis.core import QgsVectorLayer, QgsVectorLayerTemporalContext


def temporal_filter(layer, interval):

    if interval is None or not isinstance(layer, QgsVectorLayer):
        return ''
    properties = layer.temporalProperties()
    if not properties.isActive():
        return ''
    if not properties.isVisibleInTemporalRange(interval):
        return None
    context = QgsVectorLayerTemporalContext()
    context.setLayer(layer)
    return properties.createFilterString(context, interval)


def intersect_filters(first, second):
    return f'({first}) AND ({second})' if first and second else first or second
