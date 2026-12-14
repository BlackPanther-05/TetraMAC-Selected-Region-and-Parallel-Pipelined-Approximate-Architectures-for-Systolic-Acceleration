#!/usr/bin/env python3
"""ZCU106 DSP-free systolic P&R, routed timing search, checked SDF VCD/SAIF power.
Does not program the board. Reuses exactly the existing MAC/multiplier XDC/Tcl.
"""
import argparse,concurrent.futures,csv,hashlib,json,math,shutil,signal,sys
from pathlib import Path
from systolic_fpga_support import ROOT,ACC,DESIGNS,FORMATS,FPGA,BOARDS,engine,initialize,make_spec,validated_source,finish_row
from run_systolic_testbenches import digest

def run_signature(s,args):
 files=list(s['sources'])+[s['vcd'],Path(__file__).resolve(),ROOT/'systolic_fpga_support.py',
  ACC/'MAC/mac_fpga_support.py',ACC.parent/'Multiplier/run_fpga_synthesis.py',ACC.parent/'Multiplier/fpga_activity.py',
  FPGA/'constraints/zcu106.xdc',*sorted((FPGA/'tcl').glob('*.tcl'))]
 config={k:getattr(args,k) for k in ['zcu106_part','threads','min_period','max_period','max_trials','period_tolerance',
  'power_vectors','min_saif_coverage_pct','max_unknown_pct','ambient_c']}
 # Include the installed Vivado launcher identity/version directory; do not
 # reuse results from a different requested installation or tool binary.
 config['vivado']=str(Path(args.vivado).resolve())
 if Path(args.vivado).is_file():files.append(Path(args.vivado))
 data=dict(job=s['job'],configuration=config,files={str(p):digest(p) for p in files})
 return hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()

def main():
 ap=argparse.ArgumentParser(description=__doc__)
 ap.add_argument('--design',choices=['all',*DESIGNS],default='all')
 ap.add_argument('--size',type=int,help='MAC tile rows/columns, as in the functional runner')
 ap.add_argument('--format',choices=['all',*FORMATS],default='all')
 ap.add_argument('--boards',nargs='+',choices=['zcu106'],default=['zcu106'])
 ap.add_argument('--jobs',type=int,default=5);ap.add_argument('--threads',type=int,default=1)
 ap.add_argument('--dsp',choices=['without_dsp'],default='without_dsp')
 ap.add_argument('--vivado',default=shutil.which('vivado') or 'vivado')
 ap.add_argument('--zcu106-part',default=None)
 ap.add_argument('--min-period',type=float,default=.5);ap.add_argument('--max-period',type=float,default=100.)
 ap.add_argument('--max-trials',type=int,default=10);ap.add_argument('--period-tolerance',type=float,default=.05)
 ap.add_argument('--power-vectors',type=int,default=65536,help='Maximum clock snapshots; replay crops at last complete recorded frame')
 ap.add_argument('--min-saif-coverage-pct',type=float,default=95.)
 ap.add_argument('--max-unknown-pct',type=float,default=.1)
 ap.add_argument('--ambient-c',type=float,default=25.)
 ap.add_argument('--timeout',type=float,default=7200.,help='Per-tool-command timeout, seconds')
 ap.add_argument('--comparison',type=Path,default=ROOT/'Results_Analysis/systolic_comparison.csv')
 ap.add_argument('--keep-build',action='store_true')
 ap.add_argument('--prepare-only',action='store_true',help='Validate and prepare RTL/XDC/VCD replay without running Vivado or updating CSV')
 ap.add_argument('--force',action='store_true',help='Rerun even when a matching successful signature exists')
 ap.add_argument('--list',action='store_true',help='List selected configurations without creating files')
 args=ap.parse_args()
 if args.jobs<1 or not 1<=args.threads<=8 or args.max_trials<2 or args.power_vectors<2:ap.error('Invalid jobs/threads/trials/vector count')
 if not 0<args.min_period<args.max_period or args.period_tolerance<=0:ap.error('Invalid timing search bounds')
 if not 0<=args.min_saif_coverage_pct<=100 or not 0<=args.max_unknown_pct<=100:ap.error('Invalid activity thresholds')
 if not math.isfinite(args.timeout) or args.timeout<=0:ap.error('timeout must be positive and finite')
 designs=list(DESIGNS) if args.design=='all' else [args.design];keys=[]
 for d in designs:
  sizes=DESIGNS[d][3] if args.size is None else [args.size]
  if any(s not in DESIGNS[d][3] for s in sizes):ap.error(f'{d}: choose sizes {DESIGNS[d][3]}')
  keys.extend((d,s,f) for s in sizes for f in (range(5) if args.format=='all' else [FORMATS.index(args.format)]))
 if args.list:
  for d,s,f in keys:print(d,f'{s}x{s} tiles',f'{s*DESIGNS[d][1]}x{s*DESIGNS[d][1]} PEs',FORMATS[f],'zcu106',args.dsp)
  print(len(keys),'FPGA configurations');return
 if not args.prepare_only:
  tool=shutil.which(args.vivado)
  if not tool:ap.error('Vivado not found; source the Vivado settings64.sh first')
  args.vivado=str(Path(tool).resolve())
  for exe in ['xvlog','xelab','xsim']:
   if not (Path(args.vivado).parent/exe).is_file():ap.error(f'Missing Vivado companion: {exe}')
  try:import matplotlib,numpy
  except ImportError:ap.error('matplotlib and numpy are required for implementation images')
 # Verify exact constraint/methodology parity before an expensive run.
 for name in ['constraints/zcu106.xdc','tcl/implement.tcl','tcl/power.tcl','tcl/images.tcl']:
  if digest(FPGA/name)!=digest(ACC/'MAC/FPGA'/name):ap.error(f'Constraint/flow differs from MAC reference: {name}')
 initialize();specs=[make_spec(*key) for key in keys]
 all_rows=list(csv.DictReader(args.comparison.open())) if args.comparison.exists() else []
 prior={r['job']:r for r in all_rows if r.get('record_type')!='fpga'}
 previous={r['job']:r for r in all_rows if r.get('record_type')=='fpga'}
 tasks=[];signatures={};skipped=0
 try:
  for s in specs:
   validated_source(s,prior);signature=run_signature(s,args);signatures[s['job']]=signature
   old=previous.get(f'{s["job"]}/fpga/zcu106/without_dsp',{})
   reusable=(old.get('fpga_status')=='passed' and old.get('fpga_systolic_run_signature')==signature
    and Path(old.get('fpga_image','')).is_file() and Path(old.get('fpga_power_report','')).is_file())
   if reusable and not args.force and not args.prepare_only:
    print('SKIP matching completed result:',s['job'],flush=True);skipped+=1
   else:tasks.append((s,'zcu106',args.dsp))
 except (ValueError,FileNotFoundError,KeyError) as exc:ap.error(str(exc))
 print(f'{len(tasks)} selected to run, {skipped} reused; up to {min(args.jobs,len(tasks))} jobs x {args.threads} threads; per-job archive -> CSV -> cleanup',flush=True)
 signal.signal(signal.SIGTERM,lambda *_:engine.stop_tools())
 def work(task):
  s,_,_=task;row=engine.execute(task,args,prior)
  row['fpga_systolic_run_signature']=signatures[s['job']]
  row['fpga_flow_engine_sha256']=digest(ACC.parent/'Multiplier/run_fpga_synthesis.py')
  row['fpga_systolic_adapter_sha256']=digest(ROOT/'systolic_fpga_support.py')
  try:finish_row(row,s)
  except Exception as exc:
   row.update(fpga_status='failed',status='fpga_failed',fpga_error=f'Array activity accounting: {exc}',
    fpga_dynamic_energy_pj_per_product='',fpga_dynamic_energy_pj_per_mac_update='')
  if row['fpga_status']=='prepared':return row
  if args.keep_build or row['fpga_status']=='failed':
   reports=Path(row['fpga_report_dir']);engine.archive_reports(Path(row['fpga_work_dir']),reports)
   row.update(fpga_cleanup_status=('retained_for_failure_diagnosis' if row['fpga_status']=='failed' else 'retained_by_request'),fpga_build_artifacts_retained=True)
   engine.update_comparison(args.comparison,[row],kind='fpga')
   (reports/'result.json').write_text(json.dumps(row,indent=2,default=str)+'\n')
  else:engine.commit_and_cleanup(row,args.comparison)
  return row
 failures=0;pool=concurrent.futures.ThreadPoolExecutor(max_workers=max(1,min(args.jobs,len(tasks))))
 pending=set();iterator=iter(tasks)
 try:
  for _ in range(min(args.jobs,len(tasks))):pending.add(pool.submit(work,next(iterator)))
  while pending:
   completed,pending=concurrent.futures.wait(pending,return_when=concurrent.futures.FIRST_COMPLETED)
   for future in completed:
    row=future.result();failures+=row['fpga_status'] not in ('passed','prepared')
    print(row['job'],row['fpga_status'],row.get('fpga_error',''),flush=True)
    if not engine.STOP.is_set():
     task=next(iterator,None)
     if task is not None:pending.add(pool.submit(work,task))
   if engine.STOP.is_set():raise KeyboardInterrupt
 except BaseException:
  engine.stop_tools()
  for future in pending:future.cancel()
  raise
 finally:pool.shutdown(wait=True,cancel_futures=True)
 if not args.prepare_only:print('Systolic comparison CSV:',args.comparison)
 raise SystemExit(int(bool(failures)))
if __name__=='__main__':main()
