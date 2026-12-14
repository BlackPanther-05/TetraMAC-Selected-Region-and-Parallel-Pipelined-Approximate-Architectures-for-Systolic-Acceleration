"""Power-mode arithmetic, enabled-cycle scoreboarding and FPGA interfaces."""
from pathlib import Path
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from run_testbenches import jobs,artifact_paths,COMMON
from run_fpga_synthesis import describe,wrapper,gate_bench
from parallel_four_support import convert_and_validate,validate_core,expected_bits,core_product


@unittest.skipUnless(shutil.which('iverilog') and shutil.which('vvp'),'Icarus required')
class PowerModeTests(unittest.TestCase):
    def test_both_modes_canonical_streams_and_independent_bubbles(self):
        selected=[j for j in jobs() if '-power-' in j[0]]
        self.assertEqual(len(selected),14)
        with tempfile.TemporaryDirectory() as directory:
            temp=Path(directory)
            values=[0,0x80000000,1,0x007fffff,0x00800000,0x3f800000,0x3fa00000,0x3fc00000,
                    0x3fe00000,0x3fffffff,0x7f7fffff,0x7f800000,0xff800000,0x7fc00000,0xbf800000,0x40000000]
            vectors=temp/'vectors.hex'
            vectors.write_text(''.join(f'{values[i%16]:08x}{values[(i*7+i//16)%16]:08x}\n' for i in range(64)))
            for job in selected:
                jid,bench,sources,top,_,_,_=job
                paths=artifact_paths(bench,ROOT,[])
                for path in paths:(temp/path.relative_to(ROOT)).parent.mkdir(parents=True,exist_ok=True)
                result=subprocess.run(['iverilog','-g2012','-s',top,f'-P{top}.NUM_CASES=64',f'-P{top}.NUM_RAND=256',
                    '-o',str(temp/'sim'),*map(str,sources),str(bench)],capture_output=True,text=True)
                self.assertEqual(result.returncode,0,jid+result.stderr)
                result=subprocess.run(['vvp',str(temp/'sim'),f'+fp32_vectors={vectors}'],cwd=temp,capture_output=True,text=True,timeout=30)
                self.assertEqual(result.returncode,0,jid+result.stdout+result.stderr)
                self.assertIn('PIPELINE PASS',result.stdout)
                path=next(temp/p.relative_to(ROOT) for p in paths if p.suffix=='.csv')
                info=validate_core(path,int(jid.split('/')[1][1:])) if '-core/' in jid else convert_and_validate(path,bench.parent.name)
                self.assertEqual(info['model_mismatches'],0,jid)

    def test_mode_changes_reset_and_inactive_internal_state_hold(self):
        rng=random.Random(2026)
        sources=sorted((ROOT/'RTL_proposed_Approx_t_parallel_four_computation_pipeline_power_modes').glob('*.v'))
        with tempfile.TemporaryDirectory() as directory:
            temp=Path(directory)
            # All formats/widths exercise arbitrary runtime mode transitions and reset.
            unique=[j for j in jobs() if j[0].startswith('four-computation-pipeline-power-high')]
            for job in unique:
                spec=describe(job);core=spec['format']=='core';ib=spec['input_width'];ob=spec['output_width']
                pa,pb,pr=('x','y','f') if core else ('A','B','R')
                ports=['.clk(clk)','.rst(rst)','.low_power_mode(lp)']
                for i in range(4):ports += [f'.{pa}{i}(a[{i}])',f'.{pb}{i}(b[{i}])',f'.{pr}{i}(r[{i}])',
                    f'.in_valid{i}(iv[{i}])',f'.out_valid{i}(ov[{i}])',f'.in_ready{i}(ready[{i}])']
                phase=0;queues=[[None]*4 for _ in range(4)];body=[]
                for cycle in range(100):
                    reset=cycle in (0,1,39,72)
                    low=(cycle//7)%2
                    mask=0 if reset else 15 if not low else 12 if phase else 3
                    body += ['@(negedge clk);',f"rst=1'b{int(reset)};lp=1'b{low};iv=4'b{rng.randrange(16):04b};"]
                    pairs=[]
                    for i in range(4):
                        a,b=rng.randrange(1<<ib),rng.randrange(1<<ib)
                        pairs.append((a,b));body.append(f"a[{i}]={ib}'h{a:x};b[{i}]={ib}'h{b:x};")
                    body += ['#1;',f"if(ready!==4'b{mask:04b}) $fatal(1,\"schedule\");"]
                    # Capture internal register state before the edge, then verify that
                    # inactive pipelines retain it. Output valid is deliberately a pulse.
                    if core:
                        for i in range(4):
                            h=f'dut.lane{i}.normalized.arithmetic'
                            expression='{'+','.join(h+'.'+s for s in ('qx1','qy1','base1','base2','sub1','sub2','p2','product','v1','v2','out_valid'))+'}'
                            body.append(f'held[{i}]={expression};')
                    body.append('@(posedge clk);#1;')
                    for i in range(4):
                        if reset:queues[i]=[None]*4;expected=None
                        elif mask&(1<<i):
                            # Match the emitted literal iv from this cycle.
                            iv_literal=next(s for s in reversed(body) if 'iv=4\'b' in s).split("iv=4'b")[1][:4]
                            a,b=pairs[i]
                            value=core_product(a,b,spec['width'],i) if core else expected_bits(a,b,spec['format'],i)
                            queues[i]=[value if int(iv_literal,2)&(1<<i) else None]+queues[i][:3]
                            expected=queues[i][3]
                        else:expected=None
                        body.append(f"if(ov[{i}]!==1'b{int(expected is not None)}) $fatal(1,\"valid/reset/duplicate\");")
                        if expected is not None:body.append(f"if(r[{i}]!=={ob}'h{expected:x}) $fatal(1,\"arithmetic/tag alignment\");")
                        if core and not reset and not mask&(1<<i):
                            h=f'dut.lane{i}.normalized.arithmetic'
                            expression='{'+','.join(h+'.'+s for s in ('qx1','qy1','base1','base2','sub1','sub2','p2','product','v1','v2','out_valid'))+'}'
                            body.append(f'if(held[{i}]!=={expression}) $fatal(1,"inactive pipeline state switched");')
                    phase=0 if reset or not low else 1-phase
                text=f"module power_tb;reg clk=0;always #5 clk=~clk;reg rst=1,lp=0;reg [3:0] iv=0;wire [3:0] ov,ready;reg [{ib-1}:0] a[0:3],b[0:3];wire [{ob-1}:0] r[0:3];reg [1023:0] held[0:3];"
                text+=spec['module']+(f" #(.WIDTH({spec['width']}))" if core else '')+' dut('+','.join(ports)+');initial begin '+''.join(body)+'$finish;end endmodule'
                (temp/'tb.v').write_text(text)
                result=subprocess.run(['iverilog','-g2012','-s','power_tb','-o',str(temp/'sim'),*map(str,sources),str(temp/'tb.v')],capture_output=True,text=True)
                self.assertEqual(result.returncode,0,result.stderr)
                result=subprocess.run(['vvp',str(temp/'sim')],capture_output=True,text=True,timeout=10)
                self.assertEqual(result.returncode,0,spec['job']+result.stdout+result.stderr)

    def test_fpga_wrappers_and_mode_specific_energy_denominators(self):
        with tempfile.TemporaryDirectory() as directory:
            temp=Path(directory)
            for job in jobs():
                if '-power-' not in job[0]:continue
                spec=describe(job);text=wrapper(spec)
                low=spec['power_mode']=='low'
                self.assertEqual(spec['lanes'],4)
                self.assertEqual(spec['products_per_cycle'],2 if low else 4)
                self.assertIn('.low_power_mode(low_power_mode_q)',text)
                self.assertIn('input low_power_mode',text)
                gate_bench(spec,5,dict(vectors=2),temp)
                self.assertIn(f"reg low_power_mode=1'b{int(low)}",(temp/'gate_tb.v').read_text())
                # Identical RTL and wrapper for high/low; only replay changes.
                other=dict(spec,power_mode='high' if low else 'low')
                self.assertEqual(text,wrapper(other))
                (temp/'top.v').write_text(text)
                result=subprocess.run(['iverilog','-g2012','-s','fpga_top','-o',str(temp/'sim'),*map(str,spec['sources']),str(temp/'top.v')],capture_output=True,text=True)
                self.assertEqual(result.returncode,0,spec['job']+result.stderr)


if __name__=='__main__':unittest.main()
