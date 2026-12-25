import importlib.util
import math
import unittest
from pathlib import Path
p = Path(__file__).resolve().parents[1] / 'scripts' / 'framing.py'
spec = importlib.util.spec_from_file_location('framing', p)
framing = importlib.util.module_from_spec(spec)
spec.loader.exec_module(framing)

class FramingTest(unittest.TestCase):
    def test_fits_translated_boxes_at_multiple_scales_and_aspects(self):
        for scale in (0.001, 1, 1000):
            for aspect in (0.5, 1, 16/9):
                low = (10*scale, -4*scale, 2*scale)
                high = (14*scale, 2*scale, 8*scale)
                for direction in ((1,0,0), (1,1,1), (0,0,1)):
                    eye, target, up, near, far = framing.fit_camera(low, high, direction, aspect, 40)
                    forward = [(target[i]-eye[i]) for i in range(3)]
                    length = math.sqrt(sum(x*x for x in forward))
                    self.assertGreater(near, 0)
                    self.assertGreater(far, length)
                    self.assertGreater(length, 0)
                    self.assertLess(abs(sum(forward[i]*up[i] for i in range(3))/length), 0.99)
                    radius = 0.5 * math.sqrt(sum((high[i]-low[i])**2 for i in range(3)))
                    half = min(math.radians(40)/2, math.atan(math.tan(math.radians(40)/2)*aspect))
                    self.assertGreater(length * math.sin(half), radius)
    def test_empty_bounds_are_rejected(self):
        with self.assertRaises(ValueError):
            framing.fit_camera((0,0,0), (0,0,0), (1,1,1), 1, 40)

if __name__ == '__main__': unittest.main()
