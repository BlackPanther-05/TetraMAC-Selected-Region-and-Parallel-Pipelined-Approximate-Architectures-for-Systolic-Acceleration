"""Inventory/config/report tests; no physical implementation or GDS claims."""
import csv
import importlib.util
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import asap7_flow as flow


class FlowTests(unittest.TestCase):
    def test_inventory_has_all_existing_configurations(self):
        self.assertEqual(len(flow.discover('multiplier')), 50)
        self.assertEqual(len(flow.discover('mac')), 40)
        jobs = flow.discover('systems')
        self.assertEqual(len(jobs), 181)
        for kind in ('array', 'stream', 'accelerator', 'soc'):
            self.assertEqual(sum(j.kind == kind for j in jobs), 45)
        self.assertEqual(sum(j.kind == 'riscv' for j in jobs), 1)
        for group in ('multiplier', 'mac', 'systems'):
            jobs = flow.discover(group)
            self.assertEqual(len(jobs), len({j.name for j in jobs}))
            self.assertTrue(all(Path(p).is_file() for j in jobs for p in j.sources))

    def test_clock_detection_and_ps_conversion(self):
        jobs = {j.name: j for j in flow.discover('multiplier')}
        self.assertFalse(jobs['RTL_base_Unsigned_int'].clocked)
        self.assertTrue(jobs['RTL_proposed_Approx_t_prallel_four_computation_pipeline_Unsigned_int'].clocked)
        self.assertIn('-period 1000 [get_ports clk]', flow.sdc_text(1, True))
        self.assertIn('-period 1000 \n', flow.sdc_text(1, False))
        self.assertIn('set_input_delay 100 ', flow.sdc_text(1, True))
        self.assertIn('-period 500 ', flow.sdc_text(.5, True))
        self.assertNotIn('foreach_in_collection', flow.sdc_text(1, True))

    def test_onchip_uncertainty_does_not_grow_with_period(self):
        text = flow.sdc_text(5, True, .02, .02, .02)
        self.assertIn('set_input_delay 100 ', text)
        self.assertIn('set_clock_uncertainty -setup 20 ', text)
        self.assertIn('set_clock_uncertainty -hold 20 ', text)
        self.assertNotIn('false_path', text)

    def test_quad_array_keeps_independent_pipeline_flags(self):
        job = next(j for j in flow.discover('systems') if j.name == 'array_four-computation-pipeline_1x1_fp32')
        self.assertEqual(job.parameters, dict(FORMAT=4, SIZE=1, TILE=2))
        self.assertEqual(job.defines, ['MAC_QUAD', 'MAC_PIPE'])
        cpu = flow.discover('systems')[0]
        self.assertEqual(cpu.parameters['ENABLE_MUL'], 0)

    def test_non_fp32_system_inventory_includes_stream_adapter(self):
        jobs = [j for j in flow.discover('systems')
                if j.kind in ('accelerator', 'soc') and j.parameters['FORMAT'] < 4]
        self.assertEqual(len(jobs), 72)
        for job in jobs:
            self.assertTrue(any(Path(source).name == 'accelerator_stream_array.v'
                                for source in job.sources), job.name)

    def test_activity_requires_unique_scope_and_preserves_timestamps(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'test.vcd'
            content = '$timescale 1ps $end\n$scope module tb $end\n$scope module dut $end\n$upscope $end\n$upscope $end\n$enddefinitions $end\n#1000\n'
            path.write_text(content)
            self.assertEqual(flow.vcd_scope(path), 'tb/dut')
            job = flow.Job('a', 'multiplier', 'a', [], vcd=str(path))
            activity = flow.activity_for(job, {})
            self.assertEqual(activity['sha256'], flow.digest(path))
            self.assertIn('read_vcd -scope {tb/dut}', flow.final_report_tcl(activity))
            self.assertEqual(path.read_text(), content)
            self.assertNotIn('read_vcd ', flow.final_report_tcl(None))

    def test_collect_reports_has_explicit_units_and_negative_slack(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            report = folder / 'work/reports/asap7/a/base'
            logs = folder / 'work/logs/asap7/a/base'
            results = folder / 'work/results/asap7/a/base'
            for path in (report, logs, results):
                path.mkdir(parents=True)
            (report / 'asap7_wns.rpt').write_text('worst slack -25.00\n')
            (report / 'asap7_hold_wns.rpt').write_text('worst slack 4.00\n')
            (report / 'asap7_tns.rpt').write_text('tns -100.00\n')
            (report / 'asap7_power.rpt').write_text('Total 1.0e-4 2.0e-4 3.0e-6 3.03e-4 100.0%\n')
            (logs / '6_report.json').write_text(json.dumps({'finish__design__instance__area': 42}))
            (results / '6_final.gds').write_bytes(b'test artifact')
            row = flow.collect(folder, flow.Job('a', 'mac', 'a', []))
            self.assertAlmostEqual(row['setup_wns_ns'], -.025)
            self.assertFalse(row['timing_met'])
            self.assertAlmostEqual(row['dynamic_power_w'], .0003)
            self.assertEqual(row['cell_area_um2'], 42)
            self.assertTrue(row['gds_exists'])
            # Current OpenSTA includes max/min and may print signed exponents.
            (report / 'asap7_wns.rpt').write_text('worst slack max -1371.31\n')
            (report / 'asap7_hold_wns.rpt').write_text('worst slack min 1.0e-2\n')
            row = flow.collect(folder, flow.Job('a', 'mac', 'a', []))
            self.assertAlmostEqual(row['setup_wns_ns'], -1.37131)
            self.assertAlmostEqual(row['hold_wns_ns'], .00001)
            self.assertFalse(row['timing_met'])


    def test_csv_keeps_other_jobs_and_replaces_same_job(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / 'comparison.csv'
            flow.update_csv(path, dict(job='a', status='FAILED'))
            flow.update_csv(path, dict(job='b', status='completed'))
            flow.update_csv(path, dict(job='a', status='prepared', config='test.mk'))
            with path.open() as stream:
                rows = list(csv.DictReader(stream))
            self.assertEqual(len(rows), 2)
            self.assertEqual(next(r for r in rows if r['job'] == 'a')['status'], 'prepared')

    @unittest.skipUnless(shutil.which('yosys'), 'Yosys required')
    def test_real_parameter_elaboration_of_system_variants(self):
        names = ('picorv32_rv32i', 'array_four-computation-pipeline_1x1_fp32',
                 'accelerator_four-regions_2x2_unsigned', 'soc_proposed_2x2_unsigned')
        args = SimpleNamespace(yosys='yosys', clock_period_ns=1., corner='TC', utilization=35,
                               place_density=.60, threads=2, ram_words=4096,
                               setup_margin_ns=.02, hold_margin_ns=.01)
        jobs = {j.name: j for j in flow.discover('systems')}
        with tempfile.TemporaryDirectory() as temporary:
            for name in names:
                with self.subTest(job=name):
                    directory = Path(temporary) / name
                    config = flow.prepare(jobs[name], args, directory)
                    self.assertTrue(config.is_file())
                    self.assertIn("export SETUP_SLACK_MARGIN = 20\n", config.read_text())
                    self.assertIn("export HOLD_SLACK_MARGIN = 10\n", config.read_text())
                    rtl = directory / 'inputs' / (jobs[name].top + '.v')
                    log = directory / 'reread.log'
                    # Ensure the emitted portable source can be re-read by the
                    # same frontend used for ORFS mapping, not just by Icarus.
                    script = f'read_verilog {flow.yosys_quote(rtl)}; hierarchy -check -top {jobs[name].top}; proc; check -assert'
                    flow.run_command(['yosys', '-Q', '-T', '-p', script], log)


if __name__ == '__main__':
    unittest.main()
