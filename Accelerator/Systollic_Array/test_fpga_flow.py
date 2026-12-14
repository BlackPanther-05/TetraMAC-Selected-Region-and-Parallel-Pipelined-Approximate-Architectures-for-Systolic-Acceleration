#!/usr/bin/env python3
"""Test routed-flow plumbing using RTL replay; does not run Vivado P&R."""
import json,subprocess,tempfile,unittest
from unittest.mock import patch
from pathlib import Path
from systolic_fpga_support import ROOT,ACC,FPGA,DESIGNS,FORMATS,INPUTS,make_spec,wrapper,extract_cycles,gate_bench,finish_row,engine
from run_systolic_testbenches import digest

class FPGAFlowTests(unittest.TestCase):
 def test_exact_constraints_and_implementation_flow(self):
  for name in ['constraints/zcu106.xdc','tcl/implement.tcl','tcl/power.tcl','tcl/images.tcl']:
   self.assertEqual(digest(FPGA/name),digest(ACC/'MAC/FPGA'/name))
  self.assertEqual(digest(FPGA/'constraints/zcu106.xdc'),digest(ACC.parent/'Multiplier/FPGA/constraints/zcu106.xdc'))

 def test_prefix_must_contain_a_complete_matrix(self):
  s=make_spec('four-computation-pipeline',1,0)
  with tempfile.TemporaryDirectory() as tmp:
   with self.assertRaisesRegex(ValueError,'No complete matrix'):
    extract_cycles(s['vcd'],INPUTS,Path(tmp)/'inputs.hex',2)

 def test_energy_uses_completed_matrices_not_peak_lane_rate(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp);(p/'activity').mkdir()
   (p/'activity/activity_counts.tsv').write_text('offered_starts\t5\ncompleted_matrices\t2\n')
   (p/'power_metrics.json').write_text(json.dumps(dict(timescale='1 ps',duration_ticks=100000)))
   (p/'activity/routed.vcd').write_text('hash-test-vcd')
   (p/'activity/routed.saif').write_text('hash-test-saif')
   row=dict(fpga_status='passed',fpga_work_dir=str(p),fpga_dynamic_power_w=.01,fpga_period_ns=2)
   s=dict(n=2,size=1,pipelined=True,frame_cycles=9)
   finish_row(row,s)
   self.assertEqual(row['fpga_completed_useful_mac_updates'],16)
   self.assertAlmostEqual(row['fpga_dynamic_energy_pj_per_matrix'],500.)
   self.assertAlmostEqual(row['fpga_dynamic_energy_pj_per_mac_update'],62.5)
   self.assertEqual(row['fpga_frame_latency_ns'],22.)

 def test_commit_archives_then_updates_csv_then_removes_workspace(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp);work=p/'work/cfg/run';reports=p/'reports/cfg/run';work.mkdir(parents=True)
   (work/'power.rpt').write_text('power evidence')
   image=p/'images/result.png';image.parent.mkdir();image.write_bytes(b'image')
   csvfile=p/'comparison.csv'
   engine.update_comparison(csvfile,[dict(job='simulation',status='passed')],kind='simulation')
   row=dict(job='cfg/fpga/zcu106/without_dsp',status='fpga_passed',record_type='fpga',fpga_status='passed',
    fpga_work_dir=str(work),fpga_report_dir=str(reports),fpga_image=str(image),fpga_power_report=str(work/'power.rpt'))
   with patch.object(engine,'FPGA',p):engine.commit_and_cleanup(row,csvfile)
   self.assertFalse(work.exists());self.assertTrue((reports/'power.rpt').is_file())
   self.assertTrue((reports/'result.json').is_file());self.assertTrue(image.is_file())
   self.assertEqual(row['fpga_cleanup_status'],'deleted')
   self.assertIn('simulation',csvfile.read_text())

 def test_csv_failure_preserves_workspace(self):
  with tempfile.TemporaryDirectory() as tmp:
   p=Path(tmp);work=p/'work/cfg/run';work.mkdir(parents=True);(work/'diagnostic.log').write_text('keep me')
   row=dict(job='cfg/fpga/zcu106/without_dsp',fpga_status='failed',fpga_work_dir=str(work),fpga_report_dir=str(p/'reports/cfg'))
   with patch.object(engine,'FPGA',p),patch.object(engine,'update_comparison',side_effect=OSError('disk full')):
    with self.assertRaises(OSError):engine.commit_and_cleanup(row,p/'comparison.csv')
   self.assertTrue(work.exists());self.assertTrue((work/'diagnostic.log').is_file())

 def test_registered_replay_and_saif_conversion(self):
  cases=[(d,DESIGNS[d][3][0],fmt) for d in DESIGNS for fmt in range(5)]
  cases +=[('four-computation-pipeline',4,4),('four-regions',8,4)]
  for d,size,fmt in cases:
   with self.subTest(design=d,size=size,format=FORMATS[fmt]),tempfile.TemporaryDirectory() as tmp:
    p=Path(tmp);s=make_spec(d,size,fmt)
    m=extract_cycles(s['vcd'],INPUTS,p/'inputs.hex',10000)
    self.assertEqual(m['expected_matrices'],8)
    self.assertEqual(m['observed_period_ticks'],[1000])
    # Complete-frame cropping must never keep more than a requested prefix.
    clip=extract_cycles(s['vcd'],INPUTS,p/'clip/inputs.hex',max(2,m['vectors']-1))
    self.assertLess(clip['expected_matrices'],8)
    warmup=gate_bench(s,10.,m,p);(p/'fpga_top.v').write_text(wrapper(s))
    bench=p/'gate_tb.v'
    bench.write_text(bench.read_text().replace('module gate_tb;', 'module gate_tb;\ninitial begin $dumpfile("rtl_replay.vcd");$dumpvars(0,dut);end'))
    cmd=['iverilog','-g2012','-s','gate_tb','-o',str(p/'sim.vvp'),*[str(f) for f in s['sources']],str(p/'fpga_top.v'),str(bench)]
    cp=subprocess.run(cmd,capture_output=True,text=True);self.assertEqual(cp.returncode,0,cp.stderr)
    cp=subprocess.run(['vvp',str(p/'sim.vvp')],cwd=p,capture_output=True,text=True)
    self.assertEqual(cp.returncode,0,cp.stdout+cp.stderr)
    counts=dict(line.split('\t') for line in (p/'activity_counts.tsv').read_text().splitlines())
    self.assertEqual(int(counts['completed_matrices']),8)
    # One small case exercises the exact converter used by the real flow.
    # Larger cases test replay correctness without constructing huge SAIFs.
    if d=='four-computation-pipeline' and size==1 and fmt==0:
     activity=engine.vcd_to_saif(p/'rtl_replay.vcd',p/'rtl_replay.saif',warmup_ns=warmup)
     self.assertGreater(activity['known_transitions'],0)
     self.assertEqual(activity['unknown_time_pct'],0)
     self.assertGreater(activity['duration_ticks'],0)

if __name__=='__main__':unittest.main()
