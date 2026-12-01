import math, unittest
from games.racing.track import Track, mapxy, rotate_xy
from games.racing.physics import Kart, Race, RETURN_DELAY, TOP_SPEED, TURBO_SPEED

class TestGrandPrix(unittest.TestCase):
    def setUp(self):
        self.t=Track(); self.r=Race(self.t)
        self.road=lambda x,y:self.t.nearest(x,y)[1]<=5.5
        self.no_pad=lambda x,y:False
    def drive(self, seconds, throttle=1, brake=0, steer=0, drift=False, pad=None):
        for _ in range(round(seconds*60)):
            self.r.step(1/60,throttle,brake,steer,drift,self.road,pad or self.no_pad)
    def test_track_closed(self):
        self.assertEqual(self.t.points[0],self.t.points[-1]); self.assertGreater(self.t.length,350)
        for i in range(100):
            s=self.t.length*i/100; x,y,_=self.t.sample(s); n,d=self.t.nearest(x,y)
            self.assertLess(d,1e-8); self.assertAlmostEqual(self.t.delta(s,n),0.,places=6)
    def test_start_idle_acceleration_brake(self):
        self.drive(1,0); self.assertEqual(self.r.elapsed,0.)
        self.drive(.8); self.assertGreater(self.r.kart.speed,12.)
        self.drive(.4,0,1); self.assertLess(self.r.kart.speed,3.)
    def test_steering(self):
        self.drive(.4); a=self.r.kart.heading; self.drive(.3,steer=1)
        self.assertGreater(self.r.kart.heading,a)
    def test_turbo(self):
        self.drive(.6); self.drive(.1,pad=lambda x,y:True); self.assertGreater(self.r.boost,1.)
    def test_respawn(self):
        self.r.checkpoint_progress = self.t.length / 4
        self.r.progress = self.r.checkpoint_progress + 50
        self.r.respawn()
        self.assertAlmostEqual(self.t.nearest(self.r.kart.x, self.r.kart.y)[0], self.t.length / 4)
        self.assertAlmostEqual(self.r.progress, self.t.length / 4)
        self.assertEqual(self.r.kart.speed,0.)
    def test_three_laps_with_steering(self):
        for _ in range(60*220):
            k=self.r.kart; s,_=self.t.nearest(k.x,k.y); x,y,_=self.t.sample(s+7.)
            desired=math.atan2(y-k.y,x-k.x); err=(desired-k.heading+math.pi)%math.tau-math.pi
            steer=max(-1.,min(1.,err*2.7)); throttle=1 if k.speed<11 else 0
            self.r.step(1/60,throttle,0,steer,False,self.road,self.no_pad)
            if self.r.finished: break
        self.assertTrue(self.r.finished, f'progress {self.r.progress}, laps {self.r.laps}')
        self.assertEqual(self.r.laps,3); self.assertGreater(self.r.best,0.)
    def test_gate_requires_correct_direction_and_order(self):
        self.r.progress = self.t.length
        self.r.kart.x, self.r.kart.y, _ = self.t.sample(self.t.length-.1)
        self.r.kart.speed = 13
        self.drive(1/60)
        self.assertEqual(self.r.laps, 0)
        self.assertEqual(self.r.sector, 0)
        gate, x, y, dx, dy = self.r.gates[0]
        self.assertFalse(self.r._crossed_gate(x+dx, y+dy, x-dx, y-dy))
        self.assertFalse(self.r._crossed_gate(x-dx-20*dy, y-dy+20*dx, x+dx-20*dy, y+dy+20*dx))
        self.assertTrue(self.r._crossed_gate(x-dx, y-dy, x+dx, y+dy))

    def test_throttle_respects_speed_cap_and_coasting_stops(self):
        self.r.kart.speed = TOP_SPEED
        self.drive(1/60)
        self.assertLessEqual(self.r.kart.speed, TOP_SPEED)
        self.r.kart.speed = TOP_SPEED
        self.r.boost = 1.8
        self.drive(.5)
        self.assertEqual(self.r.kart.speed, TURBO_SPEED)
        self.r.kart.speed = .01
        self.drive(.1, throttle=0)
        self.assertEqual(self.r.kart.speed, 0.)

    def test_swept_collision_stops_the_kart_at_a_thin_obstacle(self):
        x, y, angle = self.t.sample(0.)
        self.r.kart = Kart(x, y, angle, TURBO_SPEED, angle)
        self.r.boost = 1.
        def wall(px, py):
            distance = (px-x)*math.cos(angle) + (py-y)*math.sin(angle)
            return not .18 <= distance <= .39

        self.r.step(1/60, 1, 0, 0, False, self.road, self.no_pad, wall)
        self.assertLess(math.hypot(self.r.kart.x-x, self.r.kart.y-y), .18)
        self.assertLess(self.r.kart.speed, 0.)
        self.assertGreater(self.r.impact, 0.)

    def test_return_from_the_grass_preserves_the_last_sector_and_time(self):
        self.r.started = True
        self.r.sector = 1
        self.r.checkpoint_progress = self.t.length/4
        x, y, angle = self.t.sample(self.t.length/4)
        self.r.kart = Kart(*rotate_xy(x, y, angle, 0., self.t.half_width+2), angle)
        parked = self.r.kart
        self.drive(RETURN_DELAY-.1, throttle=0)
        self.assertIs(self.r.kart, parked)
        self.drive(.2, throttle=0)
        self.assertIsNot(self.r.kart, parked)
        self.assertAlmostEqual(self.r.kart.x, x)
        self.assertAlmostEqual(self.r.kart.y, y)
        self.assertEqual(self.r.sector, 1)
        self.assertGreaterEqual(self.r.lap_time, RETURN_DELAY)
        self.assertGreater(self.r.recovery, 0.)

    def test_curbs_are_inside_the_recovery_boundary(self):
        self.r.started = True
        kart = self.r.kart
        for _ in range(90):
            self.r.step(1/60, 0, 0, 0, False, lambda *_: False, self.no_pad, shoulder=lambda *_: True)
        self.assertIs(self.r.kart, kart)
        self.assertFalse(self.r.on_road)
        self.assertEqual(self.r.off_track, 0.)

    def test_map_transform(self):
        self.assertEqual(mapxy(1,2),(1,2))
        x,y=rotate_xy(0,0,math.pi/2,1,0); self.assertAlmostEqual(x,0); self.assertAlmostEqual(y,1)
if __name__=='__main__':unittest.main()
