#!/usr/bin/env python3
"""DSP-free MAC FPGA characterization: routed search, SDF VCD -> SAIF power.

Shares the multiplier implementation engine; keeps MAC projects/reports separate.
No physical FPGA programming. Eighteen jobs default, 1 Vivado thread per job.
"""
import argparse,concurrent.futures,csv,hashlib,json,math,shutil,signal,sys
from pathlib import Path
from mac_fpga_support import ROOT,ACC,DESIGNS,FORMATS,FPGA,engine,initialize,make_spec

BOARDS=json.loads((FPGA/'boards.json').read_text())

def validated_source(spec):
    vcd=spec['vcd'];manifest=vcd.with_name('activity_manifest.json')
    if not vcd.is_file() or not manifest.is_file():
        raise FileNotFoundError(f'Run MAC testbench with VCD enabled first: {spec["job"]}')
    info=json.loads(manifest.read_text())
    if info['job']!=spec['job'] or hashlib.sha256(vcd.read_bytes()).hexdigest()!=info['vcd_sha256']:
        raise ValueError('Activity VCD/manifest identity mismatch')
    for name,digest in info['sources'].items():
        if not Path(name).is_file() or hashlib.sha256(Path(name).read_bytes()).hexdigest()!=digest:
            raise ValueError(f'Stale activity VCD after RTL/testbench change: {name}')


def finish_row(row):
    """Use actual committed updates, not ideal occupied products/cycle."""
    row['fpga_timing_scope']='Native MAC plus benchmark input/output registers; includes all wrapper resources'
    row['fpga_operation']='Non-fused multiply then accumulate; one independent accumulator per lane'
    if 'fpga_period_ns' in row:
        row['fpga_peak_mac_updates_per_second']=row.get('fpga_peak_products_per_second','')
    row['fpga_dynamic_energy_pj_per_product']=''
    if row['fpga_status']=='passed':
        directory=Path(row['fpga_work_dir']);activity=directory/'activity'
        counts=dict(line.split('\t') for line in (activity/'activity_counts.tsv').read_text().splitlines())
        p=json.loads((directory/'power_metrics.json').read_text())
        unit=p['timescale'].split();scale={'s':1e9,'ms':1e6,'us':1e3,'ns':1,'ps':1e-3,'fs':1e-6}[unit[1]]*int(unit[0])
        duration_ns=p['duration_ticks']*scale;completed=int(counts['completed'])
        if completed<=0 or duration_ns<=0:raise ValueError('No completed MAC updates in measured activity window')
        rate=completed*1e9/duration_ns
        row.update(fpga_activity_accepted_tokens=int(counts['accepted']),fpga_activity_completed_mac_updates=completed,
            fpga_activity_duration_ns=duration_ns,fpga_measured_mac_updates_per_second=rate,
            fpga_dynamic_energy_pj_per_mac_update=float(row['fpga_dynamic_power_w'])*duration_ns*1000/completed,
            fpga_activity_replay_policy='Every input rising edge from functional VCD, including bubbles/reset/control; routed max-SDF simulation',
            fpga_energy_denominator='Actual output-valid MAC updates in the SAIF measurement interval; includes fill/drain overhead')
        # A MAC update consumes one multiplier result per lane. Keep the legacy
        # column as an explicit alias, not the original peak-throughput estimate.
        row['fpga_dynamic_energy_pj_per_product']=row['fpga_dynamic_energy_pj_per_mac_update']


def execute(task,args,simulation_rows):
    spec,board,mode=task
    row=engine.execute(task,args,simulation_rows)
    row['local_accum']=spec['local']
    row['fpga_flow_engine_sha256']=hashlib.sha256((ACC.parent/'Multiplier/run_fpga_synthesis.py').read_bytes()).hexdigest()
    row['fpga_mac_adapter_sha256']=hashlib.sha256((ROOT/'mac_fpga_support.py').read_bytes()).hexdigest()
    try:finish_row(row)
    except Exception as exc:
        row.update(fpga_status='failed',status='fpga_failed',fpga_error=f'Activity accounting: {exc}',
                   fpga_dynamic_energy_pj_per_product='',fpga_dynamic_energy_pj_per_mac_update='')
    return row


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--design',choices=['all',*DESIGNS],default='all')
    ap.add_argument('--format',choices=['all',*FORMATS],default='all')
    ap.add_argument('--accumulation',choices=['both','local','external'],default='both')
    ap.add_argument('--boards',nargs='+',choices=list(BOARDS),default=list(BOARDS))
    ap.add_argument('--jobs',type=int,default=18);ap.add_argument('--threads',type=int,default=1)
    ap.add_argument('--dsp',choices=['without_dsp'],default='without_dsp')
    ap.add_argument('--vivado',default=shutil.which('vivado') or 'vivado')
    for board in BOARDS:ap.add_argument('--'+board+'-part',default=None)
    ap.add_argument('--min-period',type=float,default=.5);ap.add_argument('--max-period',type=float,default=100.)
    ap.add_argument('--max-trials',type=int,default=10);ap.add_argument('--period-tolerance',type=float,default=.05)
    ap.add_argument('--power-vectors',type=int,default=65536,help='Maximum clocked VCD snapshots, not changed states')
    ap.add_argument('--min-saif-coverage-pct',type=float,default=95.)
    ap.add_argument('--max-unknown-pct',type=float,default=.1)
    ap.add_argument('--ambient-c',type=float,default=25.)
    ap.add_argument('--timeout',type=float,default=7200.)
    ap.add_argument('--comparison',type=Path,default=ROOT/'Results_Analysis/mac_comparison.csv')
    ap.add_argument('--keep-build',action='store_true',help='Retain checkpoints, VCD/SAIF and projects after reporting')
    ap.add_argument('--prepare-only',action='store_true',help='Prepare copied RTL and VCD replay inputs without running Vivado or updating CSV')
    ap.add_argument('--list',action='store_true',help='List selected jobs without writing files')
    args=ap.parse_args()
    if args.jobs<1 or not 1<=args.threads<=8 or args.max_trials<2 or args.power_vectors<2:ap.error('Invalid jobs/threads/trials/vectors')
    if not 0<args.min_period<args.max_period or args.period_tolerance<=0:ap.error('Invalid period bounds/tolerance')
    if not 0<=args.min_saif_coverage_pct<=100 or not 0<=args.max_unknown_pct<=100:ap.error('Invalid activity thresholds')
    if args.timeout<=0 or not math.isfinite(args.timeout):ap.error('timeout must be positive and finite')
    designs=list(DESIGNS) if args.design=='all' else [args.design]
    formats=range(5) if args.format=='all' else [FORMATS.index(args.format)]
    modes=[1,0] if args.accumulation=='both' else [int(args.accumulation=='local')]
    keys=[(d,f,l) for d in designs for f in formats for l in modes]
    if args.list:
        for d,f,l in keys:
            for b in args.boards:print(d,FORMATS[f],'local' if l else 'external',b,args.dsp)
        print(f'{len(keys)*len(args.boards)} FPGA configurations');return
    if not args.prepare_only:
        tool=shutil.which(args.vivado)
        if not tool:ap.error('Vivado not found; source your Vivado settings64.sh first')
        args.vivado=str(Path(tool).resolve())
        for exe in ['xvlog','xelab','xsim']:
            if not (Path(args.vivado).parent/exe).is_file():ap.error(f'Missing Vivado companion executable: {exe}')
        try:import matplotlib,numpy
        except ImportError:ap.error('Install matplotlib and numpy for placed/routed images')
    initialize()
    specs=[make_spec(*k) for k in keys]
    prior={}
    if args.comparison.exists():
        prior={r['job']:r for r in csv.DictReader(args.comparison.open()) if r.get('record_type')!='fpga'}
    # Validate once before any expensive implementation starts.
    try:
        for spec in specs:
            validated_source(spec)
            validation=prior.get(spec['job'],{})
            if validation.get('status')!='passed' or validation.get('vcd_file')!=str(spec['vcd']):
                raise ValueError(f'No passing VCD-enabled MAC validation row: {spec["job"]}')
    except (ValueError,FileNotFoundError) as exc:ap.error(str(exc))
    tasks=[(s,b,args.dsp) for s in specs for b in args.boards]
    signal.signal(signal.SIGTERM,lambda *_:engine.stop_tools())
    failures=0
    try:
        # Bounded scheduling: each slot commits and cleans its own configuration
        # before another configuration occupies that slot.
        def work(task):
            row=execute(task,args,prior)
            if row['fpga_status']=='prepared':return row
            if args.keep_build:
                reports=Path(row['fpga_report_dir']);engine.archive_reports(Path(row['fpga_work_dir']),reports)
                row.update(fpga_cleanup_status='retained_by_request',fpga_build_artifacts_retained=True)
                engine.update_comparison(args.comparison,[row],kind='fpga')
                (reports/'result.json').write_text(json.dumps(row,indent=2,default=str)+'\n')
            else:engine.commit_and_cleanup(row,args.comparison)
            return row
        pool=concurrent.futures.ThreadPoolExecutor(max_workers=min(args.jobs,len(tasks)))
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
    except KeyboardInterrupt:
        engine.stop_tools();raise SystemExit(130)
    print('MAC comparison CSV:',args.comparison)
    raise SystemExit(int(bool(failures)))

if __name__=='__main__':main()
