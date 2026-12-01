import math
from bisect import bisect_right

CONTROL = [(-68,-38),(-8,-48),(55,-40),(78,-12),(60,25),(22,18),(-1,43),(-48,46),(-79,13)]
HALF_WIDTH = 5.5

def smooth_closed(points, subdivisions=12):
    out=[]
    for i,p1 in enumerate(points):
        p0,p2,p3 = points[i-1],points[(i+1)%len(points)],points[(i+2)%len(points)]
        for j in range(subdivisions):
            t=j/subdivisions
            out.append(tuple(.5*((2*b)+(-a+c)*t+(2*a-5*b+4*c-d)*t*t+(-a+3*b-3*c+d)*t*t*t) for a,b,c,d in zip(p0,p1,p2,p3)))
    return out+[out[0]]

class Track:
    def __init__(self,points=None,half_width=HALF_WIDTH):
        self.points=list(points) if points is not None else smooth_closed(CONTROL)
        self.half_width=half_width
        if len(self.points)<4 or self.points[0]!=self.points[-1]: raise ValueError("Closed track required")
        self.points=[p for i,p in enumerate(self.points) if i==0 or p!=self.points[i-1]]
        if len(self.points)<4: raise ValueError("Invalid circuit geometry")
        self.cumulative=[0.0]
        for a,b in zip(self.points,self.points[1:]):
            self.cumulative.append(self.cumulative[-1]+math.dist(a,b))
        self.length=self.cumulative[-1]
        self.boosts=[self.length*.17,self.length*.66]
    def sample(self,s):
        s%=self.length
        i=min(len(self.points)-2,bisect_right(self.cumulative,s)-1)
        a,b=self.points[i:i+2]
        f=(s-self.cumulative[i])/(self.cumulative[i+1]-self.cumulative[i])
        return a[0]+(b[0]-a[0])*f,a[1]+(b[1]-a[1])*f,math.atan2(b[1]-a[1],b[0]-a[0])
    def nearest(self,x,y):
        best=(float('inf'),0.)
        for i,(a,b) in enumerate(zip(self.points,self.points[1:])):
            dx,dy=b[0]-a[0],b[1]-a[1]
            ll=dx*dx+dy*dy
            t=max(0.,min(1.,((x-a[0])*dx+(y-a[1])*dy)/ll))
            d=(x-a[0]-t*dx)**2+(y-a[1]-t*dy)**2
            if d<best[0]: best=(d,self.cumulative[i]+math.sqrt(ll)*t)
        return best[1]%self.length,math.sqrt(best[0])
    def delta(self,a,b):
        return (b-a+self.length/2)%self.length-self.length/2

def mapxy(x,y):
    return x,y

def rotate_xy(x,y,heading,local_x,local_y):
    c,s=math.cos(heading),math.sin(heading)
    return x+c*local_x-s*local_y,y+s*local_x+c*local_y
