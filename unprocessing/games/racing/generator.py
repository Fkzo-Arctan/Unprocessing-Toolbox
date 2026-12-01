import math,random
from uuid import uuid4
from qgis.core import QgsGeometry,QgsPointXY,QgsCoordinateTransform
from ...core.crs_manager import LocalCRS
from ...core.terrain import Grid
from ...core.layers import polygons
from .profile import SHOULDER, bridge_spans, carriageway, terrain_cost
from .track import Track, CONTROL, smooth_closed

def bounds(g):
    r=g.boundingBox(); return r.xMinimum(),r.yMinimum(),r.xMaximum(),r.yMaximum()
def axis_geom(pts): return QgsGeometry.fromPolylineXY([QgsPointXY(*p) for p in pts])
def generate_track(boundary,width,seed,complexity,terrain=None):
    half=width/2; safe=boundary.buffer(-(half+SHOULDER+.55),8)
    if safe.isEmpty(): raise ValueError('Area too narrow for this track width.')
    x,y,X,Y=bounds(safe); cx=(x+X)/2; cy=(y+Y)/2
    rng=random.Random(seed)
    layouts = {
        'Simple': [(-70,-40),(0,-48),(70,-40),(75,25),(0,43),(-75,25)],
        'Technical': CONTROL,
        'Extreme': [(-70,-40),(-30,-20),(5,-47),(60,-43),(78,-8),(45,8),(68,36),(5,30),(-24,47),(-50,16),(-78,15)],
        'Winding': [(-76,-30),(-39,-45),(-6,-18),(32,-45),(73,-22),(60,14),(25,41),(-10,26),(-45,46),(-76,17)],
        'Hairpins': [(-78,-36),(-20,-45),(44,-43),(76,-28),(74,-5),(52,0),(-13,-9),(-28,14),(14,32),(74,26),(61,48),(-54,46),(-80,18)],
    }
    controls = rng.choice(list(layouts.values())) if complexity == 'Random' else layouts[complexity]
    controls=[(a+rng.uniform(-7,7),b+rng.uniform(-5,5)) for a,b in controls]
    def valid(pts):
        g=axis_geom(pts)
        if g.length()<max(45,width*10) or not g.isSimple(): return False
        road=g.buffer(half+1.,8)
        return road.isGeosValid() and boundary.contains(road) and road.area()>=g.length()*width*.83

    def candidate(scale, ox=0., oy=0.):
        points = smooth_closed([(cx+(ox+a*scale/170)*(X-x), cy+(oy+b*scale/110)*(Y-y))
                                for a, b in controls])
        return Track(points, half) if valid(points) else None

    def inset_track():

        parts=polygons(safe)
        for rings in sorted(parts,key=lambda p:QgsGeometry.fromPolygonXY(p).area(),reverse=True):
            g=QgsGeometry.fromPolygonXY(rings).simplify(max(1.,width*.15))
            for p in polygons(g):
                ring=[(v.x(),v.y()) for v in p[0]][:-1]
                for _ in range(2):
                    ring=[pt for a,b in zip(ring,ring[1:]+ring[:1]) for pt in ((.75*a[0]+.25*b[0],.75*a[1]+.25*b[1]),(.25*a[0]+.75*b[0],.25*a[1]+.75*b[1]))]
                if ring and valid(ring+[ring[0]]):
                    return Track(ring+[ring[0]],half)
        return None

    scales = (1., .88, .75, .63, .52, .42)
    centered = [candidate(scale) for scale in scales]
    original = next((track for track in centered if track is not None), None) or inset_track()
    if original is None:
        raise ValueError('Impossible de fermer un circuit dans cette emprise. Agrandis-la ou réduis la largeur.')
    if terrain is None:
        return original
    best = original
    score = terrain_cost(original, terrain)
    if score < .24:
        return best

    def compare(track):
        nonlocal best, score
        if track is None or track is original or track.length < .57 * original.length:
            return
        shortening = max(0., 1 - track.length/original.length)
        cost = terrain_cost(track, terrain) + shortening * 4
        if cost < score:
            best, score = track, cost

    for track in centered:
        compare(track)
    for scale in (.88, .75, .63, .52):
        offset = (1-scale) * .42
        for dx in (-offset, 0., offset):
            for dy in (-offset, 0., offset):
                if dx or dy:
                    compare(candidate(scale, dx, dy))
    return best

def prepare(project,boundary,source,path,width,seed,complexity,dem,band,step,flat,relief,trees,buildings,barriers):
    local=LocalCRS(project,boundary,source); boundary=local.boundary
    x,y,X,Y=bounds(boundary)
    if max(X-x,Y-y)>5000: raise ValueError('Prototype limit: selected area must be under 5 km wide/high.')
    if dem:
        transform=QgsCoordinateTransform(local.crs,dem.crs(),project); provider=dem.dataProvider()
        def sample(a,b):
            value,ok=provider.sample(transform.transform(QgsPointXY(a,b)),band)
            return value if ok else None
        source_name=dem.name()
    else:
        def sample(a,b):
            if not relief: return flat
            u=(a-x)/(X-x); v=(b-y)/(Y-y)
            return flat+relief*(.55*math.sin(2*math.pi*u)*math.cos(2*math.pi*v)+.25*math.sin(4*math.pi*v+u))
        source_name='Synthetic terrain' if relief else 'Flat terrain'
    grid=Grid.generate((x,y,X,Y),step,sample)
    base = grid.values[0][0]
    varied = any(abs(z-base) > 1e-6 for row in grid.values for z in row)
    track = generate_track(boundary, width, seed, complexity, grid if varied else None)
    data = dict(path=path,record_id=uuid4().hex,crs=local.crs,boundary=boundary,track=track,grid=grid,
                seed=seed,source=source_name,trees=trees,buildings=buildings,barriers=barriers,existing=False)
    if varied:
        corridor = axis_geom(track.points).buffer(track.half_width + SHOULDER, 8).intersection(boundary)
        deck, grade = carriageway(grid, corridor)
        spans = bridge_spans(track, grid, deck)
        data.update(design=3, deck=deck, spans=spans,
                    profile=dict(grade=grade, bridge_length=sum(length for _, length in spans),
                                 bridge_count=len(spans)))
    return data
