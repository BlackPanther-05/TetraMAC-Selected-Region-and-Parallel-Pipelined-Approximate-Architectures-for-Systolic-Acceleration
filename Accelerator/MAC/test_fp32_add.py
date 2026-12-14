#!/usr/bin/env python3
"""Independent exact-integer binary32-add oracle: corners, cancellation, random."""
import argparse,random,subprocess
from pathlib import Path
from run_mac_testbenches import ROOT,CORNERS,add

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--samples',type=int,default=200000);args=ap.parse_args()
    if args.samples<1:ap.error('samples must be positive')
    out=ROOT/'build/fp32_add';out.mkdir(parents=True,exist_ok=True)
    rng=random.Random(20261107);pairs=[(a,b) for a in CORNERS for b in CORNERS]
    for i in range(args.samples):
        a=rng.getrandbits(32);b=rng.getrandbits(32)
        if i%4==0:b=a^0x80000000
        elif i%4==1:a&=0x807fffff;b&=0x807fffff
        elif i%4==2:b=(a^0x80000000)+rng.randrange(-3,4);b&=0xffffffff
        pairs.append((a,b))
    with (out/'input.txt').open('w') as f:
        for a,b in pairs:f.write(f'{a:08x} {b:08x}\n')
    subprocess.run(['iverilog','-g2012','-s','fp32_add_tb','-o',str(out/'sim.vvp'),str(ROOT/'RTL/mac_fp32_add.v'),str(ROOT/'Test_Bench/fp32_add_tb.sv')],check=True)
    subprocess.run(['vvp',str(out/'sim.vvp'),f'+INPUT={out/"input.txt"}',f'+OUTPUT={out/"output.txt"}'],check=True)
    lines=(out/'output.txt').read_text().splitlines();assert len(lines)==len(pairs)
    for (a,b),line in zip(pairs,lines):
        expected=add(a,b);got=int(line,16)
        if got!=expected:raise AssertionError(f'{a:08x}+{b:08x}: got {got:08x}, expected {expected:08x}')
    for name in ['input.txt','output.txt']:(out/name).unlink()
    print(f'PASS: {len(pairs):,} independent FP32 adder tests')
    (ROOT/'Results_Analysis/fp32_add_validation.txt').write_text(f'PASS: {len(pairs)} cases; exact integer RNE oracle; deterministic seed 20261107\n')
if __name__=='__main__':main()
