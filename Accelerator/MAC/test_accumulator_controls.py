#!/usr/bin/env python3
"""Check clear bypass, bubbles, sticky overflow and external/local FP32 sums."""
import random, subprocess, tempfile
from pathlib import Path
from run_mac_testbenches import ROOT, CORNERS, add

def main():
    rng=random.Random(731)
    with tempfile.TemporaryDirectory(prefix='mac-controls-') as tmp:
        tmp=Path(tmp)
        for local in (0,1):
            rows=[]
            for p in CORNERS:
                for base in CORNERS:
                    rows.extend([(1,0,0,0,0),(0,1,1,base,0),(0,1,1,p,base),
                                 (0,0,1,p,base),(0,1,0,p,base)])
            rows += [(0,rng.randrange(2),rng.randrange(2),rng.getrandbits(32),rng.getrandbits(32)) for _ in range(5000)]
            vectors=tmp/'in'; vectors.write_text(''.join('%x %x %x %x %x\n'%r for r in rows))
            tb=tmp/'tb.v'; tb.write_text('''module tb;
reg clk=0; always #5 clk=~clk;
reg rst,v,c; reg [31:0] p,ps;
wire [31:0] s; wire ov,done,overflow;
mac_accumulator #(.FORMAT(4),.PW(32),.AW(32),.LOCAL_ACCUM(%d)) dut(clk,rst,v,c,1'b1,p,ps,s,ov,done,overflow);
integer fi,fo,n;
initial begin fi=$fopen("%s","r");fo=$fopen("%s","w");
while(!$feof(fi)) begin @(negedge clk); n=$fscanf(fi,"%%h %%h %%h %%h %%h\\n",rst,v,c,p,ps);
@(posedge clk);#1;$fwrite(fo,"%%h %%h %%h %%h\\n",s,ov,done,overflow);end
$fclose(fi);$fclose(fo);$finish;end endmodule
'''%(local,vectors,tmp/'out'))
            subprocess.run(['iverilog','-g2012','-s','tb','-o',str(tmp/'sim'),str(tb),str(ROOT/'RTL/mac_accumulator.v'),str(ROOT/'RTL/mac_fp32_add.v')],check=True)
            subprocess.run(['vvp',str(tmp/'sim')],check=True)
            lines=(tmp/'out').read_text().splitlines(); assert len(lines)==len(rows)
            state=sticky=0
            for row,line in zip(rows,lines):
                rst,v,c,p,ps=row
                if rst: state=sticky=0
                elif v:
                    base=0 if c else (state if local else ps)
                    state=add(base,p)
                    err=int(state&0x7fffffff==0x7f800000 and (base>>23)&255!=255 and (p>>23)&255!=255)
                    sticky=err|(sticky if local and not c else 0)
                expected=[state,int(v and not rst),int(v and not rst),sticky]
                actual=[int(x,16) for x in line.split()]
                assert actual==expected,(local,row,actual,expected)
            print(f'PASS accumulator controls local={local}: {len(rows)} cases')
if __name__=='__main__':main()
