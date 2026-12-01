from dataclasses import dataclass
import math

TOP_SPEED = 22.
TURBO_SPEED = 30.
RETURN_DELAY = .85
COLLISION_STEP = .25


@dataclass
class Kart:
    x: float
    y: float
    heading: float
    speed: float = 0.
    travel_heading: float = 0.


def angle_delta(source, target):
    return (target - source + math.pi) % math.tau - math.pi


class Race:
    lap_count = 3

    def __init__(self, track, best=0.):
        self.track = track
        self.best = best
        stations = (track.length/4, track.length/2, 3*track.length/4, track.length)
        self.gates = []
        for station in stations:
            x, y, angle = track.sample(station)
            self.gates.append((station, x, y, math.cos(angle), math.sin(angle)))
        self.reset()

    def reset(self):
        x, y, heading = self.track.sample(0.)
        self.kart = Kart(x, y, heading, travel_heading=heading)
        self.elapsed = self.lap_time = self.last_lap = 0.
        self.laps = self.sector = 0
        self.progress = self.last_s = self.checkpoint_progress = 0.
        self.steering = self.boost = 0.
        self.off_track = self.impact = self.recovery = 0.
        self.pad_lock = self.finished = self.started = False
        self.on_road = True
        self.on_course = True

    def respawn(self, automatic=False):
        self.progress = self.checkpoint_progress
        self.last_s = self.progress % self.track.length
        x, y, heading = self.track.sample(self.last_s)
        self.kart = Kart(x, y, heading, travel_heading=heading)
        self.boost = self.steering = 0.
        self.off_track = self.impact = 0.
        self.recovery = 1.15 if automatic else 0.
        self.pad_lock = False
        self.on_road = True
        self.on_course = True

    def step(self, dt, throttle, brake, steer, drift, road_query, pad_query, allowed=None, *, shoulder=None):
        if self.finished:
            return
        if throttle or brake:
            self.started = True
        if not self.started:
            return

        kart = self.kart
        self.elapsed += dt
        self.lap_time += dt
        self.impact = max(0., self.impact - dt)
        self.recovery = max(0., self.recovery - dt)
        self.on_road = road_query(kart.x, kart.y)
        on_pad = self.on_road and pad_query(kart.x, kart.y)
        if on_pad and not self.pad_lock and kart.speed > 2.:
            self.boost = 1.8
        self.pad_lock = on_pad
        self.boost = max(0., self.boost - dt)
        top_speed = (TURBO_SPEED if self.boost else TOP_SPEED) if self.on_road else 7.
        speed = kart.speed
        if brake:
            if speed > 0.:
                speed = max(0., speed - 27. * brake * dt)
            else:
                speed = max(-4., speed - 6. * brake * dt)
        elif throttle:
            acceleration = 17.5 if speed >= 0. else 21.
            speed += dt * (acceleration * throttle - .10 * max(0., speed))
        else:
            drag = (1.7 if self.on_road else 4.) + .045 * abs(speed)
            speed = math.copysign(max(0., abs(speed) - drag * dt), speed)
        if self.boost and speed > 0. and not brake:
            speed += 9.5 * dt
        if speed > top_speed:
            speed = min(speed, max(top_speed, kart.speed - (29. if not self.on_road else 7.) * dt))
        kart.speed = speed

        self.steering += (steer - self.steering) * -math.expm1(-15. * dt)
        steering_limit = 2.55 if drift else 2.09
        steer_strength = min(1., abs(speed) / 2.8)
        turn = self.steering * steering_limit * steer_strength
        heading = kart.heading + math.copysign(1., speed) * turn * dt
        kart.heading = (heading + math.pi) % math.tau - math.pi
        grip = 5.2 if drift else 13.
        kart.travel_heading += angle_delta(kart.travel_heading, kart.heading) * -math.expm1(-grip * dt)

        old_x, old_y = kart.x, kart.y
        next_x = old_x + math.cos(kart.travel_heading) * speed * dt
        next_y = old_y + math.sin(kart.travel_heading) * speed * dt
        self._move(kart, next_x, next_y, allowed)

        station, distance = self.track.nearest(kart.x, kart.y)
        self.on_road = road_query(kart.x, kart.y)
        self.on_course = self.on_road or (shoulder is not None and shoulder(kart.x, kart.y))
        self.off_track = 0. if self.on_course else self.off_track + dt
        if not self.on_course and (self.off_track >= RETURN_DELAY or distance > self.track.half_width + 4.):
            self.respawn(automatic=True)
            return
        delta = self.track.delta(self.last_s, station)
        if abs(delta) < 3.:
            self.progress += delta
        self.last_s = station

        if self.on_road and self._crossed_gate(old_x, old_y, kart.x, kart.y):
            self._advance_gate()

    def _move(self, kart, x, y, allowed):
        old_x, old_y = kart.x, kart.y
        dx, dy = x-old_x, y-old_y
        if allowed is None or (abs(dx) < 1e-8 and abs(dy) < 1e-8):
            kart.x, kart.y = x, y
            return
        steps = math.ceil(math.hypot(dx, dy) / COLLISION_STEP)
        for i in range(1, steps+1):
            x, y = old_x + dx*i/steps, old_y + dy*i/steps
            if not allowed(x, y):
                if abs(kart.speed) >= 1.:
                    self.impact = .45
                    kart.speed = -math.copysign(min(4., abs(kart.speed)*.23), kart.speed)
                else:
                    kart.speed = 0.
                return
            kart.x, kart.y = x, y

    def _crossed_gate(self, x0, y0, x1, y1):
        _, x, y, dx, dy = self.gates[self.sector]
        start = (x0 - x)*dx + (y0 - y)*dy
        end = (x1 - x)*dx + (y1 - y)*dy
        if not start < 0. <= end:
            return False
        fraction = -start / (end - start)
        lateral = -(x0 + fraction*(x1 - x0) - x)*dy + (y0 + fraction*(y1 - y0) - y)*dx
        return abs(lateral) <= self.track.half_width + .05

    def _advance_gate(self):
        station, *_ = self.gates[self.sector]
        self.checkpoint_progress = self.laps * self.track.length + station
        self.sector += 1
        if self.sector < len(self.gates):
            return
        self.sector = 0
        self.laps += 1
        self.last_lap = self.lap_time
        if not self.best or self.last_lap < self.best:
            self.best = self.last_lap
        self.lap_time = 0.
        if self.laps >= self.lap_count:
            self.finished = True
            self.kart.speed = 0.
