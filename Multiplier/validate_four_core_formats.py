#!/usr/bin/env python3
"""Validate recorded four-region outputs against independent bit-level models.

Run run_testbenches.py --design four-regions first. FP32 remains approximate;
its normal arithmetic is checked against the specified Taylor model, while
IEEE-rounded exact multiplication is reported separately.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import math
from pathlib import Path
import struct
from format_reference import float_product, rshift_rne, parts
from run_testbenches import available_cpus
ROOT=Path(__file__).resolve().parent


def analyze(task):
    design,fmt=task
    path=ROOT/f'Simulation_Results/{design}/{fmt}/{fmt}_L0.csv'
    n=bad=rounded_bad=special=special_bad=normal_n=0
    normal_error=0.
    first=[]
    with path.open() as stream:
        for row in csv.DictReader(stream):
            if not all(row.get(k) for k in ('A_bits','B_bits','R_bits')):
                raise ValueError(f'{path}: rerun testbench to record output bits')
            a,b,r=(int(row[k],16) for k in ('A_bits','B_bits','R_bits'))
            n+=1
            lane=int(row.get('Lane',0))
            if fmt=='Unsigned_int':expected=exact=a*b
            elif fmt in ('Signed_int','Fixed_point'):
                sa=a-256 if a&128 else a;sb=b-256 if b&128 else b
                product=sa*sb
                q=abs(product) if fmt=='Signed_int' else rshift_rne(abs(product),4)
                expected=exact=(-q if product<0 else q)&65535
            else:
                eb,fb,fn=(8,23,False) if fmt=='Floating_point' else (4,3,True)
                expected=float_product(a,b,eb,fb,fn,approximate=True)
                exact=float_product(a,b,eb,fb,fn,approximate=False)
                ca,cb=parts(a,eb,fb,fn)[1],parts(b,eb,fb,fn)[1]
                if ca in ('nan','inf','zero') or cb in ('nan','inf','zero'):
                    special+=1;special_bad+=r!=exact
                if fmt=='Floating_point' and ca=='finite' and cb=='finite' and 0<((exact>>23)&255)<255:
                    av,bv,rv=(struct.unpack('!f',struct.pack('!I',v))[0] for v in (a,b,r))
                    value=av*bv
                    if math.isfinite(rv) and value:
                        normal_n+=1;normal_error+=100*abs(rv-value)/abs(value)
            if design.startswith('four-computation'):
                from parallel_four_support import expected_bits
                expected=expected_bits(a,b,fmt,lane)
            bad+=r!=expected
            rounded_bad+=r!=exact
            if r!=expected and len(first)<10:
                first.append(dict(a=f'{a:x}',b=f'{b:x}',got=f'{r:x}',expected=f'{expected:x}'))
    target=65536*(4 if design.startswith('four-computation') else 1)
    return dict(design=design,format=fmt,tested_pairs=n,model_mismatches=bad,rounded_exact_mismatches=rounded_bad,
                rounded_exact_mismatch_pct=100*rounded_bad/n,special_pairs=special,special_mismatches=special_bad,
                normal_fp32_pairs=normal_n,normal_fp32_mape_pct=normal_error/normal_n if normal_n else '',
                passed=bad==0 and n==target,first_errors=first)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('-j','--jobs',type=int,default=18)
    parser.add_argument('--design',choices=['four-regions','four-computation','four-computation-pipeline','four-computation-pipeline-power-high','four-computation-pipeline-power-low','all'],default='four-regions')
    args=parser.parse_args()
    if args.jobs<0:parser.error('--jobs must be nonnegative')
    formats=['Unsigned_int','Signed_int','Fixed_point','FP8_E4M3','Floating_point']
    with ProcessPoolExecutor(max_workers=min(args.jobs or available_cpus(),len(formats))) as executor:
        designs=['four-regions','four-computation','four-computation-pipeline','four-computation-pipeline-power-high','four-computation-pipeline-power-low'] if args.design=='all' else [args.design]
        rows=list(executor.map(analyze,[(d,f) for d in designs for f in formats]))
    output=ROOT/('Results_Analysis/'+args.design.replace('-','_') if '-power-' in args.design else 'Results_Analysis/four_computation_pipeline' if args.design=='four-computation-pipeline' else 'Results_Analysis/format_fix' if args.design=='four-regions' else 'Results_Analysis/four_computation')
    output.mkdir(parents=True,exist_ok=True)
    for row in rows: print(row)
    with (output/'format_validation.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    return 0 if all(row['passed'] for row in rows) else 1


if __name__=='__main__':raise SystemExit(main())
