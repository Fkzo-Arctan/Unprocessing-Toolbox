import unittest
from core.terrain import Grid
from games.racing.track import Track
from games.racing.physics import Race

class TestGrid(unittest.TestCase):
    def test_exact_plane(self):
        f=lambda x,y: 130+2*x-3*y
        g=Grid.generate((-10,-20,20,20),3,f)
        for x,y in [(-10,-20),(20,20),(0,0),(2.3,-4.4),(19.9,19.7)]:
            self.assertAlmostEqual(g.height(x,y),f(x,y))
    def test_triangle_not_bilinear(self):
        g=Grid(0,0,1,1,[[0,0],[0,10]])
        self.assertAlmostEqual(g.height(.8,.2),2)
        self.assertAlmostEqual(g.height(.2,.8),2)
        self.assertAlmostEqual(g.height(.5,.5),5)
    def test_dump_load(self):
        g=Grid.generate((0,0,10,10),2,lambda x,y:x*y)
        h=Grid.load(g.dump())
        self.assertEqual(h.dump(),g.dump())
        self.assertEqual(h.height(4.5,2.4),g.height(4.5,2.4))
    def test_nodata(self):
        for bad in (None,float('nan'),float('inf')):
            with self.assertRaises(ValueError):Grid.generate((0,0,10,10),2,lambda x,y:bad)
    def test_cap(self):
        g=Grid.generate((0,0,5000,5000),.5,lambda x,y:0)
        self.assertLessEqual(g.nx*g.ny,10201)
    def test_indices(self):
        g=Grid.generate((0,0,10,10),2,lambda x,y:0)
        self.assertEqual(list(g.indices((2.1,4.1,3.8,5.9))),[(1,2)])
    def test_collision(self):
        r=Race(Track()); x,y=r.kart.x,r.kart.y
        for _ in range(60):r.step(1/60,1,0,0,False,lambda x,y:True,lambda x,y:False,lambda x,y:False)
        self.assertEqual((r.kart.x,r.kart.y),(x,y));self.assertEqual(r.kart.speed,0)
    def test_custom_track(self):
        t=Track([(0,0),(10,0),(10,10),(0,10),(0,0)],3)
        self.assertEqual(t.length,40);self.assertEqual(t.half_width,3);self.assertEqual(t.sample(5)[:2],(5,0))

if __name__=='__main__':unittest.main()
