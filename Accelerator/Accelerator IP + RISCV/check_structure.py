#!/usr/bin/env python3
"""Check accelerator and PicoRV32 system elaboration, drivers and no latches."""
import argparse,concurrent.futures,json,subprocess
from pathlib import Path
from run_tests import ROOT,ACC,array

def check(job):
 d,size,fmt=job;folder,tile,piped,_=array.DESIGNS[d]
 name=f'{d}_{size}x{size}_{array.FORMATS[fmt]}'
 out=ROOT/'build'/'structure'/name;out.mkdir(parents=True,exist_ok=True)
 sources=sorted((ACC/folder).glob('*.v'))+sorted((ACC/'MAC/RTL').glob('*.v'))
 sources += [ACC/'Systollic_Array/RTL/systolic_matmul.v',*sorted((ROOT/'RTL').glob('*.v')),ROOT/'vendor/picorv32/picorv32.v']
 flags=' -DMAC_QUAD -DMAC_PIPE' if piped else ''
 results=[]
 for top in ['accelerator_core','accelerator_picorv32']:
  script='read_verilog -defer -sv'+flags+' '+' '.join('"'+str(p)+'"' for p in sources)
  script+=f'; chparam -set FORMAT {fmt} -set SIZE {size} -set TILE {tile} {top}'
  script+=f'; hierarchy -check -top {top}; proc; opt_clean; check -assert; select -assert-none t:$dlatch t:$adlatch; stat'
  ys=out/(top+'.ys');ys.write_text(script+'\n');log=out/(top+'.log')
  with log.open('w') as f:r=subprocess.run(['yosys','-Q','-T','-s',str(ys)],stdout=f,stderr=subprocess.STDOUT)
  results.append(dict(job=name,top=top,status='passed' if r.returncode==0 else 'FAILED',log=str(log)))
 print(name,[(r['top'],r['status']) for r in results],flush=True)
 return results

def main():
 ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--jobs',type=int,default=6);ap.add_argument('--design',choices=['all',*array.DESIGNS],default='all');ap.add_argument('--format',choices=['non-fp32','all',*array.FORMATS],default='non-fp32');args=ap.parse_args()
 if args.jobs<1:ap.error('jobs must be positive')
 jobs=[(d,s,f) for d in array.DESIGNS if args.design in ('all',d) for s in array.DESIGNS[d][3] for f in (range(4) if args.format=='non-fp32' else range(5) if args.format=='all' else [array.FORMATS.index(args.format)])]
 with concurrent.futures.ThreadPoolExecutor(max_workers=min(args.jobs,len(jobs))) as pool:rows=[r for group in pool.map(check,jobs) for r in group]
 (ROOT/'Results_Analysis').mkdir(parents=True,exist_ok=True)
 (ROOT/'Results_Analysis/structure_checks.json').write_text(json.dumps(rows,indent=2)+'\n')
 return int(any(r['status']!='passed' for r in rows))
if __name__=='__main__':raise SystemExit(main())
