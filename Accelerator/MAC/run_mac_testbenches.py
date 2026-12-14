#!/usr/bin/env python3
"""Compile/test copied multipliers plus MACs; never modifies Multiplier results.
Exhaustive 8-bit operand pairs per lane; deterministic sampled/corner FP32.
"""
import bisect
import sys
import argparse, concurrent.futures, csv, hashlib, json, os, random, shutil, subprocess, time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
ACC=ROOT.parent
sys.path.insert(0,str(ACC.parent/'Multiplier'))
from comparison_store import update_comparison
DESIGNS={
 'proposed':('RTL_proposed_Approx_t',1,False),
 'four-regions':('RTL_proposed_Approx_t_Parallel_four_regions',1,False),
 'four-computation':('RTL_proposed_Approx_t_Parallel_four_computation',4,False),
 'four-computation-pipeline':('RTL_proposed_Approx_t_prallel_four_computation_pipeline',4,True)}
FORMATS=['unsigned','signed','fixed','fp8','fp32']
MASK=(1<<32)-1

def units(x):
    e=(x>>23)&255;f=x&0x7fffff
    if e==255:return None
    m=f if e==0 else ((1<<23)|f)<<(e-1)
    return -m if x>>31 else m

def pack(n):
    if not n:return 0
    sign=int(n<0)<<31;n=abs(n);shift=max(0,n.bit_length()-24)
    q=n>>shift
    if shift:
        rem=n- (q<<shift);half=1<<(shift-1)
        q+=rem>half or (rem==half and bool(q&1))
    if q >= 1<<24:q>>=1;shift+=1
    if q < 1<<23:return sign|q
    e=shift+1
    return sign|(0x7f800000 if e>=255 else (e<<23)|(q&0x7fffff))

def add(a,b):
    ea=(a>>23)&255;eb=(b>>23)&255
    if ea==255 or eb==255:
        if (ea==255 and a&0x7fffff) or (eb==255 and b&0x7fffff) or (ea==eb==255 and (a^b)>>31):return 0x7fc00000
        return (a if ea==255 else b)&0xff800000
    n=units(a)+units(b)
    return pack(n) if n else ((a&b)&0x80000000)

def fp8(x):
    e=(x>>3)&15;f=x&7
    if e==15 and f==7:return 0x7fc00000
    n=(f<<140) if not e else ((8+f)<<(139+e))
    return pack(-n if x>>7 else n) if n else (x>>7)<<31

def signed(x,w):return x-(1<<w) if x>>(w-1) else x

def rne(n,s):
    q,r=divmod(n,1<<s);return q+(r>(1<<(s-1)) or (r==(1<<(s-1)) and q&1))

def exact_product(fmt,a,b):
    if fmt==0:return a*b
    if fmt==1:return (signed(a,8)*signed(b,8))&65535
    if fmt==2:
        n=signed(a,8)*signed(b,8);v=rne(abs(n),4);return (-v if n<0 else v)&65535
    if fmt==3:
        # Products of finite FP8 values are exact rational dyadics; nearest
        # representable E4M3FN with saturation and ties to even.
        if a&127==127 or b&127==127:return 127
        sign=(a^b)&128
        def val(x):
            e=(x>>3)&15;f=x&7
            return f if e==0 else (8+f)<<(e-1) # units 2^-9
        n=val(a)*val(b) # units 2^-18
        if not n:return sign
        values=FP8_VALUES
        hi=min(126,bisect.bisect_left(values,n));lo=max(0,hi-1)
        k=min((lo,hi),key=lambda i:(abs(values[i]-n),i&1))
        return sign|k
    return None

FP8_VALUES=[((i&7) if (i>>3)==0 else (8+(i&7))<<((i>>3)-1))<<9 for i in range(127)]

CORNERS=[0,0x80000000,1,0x80000001,0x007fffff,0x00800000,0x00800001,
 0x3f800000,0xbf800000,0x3f000000,0x3f800001,0x7f7fffff,0xff7fffff,
 0x7f800000,0xff800000,0x7fc00000,0x7f800001,0x33800000,0x34000000]

def make_vectors(path,fmt,lanes,count,seed):
    rng=random.Random(seed);counters=[0]*lanes;cycle=0
    total=65536 if fmt<4 else count
    # Explicit reset during drain verifies cancellation of in-flight work;
    # exhaustive enumeration occurs after this prelude and is not interrupted.
    one=sum(1<<(lane*(32 if fmt==4 else 8)) for lane in range(lanes))
    rows=[(1,0,0,0,0,0,0),(0,(1<<lanes)-1,(1<<lanes)-1,0,one,one,0),
          (1,0,0,0,0,0,0),(0,0,0,0,0,0,0)]
    if fmt<3:
        # Deliberately exceed MAX_TERMS to check local overflow/sticky state.
        # Signed 520*(-128)*(-128) and unsigned 520*255*255 overflow AW=24.
        operand=128 if fmt==1 else 255
        packed=one*operand
        for j in range(520):
            rows.append((0,(1<<lanes)-1,((1<<lanes)-1 if j==0 else 0),
                         ((1<<lanes)-1 if j==519 else 0),packed,packed,0))
        rows.extend([(0,0,0,0,0,0,0)]*7)
        rows.extend([(1,0,0,0,0,0,0),(0,0,0,0,0,0,0)])
    width=32 if fmt==4 else 8;aw=32 if fmt>=3 else 24
    while min(counters)<total:
        iv=cl=last=a=b=ps=0
        for lane in range(lanes):
            i=counters[lane]
            if i>=total or (cycle+lane*3)%17==0:continue
            if fmt<4:aa=((i>>8)^(lane*53))&255;bb=((i&255)^(lane*71))&255
            elif i<len(CORNERS)**2:aa=CORNERS[i//len(CORNERS)];bb=CORNERS[i%len(CORNERS)]
            else:
                aa=rng.getrandbits(32);bb=rng.getrandbits(32)
                if i%4==0:bb=aa^0x80000000
            iv|=1<<lane;cl|=(i%256==0)<<lane;last|=(i%256==255 or i==total-1)<<lane
            a|=aa<<(lane*width);b|=bb<<(lane*width)
            pp=(CORNERS[(i+lane)%len(CORNERS)] if fmt>=3 else ((i*8191+lane*3)&((1<<aw)-1)))
            ps|=pp<<(lane*aw);counters[lane]+=1
        rows.append((0,iv,cl,last,a,b,ps));cycle+=1
    rows.extend([(0,0,0,0,0,0,0)]*7)
    with path.open('w') as f:
        for row in rows:f.write(' '.join(f'{v:x}' for v in row)+'\n')
    return rows

def verify(trace,rows,fmt,lanes,piped,local,design):
    w=32 if fmt==4 else 8;pw=w if fmt>=3 else 16;aw=32 if fmt>=3 else 24
    mask=(1<<aw)-1;pm=(1<<pw)-1;state=[0]*lanes;sticky=[0]*lanes
    pending=[[] for _ in range(lanes)];hashes=[hashlib.sha256() for _ in range(lanes)]
    consumed=[0]*lanes;latency=4 if piped else 0;checks=0
    lines=trace.open()
    for cycle,row in enumerate(rows):
        line=next(lines,'')
        if not line:raise AssertionError(f'Trace ended at {cycle}')
        pv,products,ov,done,overflow,sums,ready,fv,af,bf=[int(v,16) for v in line.split()]
        rst,iv,cl,last,a,b,ps=row
        if ready!=(0 if rst else (1<<lanes)-1):raise AssertionError('ready')
        if fv!=(0 if rst else iv):raise AssertionError('forward valid')
        for lane in range(lanes):
            if not rst and iv>>lane&1:
                aa=(a>>(lane*w))&((1<<w)-1);bb=(b>>(lane*w))&((1<<w)-1)
                assert (af>>(lane*w))&((1<<w)-1)==aa
                assert (bf>>(lane*w))&((1<<w)-1)==bb
                pending[lane].append((cycle+latency,cl>>lane&1,last>>lane&1,(ps>>(lane*aw))&mask,aa,bb))
            expected_valid=0;expected_done=0
            if rst:
                state[lane]=sticky[lane]=0;pending[lane].clear()
                consumed[lane]=0;hashes[lane]=hashlib.sha256()
            elif pending[lane] and pending[lane][0][0]==cycle:
                _,clear,islast,psum,aa,bb=pending[lane].pop(0)
                expected_valid=1;expected_done=islast
                assert pv>>lane&1,('missing product',cycle,lane)
                product=(products>>(lane*pw))&pm
                # Legacy approximate products remain approximate; newer small
                # formats additionally checked against exact rounded arithmetic.
                if design!='proposed' and fmt<4:
                    exact=exact_product(fmt,aa,bb)
                    if fmt==3 and product&127==127 and exact&127==127:pass
                    elif product!=exact:raise AssertionError(('product',cycle,lane,hex(aa),hex(bb),hex(product),hex(exact)))
                hashes[lane].update(product.to_bytes((pw+7)//8,'little'))
                base=0 if clear else (state[lane] if local else psum)
                if fmt>=3:
                    p=fp8(product) if fmt==3 else product
                    result=add(base,p)
                    err=int(result&0x7fffffff==0x7f800000 and (base>>23)&255!=255 and (p>>23)&255!=255)
                else:
                    p=product if fmt==0 else signed(product,pw)
                    raw=(base if fmt==0 else signed(base,aw))+p
                    err=int(raw>mask if fmt==0 else not (-(1<<(aw-1))<=raw<(1<<(aw-1))))
                    result=raw&mask
                state[lane]=result
                sticky[lane]=err| (sticky[lane] if local and not clear else 0)
                consumed[lane]+=1;checks+=1
            if (ov>>lane&1)!=expected_valid or (done>>lane&1)!=expected_done:
                raise AssertionError(('valid/done',cycle,lane,ov,done,expected_valid,expected_done))
            if ((sums>>(lane*aw))&mask)!=state[lane] or (overflow>>lane&1)!=sticky[lane]:
                raise AssertionError(('sum/overflow',cycle,lane,hex((sums>>(lane*aw))&mask),hex(state[lane]),overflow,sticky[lane]))
    assert all(not p for p in pending),'undrained'
    return checks,consumed,[h.hexdigest() for h in hashes]

def speed_metrics(trace, rows, lanes, piped):
    """Measure the final reset-free test epoch; report RTL-cycle rates, not Fmax."""
    start=max(i for i,row in enumerate(rows) if row[0])+1
    last_issue=max(i for i,row in enumerate(rows) if i>=start and row[1])
    first_issue=next(i for i in range(start,len(rows)) if rows[i][1])
    completion_cycles=[]; operations=0; peak=0; previous=[None]*lanes; gaps=[]
    with trace.open() as stream:
        for cycle,line in enumerate(stream):
            if cycle<first_issue: continue
            valid=int(line.split()[2],16)
            count=valid.bit_count(); operations+=count; peak=max(peak,count)
            if count: completion_cycles.append(cycle)
            for lane in range(lanes):
                if valid>>lane&1:
                    if previous[lane] is not None: gaps.append(cycle-previous[lane])
                    previous[lane]=cycle
    elapsed=completion_cycles[-1]-first_issue+1
    rate=operations/elapsed
    return dict(sim_clock_period_ns=1, sim_clock_mhz=1000,
        latency_cycles_including_capture=(5 if piped else 1),
        latency_edge_offset_cycles=(4 if piped else 0),
        observed_min_completion_interval_cycles=min(gaps),
        measured_peak_macs_per_cycle=peak, measured_macs_per_cycle=round(rate,6),
        measured_completed_macs=operations, measured_window_cycles=elapsed,
        simulated_gmac_per_second=round(rate,6),
        speed_basis='RTL simulation at 1 ns; not timing-validated Fmax',
        timing_validated=False)


def run(job,args):
    design,fmt,local=job;folder,lanes,piped=DESIGNS[design];name=f'{design}_{FORMATS[fmt]}_'+('local' if local else 'external')
    out=ROOT/'build'/name;out.mkdir(parents=True,exist_ok=True)
    cmd=['iverilog','-g2012','-s','mac_tb',f'-Pmac_tb.FORMAT={fmt}',f'-Pmac_tb.LANES={lanes}',f'-Pmac_tb.LOCAL_ACCUM={local}','-o',str(out/'sim.vvp')]
    if lanes==4:cmd+=['-DMAC_QUAD']
    if piped:cmd+=['-DMAC_PIPE']
    cmd += [str(p) for p in sorted((ACC/folder).glob('*.v'))]+[str(p) for p in sorted((ROOT/'RTL').glob('*.v'))]+[str(ROOT/'Test_Bench/mac_tb.sv')]
    start=time.monotonic();log=out/'run.log'
    with log.open('w') as f:subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,check=True)
    if args.compile_only:return dict(job=name,status='compiled',checks=0,seconds=time.monotonic()-start)
    rows=make_vectors(out/'vectors.txt',fmt,lanes,args.fp32_samples,args.seed)
    sim=['vvp',str(out/'sim.vvp'),f'+INPUT={out/"vectors.txt"}',f'+OUTPUT={out/"trace.txt"}']
    if not args.no_vcd:sim.append(f'+VCD={out/"activity.vcd"}')
    with log.open('a') as f:subprocess.run(sim,stdout=f,stderr=subprocess.STDOUT,check=True)
    checks,counts,digests=verify(out/'trace.txt',rows,fmt,lanes,piped,local,design)
    speed=speed_metrics(out/'trace.txt',rows,lanes,piped)
    if not args.no_vcd:
        source_files=sorted((ACC/folder).glob('*.v'))+sorted((ROOT/'RTL').glob('*.v'))+[ROOT/'Test_Bench/mac_tb.sv']
        (out/'activity_manifest.json').write_text(json.dumps(dict(job=name,seed=args.seed,fp32_samples=args.fp32_samples,
            clock_period_ns=1.0, stimulus_clock_mhz=1000,
            vcd_sha256=hashlib.sha256((out/'activity.vcd').read_bytes()).hexdigest(),
            sources={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in source_files}),indent=2)+'\n')
    if not args.keep_traces:
        (out/'trace.txt').unlink();(out/'vectors.txt').unlink()
    return dict(job=name,design=design,format=FORMATS[fmt],local_accum=local,status='passed',checks=checks,
                vcd_file=str(out/'activity.vcd') if not args.no_vcd else '',seed=args.seed,fp32_samples=args.fp32_samples,
                products_per_lane=json.dumps(counts),product_hashes=json.dumps(digests),seconds=round(time.monotonic()-start,3),**speed)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--design',choices=['all',*DESIGNS],default='all')
    ap.add_argument('--format',choices=['all',*FORMATS],default='all')
    ap.add_argument('--jobs',type=int,default=os.cpu_count() or 1)
    ap.add_argument('--fp32-samples',type=int,default=65536)
    ap.add_argument('--seed',type=int,default=20261107)
    ap.add_argument('--no-vcd',action='store_true',help='Disable functional VCD; FPGA power requires VCD')
    ap.add_argument('--compile-only',action='store_true');ap.add_argument('--keep-traces',action='store_true')
    ap.add_argument('--accumulation',choices=['both','local','external'],default='both')
    args=ap.parse_args()
    if args.jobs<1 or args.fp32_samples<len(CORNERS)**2:ap.error('jobs >=1 and fp32-samples >=361 required')
    for exe in ['iverilog','vvp']:
        if not shutil.which(exe):ap.error(f'{exe} is required')
    designs=list(DESIGNS) if args.design=='all' else [args.design]
    formats=range(5) if args.format=='all' else [FORMATS.index(args.format)]
    modes=[1,0] if args.accumulation=='both' else [int(args.accumulation=='local')]
    jobs=[(d,f,l) for d in designs for f in formats for l in modes];results=[]
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(args.jobs,len(jobs))) as pool:
        futures={pool.submit(run,j,args):j for j in jobs}
        for future in concurrent.futures.as_completed(futures):
            job=futures[future]
            try:r=future.result()
            except Exception as ex:r=dict(job=str(job),status='FAILED',error=str(ex));print('FAILED',job,type(ex).__name__,str(ex)[:180],flush=True)
            else:print(r['status'].upper(),r['job'],'checks=',r['checks'],flush=True)
            results.append(r)
    passed=[r for r in results if r['status']=='passed']
    if passed:
        print('\nMAC cycle performance (1 GHz stimulus; NOT measured hardware Fmax)')
        print(f"{'Job':52} {'Latency*':>9} {'II min':>7} {'MAC/cyc':>9} {'GMAC/s**':>10}")
        for r in sorted(passed,key=lambda r:r['job']):
            print(f"{r['job']:52} {r['latency_cycles_including_capture']:9} "
                  f"{r['observed_min_completion_interval_cycles']:7} "
                  f"{r['measured_macs_per_cycle']:9.4f} {r['simulated_gmac_per_second']:10.4f}")
        print('*Includes the capture stage; **at the simulation clock, includes bubbles and drain.')
    # Pipeline must preserve the combinational fixed-lane product stream.
    lookup={(r.get('design'),r.get('format'),r.get('local_accum')):r for r in results if r['status']=='passed'}
    for (d,f,l),r in list(lookup.items()):
        other=lookup.get(('four-computation',f,l))
        if d=='four-computation-pipeline' and other and r['product_hashes']!=other['product_hashes']:
            results.append(dict(job=f'pipeline_equivalence_{f}_{l}',status='FAILED',error='Product stream mismatch'))
    results.sort(key=lambda r:r['job'])
    output=ROOT/'Results_Analysis/mac_comparison.csv'
    update_comparison(output,results,kind='simulation')
    print('Results:',output)
    raise SystemExit(int(any(r['status']=='FAILED' for r in results)))
if __name__=='__main__':main()
