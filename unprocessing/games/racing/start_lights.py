class StartLights:
    cues = ('1', '2', '3', 'START !')

    def __init__(self):
        self.reset()

    def reset(self):
        self.phase = -1
        self.remaining = 0.

    @property
    def ready(self):
        return self.phase >= len(self.cues)-1

    @property
    def cue(self):
        return self.cues[self.phase] if 0 <= self.phase < len(self.cues) else ''

    def advance(self, dt, start=False):
        if self.phase < 0:
            if not start:
                return None
            self.phase = 0
            self.remaining = 1.
            return self.cue
        if not self.cue:
            return None
        self.remaining -= dt
        if self.remaining > 1e-8:
            return None
        self.phase += 1
        self.remaining += 1.
        return self.cue
