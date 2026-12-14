#!/usr/bin/env python3
"""Re-synthesize old/new four-region cores and enforce the measured area budget.

Requires Yosys with ABC. Gate/LUT counts are resource proxies, not physical area.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import csv
import json
from pathlib import Path
import shutil
import subprocess
from run_testbenches import available_cpus

ROOT=Path(__file__).resolve().parent


def synthesize(task):
    width, version, mapping, source, output, top = task
    prefix=output/f'{mapping}_{version}_w{width}'
    passes=f'synth -top {top} -flatten' if mapping=='gates' else f'synth -top {top} -flatten -noabc; abc -lut 6'
    if top=='approx_t':
        read_sources=json.dumps(str(source))
    else:
        directory=ROOT/('Test_Bench/reference/pre_format_fix' if version=='before' else 'RTL_proposed_Approx_t_Parallel_four_regions')
        read_sources=' '.join(json.dumps(str(p)) for p in sorted(directory.glob('*.v')))
    parameter=f'chparam -set WIDTH {width} approx_t; ' if top=='approx_t' else ''
    script=(f'read_verilog -sv {read_sources}; {parameter}'
            f'{passes}; stat; write_json {json.dumps(str(prefix.with_suffix(".json")))}')
    with prefix.with_suffix('.log').open('w') as stream:
        subprocess.run(['yosys','-Q','-p',script],stdout=stream,stderr=subprocess.STDOUT,check=True,timeout=180)
    cells=json.loads(prefix.with_suffix('.json').read_text())['modules'][top]['cells']
    unknown={cell['type'] for cell in cells.values() if cell['type']!='$scopeinfo' and not (cell['type'].startswith('$_') if mapping=='gates' else cell['type']=='$lut')}
    if unknown:
        raise RuntimeError(f'Unmapped hardware cells prevent a valid budget check: {unknown}')
    count=sum(cell['type'].startswith('$_') if mapping=='gates' else cell['type']=='$lut' for cell in cells.values())
    return width,version,mapping,count


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('-j','--jobs',type=int,default=18,help='0 uses available CPUs')
    parser.add_argument('--report-only',action='store_true',help='Report full-wrapper budget differences without enforcing the older incomplete-wrapper budget')
    parser.add_argument('--core-only',action='store_true',help='Check the core budget separately; corrected floating wrappers have additional cost')
    parser.add_argument('--output-dir',type=Path,default=ROOT/'Results_Analysis/region_tailoring/area_check')
    args=parser.parse_args()
    if args.jobs<0: parser.error('--jobs must be nonnegative')
    if not shutil.which('yosys'): parser.error('Yosys is required')
    args.output_dir.mkdir(parents=True,exist_ok=True)
    sources={'before':ROOT/'Test_Bench/reference/pre_format_fix/approx_t.v',
             'after':ROOT/'RTL_proposed_Approx_t_Parallel_four_regions/approx_t.v'}
    tasks=[(w,v,m,s,args.output_dir,'approx_t' if w!=32 else 'floating_point_mul') for w in ((8,24) if args.core_only else (8,24,32)) for v,s in sources.items() for m in ('gates','lut6')]
    values={}
    with ProcessPoolExecutor(max_workers=min(args.jobs or available_cpus(),len(tasks))) as executor:
        futures=[executor.submit(synthesize,task) for task in tasks]
        for future in as_completed(futures):
            width,version,mapping,count=future.result()
            values[width,version,mapping]=count
            print(f'WIDTH={width} {version} {mapping}: {count}',flush=True)
    rows=[]
    for width in ((8,24) if args.core_only else (8,24,32)):
        for mapping in ('gates','lut6'):
            before,after=values[width,'before',mapping],values[width,'after',mapping]
            passed=after<=before
            rows.append(dict(width=width,scope='core' if width!=32 else 'FP32 wrapper',mapping=mapping,before=before,after=after,
                             change_pct=100*(after/before-1),budget_pass=passed))
    path=args.output_dir/'area_budget.csv'
    with path.open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    passed=all(row['budget_pass'] for row in rows)
    print(f'Area budget {"PASS" if passed else "FAIL"}: {path}')
    return 0 if passed or args.report_only else 1


if __name__=='__main__':
    raise SystemExit(main())
