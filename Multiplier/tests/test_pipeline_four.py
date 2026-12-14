"""Small isolated simulations: arithmetic, latency, bubbles, reset and FPGA ports."""
import csv
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import random

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from run_testbenches import jobs, artifact_paths, COMMON
from run_fpga_synthesis import describe, wrapper
from parallel_four_support import convert_and_validate, validate_core
from parallel_four_support import expected_bits, core_product


@unittest.skipUnless(shutil.which('iverilog') and shutil.which('vvp'),'Icarus required')
class PipelineFourTests(unittest.TestCase):
    def test_directed_and_random_products_match_independent_models(self):
        rng=random.Random(2026)
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)
            for job in jobs():
                if job[0].split('/')[0] not in ('four-computation-pipeline','four-computation-pipeline-core'):continue
                spec=describe(job)
                core=spec['format']=='core';ib=spec['input_width'];ob=spec['output_width']
                module=spec['module'];pairs=[]
                extremes=[0,1,(1<<ib)-1,1<<(ib-1),(1<<(ib-1))-1]
                for step in range(64):
                    pairs.append([(extremes[(step+i)%5],extremes[(step//5+i)%5]) if step<25 else
                                  (rng.randrange(1<<ib),rng.randrange(1<<ib)) for i in range(4)])
                pa,pb,pr=('x','y','f') if core else ('A','B','R')
                ports=['.clk(clk)','.rst(rst)']
                for i in range(4):ports += [f'.{pa}{i}(a[{i}])',f'.{pb}{i}(b[{i}])',f'.{pr}{i}(r[{i}])',f'.in_valid{i}(iv)',f'.out_valid{i}(ov[{i}])']
                body=[]
                for step in range(67):
                    body.append('@(negedge clk);')
                    body.append(f"iv=1'b{int(step<64)};")
                    for i in range(4):
                        a,b=pairs[step][i] if step<64 else (0,0)
                        body.append(f"a[{i}]={ib}'h{a:x};b[{i}]={ib}'h{b:x};")
                    body.append('@(posedge clk);#1;')
                    for i in range(4):
                        valid=step>=3
                        body.append(f"if(ov[{i}]!==1'b{int(valid)}) $fatal(1,\"valid\");")
                        if valid:
                            a,b=pairs[step-3][i]
                            expected=core_product(a,b,spec['width'],i) if core else expected_bits(a,b,spec['format'],i)
                            body.append(f"if(r[{i}]!=={ob}'h{expected:x}) $fatal(1,\"numerical mismatch lane {i} step {step}\");")
                text=f"module numeric_tb;reg clk=0;always #5 clk=~clk;reg rst=1,iv=0;reg [{ib-1}:0] a[0:3],b[0:3];wire [{ob-1}:0] r[0:3];wire [3:0] ov;"
                text+=module+(f" #(.WIDTH({spec['width']}))" if core else '')+' dut('+','.join(ports)+');'
                text+='initial begin repeat(2) @(negedge clk);rst=0;'+''.join(body)+'$finish;end endmodule'
                (p/'tb.v').write_text(text)
                result=subprocess.run(['iverilog','-g2012','-s','numeric_tb','-o',str(p/'sim'),*map(str,spec['sources']),str(p/'tb.v')],capture_output=True,text=True)
                self.assertEqual(result.returncode,0,result.stderr)
                result=subprocess.run(['vvp',str(p/'sim')],capture_output=True,text=True,timeout=10)
                self.assertEqual(result.returncode,0,spec['job']+result.stdout+result.stderr)

    def test_all_formats_and_widths_stream_with_independent_bubbles(self):
        selected=[j for j in jobs() if j[0].split('/')[0] in ('four-computation-pipeline','four-computation-pipeline-core')]
        self.assertEqual(len(selected),7)
        with tempfile.TemporaryDirectory() as directory:
            temp=Path(directory)
            vectors=temp/'fp32.hex'
            # Special values, subnormals, region/rounding boundaries and normal products.
            values=[0,0x80000000,1,0x007fffff,0x00800000,0x3f800000,
                    0x3fa00000,0x3fc00000,0x3fe00000,0x3fffffff,
                    0x7f7fffff,0x7f800000,0xff800000,0x7fc00000,0xbf800000,0x40000000]
            vectors.write_text(''.join(f'{values[i%16]:08x}{values[(i*7+i//16)%16]:08x}\n' for i in range(64)))
            for job in selected:
                jid,bench,sources,top,_,_,_=job
                binary=temp/'test.vvp'
                paths=artifact_paths(bench,ROOT,[])
                for path in paths:(temp/path.relative_to(ROOT)).parent.mkdir(parents=True,exist_ok=True)
                params=[f'-P{top}.NUM_CASES=64',f'-P{top}.NUM_RAND=64']
                result=subprocess.run(['iverilog','-g2012','-I',str(COMMON),'-s',top,*params,'-o',str(binary),*map(str,sources),str(bench)],capture_output=True,text=True)
                self.assertEqual(result.returncode,0,jid+result.stderr)
                result=subprocess.run(['vvp',str(binary),f'+fp32_vectors={vectors}'],cwd=temp,capture_output=True,text=True,timeout=30)
                self.assertEqual(result.returncode,0,jid+result.stdout+result.stderr)
                self.assertIn('PIPELINE PASS',result.stdout)
                path=next(temp/p.relative_to(ROOT) for p in paths if p.suffix=='.csv')
                if '-core/' in jid:
                    info=validate_core(path,int(jid.split('/')[1][1:]))
                else:info=convert_and_validate(path,bench.parent.name)
                self.assertEqual(info['model_mismatches'],0,jid)
                if '-core/w8/' not in jid:self.assertEqual(info['pairs_per_lane'],64,jid)

    def test_reset_discards_inflight_results_and_recovers(self):
        sources=sorted((ROOT/'RTL_proposed_Approx_t_prallel_four_computation_pipeline').glob('*.v'))
        text='''module reset_tb;
reg clk=0;always #5 clk=~clk;
reg rst=1,v=0;reg [6:0] x=0,y=0;wire ov;wire [15:0] f;
approx_t dut(.clk(clk),.rst(rst),.in_valid0(v),.x0(x),.y0(y),.out_valid0(ov),.f0(f),
 .in_valid1(1'b0),.x1(7'd0),.y1(7'd0),.out_valid1(),.f1(),
 .in_valid2(1'b0),.x2(7'd0),.y2(7'd0),.out_valid2(),.f2(),
 .in_valid3(1'b0),.x3(7'd0),.y3(7'd0),.out_valid3(),.f3());
initial begin
 @(negedge clk);rst=0;v=1;x=16;y=48;
 @(negedge clk);rst=1;v=0;
 @(posedge clk);#1;if(ov!==0) $fatal(1,"Reset left valid result");
 @(negedge clk);rst=0;
 repeat(5) begin @(posedge clk);#1;if(ov!==0) $fatal(1,"Flushed operation escaped");end
 @(negedge clk);v=1;
 @(negedge clk);v=0;
 repeat(2) begin @(posedge clk);#1;if(ov!==0) $fatal(1,"Result arrived early");end
 @(posedge clk);#1;if(ov!==1 || f!==198) $fatal(1,"Reset recovery/latency failed");
 @(posedge clk);#1;if(ov!==0) $fatal(1,"Duplicate result");
 $finish;
end endmodule'''
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory);(p/'tb.v').write_text(text)
            result=subprocess.run(['iverilog','-g2012','-s','reset_tb','-o',str(p/'sim'),*map(str,sources),str(p/'tb.v')],capture_output=True,text=True)
            self.assertEqual(result.returncode,0,result.stderr)
            result=subprocess.run(['vvp',str(p/'sim')],capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_all_pipeline_fpga_wrappers_elaborate(self):
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)
            for job in jobs():
                if job[0].split('/')[0] not in ('four-computation-pipeline','four-computation-pipeline-core'):continue
                spec=describe(job);text=wrapper(spec)
                self.assertIn('.clk(clk)',text)
                self.assertNotIn('Conf_Bit_Mask',text)
                (p/'top.v').write_text(text)
                result=subprocess.run(['iverilog','-g2012','-s','fpga_top','-o',str(p/'sim'),*map(str,spec['sources']),str(p/'top.v')],capture_output=True,text=True)
                self.assertEqual(result.returncode,0,spec['job']+result.stderr)


if __name__=='__main__':unittest.main()
