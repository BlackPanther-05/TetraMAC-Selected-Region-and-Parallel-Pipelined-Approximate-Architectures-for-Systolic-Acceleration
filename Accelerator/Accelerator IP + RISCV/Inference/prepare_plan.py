#!/usr/bin/env python3
"""Validate application selections and multiplier compatibility; no timing claims."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT/'Accelerator/Systollic_Array'))
import run_systolic_testbenches as array
MODES = {'uint8': 0, 'int8': 1, 'fixed8': 2, 'fp8': 3}
DESIGNS = ['proposed', 'four-regions', 'four-computation-pipeline']


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_products(design, mode, cache):
    fmt = MODES[mode]
    folder, tile, piped, _ = array.DESIGNS[design]
    manifest = json.loads((cache/design/'manifest.json').read_text())
    filename = mode+'_bits.npy'
    table_file = cache/design/filename
    if sha(table_file) != manifest['artifacts'][filename]:
        raise RuntimeError(f'Stale application product table: {table_file}')
    for name, digest in manifest['identity']['rtl'].items():
        if sha(ROOT/name) != digest:
            raise RuntimeError(f'Application RTL identity differs: {name}')
    table = np.load(table_file, mmap_mode='r')
    assert table.shape == (65536, 4)
    with tempfile.TemporaryDirectory(prefix='inference-products-') as tmp:
        out = Path(tmp)
        inp, result = out/'pairs.txt', out/'products.txt'
        inp.write_text(''.join(f'{a:x} {b:x}\n' for a in range(256) for b in range(256)))
        bench = out/'reference.sv'
        bench.write_text(array.reference_bench(design, fmt))
        sources = sorted((array.ACC/folder).glob('*.v')) + sorted((array.ACC/'MAC/RTL').glob('*.v'))
        flags = ['-DMAC_QUAD', '-DMAC_PIPE'] if piped else []
        with (out/'run.log').open('w') as log:
            subprocess.run(['iverilog', '-g2012', '-s', 'reference_tb', *flags, '-o', str(out/'test.vvp'), *map(str, sources), str(bench)], stdout=log, stderr=subprocess.STDOUT, check=True)
            subprocess.run(['vvp', str(out/'test.vvp'), f'+INPUT={inp}', f'+OUTPUT={result}'], stdout=log, stderr=subprocess.STDOUT, check=True)
        lines = result.read_text().splitlines()
        assert len(lines) == 65536
        for index, line in enumerate(lines):
            actual = [int(x, 16) for x in line.split()]
            expected = [int(x) for x in table[index]]
            if actual != expected:
                raise RuntimeError(f'{design}/{mode}: product mismatch at pair {index:#06x}: {actual} != {expected}')
    return dict(design=design, mode=mode, pairs=65536, lanes=tile*tile, table_sha256=sha(table_file))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--results', type=Path, required=True)
    p.add_argument('--cache', type=Path, required=True)
    p.add_argument('--models', nargs='+', choices=['lenet', 'bert', 'gpt2', 'hubert'], default=['lenet', 'bert', 'gpt2', 'hubert'])
    p.add_argument('--max-relative-loss', type=float, default=.03)
    p.add_argument('--out', type=Path, default=Path(__file__).parent/'build/application_plan.json')
    args = p.parse_args()
    if not 0 <= args.max_relative_loss < 1:
        p.error('max-relative-loss must be in [0,1)')
    checks = []
    for design in DESIGNS:
        for mode in MODES:
            checks.append(verify_products(design, mode, args.cache))
            print('PRODUCT PASS', design, mode, flush=True)
    with (args.results/'comparison.csv').open() as stream:
        current = {(r['model'], r['design'], r['numeric_mode']): r for r in csv.DictReader(stream)}
    selections = []
    for name in args.models:
        inventory = json.loads((args.results/name/'inventory.json').read_text())
        reference = json.loads((args.results/name/'reference_fp32.json').read_text())
        layers, counts = inventory['layers'], reference['counts']
        for design in DESIGNS:
            for mode in MODES:
                path = args.results/name/f'{design}_{mode}'/'result.json'
                row = dict(model=name, design=design, mode=mode, eligible=False)
                current_row = current.get((name, design, mode), {})
                if current_row.get('status') != 'completed':
                    row['reason'] = 'application job is not completed in the current comparison table'
                elif not path.exists():
                    row['reason'] = 'missing application result'
                else:
                    result = json.loads(path.read_text())
                    summary = result.get('summary', {})
                    selected = result.get('selected_layer_names', [])
                    rtl_matches = all((ROOT/n).is_file() and sha(ROOT/n) == h for n, h in result.get('rtl_identity', {}).get('rtl', {}).items())
                    if result.get('signature') != current_row.get('signature'):
                        row['reason'] = 'saved result and current application row have different signatures'
                    elif not rtl_matches:
                        row['reason'] = 'saved application multiplier RTL differs from current RTL'
                    elif result.get('status') != 'completed':
                        row['reason'] = 'application evaluation incomplete'
                    elif abs(float(summary['reference_heldout_accuracy'])-float(reference['heldout']['accuracy'])) > 1e-12:
                        row['reason'] = 'reference accuracy does not match current application inventory'
                    elif not set(selected) <= set(layers) or len(selected) != int(summary['selected_layers']):
                        row['reason'] = 'layer inventory mismatch'
                    else:
                        accuracy = float(summary['heldout_accuracy'])
                        drop = max(0., (float(reference['heldout']['accuracy'])-accuracy)/float(reference['heldout']['accuracy']))
                        row.update(eligible=bool(selected) and drop <= args.max_relative_loss, selected_layers=selected, total_sites=len(layers), heldout_accuracy=accuracy, heldout_relative_loss=drop, selected_multiply_operations_per_sample=sum(counts[k] for k in selected), selected_layer_macs={k:counts[k] for k in selected}, reference_sha256=sha(args.results/name/'reference_fp32.json'), inventory_sha256=sha(args.results/name/'inventory.json'), total_multiply_operations_per_sample=sum(counts.values()), result_sha256=sha(path), result_signature=result['signature'])
                        row['reason'] = 'accepted saved selection' if row['eligible'] else 'accuracy budget exceeded or no selected sites'
                selections.append(row)
    output = dict(scope='Validated application selection plan only; not an inference execution or a speedup measurement', accuracy_scope='Saved application accuracy only. The eventual hardware mapping, quantization and accumulation order require an inference accuracy recheck.', cpu_requested_ghz=1, accelerator_frequency_status='Requires a current timing result and a clock-domain implementation; no maximum assumed', product_checks=checks, selections=selections)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(output, indent=2)+'\n')
    print('Eligible application selections:', sum(r['eligible'] for r in selections), '/', len(selections))
    print('Plan:', args.out)


if __name__ == '__main__':
    main()
