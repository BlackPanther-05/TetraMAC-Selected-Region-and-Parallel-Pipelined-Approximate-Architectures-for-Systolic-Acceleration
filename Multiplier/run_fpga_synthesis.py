#!/usr/bin/env python3
"""Concurrent DSP-free routed timing and VCD-driven power characterization.

Registered out-of-context IP benchmarks, not board bitstreams. Every result is
saved to Results_Analysis/comparison.csv before disposable build cleanup.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
import csv
import fcntl
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import time
import threading

from run_testbenches import ROOT, jobs, artifact_paths
from comparison_store import update_comparison
from fpga_activity import extract_inputs, vcd_to_saif

FPGA=ROOT/'FPGA'
BOARDS=json.loads((FPGA/'boards.json').read_text())
STOP=threading.Event()
PROCESS_LOCK=threading.Lock()
ACTIVE_PROCESSES=set()
IMAGE_LOCK=threading.Lock()


def stop_tools():
    """Stop scheduling/launching and terminate all currently tracked tool groups."""
    STOP.set()
    with PROCESS_LOCK:processes=list(ACTIVE_PROCESSES)
    for process in processes:
        try:os.killpg(process.pid,signal.SIGTERM)
        except ProcessLookupError:pass
    deadline=time.monotonic()+5
    for process in processes:
        try:process.wait(timeout=max(.01,deadline-time.monotonic()))
        except subprocess.TimeoutExpired:
            try:os.killpg(process.pid,signal.SIGKILL)
            except ProcessLookupError:pass


def tcl(value):
    """A literal Tcl word; do not interpolate paths as Tcl code."""
    return '"'+str(value).replace('\\','\\\\').replace('"','\\"').replace('$','\\$').replace('[','\\[').replace(']','\\]')+'"'


def config(path, **values):
    path=Path(path)
    with path.open('w') as stream:
        for key,value in values.items():
            if isinstance(value,(list,tuple)):
                stream.write(f'set {key} [list '+ ' '.join(tcl(v) for v in value)+']\n')
            else:stream.write(f'set {key} {tcl(value)}\n')
    return path


def describe(job):
    jid,bench,sources,_,cwd,_,plusargs=job
    core='-core/' in jid;quad=jid.startswith('four-computation')
    fmt='core' if core else bench.parent.name
    width=int(jid.split('/')[1][1:]) if core else 32 if fmt=='Floating_point' else 8
    if core:
        module='approx_t';level=int(jid.rsplit('level',1)[1]);mask=(1<<(level+1))-1
    else:
        text=bench.read_text()
        module=re.search(r'`define DESIGN_MODULE\s+(\w+)',text)[1]
        match=re.search(r'`define CONF_MASK\s+(\d+)\s*\x27b([01]+)',text)
        mask=int(match[2],2) if match else 0
    vcd=next((p for p in artifact_paths(bench,cwd,plusargs) if p.suffix=='.vcd'),None)
    a,b,r=('x','y','f') if core else ('A','B','R')
    lanes=4 if quad else 1
    ports=[p+(str(i) if quad else '') for i in range(lanes) for p in (a,b)]
    outputs=[r+(str(i) if quad else '') for i in range(lanes)]
    return dict(job=jid,design=jid.split('/')[0],format=fmt,width=width,module=module,mask=mask,
                pipelined=jid.startswith('four-computation-pipeline'),
                power_mode=('low' if '-power-low' in jid else 'high') if '-power-' in jid else '',
                products_per_cycle=2 if '-power-low' in jid else lanes,
                input_width=width-1 if core else width,output_width=2*width if core or fmt not in ('Floating_point','FP8_E4M3') else width,
                mask_width=width-2 if core else 22 if width==32 else 6,ports=ports,outputs=outputs,
                sources=sources,vcd=vcd,lanes=lanes,quad=quad,core=core)


def wrapper(spec):
    ib,ob=spec['input_width'],spec['output_width'];ports=spec['ports'];outs=spec['outputs']
    lines=['`timescale 1ns/1ps','module fpga_top(', ' input clk,',
           ',\n'.join(([' input low_power_mode'] if spec.get('power_mode') else [])+[f' input [{ib-1}:0] {p}' for p in ports]+[f' output reg [{ob-1}:0] {p}' for p in outs]),');']
    if spec.get('power_mode'):lines.append(' reg low_power_mode_q;')
    for p in ports:lines.append(f' reg [{ib-1}:0] {p}_q;')
    for p in outs:lines.append(f' wire [{ob-1}:0] {p}_comb;')
    connections=[f'.{p}({p}_q)' for p in ports]+[f'.{p}({p}_comb)' for p in outs]
    if spec.get('pipelined'):
        connections += ['.clk(clk)',".rst(1'b0)"]
        for i in range(4):connections += [f".in_valid{i}(1'b1)",f'.out_valid{i}()']
        if spec.get('power_mode'):
            # Keep the same runtime-capable hardware in both implementations.
            # Select a constant mode in the activity bench, never in synthesis.
            connections += ['.low_power_mode(low_power_mode_q)']
            for i in range(4):connections += [f'.in_ready{i}()']
    for i in range(spec['lanes'] if not spec['design'].startswith(('proposed','four-regions','four-computation')) else 0):
        suffix=str(i) if spec['quad'] else ''
        connections.append(f".Conf_Bit_Mask{suffix}({spec['mask_width']}'d{spec['mask']})")
    parameter=f" #(.WIDTH({spec['width']}))" if spec['core'] else ''
    lines += [f" {spec['module']}{parameter} u_dut("+', '.join(connections)+');',' always @(posedge clk) begin']
    if spec.get('power_mode'):lines.append('  low_power_mode_q <= low_power_mode;')
    lines += [f'  {p}_q <= {p};' for p in ports]+[f'  {p} <= {p}_comb;' for p in outs]+[' end','endmodule']
    return '\n'.join(lines)+'\n'


def run(command,cwd,log,timeout):
    with Path(log).open('w') as stream:
        with PROCESS_LOCK:
            if STOP.is_set():raise RuntimeError('FPGA queue interrupted before tool launch')
            process=subprocess.Popen([str(c) for c in command],cwd=cwd,stdout=stream,
                                     stderr=subprocess.STDOUT,start_new_session=True)
            ACTIVE_PROCESSES.add(process)
        try:
            code=process.wait(timeout=timeout)
        except (subprocess.TimeoutExpired,KeyboardInterrupt):
            try:os.killpg(process.pid,signal.SIGTERM)
            except ProcessLookupError:pass
            try:process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid,signal.SIGKILL);process.wait()
            raise
        finally:
            with PROCESS_LOCK:ACTIVE_PROCESSES.discard(process)
        if code:raise subprocess.CalledProcessError(code,command)
    text=Path(log).read_text(errors='replace')
    if re.search(r'(?m)^\s*(?:ERROR:|FATAL_ERROR:|Fatal:)',text):
        raise RuntimeError(f'Tool reported an error; see {log}')


def vivado(args, script, cfg, directory, name):
    run([args.vivado,'-mode','batch','-nojournal','-log',directory/f'{name}.vivado.log',
         '-source',FPGA/'tcl'/script,'-tclargs',cfg],directory,directory/f'{name}.log',args.timeout)


def number_report(text,label):
    match=re.search(r'\|\s*'+re.escape(label)+r'\s*\|\s*([\d.]+)',text,re.I)
    if not match:raise ValueError(f'Missing report value: {label}')
    return float(match[1])


def supply_power(path):
    """Avoid rounding sub-mW dynamic power to zero in the text summary."""
    import xml.etree.ElementTree as ET
    from decimal import Decimal
    root=ET.parse(path).getroot()
    section=next((s for s in root.iter('section') if s.get('title')=='Power Supply Summary'),None)
    if section is None:raise ValueError('No supply-power table in report_power XML')
    rows=list(section.iter('tablerow'));headers=[];dynamic=Decimal(0);static=Decimal(0);count=0
    for row in rows:
        names=[c.get('contents','').strip() for c in row.findall('tableheader')]
        if names:headers=names;continue
        cells=[c.get('contents','').strip() for c in row.findall('tablecell')]
        if not cells or cells[0].lower()=='total':continue
        if not headers:raise ValueError('Missing supply-power column headings')
        voltage=Decimal(cells[headers.index('Voltage (V)')])
        dynamic+=voltage*Decimal(cells[headers.index('Dynamic (A)')])
        static+=voltage*Decimal(cells[headers.index('Static (A)')]);count+=1
    if not count:raise ValueError('Empty supply-power table')
    return dict(dynamic_w=float(dynamic),
                power_precision='Dynamic: XML supply V*I; total/static: report summary rounded to 1 mW')


def read_metrics(directory):
    with (directory/'metrics.tsv').open() as stream:
        result=dict(line.rstrip('\n').split('\t',1) for line in stream if '\t' in line)
    for key in ('period_ns','wns_ns','whs_ns','datapath_delay_ns','core_datapath_delay_ns','core_wns_ns'):result[key]=float(result[key])
    for key in ('luts','flip_flops','dsps','brams','carry_cells','unrouted_nets'):result[key]=int(result[key])
    summary=(directory/'timing_summary.rpt').read_text()
    # Standard Vivado min/max summary: WNS TNS failing total, WHS THS failing
    # total, WPWS TPWS failing total. Parse WPWS and all three failing counts.
    match=re.search(r'WNS\(ns\).*?\n\s*-+[^\n]*\n\s*([^\n]+)',summary,re.S)
    if not match:raise ValueError('Cannot parse Vivado timing-summary table')
    values=match[1].split()
    if len(values)<12:raise ValueError('Incomplete setup/hold/pulse-width summary')
    result.update(wpws_ns=float(values[8]),setup_failing_endpoints=int(values[2]),
                  hold_failing_endpoints=int(values[6]),pulse_failing_endpoints=int(values[10]))
    # check_timing emits count summaries, even when detailed messages are absent.
    for check in ('no_clock','unconstrained_internal_endpoints','no_input_delay','no_output_delay'):
        count=re.search(r'checking\s+'+check+r'\s*\((\d+)\)',summary,re.I)
        if not count:raise ValueError(f'Missing timing constraint coverage check: {check}')
        result[check]=int(count[1])
    result['timing_passed']=(min(result['wns_ns'],result['whs_ns'],result['wpws_ns'])>=0 and
        result['unrouted_nets']==0 and all(result[k]==0 for k in ('setup_failing_endpoints','hold_failing_endpoints',
        'pulse_failing_endpoints','no_clock','unconstrained_internal_endpoints','no_input_delay','no_output_delay')))
    return result


def prune_trial(directory):
    """Keep small trial reports, but discard a losing trial's implementation."""
    keep={'.rpt','.log','.json','.tsv','.tcl','.txt'}
    for path in directory.iterdir():
        if path.is_symlink():path.unlink()
        elif path.is_dir():shutil.rmtree(path)
        elif path.suffix not in keep:path.unlink()


def archive_reports(work, destination):
    """Retain results/diagnostics, never VCD/SAIF/WDB/checkpoint/project caches."""
    destination.mkdir(parents=True,exist_ok=True)
    keep={'.rpt','.log','.json','.tsv','.xdc','.tcl'}
    skip={'.Xil','xsim.dir','project','.cache','.gen','.runs','.sim'}
    for base,dirs,files in os.walk(work,followlinks=False):
        dirs[:]=[d for d in dirs if d not in skip and not (Path(base)/d).is_symlink()]
        for name in files:
            source=Path(base)/name
            if source.is_symlink() or source.suffix not in keep:continue
            target=destination/source.relative_to(work)
            target.parent.mkdir(parents=True,exist_ok=True)
            if source.suffix=='.log' and source.stat().st_size>1024*1024:
                with source.open('rb') as src,target.open('wb') as dst:
                    src.seek(-1024*1024,os.SEEK_END)
                    dst.write(b'[Log truncated: final 1 MiB retained]\n');shutil.copyfileobj(src,dst)
            else:shutil.copy2(source,target)


def commit_and_cleanup(row, comparison):
    """Archive -> durable CSV -> remove work -> confirm cleanup -> next task.

    An archive/CSV failure stops the queue without deleting uncommitted evidence.
    A cleanup failure also stops the queue so disk usage cannot accumulate.
    """
    work=Path(row['fpga_work_dir'])
    allowed=(FPGA/'work').resolve()
    if work.is_symlink() or not work.resolve().is_relative_to(allowed) or work.resolve()==allowed:
        raise ValueError(f'Refusing cleanup outside an individual FPGA work directory: {work}')
    reports=Path(row['fpga_report_dir'])
    if reports.resolve().is_relative_to(work.resolve()):
        raise ValueError('Persistent reports cannot be inside the disposable workspace')
    if work.exists():archive_reports(work,reports)
    elif not reports.exists():raise RuntimeError('Both workspace and permanent reports are missing')
    if row.get('fpga_power_report'):
        original=Path(row['fpga_power_report'])
        if original.is_relative_to(work):row['fpga_power_report']=str(reports/original.relative_to(work))
    if row['fpga_status']=='passed':
        for path in (row.get('fpga_image'),row.get('fpga_power_report')):
            if not path or not Path(path).is_file():raise RuntimeError('Missing permanent image/power report; retaining workspace')
    row.update(fpga_project_dir='',fpga_checkpoint='',fpga_saif_file='',
               fpga_cleanup_status='pending',fpga_build_artifacts_retained=True)
    (reports/'result.json').write_text(json.dumps(row,indent=2,default=str))
    update_comparison(comparison,[row],kind='fpga')
    try:
        if work.exists():shutil.rmtree(work)
    except OSError as exc:
        row.update(fpga_cleanup_status='failed',fpga_cleanup_error=str(exc))
        update_comparison(comparison,[row],kind='fpga')
        (reports/'result.json').write_text(json.dumps(row,indent=2,default=str))
        raise RuntimeError('Cleanup failed; stopped before starting another configuration') from exc
    row.update(fpga_cleanup_status='deleted',fpga_build_artifacts_retained=False)
    update_comparison(comparison,[row],kind='fpga')
    (reports/'result.json').write_text(json.dumps(row,indent=2,default=str))


def search(spec,board,mode,directory,sources,args):
    minimum,maximum=args.min_period,args.max_period
    trials=[];best=None;low=minimum;high=None
    def trial(period):
        nonlocal best
        period=round(round(period/.002)*.002,3);td=directory/f'trial_{len(trials):02d}_{period:.4f}ns';td.mkdir()
        cfg=config(td/'config.tcl',THREADS=args.threads,TRIAL_DIR=td,PART=board['part'],
                   SOURCES=sources,XDC=FPGA/board['xdc'],PERIOD_NS=period,DSP_MODE=mode)
        vivado(args,'implement.tcl',cfg,td,'implementation')
        result=read_metrics(td);result['directory']=str(td)
        if mode=='without_dsp' and result['dsps']!=0:raise ValueError('DSP-free implementation contains DSP primitives')
        trials.append(result)
        if result['timing_passed'] and (best is None or period<best['period_ns']):
            previous=best
            best=result
            if previous is not None:
                prune_trial(Path(previous['directory']))
        else:
            prune_trial(td)
        (directory/'frequency_search.json').write_text(json.dumps(trials,indent=2))
        print(f"{spec['job']} {board['part']} {mode}: {period:.4f} ns WNS={result['wns_ns']:.3f}, WHS={result['whs_ns']:.3f}, pass={result['timing_passed']}",flush=True)
        return result['timing_passed']
    period=min(max(board['initial_period_ns'],minimum),maximum)
    while len(trials)<args.max_trials:
        passed=trial(period)
        if passed:high=period;break
        low=period
        if period>=maximum:break
        period=min(maximum,period*1.5)
    if high is None:raise RuntimeError('No fully routed setup/hold/pulse-width passing period in search bounds')
    if low==minimum and high>minimum and len(trials)<args.max_trials:
        if trial(minimum):high=minimum
    while high-low>args.period_tolerance and len(trials)<args.max_trials:
        mid=(low+high)/2
        if trial(mid):high=mid
        else:low=mid
    best['search_lower_bound_ns']=low;best['search_resolution_ns']=high-low
    best['search_status']='minimum_bound_passed' if high==minimum else 'bracketed' if high-low<=args.period_tolerance else 'trial_budget_reached'
    return best


def gate_bench(spec,period,metadata,activity):
    ib=spec['input_width'];ob=spec['output_width'];ports=spec['ports'];outs=spec['outputs'];bits=ib*len(ports)
    # 100 ns GSR release, then 8 clocks before measurement (including the
    # one-cycle registered datapath). Inputs change on falling clock edges.
    warmup=math.ceil(100/period)+(20 if spec.get('power_mode')=='low' else 12 if spec.get('pipelined') else 8)
    text=['`timescale 1ns/1ps','module gate_tb;',f' localparam real PERIOD={period:.6f};',
          ' reg clk=0; always #(PERIOD/2.0) clk=~clk;',
          *([f" reg low_power_mode=1'b{int(spec['power_mode']=='low')};"] if spec.get('power_mode') else []),
          *[f' reg [{ib-1}:0] {p}=0;' for p in ports],*[f' wire [{ob-1}:0] {p};' for p in outs],
          f" reg [{bits-1}:0] vectors[0:{metadata['vectors']-1}];",' integer i;',
          ' fpga_top dut('+','.join(['.clk(clk)']+(['.low_power_mode(low_power_mode)'] if spec.get('power_mode') else [])+[f'.{p}({p})' for p in ports+outs])+');',
          ' initial begin',f'  $readmemh("inputs.hex",vectors); repeat({warmup}) @(negedge clk);',
          f"  for(i=0;i<{metadata['vectors']};i=i+1) begin",'   {'+','.join(ports)+'}=vectors[i];',
          '   @(negedge clk);','  end',f'  repeat({16 if spec.get("power_mode")=="low" else 8 if spec.get("pipelined") else 4}) @(negedge clk); $finish;',' end','endmodule']
    (activity/'gate_tb.v').write_text('\n'.join(text)+'\n')
    return warmup*period


def power(spec,best,directory,activity,args):
    td=Path(best['directory']);metadata=json.loads((activity/'inputs.json').read_text())
    warmup=gate_bench(spec,best['period_ns'],metadata,activity)
    bin_dir=Path(args.vivado).resolve().parent
    glbl=bin_dir.parent/'data/verilog/src/glbl.v'
    if not glbl.exists():raise FileNotFoundError(f'Cannot locate Vivado glbl.v: {glbl}')
    run([bin_dir/'xvlog',td/'routed.v',activity/'gate_tb.v',glbl],activity,activity/'xvlog.log',args.timeout)
    run([bin_dir/'xelab','gate_tb','glbl','-L','simprims_ver','-L','unisims_ver','-L','secureip',
         '--debug','all','--mt','off' if args.threads==1 else str(args.threads),'--timescale','1ns/1ps',
         '--sdfmax',f'/gate_tb/dut={td / "routed.sdf"}','-s','fpga_power'],activity,activity/'xelab.log',args.timeout)
    sim=activity/'simulate.tcl'
    sim.write_text('open_vcd routed.vcd\nlog_vcd [get_objects -r /gate_tb/dut/*]\nrun all\nclose_vcd\nquit\n')
    run([bin_dir/'xsim','fpga_power','-tclbatch',sim],activity,activity/'xsim.log',args.timeout)
    result=vcd_to_saif(activity/'routed.vcd',activity/'routed.saif',warmup_ns=warmup,allowed_nets=td/'net_names.txt')
    if result['known_transitions']==0:raise ValueError('SAIF has no known switching transitions')
    if result['unknown_time_pct']>args.max_unknown_pct:raise ValueError(f"Post-route waveform contains {result['unknown_time_pct']:.3f}% unknown time")
    cfg=config(directory/'power_config.tcl',CHECKPOINT=td/'routed.dcp',OUTPUT_DIR=directory,
               SAIF=activity/'routed.saif',AMBIENT_C=args.ambient_c)
    vivado(args,'power.tcl',cfg,directory,'power')
    text=(directory/'power.rpt').read_text()
    confidence=re.search(r'\|\s*Confidence Level\s*\|\s*([^|]+)',text)
    # Vivado prints matched-net counts during read_saif; preserve and require
    # them so zero-annotation cannot masquerade as simulation-driven power.
    log=(directory/'power.log').read_text()
    match=re.search(r'Design\s+nets\s+matched\s*=\s*(\d+)\s+of\s+(\d+)',log,re.I)
    if match is None:raise ValueError('Cannot establish SAIF annotation coverage; inspect power.log')
    matched,total=map(int,match.groups())
    coverage=100*matched/total if total else 0
    if matched==0 or coverage<args.min_saif_coverage_pct:
        raise ValueError(f'SAIF annotated {matched}/{total} nets ({coverage:.2f}%), below the required coverage')
    result.update(total_w=number_report(text,'Total On-Chip Power (W)'),dynamic_w=number_report(text,'Dynamic (W)'),
                  static_w=number_report(text,'Device Static (W)'),confidence=confidence[1].strip() if confidence else 'unavailable',
                  matched_nets=matched,total_design_nets=total,coverage_pct=coverage)
    result['reported_summary_dynamic_w']=result['dynamic_w']
    refined=supply_power(directory/'power.xml')
    if abs(refined['dynamic_w']-result['dynamic_w'])>.001:
        raise ValueError('XML supply dynamic power disagrees with on-chip summary beyond report precision')
    result.update(refined)
    (directory/'power_metrics.json').write_text(json.dumps(result,indent=2))
    return result


def render_images(directory,output,title):
    # Matplotlib has global state; only rendering is serialized, not tool runs.
    with IMAGE_LOCK:_render_images(directory,output,title)


def _render_images(directory,output,title):
    os.environ.setdefault('MPLCONFIGDIR',str(FPGA/'cache/matplotlib'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    with (directory/'placement.csv').open() as stream:cells=list(csv.DictReader(stream))
    with (directory/'routed_tiles.csv').open() as stream:tiles=list(csv.DictReader(stream))
    if not cells or not tiles:raise ValueError('No physical placement/routing data to render')
    fig,axes=plt.subplots(1,2,figsize=(16,9),sharex=True,sharey=True)
    for family,color in [('LUT','tab:blue'),('FD','tab:green'),('DSP','tab:red'),('RAMB','tab:purple'),('CARRY','tab:orange'),('BUFG','black')]:
        subset=[c for c in cells if c['primitive'].startswith(family)]
        if subset:axes[0].scatter([int(c['tile_x']) for c in subset],[int(c['tile_y']) for c in subset],s=9,alpha=.65,c=color,label=family)
    axes[0].legend();axes[0].set_title('Final placed primitives (tile coordinates)')
    values=np.array([int(t['pip_count']) for t in tiles])
    points=axes[1].scatter([int(t['tile_x']) for t in tiles],[int(t['tile_y']) for t in tiles],c=np.log1p(values),s=10,cmap='inferno')
    fig.colorbar(points,ax=axes[1],label='log(1 + routed PIP count)')
    axes[1].set_title('Actual routed PIP tile occupancy')
    for ax in axes:ax.set_xlabel('Tile X');ax.set_ylabel('Tile Y');ax.set_aspect('equal',adjustable='box')
    fig.suptitle(title);fig.tight_layout();output.parent.mkdir(parents=True,exist_ok=True)
    fig.savefig(output,dpi=200);plt.close(fig)


def execute(task,args,simulation_rows):
    spec,board_name,mode=task;board=dict(BOARDS[board_name])
    if mode!='without_dsp':raise ValueError('Only DSP-free implementations are supported')
    board['part']=getattr(args,board_name+'_part') or board['part']
    folder=FPGA/'work'/board_name/mode/spec['job'];folder.mkdir(parents=True,exist_ok=True)
    # Never silently reuse stale checkpoints/activity from a different RTL run.
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ');directory=folder/stamp;directory.mkdir()
    row=dict(simulation_rows.get(spec['job'],{}))
    row.update(job=f"{spec['job']}/fpga/{board_name}/{mode}",source_job=spec['job'],record_type='fpga',status='fpga_pending',
        design=spec['design'],format=spec['format'],fpga_board=board_name,fpga_part=board['part'],
        fpga_dsp_mode=mode,fpga_status='preparing',fpga_project_dir=str(directory),
        fpga_work_dir=str(directory),
        fpga_report_dir=str(FPGA/'reports'/board_name/mode/spec['job']/stamp),
        fpga_flow='Registered OOC; routed period search; VCD replay with max SDF -> SAIF -> routed power',
        fpga_parallel_lanes=spec['lanes'],fpga_ambient_c=args.ambient_c,
        fpga_timing_scope='Input/output-registered benchmark, one internal cycle; includes wrapper resources',
        fpga_completed_utc='')
    if spec.get('pipelined'):
        row.update(pipeline_stages=4,fpga_timing_scope='Four-stage native pipelines plus benchmark input/output registers; initiation interval 1 per lane; includes wrapper resources')
    if spec.get('power_mode'):
        row.update(power_mode=spec['power_mode'],fpga_timing_scope='Clock-enable/operand-isolated four-stage pipelines; high 4 products/clock, low 2 products/clock, includes benchmark registers')
    # Simulation-row throughput is unrelated to FPGA timing. Keep it only as
    # original evidence; clear any old unmeasured hardware values before updates.
    row.update(hardware_delay_ns='',hardware_fmax_mhz='',timing_note='FPGA run not completed')
    try:
        src=directory/'rtl';src.mkdir();sources=[];digest=hashlib.sha256()
        for index,path in enumerate(spec['sources']):
            original=Path(path).read_text();digest.update(str(path).encode());digest.update(original.encode())
            policy='no'
            text=re.sub(r'(\buse_dsp\s*=\s*)"[^"]*"',lambda m:m[1]+'"'+policy+'"',original,flags=re.I)
            text=re.sub(r'(?m)^(\s*)module\b',lambda m:m[1]+f'(* use_dsp = "{policy}" *) module',text)
            target=src/f'{index:02d}_{Path(path).name}';target.write_text(text);sources.append(target)
        generated=src/'fpga_top.v';generated.write_text(wrapper(spec));sources.append(generated)
        digest.update(generated.read_bytes());row['fpga_rtl_sha256']=digest.hexdigest()
        row['fpga_constraints_sha256']=hashlib.sha256((FPGA/board['xdc']).read_bytes()).hexdigest()
        # Copy the selected constraint into the project for provenance.
        shutil.copy2(FPGA/board['xdc'],directory/'board.xdc')
        activity=directory/'activity';activity.mkdir()
        if spec['vcd'] is None or not spec['vcd'].is_file():raise FileNotFoundError(f"Missing VCD for {spec['job']}; run run_testbenches.py first")
        metadata=extract_inputs(spec['vcd'],spec['ports'],activity/'inputs.hex',args.power_vectors)
        row.update(fpga_stimulus_sha256=hashlib.sha256((activity/'inputs.hex').read_bytes()).hexdigest(),fpga_source_vcd=str(spec['vcd']),fpga_activity_vectors=metadata['vectors'],
                   fpga_activity_replay_policy=metadata['replay_policy'],fpga_activity_scope=metadata['source_scope'])
        (directory/'manifest.json').write_text(json.dumps(dict(row,source_files=list(map(str,spec['sources'])),
                 copied_sources=list(map(str,sources)),arguments=vars(args)),indent=2,default=str))
        if args.prepare_only:
            config(directory/'preview_config.tcl',THREADS=args.threads,TRIAL_DIR=directory/'trial_preview',
                   PART=board['part'],SOURCES=sources,XDC=directory/'board.xdc',
                   PERIOD_NS=board['initial_period_ns'],DSP_MODE=mode)
            row['fpga_status']='prepared';return row
        best=search(spec,dict(board,xdc=str(directory/'board.xdc')),mode,directory,sources,args)
        td=Path(best['directory'])
        row.update(fpga_status='timing_passed',hardware_delay_ns=best['core_datapath_delay_ns'],
            hardware_fmax_mhz=1000/best['period_ns'],fpga_period_ns=best['period_ns'],fpga_wns_ns=best['wns_ns'],
            fpga_whs_ns=best['whs_ns'],fpga_wpws_ns=best['wpws_ns'],fpga_luts=best['luts'],
            fpga_worst_path_delay_ns=best['datapath_delay_ns'],fpga_core_wns_ns=best['core_wns_ns'],
            fpga_core_fmax_estimate_mhz=1000/(best['period_ns']-best['core_wns_ns']),
            fpga_io_assumption='Falling-edge input launch; OOC port routes estimated, not board IO signoff',
            fpga_flip_flops=best['flip_flops'],fpga_dsps=best['dsps'],fpga_brams=best['brams'],
            fpga_carry_cells=best['carry_cells'],fpga_checkpoint=str(td/'routed.dcp'),fpga_vivado_version=best['vivado_version'],
            fpga_search_status=best['search_status'],fpga_search_resolution_ns=best['search_resolution_ns'],
            fpga_products_per_cycle=spec['products_per_cycle'],fpga_peak_products_per_second=spec['products_per_cycle']*1e9/best['period_ns'],
            timing_note='Highest tested timing-clean frequency within configured search bounds; not a global optimum')
        image_dir=FPGA/'images'/board_name/mode/spec['job']/stamp;image_dir.mkdir(parents=True)
        cfg=config(directory/'images_config.tcl',CHECKPOINT=td/'routed.dcp',OUTPUT_DIR=image_dir)
        vivado(args,'images.tcl',cfg,directory,'images')
        image=image_dir/'placed_and_routed.png';render_images(image_dir,image,f"{spec['job']} | {board_name} | {mode} | {1000/best['period_ns']:.2f} MHz")
        row['fpga_image']=str(image)
        p=power(spec,best,directory,activity,args)
        row.update(fpga_status='passed',fpga_power_frequency_mhz=1000/best['period_ns'],fpga_total_power_w=p['total_w'],fpga_dynamic_power_w=p['dynamic_w'],
            fpga_static_power_w=p['static_w'],fpga_power_precision=p['power_precision'],fpga_reported_summary_dynamic_w=p['reported_summary_dynamic_w'],fpga_power_confidence=p['confidence'],fpga_saif_matched_nets=p['matched_nets'],fpga_saif_coverage_pct=p['coverage_pct'],
            fpga_saif_unknown_time_pct=p['unknown_time_pct'],fpga_saif_file=p['saif_file'],
            fpga_power_report=str(directory/'power.rpt'),fpga_activity_model='Post-route max-SDF timing simulation; VCD-derived SAIF',
            fpga_dynamic_energy_pj_per_product=p['dynamic_w']*best['period_ns']*1000/spec['products_per_cycle'])
    except Exception as exc:
        row.update(fpga_status='interrupted' if STOP.is_set() else 'failed',fpga_error=f'{type(exc).__name__}: {exc}')
    except KeyboardInterrupt:
        row.update(fpga_status='interrupted',fpga_error='Interrupted by user; queue stopped')
    row['status']='fpga_'+row['fpga_status']
    row['fpga_completed_utc']=datetime.now(timezone.utc).isoformat()
    (directory/'result.json').write_text(json.dumps(row,indent=2,default=str))
    return row


def reset_generated_outputs(comparison):
    """Explicit reset: preserve code/constraints and non-FPGA simulation data."""
    for name in ('work','projects','activity','images','reports','cache'):
        path=FPGA/name
        if path.is_symlink():path.unlink()
        elif path.exists():shutil.rmtree(path)
    comparison=Path(comparison)
    if comparison.exists():
        with comparison.open() as stream:
            reader=csv.DictReader(stream);fields=reader.fieldnames;rows=list(reader)
        old=[r for r in rows if r.get('record_type')=='fpga']
        if old:
            archive=comparison.with_name('fpga_previous_summary.csv')
            with archive.open('w',newline='') as stream:
                writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader();writer.writerows(old)
        update_comparison(comparison,[r for r in rows if r.get('record_type')!='fpga'],kind='reset')


def run_queue(tasks,args,prior):
    """At most jobs uncommitted workspaces; replace a job only after cleanup.

    Workers run isolated tool flows. The coordinator alone archives, commits
    CSV rows and cleans them, so result writes are serialized and backpressure
    includes completed jobs waiting for their archive/cleanup.
    """
    STOP.clear()
    failed=0;interrupted=False;fatal=None;iterator=iter(tasks)
    with ThreadPoolExecutor(max_workers=min(args.jobs,len(tasks))) as executor:
        pending={}
        def submit_next():
            if STOP.is_set():return
            task=next(iterator,None)
            if task is not None:pending[executor.submit(execute,task,args,prior)]=task
        for _ in range(min(args.jobs,len(tasks))):submit_next()
        while pending:
            current=None
            try:
                done,_=wait(pending,timeout=.5,return_when=FIRST_COMPLETED)
                for future in done:
                    current=future
                    row=future.result()
                    if not args.prepare_only:commit_and_cleanup(row,args.comparison)
                    pending.pop(future)
                    failed+=row['fpga_status']=='failed'
                    print(f"{row['fpga_status'].upper()}: {row['job']}"+(f" | {row['fpga_error']}" if row.get('fpga_error') else ''),flush=True)
                    if row['fpga_status']=='interrupted':interrupted=True;stop_tools()
                    submit_next()
            except KeyboardInterrupt:
                interrupted=True;stop_tools()
                print('Stopping tools; committing and cleaning active jobs before exit...',flush=True)
            except Exception as exc:
                # Do not start more work after an uncommitted result or cleanup
                # failure. Drain existing workers, retaining uncommitted files.
                fatal=fatal or exc;stop_tools()
                if current is not None:pending.pop(current,None)
                print(f'Queue stopped: {type(exc).__name__}: {exc}',flush=True)
    if fatal:raise RuntimeError('FPGA queue stopped after persistence/cleanup failure; uncommitted work retained') from fatal
    return failed,interrupted


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--design',default='all',choices=['all']+sorted({j[0].split('/')[0] for j in jobs()}))
    parser.add_argument('--filter',default='',help='Substring in simulation job ID, e.g. Unsigned_int or w24')
    parser.add_argument('--boards',nargs='+',choices=list(BOARDS),default=list(BOARDS))
    parser.add_argument('--dsp',nargs='+',choices=['without_dsp'],default=['without_dsp'])
    parser.add_argument('--jobs',type=int,default=18,help='Concurrent isolated configurations; each slot is reused after CSV commit and cleanup (default 18)')
    parser.add_argument('--threads',type=int,default=1,help='Threads per Vivado/xelab process (1..8, default 1)')
    parser.add_argument('--vivado',default=shutil.which('vivado') or 'vivado')
    for name in BOARDS:parser.add_argument('--'+name+'-part',default=None,help='Override full package/speed-grade part')
    parser.add_argument('--min-period',type=float,default=.5)
    parser.add_argument('--max-period',type=float,default=100.)
    parser.add_argument('--period-tolerance',type=float,default=.05,help='Routed frequency-search resolution, ns')
    parser.add_argument('--max-trials',type=int,default=10)
    parser.add_argument('--power-vectors',type=int,default=65536,help='Max changed input states replayed from source VCD')
    parser.add_argument('--min-saif-coverage-pct',type=float,default=95.,help='Reject insufficient SAIF design-net annotation')
    parser.add_argument('--max-unknown-pct',type=float,default=.1,help='Reject post-warmup unknown waveform time above this percentage')
    parser.add_argument('--ambient-c',type=float,default=25.)
    parser.add_argument('--timeout',type=float,default=7200,help='Seconds per tool stage')
    parser.add_argument('--comparison',type=Path,default=ROOT/'Results_Analysis/comparison.csv')
    parser.add_argument('--list',action='store_true',help='List configurations; no files written')
    parser.add_argument('--prepare-only',action='store_true',help='Prepare copied RTL, constraints and VCD-derived inputs, without Vivado or CSV changes')
    parser.add_argument('--clean-only',action='store_true',help='Delete generated FPGA builds/images/reports and old FPGA CSV rows, preserving simulation results; do not synthesize')
    args=parser.parse_args()
    if args.jobs<1 or not 1<=args.threads<=8 or args.max_trials<2 or args.power_vectors<2:parser.error('Invalid jobs/threads/trials/vector count')
    if not 0<args.min_period<args.max_period or args.period_tolerance<=0 or args.timeout<=0:parser.error('Invalid search bounds/tolerance/timeout')
    if not 0<=args.min_saif_coverage_pct<=100:parser.error('SAIF coverage must be within 0..100')
    if not 0<=args.max_unknown_pct<=100:parser.error('Unknown percentage must be within 0..100')
    selected=[describe(j) for j in jobs() if (args.design=='all' or j[0].split('/')[0]==args.design) and args.filter in j[0]]
    tasks=[(s,b,d) for s in selected for b in dict.fromkeys(args.boards) for d in dict.fromkeys(args.dsp)]
    if not tasks:parser.error('No matching configurations')
    if args.list:
        for s,b,d in tasks:print(s['job'],b,getattr(args,b+'_part') or BOARDS[b]['part'],d)
        print(f'{len(tasks)} configurations');return 0
    FPGA.mkdir(parents=True,exist_ok=True)
    lock=(FPGA/'.runner.lock').open('a')
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close();parser.error('Another FPGA runner is active; only one queue may use disk at a time')
    if args.clean_only:
        reset_generated_outputs(args.comparison)
        print('Generated FPGA outputs and FPGA summary rows cleared; scripts, constraints and simulation results preserved')
        lock.close();return 0
    if not args.prepare_only:
        found=shutil.which(args.vivado)
        if found is None:parser.error('Vivado is unavailable; source its settings64.sh first')
        args.vivado=found
    prior={}
    if args.comparison.exists():
        with args.comparison.open() as stream:prior={r['job']:r for r in csv.DictReader(stream) if r.get('record_type')!='fpga'}
    print(f'{len(tasks)} DSP-free configurations; up to {min(args.jobs,len(tasks))} concurrent jobs x {args.threads} tool threads; per-job archive -> CSV -> cleanup',flush=True)
    try:
        failed,interrupted=run_queue(tasks,args,prior)
    finally:lock.close()
    if interrupted:return 130
    if not args.prepare_only:print(f'Results: {args.comparison}')
    print(f'{len(tasks)} configurations; {failed} failed')
    return int(bool(failed))


if __name__=='__main__':raise SystemExit(main())
