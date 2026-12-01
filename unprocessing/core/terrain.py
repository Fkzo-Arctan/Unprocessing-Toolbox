import math

class Grid:
    def __init__(self,x,y,dx,dy,values):
        self.x,self.y,self.dx,self.dy=x,y,dx,dy
        self.values=values; self.ny=len(values)-1; self.nx=len(values[0])-1
    @classmethod
    def generate(cls,bounds,step,sample):
        x,y,X,Y=bounds; nx=max(1,math.ceil((X-x)/step)); ny=max(1,math.ceil((Y-y)/step))
        scale=max(1.,math.sqrt(nx*ny/10000),nx/220,ny/220)
        nx=max(1,math.ceil(nx/scale)); ny=max(1,math.ceil(ny/scale))
        dx=(X-x)/nx; dy=(Y-y)/ny
        vals=[]
        for j in range(ny+1):
            row=[]
            for i in range(nx+1):
                z=sample(x+i*dx,y+j*dy)
                if z is None or not math.isfinite(z): raise ValueError(f'MNT: NoData / missing elevation near local XY {x+i*dx:.1f}, {y+j*dy:.1f}. Choose a fully covered area or flat terrain.')
                row.append(float(z))
            vals.append(row)
        return cls(x,y,dx,dy,vals)
    def dump(self): return dict(x=self.x,y=self.y,dx=self.dx,dy=self.dy,values=self.values)
    @classmethod
    def load(cls,data): return cls(**data)
    def height(self,x,y):
        u=max(0.,min(self.nx,(x-self.x)/self.dx)); v=max(0.,min(self.ny,(y-self.y)/self.dy))
        i=min(self.nx-1,int(u)); j=min(self.ny-1,int(v)); a=u-i; b=v-j
        z00,z10=self.values[j][i:i+2]; z01,z11=self.values[j+1][i:i+2]
        if a>=b: return z00+(z10-z00)*a+(z11-z10)*b
        return z00+(z11-z01)*a+(z01-z00)*b
    def triangles(self,i,j):
        x=self.x+i*self.dx; y=self.y+j*self.dy; X=x+self.dx; Y=y+self.dy
        return (((x,y),(X,y),(X,Y)),((x,y),(X,Y),(x,Y)))
    def indices(self,bounds):
        x,y,X,Y=bounds
        i0=max(0,math.floor((x-self.x)/self.dx)); i1=min(self.nx-1,math.floor((X-self.x)/self.dx))
        j0=max(0,math.floor((y-self.y)/self.dy)); j1=min(self.ny-1,math.floor((Y-self.y)/self.dy))
        for j in range(j0,j1+1):
            for i in range(i0,i1+1): yield i,j
