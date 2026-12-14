#!/usr/bin/env python3
"""Fast exploratory layer-count projections, calibrated on actual RV32I RTL.
Not full inference, actual tensor replay, or physical maximum-frequency closure.
"""
import argparse,concurrent.futures,csv,ctypes,fcntl,hashlib,json,math,re,struct,subprocess,sys,time
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent
SYSTEM=HERE.parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT/'Accelerator/Systollic_Array'))
import run_systolic_testbenches as array
MODES={'uint8':0,'int8':1,'fixed8':2,'fp8':3}
LABEL={'uint8':'unsigned','int8':'signed','fixed8':'fixed','fp8':'fp8'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def command(argv,log):
 with log.open('a') as f:subprocess.run(list(map(str,argv)),stdout=f,stderr=subprocess.STDOUT,check=True)
def fp8_value(c):
 e=c>>3;m=c&7
 return m*2.**-9 if not e else (8+m)*2.**(e-10)
def exact_fp8_table():
 vals=np.array([fp8_value(i) for i in range(127)])
 a=np.arange(256)[:,None];b=np.arange(256)[None,:];aa=a&127;bb=b&127
 products=vals[np.minimum(aa,126)]*vals[np.minimum(bb,126)]
 hi=np.minimum(np.searchsorted(vals,products),126);lo=np.maximum(hi-1,0)
 dl=products-vals[lo];dh=vals[hi]-products
 code=np.where((dl<dh)|((dl==dh)&((lo&1)==0)),lo,hi)|((a^b)&128)
 return np.where((aa==127)|(bb==127),127,code).astype(np.uint32)
def check_software(out):
 lib=out/'software_mac.so';src=HERE/'Software/software_mac.c'
 subprocess.run(['cc','-O2','-shared','-fPIC',str(src),'-o',str(lib)],check=True)
 dll=ctypes.CDLL(str(lib));f=dll.exact_fp8_product;f.argtypes=[ctypes.c_uint32,ctypes.c_uint32];f.restype=ctypes.c_uint32
 table=exact_fp8_table()
 for a in range(256):
  for b in range(256):
   if f(a,b)!=int(table[a,b]):raise RuntimeError(f'CPU FP8 reference mismatch {a},{b}')
 return table

def fixtures(n,mode):
 p=SYSTEM/'build/full'/f'proposed_{n}x{n}_{LABEL[mode]}'/'vectors.h'
 rows=[[int(x.strip().rstrip('u'),16) for x in row.split(',')]
       for row in re.findall(r'\{([^{}]+)\}',p.read_text())]
 assert len(rows)==8 and all(len(r)==4*n*n for r in rows)
 return p,rows

def expected(a,b,n,mode,table):
 result=[]
 for r in range(n):
  for c in range(n):
   total=0;nan=False
   for k in range(n):
    x,y=a[r*n+k],b[k*n+c]
    if mode=='uint8':total+=x*y
    elif mode in ('int8','fixed8'):
     x=x-256 if x&128 else x;y=y-256 if y&128 else y;p=x*y
     total+=p>>4 if mode=='fixed8' else p
    else:
     p=int(table[x,y]);nan|=(p&127)==127;mag=fp8_value(p&127) if (p&127)!=127 else 0
     total+=int(mag*512)*(-1 if p&128 else 1)
   if mode=='fp8':total=0x7fc00000 if nan else struct.unpack('<I',struct.pack('<f',total/512))[0]
   result.append(total&0xffffffff)
 return result

def calibrate(job,args,table):
 n,mode=job;out=args.out/'calibration'/f'{n}x{n}_{mode}';out.mkdir(parents=True,exist_ok=True)
 fixture,rows=fixtures(n,mode);sources=[HERE/'Software/software_mac.c',HERE/'Software/calibrate.c',SYSTEM/'Software/start.S',SYSTEM/'Software/link.ld',HERE/'Test_Bench/cpu_reference_tb.sv',SYSTEM/'vendor/picorv32/picorv32.v']
 identity=dict(runner_sha256=sha(Path(__file__)),toolchain_prefix=args.toolchain_prefix,compiler_version=subprocess.check_output([args.toolchain_prefix+'gcc','--version'],text=True).splitlines()[0],source_sha256={str(p.relative_to(ROOT)):sha(p) for p in sources},fixture_sha256=sha(fixture),mode=mode,n=n)
 signature=hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest();manifest=out/'result.json'
 if manifest.exists():
  old=json.loads(manifest.read_text())
  if old.get('signature')==signature:return old
 arrays={'inputs_a':[r[:n*n] for r in rows],'inputs_b':[r[n*n:2*n*n] for r in rows]}
 arrays['expected']=[expected(a,b,n,mode,table) for a,b in zip(arrays['inputs_a'],arrays['inputs_b'])]
 header=f'#define N {n}\n#define ELEMENTS {n*n}\n#define TEST_COUNT 8\n#define MODE {MODES[mode]}\n'
 for name,data in arrays.items():
  header+=f'static const {"volatile " if name.startswith("inputs") else ""}uint32_t {name}[8][{n*n}]={{'+','.join('{'+','.join(hex(x)+'u' for x in r)+'}' for r in data)+'};\n'
 (out/'cpu_vectors.h').write_text(header);log=out/'run.log';log.write_text('')
 command([args.toolchain_prefix+'gcc','-march=rv32i','-mabi=ilp32','-O2','-flto','-ffreestanding','-nostdlib','-msmall-data-limit=0','-mno-relax','-Wl,--build-id=none',f'-DBENCH_MODE={MODES[mode]}','-T',SYSTEM/'Software/link.ld','-I',out,SYSTEM/'Software/start.S',HERE/'Software/software_mac.c',HERE/'Software/calibrate.c','-o',out/'firmware.elf'],log)
 command([args.toolchain_prefix+'objcopy','-O','binary',out/'firmware.elf',out/'firmware.bin'],log)
 data=(out/'firmware.bin').read_bytes();data+=bytes((-len(data))%4);words=[int.from_bytes(data[i:i+4],'little') for i in range(0,len(data),4)]
 if len(words)>4096:raise RuntimeError('CPU calibration exceeds 16KiB RAM')
 words += [0]*(4096-len(words));image=out/'firmware.hex';image.write_text(''.join(f'{w:08x}\n' for w in words))
 command(['iverilog','-g2012','-s','cpu_reference_tb','-o',out/'cpu.vvp',SYSTEM/'vendor/picorv32/picorv32.v',HERE/'Test_Bench/cpu_reference_tb.sv'],log)
 command(['vvp',out/'cpu.vvp',f'+FIRMWARE={image}'],log)
 match=re.findall(r'PASS CPU reference: (\d+) cycles',log.read_text())
 if len(match)!=1:raise RuntimeError(f'No CPU success result: {log}')
 row=dict(signature=signature,identity=identity,n=n,mode=mode,cases=8,cycles=int(match[0]),cycles_per_matrix=int(match[0])/8,cycles_per_mac=int(match[0])/(8*n**3),scope='Actual RV32I software exact non-FP32 matrix kernels, including setup/result checks; not whole model inference')
 manifest.write_text(json.dumps(row,indent=2)+'\n');print('CPU CALIBRATED',n,mode,row['cycles_per_mac'],'cycles/MAC',flush=True);return row

def project_times(total,selected,sw,cpu_ghz,fraction,unselected_factor,tiles,tile_fast_ns,tile_slow_ns):
 """Return CPU and two projected hybrid times in ns under stated assumptions."""
 mac_cpu=selected*sw+(total-selected)*sw*unselected_factor
 other=mac_cpu*fraction/(1-fraction)
 cpu_ns=(mac_cpu+other)/cpu_ghz
 remaining=((total-selected)*sw*unselected_factor+other)/cpu_ghz
 return cpu_ns,remaining+tiles*tile_fast_ns,remaining+tiles*tile_slow_ns


def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--plan',type=Path,default=HERE/'build/application_plan.json')
 p.add_argument('--historical-ppa',type=Path,default=ROOT/'OpenROAD/outputs/systolic_arrays/comparison.csv')
 p.add_argument('--out',type=Path,default=HERE/'build/estimates')
 p.add_argument('--jobs',type=int,default=4)
 p.add_argument('--cpu-ghz',type=float,default=1.)
 p.add_argument('--other-work-fractions',nargs='+',type=float,default=[0.,.25,.5])
 p.add_argument('--unselected-cost-factor',type=float,default=1.)
 p.add_argument('--sync-cpu-cycles',type=float,default=2.)
 p.add_argument('--sync-accel-cycles',type=float,default=2.)
 p.add_argument('--toolchain-prefix',default='riscv64-unknown-elf-')
 args=p.parse_args()
 if args.jobs<1 or not math.isfinite(args.cpu_ghz) or args.cpu_ghz<=0 or any(not 0<=f<1 for f in args.other_work_fractions) or any(not math.isfinite(x) or x<0 for x in [args.unselected_cost_factor,args.sync_cpu_cycles,args.sync_accel_cycles]):p.error('Invalid cycle/frequency/fraction setting')
 args.out.mkdir(parents=True,exist_ok=True)
 lock=(args.out/'.run.lock').open('a')
 try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
 except BlockingIOError:p.error('Another estimator owns this output directory')
 plan=json.loads(args.plan.read_text())
 if not any(r['eligible'] for r in plan['selections']):p.error('No accepted completed application selections')
 table=check_software(args.out)
 with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
  calibration=list(pool.map(lambda j:calibrate(j,args,table),[(n,m) for n in [2,4,8] for m in MODES]))
 cal={(r['n'],r['mode']):r for r in calibration}
 historical={r['job']:r for r in csv.DictReader(args.historical_ppa.open())};rows=[];skipped=[];kernels={}
 for selection in plan['selections']:
  if not selection['eligible']:skipped.append(selection);continue
  design,mode=selection['design'],selection['mode']
  for n in [2,4,8]:
   size=n//2 if design=='four-computation-pipeline' else n
   name=f'{design}_{size}x{size}_{LABEL[mode]}'
   manifest=SYSTEM/'build/full'/name/'manifest.json';integration=json.loads(manifest.read_text());r=integration['result']
   if any(sha(ROOT/k)!=v for k,v in integration['sources'].items()):raise RuntimeError(f'Stale integration calibration: {name}')
   cycles=re.findall(r'PASS PicoRV32 firmware: (\d+) cycles',(manifest.parent/'run.log').read_text())
   if len(cycles)!=1:raise RuntimeError(f'Missing real CPU/accelerator cycle measurement: {name}')
   _,cpu_inputs=fixtures(n,mode)
   hardware_inputs=[[int(x.strip().rstrip('u'),16) for x in row.split(',')] for row in re.findall(r'\{([^{}]+)\}',(manifest.parent/'vectors.h').read_text())]
   if len(hardware_inputs)!=len(cpu_inputs) or any(a[:2*n*n]!=b[:2*n*n] for a,b in zip(cpu_inputs,hardware_inputs)):raise RuntimeError(f'CPU/hardware input fixtures differ: {name}')
   driver=float(cycles[0])/r['soc_matrices'];compute=r['expected_busy_cycles'];
   if sha(manifest.parent/'firmware.hex')!=integration['firmware_sha256'] or driver<compute:raise RuntimeError(f'Invalid firmware/cycle calibration: {name}')
   h=historical['stream_'+name]
   period=float(h['clock_period_ns']);slack=float(h['setup_wns_ns'])
   if h['status']!='completed' or h['timing_met']!='True' or float(h['hold_wns_ns'])<0 or not 0<period-slack:raise RuntimeError(f'No usable historical timing result: {name}')
   ghz=1/(period-slack);sw=cal[(n,mode)]['cycles_per_mac'];selected=selection['selected_multiply_operations_per_sample'];total=selection['total_multiply_operations_per_sample']
   kernels[name]=dict(job=name,design=design,format=mode,scalar_n=n,cases=r['soc_matrices'],cpu_software_cycles_per_matrix=cal[(n,mode)]['cycles_per_matrix'],cpu_accelerator_cycles_per_matrix_at_shared_clock=driver,cycle_speedup_at_shared_clock=cal[(n,mode)]['cycles_per_matrix']/driver,estimated_accelerator_ghz=ghz,integration_manifest_sha256=sha(manifest),integration_log_sha256=sha(manifest.parent/'run.log'),scope='Synthetic exact-software versus approximate-hardware matrix kernels; not whole inference')
   tiles=sum(math.ceil(ops/n**3) for ops in selection['selected_layer_macs'].values()) # ideal packing per selected site; shapes unavailable
   sync=args.sync_cpu_cycles/args.cpu_ghz+args.sync_accel_cycles/ghz
   tile_lower=(driver-compute)/args.cpu_ghz+compute/ghz+sync
   tile_upper=driver/args.cpu_ghz+sync
   lo,hi=sorted((tile_lower,tile_upper))
   for fraction in args.other_work_fractions:
    cpu_ns,fast_ns,slow_ns=project_times(total,selected,sw,args.cpu_ghz,fraction,args.unselected_cost_factor,tiles,lo,hi)
    rows.append(dict(model=selection['model'],design=design,format=mode,tile_size=size,scalar_n=n,selected_sites=len(selection['selected_layers']),total_sites=selection['total_sites'],saved_heldout_accuracy=selection['heldout_accuracy'],selected_macs=selected,total_macs=total,cpu_ghz=args.cpu_ghz,cpu_configuration='PicoRV32 RV32I; hardware multiply/divide/FPU absent',estimated_accelerator_ghz=ghz,historical_setup_slack_ns=slack,cpu_kernel_cycles_per_mac=sw,tested_mmio_driver_cycles_per_tile=driver,native_busy_cycles=compute,estimated_tiles=tiles,other_work_fraction=fraction,unselected_cost_factor=args.unselected_cost_factor,estimated_cpu_seconds=cpu_ns*1e-9,estimated_hybrid_seconds_lower=fast_ns*1e-9,estimated_hybrid_seconds_upper=slow_ns*1e-9,estimated_speedup_lower=cpu_ns/slow_ns,estimated_speedup_upper=cpu_ns/fast_ns,result_kind='exploratory estimate; not executed whole inference'))
 out=args.out/'estimates.csv'
 with out.open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
 with (args.out/'matrix_kernel_cycles.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(next(iter(kernels.values()))),lineterminator='\n');w.writeheader();w.writerows(kernels.values())
 record=dict(scope='Layer-operation-count projection, not full RISC-V inference or tensor replay.',assumptions=['CPU is assumed to run at requested clock; no physical CPU closure established.','Accelerator clock is 1/(historical period - setup slack), not a verified maximum or current-RTL closure.','Current hardware is single-clock. Separate-clock start/done synchronizer delays are assumed, not implemented.','sum(ceil(site MACs/N^3)) assumes ideal dense tile packing within each selected site and omits real layer shape/tail/K-reduction costs.','CPU software exact products and hardware approximate products differ; saved accuracy is not a new accuracy check.','Unselected-site cost is a user-set multiple of the measured mode-specific CPU MAC cost, not measured FP32 inference.','Other-work fraction supplies assumed bias/activation/normalization/quantization/memory costs.','MMIO calibration uses real firmware test timings, including validation/polling; it is not an optimized inference driver.','Timing range brackets zero versus full visibility of faster compute through CPU polling. External memory and inter-tile accumulation costs are not measured.'],parameters={k:str(v) if isinstance(v,Path) else v for k,v in vars(args).items()},plan_sha256=sha(args.plan),historical_ppa_sha256=sha(args.historical_ppa),cpu_calibration=calibration,skipped=skipped,estimate_rows=len(rows))
 (args.out/'methodology.json').write_text(json.dumps(record,indent=2)+'\n')
 lines=['# Exploratory inference-cost estimates','','These are layer-count projections, not executed RISC-V inference or measured accelerator maximum-frequency results.','','CPU kernel cycles were measured on actual PicoRV32 RV32I RTL, without hardware multiply/divide or an FPU. Accelerator/MMIO driver cycles come from the passing PicoRV32 integration tests. Historical slack is extrapolated to an estimated clock. All model, memory, tiling and clock-domain assumptions are listed in [methodology.json](methodology.json).','','Matrix-kernel cycle comparisons on matching input fixtures are in [matrix_kernel_cycles.csv](matrix_kernel_cycles.csv). Those compare software exact kernels with approximate hardware and include driver/result checks; they are not inference speedups.','','The table selects the best estimated configuration per model/format at the 25% other-work scenario. These optimistic packing estimates are suitable for exploration, not paper claims of measured inference speedup.','','| Model | Format | Design / tile size | Estimated accelerator GHz | Estimated speedup range |','|---|---|---|---:|---:|']
 for model in ['lenet','bert','gpt2','hubert']:
  for mode in MODES:
   candidates=[r for r in rows if r['model']==model and r['format']==mode and abs(r['other_work_fraction']-.25)<1e-9]
   if candidates:
    b=max(candidates,key=lambda r:r['estimated_speedup_lower']);lines.append(f"| {model} | {mode} | {b['design']} / {b['tile_size']} | {b['estimated_accelerator_ghz']:.3f} | {b['estimated_speedup_lower']:.2f}–{b['estimated_speedup_upper']:.2f}× |")
   else:lines.append(f'| {model} | {mode} | No accepted completed application selection | — | — |')
 lines+=['','All 0%, 25% and 50% other-work scenarios and every configuration are in [estimates.csv](estimates.csv). A speedup below 1× means the model predicts a slowdown.']
 (args.out/'SUMMARY.md').write_text('\n'.join(lines)+'\n');print('ESTIMATES:',out,'rows',len(rows),'skipped selections',len(skipped),flush=True)
if __name__=='__main__':main()
