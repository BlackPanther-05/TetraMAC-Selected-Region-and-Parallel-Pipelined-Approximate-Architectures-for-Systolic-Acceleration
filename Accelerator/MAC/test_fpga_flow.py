#!/usr/bin/env python3
"""Check FPGA-flow preparation/replay without launching Vivado."""
import importlib.util,json,subprocess,tempfile,unittest
from pathlib import Path
from mac_fpga_support import ROOT,INPUTS,extract_cycles,make_spec,wrapper,gate_bench,engine

class ReplayTests(unittest.TestCase):
    def test_clocked_extraction_preserves_identical_states_and_bubbles(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);v=p/'in.vcd'
            definitions='\n'.join(f'$var wire 1 {chr(66+i)} {name} $end' for i,name in enumerate(INPUTS))
            v.write_text('$timescale 1 ns $end\n$scope module tb $end\n$scope module dut $end\n$var wire 1 A clk $end\n'+definitions+'\n$upscope $end\n$upscope $end\n$enddefinitions $end\n#0\n0A\n'+''.join('0'+chr(66+i)+'\n' for i in range(len(INPUTS)))+'#5\n1A\n#10\n0A\n#15\n1A\n#20\n0A\n1C\n#25\n1A\n#30\n0A\n')
            m=extract_cycles(v,INPUTS,p/'inputs.hex',100)
            words=(p/'inputs.hex').read_text().splitlines()
            self.assertEqual(m['vectors'],3);self.assertEqual(words[0],words[1]);self.assertNotEqual(words[1],words[2])
            self.assertEqual(m['observed_period_ticks'],[10])

    def test_energy_uses_completed_work_and_saif_duration(self):
        location=importlib.util.spec_from_file_location('_mac_fpga_cli',ROOT/'run_fpga_synthesis.py')
        cli=importlib.util.module_from_spec(location);location.loader.exec_module(cli)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);(p/'activity').mkdir()
            (p/'activity/activity_counts.tsv').write_text('accepted\t24\ncompleted\t20\n')
            (p/'power_metrics.json').write_text(json.dumps(dict(timescale='1 ps',duration_ticks=100000)))
            row=dict(fpga_status='passed',fpga_work_dir=str(p),fpga_dynamic_power_w=.01,
                     fpga_period_ns=2,fpga_peak_products_per_second=2e9)
            cli.finish_row(row)
            self.assertAlmostEqual(row['fpga_dynamic_energy_pj_per_mac_update'],50.)
            self.assertAlmostEqual(row['fpga_measured_mac_updates_per_second'],2e8)
            self.assertEqual(row['fpga_activity_accepted_tokens'],24)
            self.assertEqual(row['fpga_dynamic_energy_pj_per_product'],50.)

    def test_all_specializations_and_registered_replay(self):
        for design in ['proposed','four-regions','four-computation','four-computation-pipeline']:
            for fmt in [0,4]:
                with self.subTest(design=design,fmt=fmt),tempfile.TemporaryDirectory() as tmp:
                    p=Path(tmp);s=make_spec(design,fmt,1);lanes=s['lanes'];width=s['width']
                    widths={name:s['widths'][name] for name in INPUTS}
                    rows=[];accepted=0
                    for i in range(24):
                        iv=((1<<lanes)-1) if i%3 else 0;accepted+=iv.bit_count()
                        aa=sum((0x3f800000 if fmt==4 else i)<<(lane*width) for lane in range(lanes))
                        bb=sum((0x40000000 if fmt==4 else 3)<<(lane*width) for lane in range(lanes))
                        rows.append(dict(rst=0,in_valid=iv,clear=(1<<lanes)-1,last=iv,A=aa,B=bb,partial_sum=0))
                    with (p/'inputs.hex').open('w') as f:
                        for row in rows:
                            word=0
                            for name in INPUTS:word=(word<<widths[name])|row[name]
                            f.write(f'{word:x}\n')
                    metadata=dict(vectors=len(rows),widths=widths)
                    warmup=gate_bench(s,10.,metadata,p)
                    (p/'fpga_top.v').write_text(wrapper(s))
                    bench=p/'gate_tb.v'
                    bench.write_text(bench.read_text().replace('module gate_tb;','module gate_tb;\ninitial begin $dumpfile("replay.vcd");$dumpvars(1,dut);end'))
                    command=['iverilog','-g2012','-s','gate_tb','-o',str(p/'sim.vvp'),*map(str,s['sources']),str(p/'fpga_top.v'),str(bench)]
                    subprocess.run(command,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                    subprocess.run(['vvp',str(p/'sim.vvp')],cwd=p,check=True,stdout=subprocess.PIPE)
                    counts=dict(line.split('\t') for line in (p/'activity_counts.tsv').read_text().splitlines())
                    self.assertEqual(int(counts['completed']),accepted)
                    # Same converter used in the actual post-route flow. This
                    # RTL test verifies plumbing only, not routed annotation.
                    result=engine.vcd_to_saif(p/'replay.vcd',p/'replay.saif',warmup_ns=warmup)
                    self.assertGreater(result['known_transitions'],0)
                    self.assertEqual(result['unknown_time_pct'],0)
                    self.assertGreater(result['duration_ticks'],0)

if __name__=='__main__':unittest.main()
