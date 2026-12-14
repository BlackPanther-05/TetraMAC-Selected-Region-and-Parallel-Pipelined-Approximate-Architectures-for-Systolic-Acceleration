#!/usr/bin/env python3
"""Compare complete format wrappers to the pre-fix snapshot. Reports cost increases honestly."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import json
from pathlib import Path
import shutil
import subprocess
from run_testbenches import available_cpus
ROOT=Path(__file__).resolve().parent
TOPS=('unsigned_int_mul','signed_int_mul','fixed_point_mul','fp8_e4m3_mul','floating_point_mul')


def synth(task):
    top,version,output=task
    directory=ROOT/({'before':'Test_Bench/reference/pre_format_fix','after':'RTL_proposed_Approx_t_Parallel_four_regions','parallel':'RTL_proposed_Approx_t_Parallel_four_computation'}[version])
    sources=' '.join(json.dumps(str(p)) for p in sorted(directory.glob('*.v')))
    prefix=output/f'{version}_{top}'
    command=f'read_verilog -sv {sources}; synth -top {top} -flatten -noabc; abc -lut 6; write_json {json.dumps(str(prefix.with_suffix(".json")))}'
    with prefix.with_suffix('.log').open('w') as stream:
        subprocess.run(['yosys','-Q','-p',command],stdout=stream,stderr=subprocess.STDOUT,check=True,timeout=180)
    cells=json.loads(prefix.with_suffix('.json').read_text())['modules'][top]['cells']
    if any(c['type'] not in ('$lut','$scopeinfo') for c in cells.values()):
        raise ValueError('Unmapped hardware in area report')
    return top,version,sum(c['type']=='$lut' for c in cells.values())


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('-j','--jobs',type=int,default=18)
    parser.add_argument('--enforce-budget',action='store_true',help='Exit nonzero if any complete format exceeds the older budget')
    parser.add_argument('--include-parallel',action='store_true',help='Also synthesize full four-output wrappers')
    args=parser.parse_args()
    if args.jobs<0:parser.error('--jobs must be nonnegative')
    if not shutil.which('yosys'):parser.error('Yosys is required')
    folder=ROOT/'Results_Analysis/format_fix/wrapper_area'
    folder.mkdir(parents=True,exist_ok=True)
    tasks=[(top,v,folder) for top in TOPS for v in (('before','after','parallel') if args.include_parallel else ('before','after'))]
    with ProcessPoolExecutor(max_workers=min(args.jobs or available_cpus(),len(tasks))) as executor:
        values={(top,v):count for top,v,count in executor.map(synth,tasks)}
    rows=[]
    for top in TOPS:
        a,b=values[top,'before'],values[top,'after']
        row=dict(module=top,lut6_before=a,lut6_after=b,change_pct=100*(b/a-1),within_old_budget=b<=a)
        if args.include_parallel:
            row.update(lut6_parallel_total=values[top,'parallel'],lut6_parallel_per_lane=values[top,'parallel']/4,parallel_lanes=4)
        rows.append(row)
        print(row)
    with (folder/'comparison.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    return int(args.enforce_budget and not all(r['within_old_budget'] for r in rows))


if __name__=='__main__':raise SystemExit(main())
