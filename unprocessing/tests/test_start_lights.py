import unittest

from games.racing.start_lights import StartLights


class TestStartLights(unittest.TestCase):
    def test_cues_gate_the_start_and_play_once(self):
        lights = StartLights()
        step = 1/60
        self.assertIsNone(lights.advance(step))
        self.assertEqual(lights.advance(step, start=True), '1')
        for cue in ('2', '3', 'START !'):
            for _ in range(59):
                self.assertIsNone(lights.advance(step))
                self.assertFalse(lights.ready)
            self.assertEqual(lights.advance(step), cue)
        self.assertTrue(lights.ready)
        self.assertEqual(lights.cue, 'START !')
        for _ in range(59):
            self.assertIsNone(lights.advance(step))
        self.assertEqual(lights.advance(step), '')
        self.assertTrue(lights.ready)
        lights.reset()
        self.assertFalse(lights.ready)
        self.assertEqual(lights.cue, '')
        self.assertEqual(lights.advance(step, start=True), '1')
