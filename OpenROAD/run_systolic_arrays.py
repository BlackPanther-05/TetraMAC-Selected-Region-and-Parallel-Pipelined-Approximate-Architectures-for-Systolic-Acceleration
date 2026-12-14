#!/usr/bin/env python3
"""Systolic-only ASAP7 flow: verified portable VCDs and explicit timing status."""
import argparse
from decimal import Decimal
import fnmatch
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_path(name, root):
    path = Path(name)
    if not path.is_absolute():
        return root / path
    # Older manifests used absolute paths. Relocate them to this checkout.
    parts = path.parts
    if 'Accelerator' in parts:
        return root.joinpath(*parts[parts.index('Accelerator'):])
    return path


def activity_entries(root, output, period):
    entries = {}
    # Prefer full-coverage artifacts; smoke is a verified fallback per design.
    for build in ('build_smoke', 'build'):
        for manifest in sorted((root / 'Accelerator/Systollic_Array' / build).glob('*/manifest.json')):
            data = json.loads(manifest.read_text())
            result = data['result']
            if result.get('status') != 'passed' or result.get('stream_status') != 'passed':
                continue
            if any(not source_path(p, root).is_file() or digest(source_path(p, root)) != h
                   for p, h in data['sources'].items()):
                continue
            for kind, filename, key, scope in (
                    ('array', 'activity.vcd', 'vcd_sha256', 'matrix_tb/dut'),
                    ('stream', 'stream_activity.vcd', 'stream_vcd_sha256', 'stream_tb/dut')):
                vcd = manifest.parent / filename
                if not vcd.is_file() or digest(vcd) != data.get(key):
                    continue
                # Match waveform clock and stimulus rate to the physical target.
                factor = Decimal(str(period)) / Decimal(str(result['clock_period_ns']))
                target = output / 'activity' / f'{kind}_{manifest.parent.name}.vcd'
                target.parent.mkdir(parents=True, exist_ok=True)
                with vcd.open() as src, target.open('w') as dst:
                    for line in src:
                        if line.startswith('#'):
                            ticks = Decimal(line[1:].strip()) * factor
                            if ticks != ticks.to_integral_value():
                                raise ValueError('Clock scaling exceeds VCD timestamp precision')
                            line = f'#{int(ticks)}\n'
                        dst.write(line)
                entries[f'{kind}_{manifest.parent.name}'] = {'path': str(target), 'scope': scope}
    return entries


def main():
    parser = argparse.ArgumentParser(description=__doc__, add_help=False)
    parser.add_argument('--clock-period-ns', type=float, default=1.0)
    parser.add_argument('--out-dir', type=Path, default=ROOT / 'OpenROAD/outputs/systolic_arrays')
    parser.add_argument('--kind', nargs='+', choices=('array', 'stream'), default=['stream'])
    parser.add_argument('--select', nargs='+', default=['*'])
    args, forwarded = parser.parse_known_args()
    if not 0 < args.clock_period_ns < float('inf'):
        parser.error('Clock period must be finite and positive')
    if '--help' in forwarded or '--list' in forwarded:
        return subprocess.call([sys.executable, str(ROOT / 'OpenROAD/run_systems.py'),
                                '--kind', *args.kind, '--select', *args.select, *forwarded], cwd=ROOT)
    output = args.out_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    entries = activity_entries(ROOT, output, args.clock_period_ns)
    if not entries:
        raise SystemExit('No current passing VCDs. Run Accelerator/Systollic_Array/run_systolic_testbenches.py first.')
    from asap7_flow import discover
    selected = [job.name for job in discover('systems') if job.kind in args.kind
                and any(fnmatch.fnmatchcase(job.name, pattern) for pattern in args.select)]
    if not selected:
        parser.error('No matching systolic designs')
    missing = sorted(set(selected) - entries.keys())
    if missing:
        raise SystemExit('No current verified VCD for: ' + ', '.join(missing))
    activity = output / 'systolic_activity.json'
    activity.write_text(json.dumps(entries, indent=2) + '\n')
    command = [sys.executable, str(ROOT / 'OpenROAD/run_systems.py'),
               '--kind', *args.kind, '--select', *args.select,
               '--clock-period-ns', str(args.clock_period_ns),
               '--out-dir', str(output), '--jobs', '1', '--threads', '5',
               '--io-delay-fraction', '.02', '--setup-uncertainty-ns', '.02',
               '--hold-uncertainty-ns', '.02', '--setup-margin-ns', '.02',
               '--hold-margin-ns', '.01', '--retime',
               '--activity-map', str(activity), '--require-activity', *forwarded]
    status = subprocess.call(command, cwd=ROOT)
    if status or '--prepare-only' in forwarded:
        return status
    # The shared runner distinguishes GDS completion from timing closure.
    # Make this launcher fail if any selected job misses setup OR hold timing.
    inventory = json.loads((output / 'inventory.json').read_text())
    import csv
    with (output / 'comparison.csv').open() as stream:
        rows = {row['job']: row for row in csv.DictReader(stream)}
    failed = [job['name'] for job in inventory
              if rows.get(job['name'], {}).get('timing_met') != 'True']
    if failed:
        print('Timing NOT closed: ' + ', '.join(failed), file=sys.stderr)
        return 1
    print('Setup and hold timing met for every selected design.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
