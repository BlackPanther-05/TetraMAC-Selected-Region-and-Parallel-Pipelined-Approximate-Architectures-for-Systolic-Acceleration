import sys
from pathlib import Path
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fp32_vectors import generate_pairs, corner_values

class FP32VectorTests(unittest.TestCase):
    def test_unique_reproducible_and_all_selected_corners(self):
        pairs = generate_pairs()
        self.assertEqual(len(pairs), 65536)
        self.assertEqual(len(set(pairs)), 65536)
        self.assertEqual(pairs, generate_pairs())
        corners = corner_values()
        self.assertTrue(set((a,b) for a in corners for b in corners).issubset(set(pairs)))
        for value in (0, 0x80000000, 1, 0x007fffff, 0x00800000, 0x3f800000,
                      0x7f7fffff, 0x7f800000, 0xff800000, 0x7fffffff):
            self.assertIn(value, corners)
        self.assertNotEqual(pairs, generate_pairs(seed=2027))
    def test_reject_incomplete_corner_budget(self):
        with self.assertRaises(ValueError):
            generate_pairs(100)

if __name__ == '__main__':
    unittest.main()
