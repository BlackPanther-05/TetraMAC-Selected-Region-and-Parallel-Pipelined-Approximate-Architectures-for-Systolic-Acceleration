#!/usr/bin/env python3
"""Run canonical multiplier benches with Icarus Verilog, from any directory.

No simulations run with --list or --dry-run. Outputs use existing bench paths;
running again overwrites those CSV/VCD files. Matched stimuli are used across multiplier designs within each format.
Use --legacy-benches for the original base/proposed benches. Their proposed_1..6
labels all use the same current RTL, which has no configuration-mask port.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import time

from results_analysis import error_metrics, switching_metrics, write_report
from format_reference import format_metrics

ROOT = Path(__file__).resolve().parent
TB = ROOT / 'Test_Bench'
COMMON = TB / 'SOTA/common'


def jobs(legacy=False):
    for design in ('base', 'proposed', 'AMPPS', 'OPACT', 'PCTM', 'scaleTRIM', 'four-regions', 'four-computation', 'four-computation-pipeline'):
        if design in ('base', 'proposed'):
            rtl = ROOT / ('RTL_base' if design == 'base' else 'RTL_proposed_Approx_t')
            benches = sorted(p for folder in ('Unsigned_int', 'Signed_int', 'Fixed_point', 'Floating_point', 'FP8_E4M3')
                             for p in (TB / folder).glob('*.v')
                             if re.search(r'_L[0-5]\.v$' if design == 'base' else r'_proposed_[1-6]\.v$', p.name))
            if not legacy:
                benches = sorted((TB / 'Comparison' / design).rglob('*.v'))
        elif design in ('four-regions','four-computation','four-computation-pipeline'):
            rtl = ROOT / ('RTL_proposed_Approx_t_prallel_four_computation_pipeline' if design=='four-computation-pipeline' else 'RTL_proposed_Approx_t_Parallel_four_regions' if design=='four-regions' else 'RTL_proposed_Approx_t_Parallel_four_computation')
            benches = sorted(p for p in (TB / design).rglob('*.v') if not p.parent.name.startswith('w'))
        else:
            rtl = ROOT / 'RTL_SOTA' / design
            benches = sorted((TB / 'SOTA' / design).rglob('*.v'))
        sources = sorted(rtl.glob('*.v'))
        for bench in benches:
            extra = [COMMON / 'sota_fp8_e4m3_wrappers.v'] if design not in ('base', 'proposed', 'four-regions', 'four-computation','four-computation-pipeline') and bench.parent.name == 'FP8_E4M3' else []
            text = bench.read_text()
            match = re.search(r'^module\s+(\w+)', text, re.M)
            top = match.group(1) if match else 'tb'
            yield f'{design}/{bench.parent.name}/{bench.stem}', bench, sources + extra, top, ROOT, [], []
    for design, folder, rtl, levels in (
        ('base-core', 'approx_t', 'RTL_base', range(6)),
        ('proposed-core', 'RTL_proposed_Approx_t', 'RTL_proposed_Approx_t', range(1)),
        ('four-regions-core', 'RTL_proposed_Approx_t_Parallel_four_regions', 'RTL_proposed_Approx_t_Parallel_four_regions', range(1)),
    ):
        for width in (8, 24):
            for level in levels:
                bench = TB / folder / 'tb_approx_t.v'
                yield (f'{design}/w{width}/level{level}', bench,
                       sorted((ROOT / rtl).glob('*.v')), 'tb_approx_t', bench.parent,
                       [f'-Ptb_approx_t.WIDTH={width}'], [f'+width={width}', f'+level={level}'])

    for width in (8,24):
        bench=TB/'four-computation'/f'w{width}'/'tb_approx_t.v'
        yield (f'four-computation-core/w{width}/level0',bench,
               sorted((ROOT/'RTL_proposed_Approx_t_Parallel_four_computation').glob('*.v')),
               'tb_approx_t',ROOT,[],[])

    for width in (8,24):
        bench=TB/'four-computation-pipeline'/f'w{width}'/'tb_approx_t.v'
        yield (f'four-computation-pipeline-core/w{width}/level0',bench,
               sorted((ROOT/'RTL_proposed_Approx_t_prallel_four_computation_pipeline').glob('*.v')),
               'tb_approx_t',ROOT,[],[])

    for mode in ('high','low'):
        design=f'four-computation-pipeline-power-{mode}'
        sources=sorted((ROOT/'RTL_proposed_Approx_t_parallel_four_computation_pipeline_power_modes').glob('*.v'))
        for bench in sorted((TB/design).rglob('*.v')):
            if bench.parent.name.startswith('w'):
                width=int(bench.parent.name[1:])
                yield (f'{design}-core/w{width}/level0',bench,sources,'tb_approx_t',ROOT,[],[])
            else:
                yield (f'{design}/{bench.parent.name}/{bench.stem}',bench,sources,'tb',ROOT,[],[])


def output_dirs(bench, cwd):
    # Includes RESULT_CSV/VCD_FILE macro strings in SOTA benches.
    for name in re.findall(r'"([^"\n]+\.(?:csv|vcd))"', bench.read_text()):
        (cwd / name).parent.mkdir(parents=True, exist_ok=True)


def artifact_paths(bench, cwd, plusargs):
    names = re.findall(r'"([^"\n]+\.(?:csv|vcd))"', bench.read_text())
    width = next((arg.split('=')[1] for arg in plusargs if arg.startswith('+width=')), None)
    level = next((arg.split('=')[1] for arg in plusargs if arg.startswith('+level=')), None)
    if width is not None:
        names = [name for name in names if f'_w{width}_level{level}.' in name]
    return list(dict.fromkeys((cwd / name).resolve() for name in names))


def available_cpus():
    """Respect CPU affinity (e.g. taskset/container allocations)."""
    if hasattr(os, 'process_cpu_count'):
        return os.process_cpu_count() or 1
    try:
        return len(os.sched_getaffinity(0)) or 1
    except (AttributeError, OSError):
        return os.cpu_count() or 1


def run_job(job, args):
    """Compile, simulate, and analyze one job in its own worker process."""
    job_id, bench, sources, top, cwd, params, plusargs = job
    build = ROOT / 'build/testbenches' / job_id
    binary = build / 'simulation.vvp'
    compile_cmd = ['iverilog', '-g2012', '-I', str(COMMON), '-s', top, *params, '-o', str(binary), *map(str, sources), str(bench)]
    commands = [compile_cmd] + ([] if args.compile_only else [['vvp', str(binary), *plusargs]])
    row = dict(job=job_id, design=job_id.split('/')[0], format=bench.parent.name,
               status='pending', hardware_delay_ns='', hardware_fmax_mhz='',
               timing_note='Unavailable: requires synthesized timing analysis',
               simulation_wall_seconds='', simulation_vectors_per_second='')
    outputs = artifact_paths(bench, cwd, plusargs)
    before = {p: p.stat().st_mtime_ns if p.exists() else None for p in outputs}
    simulation_seconds = None
    try:
        if args.analyze_only:
            commands = []
        else:
            build.mkdir(parents=True, exist_ok=True)
            output_dirs(bench, cwd)
        for index, cmd in enumerate(commands):
            log = build / ('compile.log' if index == 0 else 'simulation.log')
            with log.open('w') as stream:
                started = time.perf_counter()
                subprocess.run(cmd, cwd=cwd, stdout=stream, stderr=subprocess.STDOUT, check=True, timeout=args.timeout)
                elapsed = time.perf_counter() - started
                if index == 1:
                    simulation_seconds = elapsed
            # Older benches use $finish on errors, yielding exit status zero.
            with log.open() as stream:
                if any(re.match(r'^\s*(?:ERROR|FATAL)\s*:', line, re.I) for line in stream):
                    raise RuntimeError(f'Error reported in {log}')
        if args.compile_only:
            row['status'] = 'compiled'
        else:
            csv_path = next(p for p in outputs if p.suffix == '.csv')
            vcd_path = next(p for p in outputs if p.suffix == '.vcd')
            for path in (csv_path, vcd_path):
                if not path.exists():
                    raise RuntimeError(f'Missing output: {path}')
                if not args.analyze_only and path.stat().st_mtime_ns == before[path]:
                    raise RuntimeError(f'Output was not refreshed: {path}')
            if job_id.startswith('four-computation'):
                from parallel_four_support import convert_and_validate, validate_core
                if '-core/' in job_id:
                    width=int(job_id.split('/')[1][1:])
                    row.update(validate_core(csv_path,width))
                else:
                    row.update(convert_and_validate(csv_path,bench.parent.name))
                row['switching_scope']='All four independent lanes'
                row['parallelism_note']='Four products per input step; combinational, no clock/fmax measured'
                if job_id.startswith('four-computation-pipeline'):
                    row['pipeline_stages']=4
                    row['parallelism_note']='Four independent four-stage pipelines; fixed latency, initiation interval 1 per lane; independent valid bubbles'
                    match=re.search(r'PIPELINE_CLOCK_CYCLES=(\d+)',(build/'simulation.log').read_text())
                    if not match:raise ValueError('Missing pipeline cycle-count evidence; rerun its testbench')
                    row['pipeline_clock_cycles']=int(match[1])
                    if '-power-' in job_id:
                        low='-power-low' in job_id
                        row['power_mode']='low' if low else 'high'
                        row['peak_products_per_cycle']=2 if low else 4
                        row['parallelism_note']='Four retained pipelines; low mode alternates left lanes 0/1 and right lanes 2/3 using clock enables and operand isolation; ready-qualified input transfers'
            row.update(csv_file=str(csv_path), vcd_file=str(vcd_path))
            row.update(error_metrics(csv_path))
            row.update(format_metrics(csv_path,bench.parent.name))
            activity_steps=row.get('pipeline_clock_cycles',row.get('parallel_input_steps',row.get('recorded_samples',row['samples'])))
            row.update(switching_metrics(vcd_path,activity_steps))
            if job_id.startswith('four-computation'):
                from parallel_four_support import lane_report
                row['switching_denominator']='DUT bits times simultaneous input steps'
                if job_id.startswith('four-computation-pipeline'):
                    row['switching_denominator']='DUT bits times elapsed clock cycles, including reset, bubbles and drain'
                row['dut_toggles_per_product']=row['dut_bit_toggles']/row['recorded_samples']
                row['lane_report']=lane_report(csv_path,bench.parent.name,args.analysis_dir/'lanes'/job_id)
            if bench.parent.name == 'Floating_point' and not args.legacy_benches:
                row['coverage_status'] = 'sampled'
                row['fp32_target_pairs'] = args.fp32_cases
                row['fp32_seed'] = args.seed
                if row.get('recorded_samples', row['samples']) != args.fp32_cases*row.get('parallel_lanes',1):
                    raise RuntimeError('FP32 CSV pair count differs from requested sample count')
            if simulation_seconds is not None:
                row.update(simulation_wall_seconds=simulation_seconds,
                           simulation_vectors_per_second=row.get('recorded_samples',row['samples'])/simulation_seconds)
            row['status'] = 'analyzed' if args.analyze_only else 'passed'
            if row['invalid_rows']:
                row['status'] = 'partial'
                row['analysis_note'] = 'Invalid/nonfinite CSV rows excluded; inspect raw results'
    except (subprocess.SubprocessError, OSError, RuntimeError, ValueError, StopIteration) as exc:
        row.update(status='failed', error=str(exc))
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--design', choices=['all', 'base', 'proposed', 'AMPPS', 'OPACT', 'PCTM', 'scaleTRIM', 'base-core', 'proposed-core', 'four-regions-core', 'four-regions', 'four-computation', 'four-computation-core','four-computation-pipeline','four-computation-pipeline-core','four-computation-pipeline-power-high','four-computation-pipeline-power-low','four-computation-pipeline-power-high-core','four-computation-pipeline-power-low-core'], default='all')
    parser.add_argument('--filter', default='', help='Select job IDs containing this text')
    parser.add_argument('--list', action='store_true', help='List jobs without running')
    parser.add_argument('--dry-run', action='store_true', help='Print commands without running or writing files')
    parser.add_argument('--compile-only', action='store_true', help='Compile without simulating')
    parser.add_argument('-j', '--jobs', type=int, default=18, help='Concurrent workers (default 18); 0 uses all available CPUs')
    parser.add_argument('--fp32-cases', type=int, default=65536, help='FP32 pairs including all selected corner-value cross-products (default 65536)')
    parser.add_argument('--seed', type=int, default=2026, help='Shared reproducible FP32 stimulus seed')
    parser.add_argument('--exhaustive', action='store_true', help='Enumerate raw input bit patterns in parallel range chunks (FP32 is extremely large)')
    parser.add_argument('--formats', nargs='+', choices=['Unsigned_int','Signed_int','Fixed_point','Floating_point','FP8_E4M3','core'], help='Restrict numeric formats')
    parser.add_argument('--start-a', type=int, default=0)
    parser.add_argument('--stop-a', type=int, help='Exclusive A endpoint; omitted means entire domain')
    parser.add_argument('--chunk-a', type=int, default=16, help='A values per exhaustive worker chunk; every chunk covers all B values')
    parser.add_argument('--chunk-b', type=int, default=65536, help='B values per exhaustive chunk (bounded also for FP32)')
    parser.add_argument('--resume', action='store_true', help='Reuse completed exhaustive chunks from unchanged RTL')
    parser.add_argument('--timeout', type=float, default=600, help='Seconds per compile/simulation')
    parser.add_argument('--legacy-benches', action='store_true', help='Use older base/proposed stimuli instead of matched comparison benches')
    parser.add_argument('--analyze-only', action='store_true', help='Analyze existing CSV/VCD outputs without compilation or simulation')
    parser.add_argument('--analysis-dir', type=Path, default=ROOT / 'Results_Analysis')
    args = parser.parse_args()
    if args.chunk_a < 1 or args.chunk_b < 1:
        parser.error('--chunk-a must be positive')
    if args.exhaustive and (args.analyze_only or args.legacy_benches):
        parser.error('--exhaustive requires canonical benches and cannot use --analyze-only')
    if args.jobs < 0:
        parser.error('--jobs must be zero (automatic) or a positive integer')
    if args.analyze_only and args.dry_run:
        parser.error('--analyze-only cannot be combined with --dry-run')
    if args.analyze_only and args.compile_only:
        parser.error('--analyze-only cannot be combined with --compile-only')
    selected = [j for j in jobs(args.legacy_benches) if (args.design == 'all' or j[0].split('/')[0] == args.design) and args.filter in j[0]]
    if args.formats:
        selected = [j for j in selected if ('core' if '-core/' in j[0] else j[1].parent.name) in args.formats]
    if not selected:
        parser.error('No matching testbenches')
    selected = [(jid, bench, src, top, cwd,
                 params+[f'-Ptb_approx_t.NUM_RAND={args.fp32_cases}', f'-Ptb_approx_t.SEED={args.seed}'], plusargs)
                if '-core/w24/' in jid else (jid, bench, src, top, cwd, params, plusargs)
                for jid, bench, src, top, cwd, params, plusargs in selected]
    if args.list:
        print('\n'.join(j[0] for j in selected))
        return 0
    if not args.dry_run and not args.analyze_only:
        for tool in ('iverilog',) if args.compile_only else ('iverilog', 'vvp'):
            if not shutil.which(tool):
                parser.error(f'{tool} is not installed or not on PATH')
    # All canonical FP32 benches receive exactly the same input pairs.
    fp32_jobs = [j for j in selected if j[1].parent.name == 'Floating_point']
    if fp32_jobs and not args.exhaustive and not args.legacy_benches:
        from fp32_vectors import corner_values, write_vectors
        if args.fp32_cases < len(corner_values())**2:
            parser.error(f'--fp32-cases must be >= {len(corner_values())**2} for complete selected corner coverage')
        path = ROOT / 'build/stimuli' / f'fp32_{args.fp32_cases}_seed{args.seed}.hex'
        if not args.dry_run and not args.analyze_only:
            path = write_vectors(path.parent, args.fp32_cases, args.seed)
        selected = [(jid, bench, src, top, cwd,
                     params+[f'-Ptb.NUM_CASES={args.fp32_cases}'],
                     plusargs+[f'+fp32_vectors={path}']) if bench.parent.name == 'Floating_point'
                    else (jid, bench, src, top, cwd, params, plusargs)
                    for jid, bench, src, top, cwd, params, plusargs in selected]
        print(f'FP32: {args.fp32_cases:,} shared sampled pairs; seed={args.seed}; {len(corner_values())**2:,} corner pairs', flush=True)
    if args.exhaustive:
        from exhaustive_sweep import run
        return run(selected, args, ROOT, COMMON, args.jobs or available_cpus())
    failures = []
    report = []
    # Reject shared output paths before starting concurrent writers.
    owners = {}
    for job in selected:
        for path in artifact_paths(job[1], job[4], job[6]):
            if path in owners:
                parser.error(f'Output collision: {owners[path]} and {job[0]}: {path}')
            owners[path] = job[0]
    workers = min(args.jobs or available_cpus(), len(selected))
    print(f'{len(selected)} jobs; up to {workers} concurrent workers', flush=True)
    if args.dry_run:
        for job_id, bench, sources, top, cwd, params, plusargs in selected:
            binary = ROOT / 'build/testbenches' / job_id / 'simulation.vvp'
            commands = [['iverilog', '-g2012', '-I', str(COMMON), '-s', top, *params,
                         '-o', str(binary), *map(str, sources), str(bench)]]
            if not args.compile_only:
                commands.append(['vvp', str(binary), *plusargs])
            print(f'{job_id} (cwd: {cwd})')
            for cmd in commands:
                print('  ' + shlex.join(cmd))
        return 0
    started = time.perf_counter()
    results = {}

    def completed(index, row):
        row['concurrent_workers'] = workers
        results[index] = row
        status = row['status']
        print(f'[{len(results)}/{len(selected)}] {status.upper()}: {row["job"]}', flush=True)
        if status == 'failed':
            failures.append(row['job'])
            print(f'  {row["error"]}', file=sys.stderr, flush=True)

    if workers == 1:
        for index, job in enumerate(selected):
            completed(index, run_job(job, args))
    else:
        with ProcessPoolExecutor(max_workers=workers) as executor:
            pending = {executor.submit(run_job, job, args): index
                       for index, job in enumerate(selected)}
            for future in as_completed(pending):
                index = pending[future]
                try:
                    row = future.result()
                except Exception as exc:
                    row = dict(job=selected[index][0], status='failed', error=str(exc))
                completed(index, row)
    # Completion order varies, but CSV/table order stays reproducible.
    report = [results[index] for index in range(len(selected))]
    print(f'Total wall time: {time.perf_counter()-started:.3f} s', flush=True)
    if report:
        write_report(report, args.analysis_dir, 'compilation.csv' if args.compile_only else 'comparison.csv')
    print(f'{len(selected)} jobs selected; {len(failures)} failed' + (' (dry run)' if args.dry_run else ''))
    return int(bool(failures))


if __name__ == '__main__':
    sys.exit(main())
