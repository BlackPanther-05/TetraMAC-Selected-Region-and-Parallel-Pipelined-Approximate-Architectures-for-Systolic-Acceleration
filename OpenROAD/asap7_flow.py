"""Isolated, resumable OpenROAD-flow-scripts RTL-to-GDS runs. Python stdlib only."""
import argparse
import concurrent.futures
import csv
from dataclasses import asdict, dataclass, field
import fcntl
import fnmatch
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
HERE = Path(__file__).resolve().parent
ACC = ROOT / 'Accelerator'
SYSTEM = ACC / 'Accelerator IP + RISCV'
FORMATS = ('unsigned', 'signed', 'fixed', 'fp8', 'fp32')
ARRAYS = {
    'proposed': ('RTL_proposed_Approx_t', 1, False, (2, 4, 8)),
    'four-regions': ('RTL_proposed_Approx_t_Parallel_four_regions', 1, False, (2, 4, 8)),
    'four-computation-pipeline': ('RTL_proposed_Approx_t_prallel_four_computation_pipeline', 2, True, (1, 2, 4)),
}


@dataclass
class Job:
    name: str
    kind: str
    top: str
    sources: list
    parameters: dict = field(default_factory=dict)
    defines: list = field(default_factory=list)
    clocked: bool = True
    vcd: str = ''


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def save(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')
    temporary.replace(path)


def discover(group):
    if group != 'systems':
        package = ROOT / 'genus_cadence' / ('MAC' if group == 'mac' else 'multiplier')
        jobs = []
        for source in sorted((package / 'rtl').glob('*/*.v')):
            name = source.parent.name
            if source.stem != name:
                raise ValueError(f'Bundle filename mismatch: {source}')
            match = re.search(r'\bmodule\s+' + re.escape(name) + r'\b(.*?)\bendmodule\b', source.read_text(), re.S)
            if not match:
                raise ValueError(f'Missing bundle top {name}')
            # Exported modules have explicit input declarations; both ANSI and
            # non-ANSI forms are recognized. No clock is added to scalar RTL.
            clocked = bool(re.search(r'\binput\b[^;\n]*\bclk\b', match[1]))
            vcd = package / 'vcd' / name / (name + '.vcd')
            jobs.append(Job(name, group, name, [str(source)], clocked=clocked,
                            vcd=str(vcd) if vcd.exists() else ''))
        if not jobs:
            raise ValueError(f'No RTL bundles in {package}')
        return jobs
    cpu = SYSTEM / 'vendor/picorv32/picorv32.v'
    jobs = [Job('picorv32_rv32i', 'riscv', 'picorv32', [str(cpu)],
                parameters=dict(ENABLE_COUNTERS=0, ENABLE_COUNTERS64=0,
                                ENABLE_PCPI=0, ENABLE_MUL=0, ENABLE_DIV=0,
                                ENABLE_IRQ=0, STACKADDR=16384, PROGADDR_RESET=0))]
    for design, (folder, tile, piped, sizes) in ARRAYS.items():
        sources = sorted((ACC / folder).glob('*.v')) + sorted((ACC / 'MAC/RTL').glob('*.v'))
        sources.append(ACC / 'Systollic_Array/RTL/systolic_matmul.v')
        for size in sizes:
            for fmt, label in enumerate(FORMATS):
                parameters = dict(FORMAT=fmt, SIZE=size, TILE=tile)
                stem = f'{design}_{size}x{size}_{label}'
                flags = ['MAC_QUAD', 'MAC_PIPE'] if piped else []
                for kind, top in [('array', 'systolic_matmul'), ('stream', 'systolic_stream'), ('accelerator', 'accelerator_core'),
                                  ('soc', 'accelerator_picorv32')]:
                    files = list(sources)
                    if kind in ('accelerator', 'soc'):
                        files.append(SYSTEM / 'RTL/accelerator_core.v')
                        if fmt < 4:
                            files.append(SYSTEM / 'RTL/accelerator_stream_array.v')
                    if kind == 'soc':
                        files += [SYSTEM / 'RTL/accelerator_picorv32.v', cpu]
                    jobs.append(Job(f'{kind}_{stem}', kind, top, list(map(str, files)),
                                    dict(parameters), list(flags)))
    return jobs


def sdc_text(period_ns, clocked, io_delay_fraction=.1, setup_uncertainty_ns=None, hold_uncertainty_ns=None):
    # ASAP7 NLDM timing uses 1ps. Do not copy the Genus nanosecond SDC.
    period = period_ns * 1000
    clock = '[get_ports clk]' if clocked else ''
    transition = f'set_clock_transition {period * .02:.9g} [get_clocks clk]\n' if clocked else ''
    setup = period * .05 if setup_uncertainty_ns is None else setup_uncertainty_ns * 1000
    hold = period * .05 if hold_uncertainty_ns is None else hold_uncertainty_ns * 1000
    return f'''# ASAP7 OpenSTA units: ps. Requested physical period: {period_ns:g} ns.
# Explicit I/O and setup/hold budgets; no timing paths are waived.
create_clock -name clk -period {period:.9g} {clock}
set_clock_uncertainty -setup {setup:.9g} [get_clocks clk]
set_clock_uncertainty -hold {hold:.9g} [get_clocks clk]
{transition.rstrip()}
set data_inputs [all_inputs -no_clocks]
if {{[llength $data_inputs] > 0}} {{
    set_input_delay {period * io_delay_fraction:.9g} -clock clk $data_inputs
    set_input_transition {period * .02:.9g} $data_inputs
}}
set data_outputs [all_outputs]
if {{[llength $data_outputs] > 0}} {{
    set_output_delay {period * io_delay_fraction:.9g} -clock clk $data_outputs
}}
# Synchronous resets remain timed. No blanket reset false paths.
'''


def path_safe(path):
    path = Path(path).expanduser().resolve()
    if re.search(r'[\s$#;{}\\]', str(path)):
        raise ValueError(f'ORFS build paths must have no whitespace or Make/Tcl metacharacters: {path}')
    return path


def yosys_quote(value):
    return '"' + str(value).replace('\\', '\\\\').replace('"', '\\"') + '"'


def run_command(command, log, cwd=None):
    with Path(log).open('w') as stream:
        stream.write('ARGV: ' + json.dumps(list(map(str, command))) + '\n')
        stream.flush()
        # Batch ORFS still renders final-report images through Qt. Avoid
        # depending on a desktop display; preserve an explicit user override.
        environment = os.environ.copy()
        environment.setdefault('QT_QPA_PLATFORM', 'offscreen')
        result = subprocess.run(list(map(str, command)), cwd=cwd, env=environment,
                                stdout=stream, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(f'Exit {result.returncode}; see {log}')


def restore_top_parameters(path, top, parameters):
    """Restore fixed elaboration metadata on the named simulation top only."""
    text = path.read_text()
    header = re.search(r'(?m)^module\s+' + re.escape(top) + r'\s*\(', text)
    if header is None:
        raise ValueError(f'Missing emitted top module {top}')
    header_end = text.find(');', header.end())
    module_end = text.find('\nendmodule', header_end)
    if header_end < 0 or module_end < 0:
        raise ValueError(f'Incomplete emitted top module {top}')
    body = text[header_end + 2:module_end]
    missing = {k: v for k, v in parameters.items()
               if not re.search(r'\bparameter\b[^;]*\b' + re.escape(k) + r'\s*=', body)}
    if missing:
        declarations = '\n' + '\n'.join(f'  parameter {k} = {v};' for k, v in missing.items()) + '\n'
        path.write_text(text[:header_end + 2] + declarations + text[header_end + 2:])


def prepare(job, args, folder):
    inputs = folder / 'inputs'
    inputs.mkdir(parents=True, exist_ok=True)
    output = inputs / (job.top + '.v')
    if job.kind in ('multiplier', 'mac'):
        shutil.copy2(job.sources[0], output)
    else:
        if not shutil.which(args.yosys):
            raise ValueError(f'Missing Yosys: {args.yosys}')
        # Parameter elaboration only: do not technology-map before ORFS. Real
        # RAM contents and logic are preserved; valid constant assertions prune.
        script = 'read_verilog -defer -sv ' + ' '.join('-D' + d for d in job.defines)
        script += ' ' + ' '.join(yosys_quote(p) for p in job.sources) + '\n'
        if job.parameters:
            script += 'chparam ' + ' '.join(f'-set {k} {v}' for k, v in job.parameters.items()) + f' {job.top}\n'
        script += f'hierarchy -check -top {job.top}\nproc\nopt_clean\ncheck -assert\n'
        script += 'select -assert-none t:$dlatch t:$adlatch\n'
        if getattr(args, 'retime', False):
            # Unmap enables/resets before ABC so all synchronous data logic is
            # visible in one clock domain. Keep a pre-retiming RTL snapshot.
            script += f'write_verilog -noattr {yosys_quote(inputs / "before_retime.v")}\n'
            script += f'synth -top {job.top} -flatten -noabc\n'
            script += 'dffunmap\nabc -dff -script +strash;retime,-o;retime,-M,5,-o;map\n'
            script += 'clean\nsetattr -mod -unset keep_hierarchy\nflatten\nopt_clean\ncheck -assert\n'
        script += f'write_verilog -noattr {yosys_quote(output)}\n'
        ys = inputs / 'elaborate.ys'
        ys.write_text(script)
        run_command([args.yosys, '-Q', '-T', '-s', ys], folder / 'elaborate.log')
        if job.parameters and output.is_file():
            restore_top_parameters(output, job.top, job.parameters)
    (inputs / 'constraint.sdc').write_text(sdc_text(args.clock_period_ns, job.clocked,
        getattr(args, 'io_delay_fraction', .1), getattr(args, 'setup_uncertainty_ns', None),
        getattr(args, 'hold_uncertainty_ns', None)))
    # All Make-visible inputs now reside at whitespace-free absolute paths.
    config = f'''export PLATFORM = asap7
export DESIGN_NAME = {job.top}
export DESIGN_NICKNAME = {job.name}
export VERILOG_FILES = {output}
export SDC_FILE = {inputs / 'constraint.sdc'}
export CORNER = {args.corner}
export ASAP7_USE_VT = RVT
export LIB_MODEL = NLDM
export CORE_UTILIZATION = {args.utilization}
export CORE_ASPECT_RATIO = 1
export CORE_MARGIN = 2
export PLACE_DENSITY = {args.place_density}
export TNS_END_PERCENT = 100
export SETUP_SLACK_MARGIN = {getattr(args, 'setup_margin_ns', 0) * 1000:g}
export HOLD_SLACK_MARGIN = {getattr(args, 'hold_margin_ns', 0) * 1000:g}
export NUM_CORES = {args.threads}
export SYNTH_MEMORY_MAX_BITS = {max(4096, args.ram_words * 32)}
'''
    (inputs / 'config.mk').write_text(config)
    return inputs / 'config.mk'


def vcd_scope(path):
    stack = []
    candidates = []
    with Path(path).open(errors='replace') as stream:
        for line in stream:
            words = line.split()
            if words[:1] == ['$scope']:
                stack.append(words[2])
                if stack[-1].lower() in ('dut', 'uut'):
                    candidates.append('/'.join(stack))
            elif words[:1] == ['$upscope']:
                stack.pop()
            elif words[:1] == ['$enddefinitions']:
                break
    if len(candidates) != 1:
        raise ValueError(f'Cannot infer a unique DUT scope from {path}; supply --activity-map')
    return candidates[0]


def activity_for(job, overrides):
    activity = overrides.get(job.name)
    if activity is None and job.vcd:
        activity = {'path': job.vcd, 'scope': vcd_scope(job.vcd)}
    if activity is None:
        return None
    activity = dict(activity)
    path = Path(activity['path']).expanduser().resolve()
    if not path.is_file() or path.suffix.lower() not in ('.vcd', '.saif'):
        raise ValueError(f'Activity must be an existing .vcd/.saif: {path}')
    if not activity.get('scope'):
        raise ValueError(f'Activity scope required for {job.name}')
    activity.update(path=str(path), sha256=digest(path))
    return activity


def final_report_tcl(activity):
    # load_design changed from two arguments to one across ORFS revisions.
    text = '''source $::env(SCRIPTS_DIR)/load.tcl
if {[llength [info args load_design]] == 1} {
    load_design 6_final.odb
} else {
    load_design 6_final.odb 6_final.sdc
}
set_propagated_clock [all_clocks]
if {![file exists $::env(RESULTS_DIR)/6_final.spef]} {
    error "Final extracted SPEF missing; refusing to label estimates as extracted results"
}
read_spef $::env(RESULTS_DIR)/6_final.spef
report_units
report_checks -path_delay max -group_path_count 10 > $::env(REPORTS_DIR)/asap7_setup.rpt
report_checks -path_delay min -group_path_count 10 > $::env(REPORTS_DIR)/asap7_hold.rpt
report_worst_slack -max > $::env(REPORTS_DIR)/asap7_wns.rpt
report_worst_slack -min > $::env(REPORTS_DIR)/asap7_hold_wns.rpt
report_tns > $::env(REPORTS_DIR)/asap7_tns.rpt
report_check_types -violators > $::env(REPORTS_DIR)/asap7_violations.rpt
report_design_area
'''
    if activity:
        command = 'read_vcd' if activity['path'].endswith('.vcd') else 'read_saif'
        # Braces are escaped so external paths cannot inject Tcl commands.
        def word(value):
            return '{' + str(value).replace('\\', '\\\\').replace('{', '\\{').replace('}', '\\}') + '}'
        text += f'{command} -scope {word(activity["scope"])} {word(activity["path"])}\n'
        text += 'report_activity_annotation > $::env(REPORTS_DIR)/asap7_activity.rpt\n'
    text += 'report_power -digits 8 > $::env(REPORTS_DIR)/asap7_power.rpt\n'
    text += 'puts "ASAP7_POSTROUTE_REPORT_COMPLETE"\n'
    return text


def collect(folder, job):
    reports = folder / 'work/reports/asap7' / job.name / 'base'
    logs = folder / 'work/logs/asap7' / job.name / 'base'
    results = folder / 'work/results/asap7' / job.name / 'base'
    values = {}
    for path in sorted(logs.glob('6*.json')):
        data = json.loads(path.read_text())
        if isinstance(data, dict):
            values.update(data)
    save(folder / 'metrics.json', values)
    row = dict(gds=str(results / '6_final.gds'), odb=str(results / '6_final.odb'),
               def_file=str(results / '6_final.def'), spef=str(results / '6_final.spef'),
               reports=str(reports), logs=str(logs), metrics=str(folder / 'metrics.json'))
    for key, metric in [('cell_area_um2', 'finish__design__instance__area'),
                        ('instances', 'finish__design__instance__count'),
                        ('route_drc_errors', 'detailedroute__route__drc_errors')]:
        if metric in values:
            row[key] = values[metric]
    for filename, key in [('asap7_wns.rpt', 'setup_wns_ns'), ('asap7_hold_wns.rpt', 'hold_wns_ns'),
                          ('asap7_tns.rpt', 'setup_tns_ns')]:
        path = reports / filename
        if path.exists():
            match = re.search(r'(?:worst slack|tns)\s+(?:(?:max|min)\s+)?([-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?)', path.read_text(), re.I)
            if match:
                row[key] = float(match[1]) / 1000
    if 'setup_wns_ns' in row and 'hold_wns_ns' in row:
        row['timing_met'] = row['setup_wns_ns'] >= 0 and row['hold_wns_ns'] >= 0
    power = reports / 'asap7_power.rpt'
    if power.exists():
        match = re.search(r'^Total\s+([\d.eE+-]+)\s+([\d.eE+-]+)\s+([\d.eE+-]+)\s+([\d.eE+-]+)', power.read_text(), re.M)
        if match:
            for key, value in zip(('internal_power_w', 'switching_power_w', 'leakage_power_w', 'total_power_w'), match.groups()):
                row[key] = float(value)
            row['dynamic_power_w'] = row['internal_power_w'] + row['switching_power_w']
    row['gds_exists'] = Path(row['gds']).is_file() and Path(row['gds']).stat().st_size > 0
    return row


def update_csv(path, row):
    rows = []
    if path.exists():
        with path.open() as stream:
            rows = list(csv.DictReader(stream))
    rows = [old for old in rows if old['job'] != row['job']] + [row]
    fields = list(dict.fromkeys(key for item in rows for key in item))
    temporary = path.with_suffix('.tmp')
    with temporary.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fields)
        writer.writeheader()
        writer.writerows(rows)
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(path)


def execute(job, args, orfs, revision, overrides):
    start = time.monotonic()
    row = dict(job=job.name, kind=job.kind, platform='asap7', corner=args.corner,
               vt='RVT', clock_period_ns=args.clock_period_ns, clock_type='real' if job.clocked else 'virtual',
               orfs_revision=revision, ram_implementation='standard-cell mapped; no SRAM macro' if job.kind == 'soc' else 'not applicable',
               signoff='research flow; GDS creation is not foundry signoff')
    try:
        activity = None if args.no_activity else activity_for(job, overrides)
        if args.require_activity and not activity:
            raise ValueError('No activity supplied for this job; use --activity-map')
        row['power_basis'] = 'RTL activity plus propagated/estimated internal activity' if activity else 'vectorless estimate'
        verification_sources = {}
        if args.retime and job.kind in ('array', 'stream') and not getattr(args, 'skip_netlist_validation', False):
            verification_sources = {str(p): digest(p) for p in (
                ACC/'Systollic_Array/run_systolic_testbenches.py',
                ACC/'Systollic_Array/Test_Bench/matrix_tb.sv',
                ACC/'Systollic_Array/Test_Bench/stream_tb.sv',
                ACC/'MAC/run_mac_testbenches.py')}
        identity = dict(verification_sources=verification_sources, job=asdict(job), sources={p: digest(p) for p in job.sources},
                        activity=activity, flow=revision, flow_files=args.flow_hashes, runner=digest(__file__),
                        settings={k: getattr(args, k) for k in ('clock_period_ns', 'corner', 'utilization', 'place_density', 'threads', 'ram_words', 'io_delay_fraction', 'setup_uncertainty_ns', 'hold_uncertainty_ns', 'setup_margin_ns', 'hold_margin_ns', 'retime', 'skip_netlist_validation')})
        signature = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()
        folder = args.out_dir / 'runs' / job.name / signature[:16]
        folder.mkdir(parents=True, exist_ok=True)
        row.update(signature=signature, run_dir=str(folder))
        manifest = folder / 'run.json'
        if manifest.exists() and not args.rerun:
            previous = json.loads(manifest.read_text())
            if previous.get('status') == 'completed' and Path(previous['gds']).is_file():
                print('RESUME', job.name, flush=True)
                return previous
        save(folder / 'inputs_manifest.json', identity)
        config = prepare(job, args, folder)
        row.update(status='prepared', config=str(config))
        if args.prepare_only:
            row['wall_seconds'] = round(time.monotonic() - start, 3)
            save(manifest, row)
            print('PREPARED', job.name, flush=True)
            return row
        if args.retime and job.kind in ('array', 'stream') and not getattr(args, 'skip_netlist_validation', False):
            design, size, fmt = job.name.split('_', 1)[1].rsplit('_', 2)
            netlist = folder / 'inputs' / (job.top + '.v')
            verification = [sys.executable, str(ACC/'Systollic_Array/run_systolic_testbenches.py'),
                '--smoke', '--design', design, '--size', size.split('x')[0],
                '--format', fmt, '--fp32-pairs', '256', '--jobs', '1',
                '--netlist', str(netlist), '--netlist-top', job.kind]
            # The regression's artifacts are keyed by configuration. Serialize
            # identical configurations across independent physical output dirs.
            lock_path = HERE/'outputs'/'netlist_locks'/(job.name+'.lock')
            lock_path.parent.mkdir(parents=True, exist_ok=True)
            with lock_path.open('a') as verification_lock:
                fcntl.flock(verification_lock, fcntl.LOCK_EX)
                run_command(verification, folder/'netlist_validation.log')
            row.update(retimed_netlist_verified=True, retimed_netlist_sha256=digest(netlist))
        command = ['make', '-C', str(orfs / 'flow'), f'DESIGN_CONFIG={config}',
                   f'FLOW_HOME={orfs / "flow"}', f'WORK_HOME={folder / "work"}',
                   'FLOW_VARIANT=base', f'NUM_CORES={args.threads}']
        row['command'] = json.dumps(command + ['all'])
        run_command(command + ['all'], folder / 'flow.log')
        if not (folder / 'work/results/asap7' / job.name / 'base/6_final.gds').is_file():
            raise RuntimeError('ORFS returned success but final GDS is missing')
        report = folder / 'inputs/postroute.tcl'
        report.write_text(final_report_tcl(activity))
        run_command(command + ['run', f'RUN_SCRIPT={report}', 'RUN_LOG_NAME_STEM=asap7_postroute'], folder / 'postroute.log')
        if 'ASAP7_POSTROUTE_REPORT_COMPLETE' not in (folder / 'postroute.log').read_text():
            raise RuntimeError('Post-route report did not complete; inspect postroute.log')
        row.update(collect(folder, job))
        row['status'] = 'completed' if row['gds_exists'] else 'FAILED'
        # Source provenance must not change underneath a long physical run.
        if any(digest(p) != h for p, h in identity['sources'].items()):
            raise RuntimeError('RTL changed during the physical run; results are not current-source results')
        if any(digest(p) != h for p, h in verification_sources.items()):
            raise RuntimeError('Netlist verification sources changed during physical run')
        if activity and digest(activity['path']) != activity['sha256']:
            raise RuntimeError('Activity changed during the physical run')
    except Exception as error:
        row.update(status='FAILED', error=str(error))
    row['wall_seconds'] = round(time.monotonic() - start, 3)
    if 'run_dir' in row:
        save(Path(row['run_dir']) / 'run.json', row)
    print(row['status'], job.name, row.get('error', f"timing_met={row.get('timing_met', 'unavailable')}"), flush=True)
    return row


def main(group):
    parser = argparse.ArgumentParser(description=f'{group}: ASAP7 RVT/NLDM RTL-to-GDS using installed ORFS')
    parser.add_argument('--orfs', type=Path, default=Path(os.environ.get('ORFS_ROOT', str(Path.home() / 'OpenROAD-flow-scripts'))))
    parser.add_argument('--out-dir', type=Path, default=HERE / 'outputs' / group)
    parser.add_argument('--select', nargs='+', default=['*'], help='Job-name shell patterns; quote wildcards')
    parser.add_argument('--list', action='store_true')
    parser.add_argument('--prepare-only', action='store_true', help='Generate RTL, SDC and Make configs without physical implementation')
    parser.add_argument('--rerun', action='store_true', help='Reinvoke Make for completed runs; Make retains valid stage outputs')
    parser.add_argument('--jobs', type=int, default=1, help='Independent designs running concurrently')
    parser.add_argument('--threads', type=int, default=min(8, os.cpu_count() or 1), help='OpenROAD threads per design')
    parser.add_argument('--clock-period-ns', type=float, default=1.0)
    parser.add_argument('--io-delay-fraction', type=float, default=.1)
    parser.add_argument('--setup-uncertainty-ns', type=float, default=None,
                        help='Explicit setup uncertainty; default 5%% of period')
    parser.add_argument('--hold-uncertainty-ns', type=float, default=None,
                        help='Explicit hold uncertainty; default 5%% of period')
    parser.add_argument('--setup-margin-ns', type=float, default=0, help='Implementation setup-repair margin; does not change SDC')
    parser.add_argument('--hold-margin-ns', type=float, default=0, help='Implementation hold-repair margin; does not change SDC')
    parser.add_argument('--retime', action='store_true', help='Enable generic register retiming before ORFS; requires netlist validation')
    parser.add_argument('--skip-netlist-validation', action='store_true', help='Skip retimed netlist simulation verification before P&R')
    parser.add_argument('--corner', choices=('BC', 'TC', 'WC'), default='TC')
    parser.add_argument('--utilization', type=float, default=35)
    parser.add_argument('--place-density', type=float, default=.60)
    parser.add_argument('--yosys', default='yosys')
    parser.add_argument('--ram-words', type=int, default=4096, help='SoC RAM words; default retains the existing 16KiB RAM')
    parser.add_argument('--activity-map', type=Path, help='JSON: job -> {path: VCD/SAIF, scope: testbench/DUT}')
    parser.add_argument('--no-activity', action='store_true', help='Explicit vectorless power estimates only')
    parser.add_argument('--require-activity', action='store_true', help='Fail jobs lacking a VCD/SAIF instead of vectorless fallback')
    parser.add_argument('--kind', nargs='+', choices=('array', 'stream', 'accelerator', 'riscv', 'soc'), default=['array', 'accelerator', 'riscv', 'soc'])
    args = parser.parse_args()
    if min(args.jobs, args.threads, args.ram_words) < 1 or not math.isfinite(args.clock_period_ns) or args.clock_period_ns <= 0:
        parser.error('jobs, threads, RAM words and period must be positive')
    if not 0 <= args.io_delay_fraction < .5:
        parser.error('Require 0 <= io-delay-fraction < 0.5')
    for value in (args.setup_uncertainty_ns, args.hold_uncertainty_ns, args.setup_margin_ns, args.hold_margin_ns):
        if value is not None and (not math.isfinite(value) or value < 0):
            parser.error('Uncertainty must be finite and nonnegative')
    if not 0 < args.utilization < 100 or not 0 < args.place_density < 1:
        parser.error('Require 0 < utilization < 100 and 0 < place-density < 1')
    if args.no_activity and args.require_activity:
        parser.error('--no-activity conflicts with --require-activity')
    jobs = [j for j in discover(group) if any(fnmatch.fnmatchcase(j.name, pattern) for pattern in args.select)
            and (group != 'systems' or j.kind in args.kind)]
    if not jobs:
        parser.error('No matching designs; use --list')
    for job in jobs:
        if job.kind == 'soc':
            job.parameters['RAM_WORDS'] = args.ram_words
        if job.kind == 'riscv':
            job.parameters['STACKADDR'] = args.ram_words * 4
    if args.list:
        for job in jobs:
            print(job.kind, job.name)
        print(f'{len(jobs)} configurations')
        return 0
    orfs = path_safe(args.orfs)
    args.out_dir = path_safe(args.out_dir)
    if not (orfs / 'flow/Makefile').is_file() or not (orfs / 'flow/platforms/asap7/config.mk').is_file():
        parser.error('ORFS with flow/platforms/asap7 is required; supply --orfs')
    if not args.prepare_only:
        for tool in ('make', 'yosys', 'openroad', 'klayout'):
            if not shutil.which(tool):
                parser.error(f'Missing {tool}; source {orfs}/env.sh and install ORFS dependencies')
        for relative in ('lib/NLDM', 'lef', 'gds'):
            if not any((orfs / 'flow/platforms/asap7' / relative).glob('*')):
                parser.error(f'ASAP7 {relative} is empty; complete the ORFS platform installation')
    overrides = json.loads(args.activity_map.read_text()) if args.activity_map else {}
    result = subprocess.run(['git', '-C', str(orfs), 'rev-parse', 'HEAD'], capture_output=True, text=True)
    revision = result.stdout.strip() if result.returncode == 0 else 'unversioned'
    tracked_flow = ['flow/Makefile', 'flow/platforms/asap7/config.mk', 'flow/scripts/load.tcl',
                    'flow/scripts/final_report.tcl', 'flow/scripts/synth.tcl', 'flow/scripts/variables.yaml',
                    'flow/scripts/read_liberty.tcl', 'flow/scripts/report_metrics.tcl']
    args.flow_hashes = {name: digest(orfs / name) for name in tracked_flow if (orfs / name).is_file()}
    args.out_dir.mkdir(parents=True, exist_ok=True)
    lock = (args.out_dir / '.lock').open('a')
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        parser.error('Another runner owns this output directory')
    save(args.out_dir / 'inventory.json', [asdict(j) for j in jobs])
    save(args.out_dir / 'settings.json', {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()})
    print(f'{len(jobs)} configurations; {args.jobs} simultaneous designs x {args.threads} threads. Target={args.clock_period_ns} ns, corner={args.corner}.', flush=True)
    rows = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futures = [pool.submit(execute, j, args, orfs, revision, overrides) for j in jobs]
        for future in concurrent.futures.as_completed(futures):
            row = future.result()
            rows.append(row)
            update_csv(args.out_dir / 'comparison.csv', row)
    print(f'\nResults: {args.out_dir / "comparison.csv"}')
    print('GDS completion does not imply timing closure, clean DRC/LVS, or foundry signoff.')
    return int(any(row['status'] == 'FAILED' for row in rows))
