#!/usr/bin/env python3
"""Actual CVA6 cosimulation of a common 8x8 workload across every array size."""
import argparse,concurrent.futures,csv,json,re,subprocess,time
from pathlib import Path
import run as sim
HERE=Path(__file__).resolve().parent
SYSTEM=HERE.parent
MODES=sim.MODES

def numbers(s):return [int(x.strip().rstrip('u'),16) for x in s.split(',')]
def prepare(design,mode,out):
 largest=4 if design=='four-computation-pipeline' else 8
 p=HERE/'Fixtures/accelerated'/f'{design}_{largest}x{largest}_{sim.LABEL[mode]}'/'vectors.h'
 rows=[numbers(r) for r in re.findall(r'\{([^{}]+)\}',p.read_text())]
 c=HERE/'Fixtures/cpu'/f'8x8_{mode}'/'cpu_vectors.h'
 cr=[numbers(r) for r in re.findall(r'\{([^{}]+)\}',c.read_text())]
 assert len(rows)==8 and len(cr)==24
 assert all(rows[i][:64]==cr[i] and rows[i][64:128]==cr[8+i] for i in range(8))
 header='#define WORK_N 8\n#define TEST_COUNT 8\n'
 for key,rr,volatile in [('inputs_a',[r[:64] for r in rows],True),('inputs_b',[r[64:128] for r in rows],True),('expected_accel',[r[128:192] for r in rows],False),('expected_cpu',cr[16:24],False)]:
  header+='static const '+('volatile ' if volatile else '')+f'uint32_t {key}[8][64]={{'+','.join('{'+','.join(hex(x)+'u' for x in r)+'}' for r in rr)+'};\n'
 (out/'common_vectors.h').write_text(header)
 return sim.digest(p),sim.digest(c)
def firmware(out,n,mode,cpu,args):
 alias=sim.paths();src=alias/'CVA6/Software';log=out/'compile.log';log.write_text('')
 flags=['-DCPU_ONLY'] if cpu else []
 sources=[src/'start.S',src/'common_workload.c']+([src/'software_mac.c'] if cpu else [])
 sim.command([args.toolchain_prefix+'gcc','-march=rv64imac_zicsr_zifencei','-mabi=lp64','-mcmodel=medany','-O2','-flto','-ffreestanding','-fno-builtin','-nostdlib','-msmall-data-limit=0','-mno-relax','-Wl,--build-id=none',f'-DBENCH_MODE={MODES[mode]}',f'-DARRAY_N={n}',*flags,'-T',src/'link.ld','-I',out,'-I',alias/'Software',*sources,'-o',out/'firmware.elf'],log)
 sim.command([args.toolchain_prefix+'objcopy','-O','binary',out/'firmware.elf',out/'firmware.bin'],log)
 return sim.digest(out/'firmware.bin')
def job(design,size,args):
 exe,signature=sim.build(design,size,args);tile=sim.DESIGNS[design][1];n=size*tile;result=[]
 for mode in args.modes:
  out=HERE/'build/common_workload'/f'{design}_{size}'/mode;out.mkdir(parents=True,exist_ok=True)
  inputs=prepare(design,mode,out);paths={};measurements={}
  for cpu,name in [(False,'accelerated'),(True,'cpu')]:
   p=out/name;p.mkdir(exist_ok=True);(p/'common_vectors.h').write_bytes((out/'common_vectors.h').read_bytes())
   fw=firmware(p,n,mode,cpu,args);cycles,inst,boot,wall,audit=sim.execute(exe,p,mode)
   measurements[name]=dict(cycles=cycles,instructions=inst,boot_validation_cycles=boot,wall_seconds=wall,audit=audit,firmware_sha256=fw)
  h=measurements['accelerated'];c=measurements['cpu'];jobs=8*(8//n)**3
  expected_busy=3*n-1+(7 if tile==2 else 3)+(3 if mode=='fp8' else 0)
  a=h['audit']
  if a['launches']!=jobs or a['completions']!=jobs or a['per_matrix_native_busy_cycles']!=[expected_busy]*jobs or a['native_busy_cycles']!=jobs*expected_busy:raise RuntimeError('Native job/latency mismatch')
  if c['audit']['launches'] or c['audit']['completions']:raise RuntimeError('CPU used accelerator')
  row=dict(design=design,size=size,tile=tile,scalar_n=n,scalar_pes=n*n,format=mode,workload='8 matrices, each 8x8 @ 8-term reduction',workload_macs=8*8**3,hardware_jobs=jobs,cpu_cycles=c['cycles'],accelerated_cycles=h['cycles'],speedup=c['cycles']/h['cycles'],cpu_us_at_1ghz=c['cycles']/1000,accelerated_us_at_1ghz=h['cycles']/1000,cpu_instructions=c['instructions'],accelerated_instructions=h['instructions'],native_busy_cycles_per_job=expected_busy,status_poll_reads=a['status_polls'],cpu_firmware_sha256=c['firmware_sha256'],accelerated_firmware_sha256=h['firmware_sha256'],build_signature=signature,scope='Actual CVA6 common-workload tiled MMIO kernel simulation at shared assumed 1GHz; no full inference')
  (out/'result.json').write_text(json.dumps(dict(row=row,measurements=measurements,fixture_sha256=inputs,source_sha256={str(p):sim.digest(p) for p in [Path(__file__),HERE/'Software/common_workload.c',HERE/'Software/software_mac.c',HERE/'Software/start.S',HERE/'Software/link.ld']}),indent=2)+'\n')
  result.append(row);print('PASS COMMON',design,size,mode,'jobs',jobs,'CPU',c['cycles'],'ACCEL',h['cycles'],'speedup',round(row['speedup'],4),flush=True)
 return result

def summarize(rows,out):
 names={'proposed':'Proposed','four-regions':'Four-region','four-computation-pipeline':'Pipeline'}
 lines=['# CVA6: identical-workload comparison across array sizes','','Every configuration computes the **same eight 8×8 matrix multiplications**, each with K=8: 4,096 scalar MACs total. CPU and accelerator both run at an assumed shared 1GHz. This is actual RTL cosimulation with ideal AXI RAM, not whole inference or physical CPU timing closure.','','Smaller physical arrays tile M/N/K in software. Timed accelerator work includes packing/loading operands, starting/polling each hardware job, reading results and merging partial sums. Every final output is checked against the matching full-8×8 reference. The CPU performs the same exact scalar C workload for every configuration. Accelerator products are approximate.','','## All physical arrays on the same workload','','| Family | Tile-grid size | Scalar array | Scalar PEs | Hardware jobs | UINT8 speedup | INT8 speedup | Fixed8 speedup | FP8 speedup |','|---|---|---|---:|---:|---:|---:|---:|---:|']
 for design,(_,tile,sizes) in sim.DESIGNS.items():
  for size in sizes:
   rr=[r for r in rows if r['design']==design and r['size']==size];v={r['format']:r['speedup'] for r in rr};n=size*tile
   lines.append(f'| {names[design]} | {size}×{size} | {n}×{n} | {n*n} | {8*(8//n)**3} | '+' | '.join(f'{v[m]:.4f}×' if m in v else '—' for m in MODES)+' |')
 lines+=['','## Equal tile-grid comparison','','At tile-grid SIZE=2 or SIZE=4, the pipeline has four scalar lanes per tile while the other families have one. It therefore has **4× as many scalar PEs** and twice the scalar array dimension. This comparison includes that hardware-resource advantage; it does not isolate the effect of adding pipeline registers.','','| Tile-grid size | Format | Proposed cycles | Four-region cycles | Pipeline cycles | Pipeline time advantage vs proposed |','|---|---|---:|---:|---:|---:|']
 for size in (2,4):
  for mode in MODES:
   rr={r['design']:r for r in rows if r['size']==size and r['format']==mode}
   if len(rr)!=3:continue
   a,b,c=(rr[d] for d in names)
   lines.append(f"| {size}×{size} | {mode} | {a['accelerated_cycles']} | {b['accelerated_cycles']} | {c['accelerated_cycles']} | {a['accelerated_cycles']/c['accelerated_cycles']:.4f}× |")
 lines+=['','## Equal scalar-PE comparison','','Pipeline SIZE=1/2/4 should be matched to proposed/four-region SIZE=2/4/8 for equal 4/16/64 scalar PEs. At a shared clock, all have the same peak scalar updates per cycle. Pipeline latency and software polling can differ. The equal tile-grid and equal scalar-PE comparisons answer different questions; the ranking must always state which one is used.','','The earlier kernel table changed the mathematical matrix size with the physical array size. It was valid as a small-kernel calibration but did not provide this common-workload equal-grid comparison. Its equality at equal scalar PE count should not have been generalized into an equal-tile-grid conclusion.','','FP8 partial sums are decoded into exact 2^-9 integer units and merged without using the CVA6 FPU; NaNs are preserved. For these <=8-term dot products all finite sums fit exactly in FP32. Signed/unsigned/fixed partial sums are merged as 32-bit integers without overflow for this workload. No new accelerator RTL was introduced.','','Raw counts and firmware identities: [common_workload_cycles.csv](common_workload_cycles.csv). Detailed counters/goldens are in `../build/common_workload/`.']
 (out/'COMMON_WORKLOAD_COMPARISON.md').write_text('\n'.join(lines)+'\n')
def main():
 from setup import check
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--modes',nargs='+',choices=list(MODES),default=list(MODES));p.add_argument('--jobs',type=int,default=2);p.add_argument('--compile-jobs',type=int,default=8);p.add_argument('--toolchain-prefix',default='riscv64-unknown-elf-');args=p.parse_args()
 check(args.toolchain_prefix)
 rows=[];start=time.monotonic()
 with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
  futures=[pool.submit(job,d,s,args) for d,(_,_,sizes) in sim.DESIGNS.items() for s in sizes]
  for f in concurrent.futures.as_completed(futures):rows+=f.result()
 # All common-input CPU baselines must be bit/cycle identical across physical configurations.
 for mode in args.modes:
  baseline={(r['cpu_cycles'],r['cpu_instructions'],r['cpu_firmware_sha256']) for r in rows if r['format']==mode}
  if len(baseline)!=1:raise RuntimeError('Common-workload CPU baseline differs across arrays')
 out=HERE/'Results';rows.sort(key=lambda r:(r['design'],r['size'],r['format']))
 with (out/'common_workload_cycles.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 summarize(rows,out)
 (out/'common_workload_verification.json').write_text(json.dumps(dict(status='PASS',configurations=len(rows),final_matrices_checked=16*len(rows),hardware_jobs_observed=sum(r['hardware_jobs'] for r in rows),same_cpu_workload_across_all_arrays=True,all_final_outputs_checked=True,all_native_launches_completions_busy_cycles_checked=True,wall_seconds=time.monotonic()-start,source_sha256={p.name:sim.digest(p) for p in [Path(__file__),HERE/'Software/common_workload.c']},csv_sha256=sim.digest(out/'common_workload_cycles.csv')),indent=2)+'\n')
 print('COMMON WORKLOAD RESULTS',out/'COMMON_WORKLOAD_COMPARISON.md',flush=True)
if __name__=='__main__':main()
