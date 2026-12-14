import random
import shutil
import subprocess
import tempfile
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from parallel_four_support import core_product, expected_bits
from format_reference import float_product
from run_testbenches import jobs


class ParallelFourTests(unittest.TestCase):
    def test_exact_small_normalized_all_centers(self):
        # Out-of-region values must still evaluate a valid Taylor identity.
        for lane in range(4):
            for x in range(128):
                for y in range(128):
                    self.assertEqual(core_product(x,y,8,lane),((128+x)*(128+y))//128)

    def test_fp32_own_region_retains_original_correction(self):
        rng=random.Random(2026)
        for lane in range(4):
            for _ in range(1024):
                a=0x3f800000 | (lane//2 << 22) | rng.randrange(1<<22)
                b=0x3f800000 | (lane%2 << 22) | rng.randrange(1<<22)
                self.assertEqual(expected_bits(a,b,'Floating_point',lane),float_product(a,b,approximate=True))

    def test_new_jobs_registered_without_removing_existing_jobs(self):
        found=list(jobs())
        self.assertEqual(len([j for j in found if j[0].startswith('four-computation/')]),5)
        self.assertEqual(len([j for j in found if j[0].startswith('four-computation-core/')]),2)
        self.assertEqual(len([j for j in found if not j[0].startswith('four-computation')]),176)


    @unittest.skipUnless(shutil.which('iverilog') and shutil.which('vvp'),'Icarus required')
    def test_holding_other_lanes_unchanged(self):
        root=Path(__file__).resolve().parents[1]
        sources=list((root/'RTL_proposed_Approx_t_Parallel_four_computation').glob('*.v'))
        modules={'Unsigned_int':'unsigned_int_mul','Signed_int':'signed_int_mul',
                 'Fixed_point':'fixed_point_mul','FP8_E4M3':'fp8_e4m3_mul',
                 'Floating_point':'floating_point_mul','core':'approx_t'}
        rng=random.Random(93)
        with tempfile.TemporaryDirectory() as directory:
            for fmt,module in modules.items():
                core=fmt=='core'
                ib=23 if core else 32 if fmt=='Floating_point' else 8
                ob=48 if core else ib if fmt in ('Floating_point','FP8_E4M3') else 16
                mb=22 if ib in (23,32) else 6
                pa,pb,pr=('x','y','f') if core else ('A','B','R')
                ports=[]
                for lane in range(4):
                    ports.extend([f'.{pa}{lane}(a[{lane}])',f'.{pb}{lane}(b[{lane}])',
                                  f'.{pr}{lane}(r[{lane}])'])
                body=[]; pairs=[(0,0)]*4
                for step in range(16):
                    lane=step%4
                    pairs[lane]=(rng.randrange(1<<ib),rng.randrange(1<<ib))
                    a,b=pairs[lane]
                    body.append(f"a[{lane}]={ib}'h{a:x};b[{lane}]={ib}'h{b:x}; #1;")
                    for j,(a,b) in enumerate(pairs):
                        expected=core_product(a,b,24,j) if core else expected_bits(a,b,fmt,j)
                        body.append(f"if(r[{j}] !== {ob}'h{expected:x}) $fatal(1, \"Lane interference {fmt} lane {j} step {step}\");")
                text=f"module isolation; reg [{ib-1}:0] a[0:3],b[0:3];wire [{ob-1}:0] r[0:3];"
                text+=module+(' #(.WIDTH(24))' if core else '')+' dut('+','.join(ports)+'); initial begin '
                text+=' '.join(f'a[{i}]=0;b[{i}]=0;' for i in range(4))
                text+=' '.join(body)+' $finish; end endmodule'
                bench=Path(directory)/'tb.v';bench.write_text(text)
                binary=Path(directory)/'sim.vvp'
                subprocess.run(['iverilog','-g2012','-s','isolation','-o',str(binary),*map(str,sources),str(bench)],
                               check=True,capture_output=True,text=True,timeout=30)
                result=subprocess.run(['vvp',str(binary)],capture_output=True,text=True,timeout=30)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)


if __name__=='__main__':unittest.main()
