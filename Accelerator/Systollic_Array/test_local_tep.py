#!/usr/bin/env python3
"""Independent integer oracle for the operand-selected FP32 Taylor pipeline."""
import random
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def expected(x, y):
    scale = 1 << 23
    rx, ry = x >> 22, y >> 22
    ax, ay = 5 + 2*rx, 5 + 2*ry
    dx, dy = x - (ax-4)*(scale//4), y - (ay-4)*(scale//4)
    sx, sy = 15+rx, 15+ry
    qx = ((abs(dx) + (1 << (sx-1))) >> sx) << rx
    qy = ((abs(dy) + (1 << (sy-1))) >> sy) << ry
    base = ay*x + ax*y + (4*ax+4*ay-ax*ay)*(scale//4)
    correction = qx*qy*512
    return base + (-correction if (dx < 0) != (dy < 0) else correction)


def main():
    rng = random.Random(20261116)
    # Endpoints, centers, region boundaries, guard ties and their neighbors.
    points = {0, (1 << 23)-1}
    for center in (1 << 21, 1 << 22, 3 << 21):
        for step in (1 << 15, 1 << 16):
            for delta in (-step, -step//2, 0, step//2, step):
                for offset in (-1, 0, 1):
                    x = center + delta + offset
                    if 0 <= x < 1 << 23:
                        points.add(x)
    pairs = [(x, y) for x in sorted(points) for y in sorted(points)]
    pairs += [(rng.randrange(1 << 23), rng.randrange(1 << 23)) for _ in range(100000)]
    with tempfile.TemporaryDirectory(prefix='local-tep-') as folder:
        work = Path(folder)
        (work/'vectors.txt').write_text(''.join(f'{x:x} {y:x} {expected(x,y):x}\n' for x,y in pairs))
        (work/'tb.v').write_text('''`timescale 1ns/1ps
module tb;
reg clk=0;always #0.5 clk=~clk;
reg rst=1,iv=0;reg [22:0] x=0,y=0;
wire ov;wire [47:0] p;
pipeline_local_fp32 dut(clk,rst,iv,x,y,ov,p);
reg [47:0] expected[0:2],value;reg [2:0] valid=0;
integer fd,got,i,count=0,cycle=0;
initial begin
fd=$fopen("vectors.txt","r");repeat(2) @(negedge clk);rst=0;
while(!$feof(fd) || valid!=0) begin
 for(i=2;i>0;i=i-1) expected[i]=expected[i-1];
 valid=valid<<1;
 got=0;
 if(cycle%7!=3 && !$feof(fd)) got=$fscanf(fd,"%h %h %h\\n",x,y,value);
 iv=(got==3);valid[0]=iv;expected[0]=value;
 @(posedge clk);#0.001;
 if(ov!==valid[2]) $fatal(1,"Valid mismatch");
 if(ov) begin
  if(p!==expected[2]) $fatal(1,"Result mismatch %h != %h",p,expected[2]);
  count=count+1;
 end
 @(negedge clk);cycle=cycle+1;
end
$display("PASS local TEP: %0d products",count);$finish;
end
endmodule
''')
        subprocess.run(['iverilog', '-g2012', '-s', 'tb', '-o', str(work/'test'),
                        str(ROOT/'RTL_proposed_Approx_t_prallel_four_computation_pipeline/pipeline_local_fp32.v'),
                        str(work/'tb.v')], check=True)
        subprocess.run(['vvp', str(work/'test')], cwd=work, check=True)
        # Check the compact metadata pipeline against the original packer fed
        # by independently computed normalized products, including specials.
        def norm(a):
            mantissa = (a & 0x7fffff) | (0x800000 if (a >> 23) & 255 else 0)
            return ((mantissa << (24-mantissa.bit_length())) & 0x7fffff) if mantissa else 0
        corners = [0, 0x80000000, 1, 0x807fffff, 0x800000, 0x3f800000,
                   0xbf800000, 0x7f7fffff, 0xff7fffff, 0x7f800000,
                   0xff800000, 0x7fc00000, 0x7f800001]
        operands = [(a,b) for a in corners for b in corners]
        operands += [(rng.getrandbits(32),rng.getrandbits(32)) for _ in range(10000)]
        (work/'float.txt').write_text(''.join(f'{a:x} {b:x} {expected(norm(a),norm(b)):x}\n' for a,b in operands))
        (work/'float_tb.v').write_text('''`timescale 1ns/1ps
module float_tb;
reg clk=0;always #0.5 clk=~clk;
reg rst=1,iv=0;reg [31:0] a=0,b=0;reg [47:0] core;
wire ov;wire [31:0] actual,golden;
pipeline_lane #(.FORMAT(4),.WIDTH(32),.LOCAL_TEP(1)) dut(clk,rst,iv,a,b,ov,actual);
pipeline_float_codec #(.EB(8),.FB(23),.CW(24),.CF(2),.BIAS(127)) oracle(
 .A(a),.B(b),.core_product(core),.metadata_in(14'b0),.metadata_out(),.norm_x(),.norm_y(),.R(golden));
reg [31:0] want[0:3];reg [3:0] valid=0;
integer fd,got,i,count=0,cycle=0;
initial begin
fd=$fopen("float.txt","r");repeat(2) @(negedge clk);rst=0;
while(!$feof(fd) || valid!=0) begin
 for(i=3;i>0;i=i-1) want[i]=want[i-1];valid=valid<<1;
 got=0;if(cycle%9!=4 && !$feof(fd)) got=$fscanf(fd,"%h %h %h\\n",a,b,core);
 iv=(got==3);valid[0]=iv;#0.001;want[0]=golden;
 @(posedge clk);#0.001;
 if(ov!==valid[3]) $fatal(1,"Float valid mismatch");
 if(ov) begin
  if(actual!==want[3]) $fatal(1,"Float packing %h != %h",actual,want[3]);count=count+1;
 end
 @(negedge clk);cycle=cycle+1;
end
$display("PASS compact float metadata: %0d products",count);$finish;
end
endmodule
''')
        sources = sorted((ROOT/'RTL_proposed_Approx_t_prallel_four_computation_pipeline').glob('*.v'))
        subprocess.run(['iverilog','-g2012','-s','float_tb','-o',str(work/'float'),
                        *map(str,sources),str(work/'float_tb.v')],check=True)
        subprocess.run(['vvp',str(work/'float')],cwd=work,check=True)



if __name__ == '__main__':
    main()
