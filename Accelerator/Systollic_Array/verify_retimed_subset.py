#!/usr/bin/env python3
"""Bounded mesh-level netlist regression; the full RTL regression is separate."""
import argparse
import json
from pathlib import Path
from types import SimpleNamespace
import run_systolic_testbenches as regression


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--design', choices=list(regression.DESIGNS), required=True)
    parser.add_argument('--size', type=int, required=True)
    parser.add_argument('--format', choices=['fp8', 'fp32'], default='fp32')
    parser.add_argument('--netlist', type=Path, required=True)
    parser.add_argument('--netlist-top', choices=['array', 'stream'], default='stream')
    parser.add_argument('--max-cases', type=int, default=32)
    args = parser.parse_args()
    if args.size not in regression.DESIGNS[args.design][3] or args.max_cases < 32:
        parser.error('Use a supported size and at least 32 cases')
    fmt = regression.FORMATS.index(args.format)
    original_dataset = regression.dataset

    def bounded_dataset(format_id, n, tile, settings):
        matrices = original_dataset(format_id, n, tile, settings)
        # Keep every directed case, one corner pair for each exceptional/input
        # encoding, and seeded random matrices. This is a bounded composition
        # check, not the full Cartesian corner or exhaustive operand-pair test.
        directed = [m for m in matrices if m[2] not in ('random', 'corner')]
        corners = [m for m in matrices if m[2] == 'corner']
        side = int(len(corners)**.5)
        selected = directed + [corners[i*(side+1)] for i in range(side)]
        random = [m for m in matrices if m[2] == 'random']
        return (selected + random)[:args.max_cases]

    regression.dataset = bounded_dataset
    settings = SimpleNamespace(smoke=True, seed=20261110, fp32_pairs=256,
                               random_matrices=32, no_vcd=True, keep_traces=False,
                               vcd_cases=0, netlist=args.netlist.resolve(),
                               netlist_top=args.netlist_top)
    helper = Path(__file__).resolve()
    helper_hash = regression.digest(helper)
    result = regression.test((args.design, args.size, fmt), settings)
    name = f'{args.design}_{args.size}x{args.size}_{args.format}_{args.netlist_top}'
    manifest_path = regression.ROOT/'build_retimed'/name/'manifest.json'
    manifest = json.loads(manifest_path.read_text())
    assert regression.digest(helper) == helper_hash
    manifest['sources'][str(helper)] = helper_hash
    manifest['result']['coverage'] = 'bounded retimed mesh regression'
    manifest['result']['case_limit'] = args.max_cases
    manifest_path.write_text(json.dumps(manifest, indent=2)+'\n')
    print('PASS BOUNDED RETIMED:', name, result['matrices'], 'matrices', flush=True)


if __name__ == '__main__':
    main()
