import csv
from pathlib import Path
import sys
import tempfile
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from comparison_store import update_comparison
from fpga_activity import extract_inputs, vcd_to_saif
from run_fpga_synthesis import describe, wrapper, jobs, tcl, read_metrics, supply_power

VCD='''$timescale 1 ps $end
$scope module gate_tb $end
$scope module dut $end
$var wire 2 ! A [1:0] $end
$var wire 1 " B $end
$var wire 2 ! alias [1:0] $end
$upscope $end
$upscope $end
$enddefinitions $end
#0
b00 !
0"
#5
b01 !
#10
1"
#15
b11 !
#20
'''

class FPGAFlowTests(unittest.TestCase):
    def test_replay_uses_actual_port_states(self):
        with tempfile.TemporaryDirectory() as d:
            v=Path(d)/'in.vcd';v.write_text(VCD)
            target=Path(d)/'inputs.hex'
            meta=extract_inputs(v,['A','B'],target)
            self.assertEqual(target.read_text().splitlines(),['0','2','3','7'])
            self.assertEqual(meta['source_scope'],'gate_tb/dut')
            self.assertEqual(meta['input_bits'],3)

    def test_saif_counts_aliases_and_excludes_warmup(self):
        with tempfile.TemporaryDirectory() as d:
            v=Path(d)/'in.vcd';v.write_text(VCD)
            target=Path(d)/'out.saif'
            meta=vcd_to_saif(v,target,warmup_ticks=5)
            text=target.read_text()
            self.assertIn('(DURATION 15)',text)
            self.assertIn(r'(A\[0\] (T0 0) (T1 15) (TX 0) (TC 0)',text)
            self.assertIn(r'(A\[1\] (T0 10) (T1 5) (TX 0) (TC 1)',text)
            self.assertIn('(B (T0 5) (T1 10) (TX 0) (TC 1)',text)
            self.assertEqual(meta['unknown_time_pct'],0)

    def test_only_real_physical_nets_contribute_unknown_time(self):
        with tempfile.TemporaryDirectory() as d:
            v=Path(d)/'in.vcd'
            v.write_text(VCD.replace('$upscope $end', '$var wire 1 # model_only $end\n$upscope $end',1))
            out=Path(d)/'out.saif'
            metadata=vcd_to_saif(v,out,allowed_nets={'A[0]','A[1]','B'})
            self.assertEqual(metadata['unknown_time_pct'],0)
            self.assertNotIn('model_only',out.read_text())
            self.assertEqual(metadata['physical_net_bits'],3)

    def test_csv_preserves_measurements_across_simulation_refreshes(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'comparison.csv'
            update_comparison(path,[dict(job='a',mape_pct=1)])
            update_comparison(path,[dict(job='a/fpga',source_job='a',record_type='fpga',fpga_luts=23)],'fpga')
            update_comparison(path,[dict(job='a',mape_pct=2)])
            with path.open() as f:rows=list(csv.DictReader(f))
            self.assertEqual(len(rows),2)
            self.assertEqual(rows[0]['mape_pct'],'2')
            self.assertEqual(rows[1]['fpga_luts'],'23')
            update_comparison(path,[dict(job='a/fpga',record_type='fpga',fpga_luts=24)],'fpga')
            with path.open() as f:rows=list(csv.DictReader(f))
            self.assertEqual(len(rows),2)
            self.assertEqual(rows[1]['fpga_luts'],'24')

    def test_wrappers_match_every_registered_testbench(self):
        for job in jobs():
            spec=describe(job);text=wrapper(spec)
            self.assertIn('always @(posedge clk)',text)
            self.assertIn('u_dut(',text)
            self.assertIn('input clk',text)
            for p in spec['ports']:self.assertIn(f'.{p}({p}_q)',text)
            if spec['design'].startswith(('proposed','four-regions','four-computation')):
                self.assertNotIn('Conf_Bit_Mask',text)
            else:
                self.assertIn('.Conf_Bit_Mask(',text)

    def test_filtered_mode_simulation_keeps_other_designs(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'comparison.csv'
            update_comparison(path,[dict(job='original',mape_pct=1),dict(job='high',mape_pct=2)])
            update_comparison(path,[dict(job='original/fpga',record_type='fpga',fpga_luts=99)],'fpga')
            update_comparison(path,[dict(job='low',mape_pct=3)])
            update_comparison(path,[dict(job='high',mape_pct=0)])
            with path.open() as stream:rows={r['job']:r for r in csv.DictReader(stream)}
            self.assertEqual(set(rows),{'original','high','low','original/fpga'})
            self.assertEqual(rows['original']['mape_pct'],'1')
            self.assertEqual(rows['high']['mape_pct'],'0')
            self.assertEqual(rows['original/fpga']['fpga_luts'],'99')

    def test_tcl_quoting_does_not_execute_paths(self):
        self.assertEqual(tcl('a[$x]"b'),'"a\\[\\$x\\]\\"b"')

    def test_supply_dynamic_preserves_sub_milliwatt_values(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'power.xml'
            p.write_text('<RptDoc><section title="Power Supply Summary"><table>'
                '<tablerow><tableheader contents="Source"/><tableheader contents="Voltage (V)"/>'
                '<tableheader contents="Dynamic (A)"/><tableheader contents="Static (A)"/></tablerow>'
                '<tablerow><tablecell contents="Vccint"/><tablecell contents="1.0"/>'
                '<tablecell contents="0.000451"/><tablecell contents="0.03"/></tablerow>'
                '</table></section></RptDoc>')
            values=supply_power(p)
            self.assertAlmostEqual(values['dynamic_w'],.000451)
            self.assertNotIn('total_w',values)

    def test_missing_constraint_checks_cannot_pass(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            p.joinpath('metrics.tsv').write_text('period_ns\t10\nwns_ns\t1\nwhs_ns\t1\ndatapath_delay_ns\t9\ncore_datapath_delay_ns\t9\ncore_wns_ns\t1\nluts\t1\nflip_flops\t1\ndsps\t0\nbrams\t0\ncarry_cells\t0\nunrouted_nets\t0\n')
            p.joinpath('timing_summary.rpt').write_text('WNS(ns) TNS(ns) x WHS(ns) x WPWS(ns)\n------------\n 1 0 0 10 1 0 0 10 1 0 0 10\n')
            with self.assertRaises(ValueError):read_metrics(p)

if __name__=='__main__':unittest.main()
