#!/usr/bin/env python3
"""Yosys hierarchy, synthesis-process, driver and latch checks for all arrays."""
import argparse, concurrent.futures, json, subprocess
from pathlib import Path
from run_systolic_testbenches import ROOT,ACC,DESIGNS,FORMATS

def check(job):
 d,size,fmt=job;folder,tile,piped,_=DESIGNS[d]
 name=f'{d}_{size}x{size}_{FORMATS[fmt]}'
 out=ROOT/'build'/name;out.mkdir(parents=True,exist_ok=True)
 sources=sorted((ACC/folder).glob('*.v'))+sorted((ACC/'MAC/RTL').glob('*.v'))+[ROOT/'RTL/systolic_matmul.v']
 flags=' -DMAC_QUAD -DMAC_PIPE' if piped else ''
 log=out/'structure.log'
 status=0
 with log.open('w') as f:
  for top in ('systolic_matmul','systolic_stream'):
   script='read_verilog -defer -sv'+flags+' '+' '.join(str(p) for p in sources)
   script+=f'; chparam -set FORMAT {fmt} -set WIDTH {32 if fmt==4 else 8} -set SIZE {size} -set TILE {tile} {top}'
   script+=f'; hierarchy -check -top {top}; proc; opt_clean; check -assert; select -assert-none t:$dlatch t:$adlatch; stat'
   r=subprocess.run(['yosys','-Q','-T','-p',script],stdout=f,stderr=subprocess.STDOUT)
   status |= r.returncode
 print(('PASS' if status==0 else 'FAILED'),name,flush=True)
 return dict(job=name,status='passed' if status==0 else 'FAILED',log=str(log))

def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--jobs',type=int,default=5);args=ap.parse_args()
 if args.jobs<1:ap.error('jobs must be positive')
 jobs=[(d,s,f) for d in DESIGNS for s in DESIGNS[d][3] for f in range(5)]
 with concurrent.futures.ThreadPoolExecutor(max_workers=min(args.jobs,len(jobs))) as pool:rows=list(pool.map(check,jobs))
 (ROOT/'Results_Analysis/structure_checks.json').write_text(json.dumps(rows,indent=2)+'\n')
 raise SystemExit(int(any(r['status']!='passed' for r in rows)))
if __name__=='__main__':main()
