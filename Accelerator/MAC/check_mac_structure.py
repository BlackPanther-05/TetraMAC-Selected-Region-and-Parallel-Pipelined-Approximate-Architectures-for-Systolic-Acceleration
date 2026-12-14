#!/usr/bin/env python3
"""Optional Yosys elaboration/process/driver check; not FPGA implementation."""
import argparse,concurrent.futures,json,shutil,subprocess
from run_mac_testbenches import ROOT,ACC,DESIGNS,FORMATS

def check(job):
    d,fmt,local=job;folder,lanes,piped=DESIGNS[d]
    sources=sorted((ACC/folder).glob('*.v'))+sorted((ROOT/'RTL').glob('*.v'))
    name=f'{d}_{FORMATS[fmt]}_'+('local' if local else 'external')
    directory=ROOT/'build'/name;directory.mkdir(parents=True,exist_ok=True)
    # Deferred elaboration applies parameters before evaluating static checks.
    defines=('-DMAC_QUAD ' if lanes==4 else '')+('-DMAC_PIPE ' if piped else '')
    quote=lambda p:'"'+str(p).replace('\\','\\\\').replace('"','\\"')+'"'
    script='read_verilog -defer -sv '+defines+' '.join(map(quote,sources))
    script+=f'; chparam -set FORMAT {fmt} -set WIDTH {32 if fmt==4 else 8} -set LANES {lanes} -set LOCAL_ACCUM {local} accelerator_mac'
    script+='; hierarchy -top accelerator_mac; proc; opt; check -assert; stat'
    with (directory/'structure.log').open('w') as f:
        r=subprocess.run(['yosys','-Q','-T','-p',script],stdout=f,stderr=subprocess.STDOUT)
    print(('PASS' if not r.returncode else 'FAIL'),name,flush=True)
    return {'job':name,'status':'passed' if not r.returncode else 'FAILED','log':str(directory/'structure.log')}

def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--jobs',type=int,default=18);args=ap.parse_args()
    if args.jobs<1:ap.error('jobs must be positive')
    if not shutil.which('yosys'):ap.error('yosys is required')
    jobs=[(d,f,l) for d in DESIGNS for f in range(5) for l in (1,0)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(args.jobs,len(jobs))) as pool:results=list(pool.map(check,jobs))
    (ROOT/'Results_Analysis/structure_checks.json').write_text(json.dumps(results,indent=2)+'\n')
    raise SystemExit(int(any(r['status']=='FAILED' for r in results)))
if __name__=='__main__':main()
