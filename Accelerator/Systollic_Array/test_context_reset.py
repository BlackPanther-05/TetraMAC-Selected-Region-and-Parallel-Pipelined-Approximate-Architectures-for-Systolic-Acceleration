#!/usr/bin/env python3
"""Abort a populated floating context pipeline and verify clean reuse (18 arrays)."""
import argparse
import concurrent.futures
import json
import subprocess
from pathlib import Path
from run_systolic_testbenches import ROOT, ACC, DESIGNS, FORMATS, digest


def test(job, netlist=None, no_vcd=False):
    design, size, fmt = job
    folder, tile, piped, _ = DESIGNS[design]
    name = f'{design}_{size}x{size}_{FORMATS[fmt]}'
    out = ROOT/('build_context_reset_retimed' if netlist else 'build_context_reset')/name
    out.mkdir(parents=True, exist_ok=True)
    sources = sorted((ACC/folder).glob('*.v')) + sorted((ACC/'MAC/RTL').glob('*.v'))
    sources += [ROOT/'RTL/systolic_matmul.v', ROOT/'Test_Bench/context_reset_tb.sv']
    if netlist:
        sources = [netlist, ROOT/'Test_Bench/context_reset_tb.sv']
    hashes = {str(p): digest(p) for p in sources+[Path(__file__)]}
    command = ['iverilog', '-g2012', '-s', 'context_reset_tb']
    if piped:
        command += ['-DMAC_QUAD', '-DMAC_PIPE']
    command += [f'-Pcontext_reset_tb.FORMAT={fmt}', f'-Pcontext_reset_tb.SIZE={size}',
                f'-Pcontext_reset_tb.TILE={tile}', f'-Pcontext_reset_tb.LAT={(4 if piped else 0)+(10 if fmt==4 else 6)}',
                '-o', str(out/'test.vvp'), *map(str, sources)]
    with (out/'run.log').open('w') as log:
        subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, check=True)
        simulation = ['vvp', str(out/'test.vvp')]
        if not no_vcd:
            simulation.append(f'+VCD={out/"context_reset.vcd"}')
        subprocess.run(simulation, stdout=log, stderr=subprocess.STDOUT, check=True)
    if any(digest(Path(p)) != h for p, h in hashes.items()):
        raise RuntimeError('Sources changed during reset verification')
    result = dict(job=name, status='passed', sources=hashes)
    if not no_vcd:
        result['vcd_sha256'] = digest(out/'context_reset.vcd')
    (out/'manifest.json').write_text(json.dumps(result, indent=2)+'\n')
    print('PASS', name, flush=True)
    return name


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--design', choices=['all', *DESIGNS], default='all')
    parser.add_argument('--size', type=int)
    parser.add_argument('--format', choices=['all', 'fp8', 'fp32'], default='all')
    parser.add_argument('--netlist', type=Path)
    parser.add_argument('--no-vcd', action='store_true')
    parser.add_argument('--jobs', type=int, default=5)
    args = parser.parse_args()
    jobs = [(d, n, f) for d, (_, _, _, sizes) in DESIGNS.items()
            for n in sizes for f in (3, 4)
            if (args.design=='all' or d==args.design)
            and (args.size is None or n==args.size)
            and (args.format=='all' or FORMATS[f]==args.format)]
    if not jobs or args.jobs<1:
        parser.error('Choose supported configurations and positive jobs')
    if args.netlist and len(jobs)!=1:
        parser.error('--netlist requires one design, size and format')
    netlist = args.netlist.resolve() if args.netlist else None
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(args.jobs,len(jobs))) as pool:
        list(pool.map(lambda job: test(job,netlist,args.no_vcd), jobs))
