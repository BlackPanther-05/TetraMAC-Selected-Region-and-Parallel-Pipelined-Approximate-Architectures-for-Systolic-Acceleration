from pathlib import Path
import sys
import csv
import io
from contextlib import redirect_stdout
from unittest.mock import patch

import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run_testbenches as runner
from results_analysis import error_metrics, switching_metrics
from run_testbenches import artifact_paths, jobs


class AnalysisTests(unittest.TestCase):
    def test_available_cpus_uses_allocation(self):
        with patch.object(runner.os, 'process_cpu_count', return_value=3, create=True):
            self.assertEqual(runner.available_cpus(), 3)

    def test_decimal_errors_and_zero_reference(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'results.csv'
            path.write_text('Test,A,B,Acc_Result,Approx_Result,Error_Bias,Relative_Error\n'
                            '1,1,2,2,1,999,999\n2,0,1,0,1,999,999\n3,1,1,1,1,0,0\n4,1,1,1,x,0,0\n')
            result = error_metrics(path)
            self.assertEqual(result['samples'], 3)
            self.assertEqual(result['invalid_rows'], 1)
            self.assertAlmostEqual(result['mismatch_pct'], 200/3)
            self.assertEqual(result['mape_pct'], 25)
            self.assertEqual(result['zero_reference_errors'], 1)

    def test_binary_and_headerless(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'results.csv'
            path.write_text('level,x_bin,y_bin,f_approx_bin,f_exact_bin,abs_error_bin\n0,1,1,11,100,1\n')
            self.assertEqual(error_metrics(path)['mape_pct'], 25)
            path.write_text('0,1,1,4,3,1,999\n')
            self.assertEqual(error_metrics(path)['mape_pct'], 25)

    def test_switching_scope_alias_unknown_and_timescale(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'waves.vcd'
            path.write_text('''$timescale
 1 ns
$end
$scope module tb $end
$var wire 1 # bench $end
$scope module dut $end
$var wire 2 ! value $end
$var wire 2 ! alias $end
$upscope $end
$scope module golden $end
$var wire 8 " value $end
$upscope $end
$upscope $end
$enddefinitions $end
#0
bxx !
b0 "
0#
#1
b00 !
b11111111 "
1#
#2
b11 !
#3
b10 !
''')
            result = switching_metrics(path, 3)
            self.assertEqual(result['dut_bits'], 2)
            self.assertEqual(result['dut_bit_toggles'], 3)
            self.assertEqual(result['unknown_bit_changes'], 2)
            self.assertEqual(result['switching_factor'], .5)
            self.assertAlmostEqual(result['dut_toggle_rate_hz']/1e9, 1)

    def test_analyze_only_writes_report_and_terminal_table(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            bench = root/'bench.v'
            bench.write_text('$fopen("result.csv", "w"); $dumpfile("result.vcd");')
            (root/'result.csv').write_text('1,1,2,2,1,0,0\n')
            (root/'result.vcd').write_text(
                '$timescale 1ns $end\n$scope module tb $end\n'
                '$scope module dut $end\n$var wire 1 ! q $end\n'
                '$upscope $end\n$upscope $end\n$enddefinitions $end\n'
                '#0\n0!\n#1\n1!\n')
            job = ('base/Unsigned_int/synthetic', bench, [], 'tb', root, [], [])
            output = io.StringIO()
            with patch.object(runner, 'jobs', return_value=iter([job])), patch.object(
                    sys, 'argv', ['run_testbenches.py', '--analyze-only',
                                  '--analysis-dir', str(root/'analysis')]), redirect_stdout(output):
                self.assertEqual(runner.main(), 0)
            with (root/'analysis/comparison.csv').open() as stream:
                row = next(csv.DictReader(stream))
            self.assertEqual(row['status'], 'analyzed')
            self.assertEqual(float(row['mape_pct']), 50)
            self.assertEqual(float(row['switching_factor']), 1)
            self.assertIn('RESULTS COMPARISON', output.getvalue())

    def test_all_job_artifacts_are_unique_and_resolved(self):
        outputs = set()
        for job_id, bench, sources, top, cwd, params, plusargs in jobs():
            self.assertTrue(bench.is_file(), job_id)
            self.assertTrue(all(p.is_file() for p in sources), job_id)
            paths = artifact_paths(bench, cwd, plusargs)
            self.assertEqual(len(paths), 2, job_id)
            self.assertEqual({p.suffix for p in paths}, {'.csv', '.vcd'})
            for path in paths:
                self.assertNotIn(path, outputs, job_id)
                outputs.add(path)


if __name__ == '__main__':
    unittest.main()
