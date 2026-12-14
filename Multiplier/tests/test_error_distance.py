import csv
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plot_error_distance import load_regions, bin_distribution, fit_beam


class ErrorDistanceTests(unittest.TestCase):
    def test_known_beam_angle(self):
        bins = [dict(distance_mid=x, samples=100, p05_error_pct=-x+.1,
                     p95_error_pct=x+.2) for x in (.1, .2, .3, .4)]
        result = fit_beam(bins)
        self.assertEqual(result['fit_status'], 'ok')
        self.assertAlmostEqual(result['angle_deg'], 90)
        self.assertAlmostEqual(result['lower_intercept'], .1)
        self.assertAlmostEqual(result['upper_intercept'], .2)
        self.assertLess(result['upper_rmse_pct'], 1e-12)
        self.assertEqual(fit_beam(bins[:2])['fit_status'], 'insufficient_bins')

    def test_single_tep_uses_midpoint(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'results.csv'
            path.write_text('x_bin,y_bin,f_approx_bin\n1000000,1000000,0000000100100000\n')
            groups = load_regions(path, 8, 'euclidean', 'single-tep')
            self.assertEqual(len(groups), 1)
            self.assertEqual(groups[0][0,4], 0)
            self.assertEqual(groups[0][0,5], 0)

    def test_centers_region_boundaries_and_signed_error(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'results.csv'
            with path.open('w', newline='') as stream:
                writer = csv.writer(stream)
                writer.writerow(['x_bin', 'y_bin', 'f_approx_bin'])
                for x, y, f in [(32,32,201), (32,96,279), (96,32,280), (96,96,392), (64,64,288)]:
                    writer.writerow([f'{x:07b}', f'{y:07b}', f'{f:016b}'])
            regions = load_regions(path, 8, 'euclidean')
            self.assertEqual([len(r) for r in regions], [1,1,1,2])
            self.assertEqual(regions[0][0,4], 0)
            self.assertAlmostEqual(regions[0][0,5], .5)
            self.assertLess(regions[1][0,5], 0)
            self.assertEqual(regions[2][0,5], 0)
            self.assertAlmostEqual(regions[3][1,4], 2**.5*.25)
            bins = bin_distribution(regions[3], 10, 2**.5*.25)
            self.assertEqual(sum(b['samples'] for b in bins), 2)
            self.assertEqual(bins[-1]['samples'], 1)


if __name__ == '__main__':
    unittest.main()
