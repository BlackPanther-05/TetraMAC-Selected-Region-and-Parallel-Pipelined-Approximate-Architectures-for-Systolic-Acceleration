#!/usr/bin/env python3
"""Actual CVA6+array kernel simulation; compile once per family/size for four modes."""
import argparse, concurrent.futures, csv, getpass, hashlib, json, os, re, subprocess, sys, tempfile, time
from pathlib import Path
HERE=Path(__file__).resolve().parent
SYSTEM=HERE.parent
ACC=SYSTEM.parent
MODES={'uint8':0,'int8':1,'fixed8':2,'fp8':3}
LABEL={'uint8':'unsigned','int8':'signed','fixed8':'fixed','fp8':'fp8'}
DESIGNS={'proposed':('RTL_proposed_Approx_t',1,[2,4,8]),'four-regions':('RTL_proposed_Approx_t_Parallel_four_regions',1,[2,4,8]),'four-computation-pipeline':('RTL_proposed_Approx_t_prallel_four_computation_pipeline',2,[1,2,4])}
# Whitespace-free scratch root (override with TETRAMAC_TMP); per-user to avoid clashes.
TMP=Path(os.environ.get('TETRAMAC_TMP',Path(tempfile.gettempdir())/f'tetramac_cva6_{getpass.getuser()}'))
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def command(cmd,log,env=None):
 with log.open('a') as f:
  p=subprocess.run(list(map(str,cmd)),stdout=f,stderr=subprocess.STDOUT,env=env)
 if p.returncode:raise RuntimeError(f'Command failed ({p.returncode}); see {log}')
def paths():
 TMP.mkdir(parents=True,exist_ok=True)
 # Verilator/Makefile manifests cannot safely consume whitespace in repository paths.
 p=TMP/'workspace'
 if p.is_symlink() and p.resolve()!=SYSTEM:raise RuntimeError(f'Existing alias points elsewhere: {p}')
 if not p.exists():p.symlink_to(SYSTEM,target_is_directory=True)
 return p

def build(design,size,args):
 alias=paths();cv=alias/'vendor/cva6';folder,tile,_=DESIGNS[design]
 out=alias/'CVA6/build'/f'{design}_{size}';out.mkdir(parents=True,exist_ok=True)
 # Resolve sibling accelerator sources through a dedicated whitespace-free root alias.
 accalias=TMP/'accelerator'
 if not accalias.exists():accalias.symlink_to(ACC,target_is_directory=True)
 files=sorted((accalias/folder).glob('*.v'))+sorted((accalias/'MAC/RTL').glob('*.v'))
 files += [accalias/'Systollic_Array/RTL/systolic_matmul.v',alias/'RTL/accelerator_stream_array.v',alias/'RTL/accelerator_core.v',alias/'CVA6/RTL/cva6_accelerator_sim.sv']
 env=dict(os.environ,CCACHE_DIR=str(TMP/'ccache'),CCACHE_TEMPDIR=str(TMP/'ccache_tmp'),CVA6_REPO_DIR=str(cv),HPDCACHE_DIR=str(cv/'core/cache_subsystem/hpdcache'),TARGET_CFG='cv64a6_imafdc_sv39')
 source_paths=[p for p in cv.rglob('*') if p.is_file() and p.suffix in ('.sv','.v','.svh','.Flist') and '.git' not in p.parts]
 source_paths += files+[HERE/'Simulation/main.cpp',Path(__file__)]
 identity=dict(sources={str(p):digest(p) for p in source_paths},verilator=subprocess.check_output(['verilator','--version'],text=True).strip(),size=size,tile=tile)
 signature=hashlib.sha256(json.dumps(identity,sort_keys=True).encode()).hexdigest()
 obj=TMP/'objects'/digest(HERE/'RTL/cva6_accelerator_sim.sv')[:12]/f'{design}_{size}'
 obj.mkdir(parents=True,exist_ok=True)
 manifest=out/'build.json';exe=obj/'Vcva6_accelerator_sim'
 if not (manifest.exists() and exe.exists() and json.loads(manifest.read_text()).get('signature')==signature):
  log=out/'build.log';log.write_text('')
  cmd=['verilator','--cc','--exe','--build','-j',str(args.compile_jobs),'--top-module','cva6_accelerator_sim','--Mdir',obj,'--timescale','1ns/1ps','-O3','--unroll-count','256','-Wno-fatal','-Wno-BLKANDNBLK','-Wno-UNOPTFLAT','-Wno-PINMISSING','-Wno-PINCONNECTEMPTY','-f',cv/'core/Flist.cva6',cv/'corev_apu/tb/ariane_axi_pkg.sv',*files,alias/'CVA6/Simulation/main.cpp',f'-GSIZE={size}',f'-GTILE={tile}','-CFLAGS','-O3 -std=c++17']
  if tile==2:cmd+=['+define+MAC_QUAD','+define+MAC_PIPE']
  print('BUILD',design,size,flush=True);command(cmd,log,env)
  manifest.write_text(json.dumps(dict(signature=signature,identity=identity),indent=2)+'\n')
 return exe,signature

def firmware(out,cpu,mode,args):
 alias=paths();root=alias/'CVA6';log=out/'compile.log';log.write_text('')
 sources=[root/'Software/start.S',root/'Software/benchmark.c']
 if cpu:sources+=[root/'Software/software_mac.c']
 if cpu:flags=['-DCPU_ONLY']
 else:
  elements=int(re.search(r"#define ELEMENTS (\d+)",(out/"vectors.h").read_text())[1])
  flags=[f'-DN={int(elements**0.5)}']
 command([args.toolchain_prefix+'gcc','-march=rv64imac_zicsr_zifencei','-mabi=lp64','-mcmodel=medany','-O2','-flto','-ffreestanding','-fno-builtin','-nostdlib','-msmall-data-limit=0','-mno-relax','-Wl,--build-id=none',f'-DBENCH_MODE={MODES[mode]}','-T',root/'Software/link.ld','-I',out,'-I',alias/'Software',*flags,*sources,'-o',out/'firmware.elf'],log)
 command([args.toolchain_prefix+'objcopy','-O','binary',out/'firmware.elf',out/'firmware.bin'],log)
 return digest(out/'firmware.bin')

def execute(exe,out,mode):
 log=out/'run.log';log.write_text('');start=time.monotonic()
 command([exe,out/'firmware.bin',MODES[mode]],log)
 m=re.findall(r'PASS CVA6 firmware: code=1 cycles=(\d+)',log.read_text())
 if len(m)!=1:raise RuntimeError(f'Missing success: {log}')
 measured=re.findall(r'MEASURED cycles=(\d+) instructions=(\d+)',log.read_text())
 if len(measured)!=1 or int(measured[0][0])==0:raise RuntimeError('Missing cycle/instruction measurement')
 audit=re.findall(r'AUDIT launches=(\d+) completions=(\d+) native_busy_cycles=(\d+) mmio_reads=(\d+) mmio_writes=(\d+) status_polls=(\d+) busy_polls=(\d+)',log.read_text())
 if len(audit)!=1:raise RuntimeError('Missing native/MMIO audit counters')
 data=dict(zip(['launches','completions','native_busy_cycles','mmio_reads','mmio_writes','status_polls','busy_polls'],map(int,audit[0])))
 data['per_matrix_native_busy_cycles']=[int(x) for x in re.findall(r'NATIVE .*busy_cycles=(\d+)',log.read_text())]
 return int(measured[0][0]),int(measured[0][1]),int(m[0]),time.monotonic()-start,data

def run_job(design,size,args):
 exe,signature=build(design,size,args);n=size*DESIGNS[design][1];rows=[]
 for mode in args.modes:
  base=HERE/'build'/f'{design}_{size}'/mode;base.mkdir(parents=True,exist_ok=True)
  hw=base/'accelerated';hw.mkdir(exist_ok=True)
  fixture=HERE/'Fixtures/accelerated'/f'{design}_{size}x{size}_{LABEL[mode]}'/'vectors.h'
  (hw/'vectors.h').write_bytes(fixture.read_bytes())
  fw=firmware(hw,False,mode,args)
  cycles,inst,boot,wall,audit=execute(exe,hw,mode)
  # Exact CPU baseline uses identical A/B fixtures and independent exact expected outputs.
  cpu=base/'cpu';cpu.mkdir(exist_ok=True)
  cpu_fixture=HERE/'Fixtures/cpu'/f'{n}x{n}_{mode}'/'cpu_vectors.h'
  (cpu/'cpu_vectors.h').write_bytes(cpu_fixture.read_bytes())
  hrows=re.findall(r'\{([^{}]+)\}',fixture.read_text())
  crows=re.findall(r'\{([^{}]+)\}',cpu_fixture.read_text())
  def nums(r):return [int(x.strip().rstrip('u'),16) for x in r.split(',')]
  if len(hrows)!=8 or any(nums(hrows[i])[:n*n]!=nums(crows[i]) or nums(hrows[i])[n*n:2*n*n]!=nums(crows[8+i]) for i in range(8)):
   raise RuntimeError('CPU/accelerator inputs do not match')
  cpu_fw=firmware(cpu,True,mode,args)
  cpu_cycles,cpu_inst,cpu_boot,cpu_wall,cpu_audit=execute(exe,cpu,mode)
  expected_busy=3*n-1+(7 if DESIGNS[design][1]==2 else 3)+(3 if mode=='fp8' else 0)
  if audit['launches']!=8 or audit['completions']!=8 or audit['per_matrix_native_busy_cycles']!=[expected_busy]*8 or audit['native_busy_cycles']!=8*expected_busy:
   raise RuntimeError(f'Native accelerator activity mismatch: {design}, {size}, {mode}, {audit}')
  if any(v for k,v in cpu_audit.items() if k!='per_matrix_native_busy_cycles') or cpu_audit['per_matrix_native_busy_cycles']:
   raise RuntimeError('CPU-only run unexpectedly used the accelerator')
  row=dict(native_busy_cycles_per_matrix=expected_busy,status_poll_reads=audit['status_polls'],busy_status_poll_reads=audit['busy_polls'],native_launches=audit['launches'],native_completions=audit['completions'],mmio_reads_including_validation=audit['mmio_reads'],mmio_writes_including_validation=audit['mmio_writes'],design=design,size=size,tile=DESIGNS[design][1],n=n,format=mode,cases=8,cpu_cycles=cpu_cycles,accelerated_cycles=cycles,cpu_instructions=cpu_inst,accelerated_instructions=inst,cpu_cpi=cpu_cycles/cpu_inst,accelerated_cpi=cycles/inst,cpu_boot_validation_cycles=cpu_boot,accelerated_boot_validation_cycles=boot,cpu_us_at_1ghz=cpu_cycles/1000,accelerated_us_at_1ghz=cycles/1000,speedup=cpu_cycles/cycles,cpu_cycles_per_mac=cpu_cycles/(8*n**3),simulation_wall_seconds=wall+cpu_wall,build_signature=signature,firmware_sha256=fw,cpu_firmware_sha256=cpu_fw,scope='Actual CVA6 RV64IMAC kernel simulation; shared assumed 1GHz; ideal AXI RAM; exact CPU vs approximate accelerator')
  (base/'result.json').write_text(json.dumps(row,indent=2)+'\n');rows.append(row)
  print('PASS',design,size,mode,'CPU',cpu_cycles,'ACCEL',cycles,'speedup',round(cpu_cycles/cycles,3),flush=True)
 return rows

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--design',choices=['all',*DESIGNS],default='all');p.add_argument('--size',type=int);p.add_argument('--modes',nargs='+',choices=list(MODES),default=list(MODES));p.add_argument('--jobs',type=int,default=2);p.add_argument('--compile-jobs',type=int,default=6);p.add_argument('--toolchain-prefix',default='riscv64-unknown-elf-');p.add_argument('--results-dir',type=Path,default=HERE/'Results',help='Output aggregate tables; use a separate folder for partial checks');args=p.parse_args()
 from setup import check
 check(args.toolchain_prefix)
 paths();jobs=[(d,s) for d,(_,_,ss) in DESIGNS.items() for s in ss if args.design in ('all',d) and (args.size is None or args.size==s)]
 if not jobs:p.error('No matching design/size')
 rows=[];start=time.monotonic()
 with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
  fs=[pool.submit(run_job,d,s,args) for d,s in jobs]
  for f in concurrent.futures.as_completed(fs):rows+=f.result()
 out=args.results_dir;out.mkdir(parents=True,exist_ok=True)
 rows.sort(key=lambda r:(r['design'],r['size'],r['format']))
 with (out/'kernel_cycles.csv').open('w') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 (out/'run.json').write_text(json.dumps(dict(scope='CVA6 RTL matrix kernels, not whole model inference or physical timing closure',core_commit=subprocess.check_output(['git','-C',str(SYSTEM/'vendor/cva6'),'rev-parse','HEAD'],text=True).strip(),configuration='cv64a6_imafdc_sv39; firmware RV64IMAC; F/D hardware present but unused',cpu_clock_ghz_assumed=1,accelerator_shared_clock_ghz_assumed=1,wall_seconds=time.monotonic()-start,rows=len(rows)),indent=2)+'\n')
 print('RESULTS',out/'kernel_cycles.csv',flush=True)
if __name__=='__main__':main()
