#!/usr/bin/env python3
"""Document existing pipeline measurements without running hardware tools."""
import csv
from collections import Counter
from pathlib import Path
from datetime import datetime, timedelta, timezone

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent

def n(value):
    return f'{float(value):,.6g}' if value not in ('',None) else '—'

def table(rows,columns):
    return '\n'.join(['| '+' | '.join(c[0] for c in columns)+' |',
                      '| '+' | '.join('---' for c in columns)+' |']+
                     ['| '+' | '.join(str(fn(r)).replace('|','\\|') for _,fn in columns)+' |' for r in rows])

def evidence(value,label):
    if not value:return '—'
    path=Path(value)
    return f'[{label}](../{path.relative_to(ROOT).as_posix()})' if path.exists() else 'missing '+label

def build():
    rows=list(csv.DictReader((ROOT/'Results_Analysis/comparison.csv').open(newline='')))
    allfpga=[r for r in rows if r.get('record_type')=='fpga']
    hardware=[r for r in allfpga if r['design'].startswith('four-computation-pipeline')]
    sim=[r for r in rows if r.get('record_type')!='fpga' and r['design'].startswith('four-computation-pipeline')]
    if not hardware:return
    last=max(r['fpga_completed_utc'] for r in hardware)
    local=datetime.fromisoformat(last).astimezone(timezone(timedelta(hours=5,minutes=30)))
    lines=['# Pipelined four-computation: measured FPGA results', '',
           '**Documentation updated 3 November 2026.** This report reads the existing comparison CSV; '
           'no simulation, FPGA synthesis or power rerun was launched for this update.', '',
           'The design has now been implemented on all three configured target parts. '
           '**All 21 configurations have timing, resources and retained physical images. '
           'Five flows passed power validation; 16 failed activity validation.** '
           'A failed power flow is not a numerical simulation failure, and an absent power value is not zero.', '',
           f'Latest pipeline completion: `{last}` ({local.strftime("%d %B %Y, %H:%M:%S IST")}).', '',
           'Read the [architecture and interface README](../RTL_proposed_Approx_t_prallel_four_computation_pipeline/README.md) '
           'for the four-stage latency contract. [ALL_RESULTS.md](ALL_RESULTS.md) includes all current configurations; '
           '[the frozen CSV](data/comparison_snapshot.csv) retains full precision and diagnostic fields.', '',
           '## Coverage and validation', '',
           table(sorted({r['fpga_board'] for r in hardware}),[
               ('Target',lambda b:b),('Configurations',lambda b:sum(r['fpga_board']==b for r in hardware)),
               ('Power flow passed',lambda b:sum(r['fpga_board']==b and r['fpga_status']=='passed' for r in hardware)),
               ('Power flow failed',lambda b:sum(r['fpga_board']==b and r['fpga_status']!='passed' for r in hardware)),
           ]), '',
           'All mappings are DSP-free. Frequency is the highest passing tested routed clock under the existing constraints, '
           'not proof of a global maximum. Pipeline search states: '+str(dict(Counter(r['fpga_search_status'] for r in hardware)))+'. '
           'These are implemented out-of-context estimates, not measurements from a programmed physical board.', '',
           '## Full-format FPGA results', '',
           'Four lanes produce an ideal four products per cycle when all lanes are occupied. '
           'The rate below is therefore four times clock MHz in millions of products/s. '
           'It excludes data movement, queueing, MAC accumulation and CPU overhead.', '']
    for board in sorted({r['fpga_board'] for r in hardware}):
        selected=sorted([r for r in hardware if r['fpga_board']==board and r['design']=='four-computation-pipeline'],key=lambda r:r['format'])
        lines += [f'### {board}', '',table(selected,[
            ('Format',lambda r:r['format']),('MHz',lambda r:n(r['hardware_fmax_mhz'])),
            ('Ideal Mproducts/s',lambda r:n(float(r['hardware_fmax_mhz'])*4)),
            ('LUTs',lambda r:n(r['fpga_luts'])),('FFs',lambda r:n(r['fpga_flip_flops'])),
            ('Dynamic W',lambda r:n(r['fpga_dynamic_power_w'])),
            ('Dynamic pJ/product',lambda r:n(r['fpga_dynamic_energy_pj_per_product'])),
            ('Flow',lambda r:r['fpga_status']),
        ]),'']
    lines += ['## Normalized-core FPGA results', '',table(sorted([r for r in hardware if '-core' in r['design']],key=lambda r:(r['source_job'],r['fpga_board'])),[
        ('Core configuration',lambda r:r['source_job']),('Target',lambda r:r['fpga_board']),
        ('MHz',lambda r:n(r['hardware_fmax_mhz'])),('LUTs / FFs',lambda r:n(r['fpga_luts'])+' / '+n(r['fpga_flip_flops'])),
        ('Flow',lambda r:r['fpga_status']),
    ]),'',
    'All six normalized-core flows failed activity validation, so their timing/resources can be assessed '
    'but their power is unavailable. WIDTH=8 reaches 615.764 MHz on ZCU106; WIDTH=24 reaches 566.251 MHz. '
    'These standalone-core values must not be substituted for full-format wrapper measurements.', '',
    '## Direct comparison with four independent combinational lanes', '',
    'Both designs already have four lanes. Pipelining does not multiply that lane count again; '
    'the ideal throughput ratio equals the clock ratio at full occupancy. The following compares '
    'the current retained FPGA configurations on the same target and format.', '']
    comparisons=[]
    for r in hardware:
        if r['design']!='four-computation-pipeline' or r['fpga_board']=='artix50t':continue
        old=next((x for x in allfpga if x['design']=='four-computation' and x['format']==r['format'] and x['fpga_board']==r['fpga_board']),None)
        if old:comparisons.append((r,old))
    lines += [table(sorted(comparisons,key=lambda x:(x[0]['fpga_board'],x[0]['format'])),[
        ('Target / format',lambda t:t[0]['fpga_board']+' / '+t[0]['format']),
        ('Old → pipeline MHz',lambda t:n(t[1]['hardware_fmax_mhz'])+' → '+n(t[0]['hardware_fmax_mhz'])),
        ('Clock ratio',lambda t:n(float(t[0]['hardware_fmax_mhz'])/float(t[1]['hardware_fmax_mhz']))+'×'),
        ('LUT change',lambda t:n(100*(float(t[0]['fpga_luts'])/float(t[1]['fpga_luts'])-1))+'%'),
        ('Old → pipeline FFs',lambda t:n(t[1]['fpga_flip_flops'])+' → '+n(t[0]['fpga_flip_flops'])),
    ]),'',
    'Artix-50T records currently match Artix-35T for these wrapper timing/resource configurations; '
    'the complete per-target evidence remains above. Full-format clock gains range from approximately '
    '**1.22× to 2.13×**, at approximately **7.23% to 30.85% more LUTs** and substantially more registers. '
    'These are gains for independent occupied streams, not latency reductions for dependent instruction chains.', '',
    '**Energy did not improve in the valid unsigned comparisons.** Artix-35T/50T unsigned dynamic energy rises '
    'from 15.0518 to 31.7604 pJ/product (about 2.11×), while ZCU106 rises from 9.97234 to 17.0690 pJ/product '
    '(about 1.71×). Pipeline registers and clock activity add cost. Power is estimated at each design’s own '
    'achieved clock, so this is not a common-frequency experiment. Old signed/fixed ZCU106 power was rejected; '
    'the newly accepted pipeline values cannot establish an energy improvement against missing old values.', '',
    '## Numerical behavior after pipelining', '',
    table(sorted(sim,key=lambda r:r['job']),[
        ('Configuration',lambda r:r['job']),('Recorded lane evaluations',lambda r:n(r['recorded_samples'])),
        ('Rounded MAPE %',lambda r:n(r['rounded_mape_pct'])),('Reference MAPE %',lambda r:n(r['mape_pct'])),
        ('Model mismatches',lambda r:n(r['model_mismatches'])),('Stages',lambda r:n(r.get('pipeline_stages',''))),
    ]),'',
    'All seven simulation configurations passed, with zero independent-model mismatches. '
    'Unsigned/signed integer, fixed-point and FP8 rounded-reference MAPE remain zero on the exhaustive '
    '8-bit datasets. FP32 rounded-reference MAPE is 0.0256505%, unchanged from the unpipelined '
    'four-computation reference; broad real-product MAPE is 7.93403%. Normalized WIDTH=24 MAPE remains '
    '0.0338199%. WIDTH=8 normalized MAPE is zero against the truncated reference. '
    'Pipelining changes timing and storage, not the intended approximation function.', '',
    'Each lane processes 65,536 common operand pairs for full formats (262,144 lane evaluations); '
    'FP32 is sampled, other 8-bit domains exhaustive. WIDTH=8 normalized tests evaluate 16,384 pairs per '
    'lane (65,536 total), and WIDTH=24 uses 65,536 per lane. Per-lane cyclic offsets do not make the '
    'fourfold evaluation count fourfold unique operand coverage. Valid bubbles and drain are checked '
    'separately from numerical reference agreement.', '',
    '## Failed power validation and retained evidence', '',
    'Ten pipeline flows exceeded the 0.1% unknown physical-net-time threshold; six failed the 95% '
    'SAIF coverage threshold. No pipeline configuration failed the routed timing search. '
    'FP8 fails coverage on all boards, FP32 fails unknown-time validation on all boards; '
    'signed/fixed Artix flows and WIDTH=8 core flows also fail unknown-time validation; '
    'WIDTH=24 core flows fail coverage. Thresholds were not relaxed to fill the tables.', '',
    table(sorted(hardware,key=lambda r:(r['source_job'],r['fpga_board'])),[
        ('Configuration / target',lambda r:r['source_job']+' / '+r['fpga_board']),
        ('Diagnostic',lambda r:r['fpga_error'] or 'Passed timing, resources and activity-driven power validation'),
        ('Evidence',lambda r:evidence(r['fpga_report_dir'],'reports')+'; '+evidence(r['fpga_image'],'physical image')),
    ]),'',
    'All 21 workspaces have recorded cleanup status `deleted`. Reports and final physical maps are retained; '
    'transient checkpoints, post-route simulation waveforms and projects are not promised available. '
    'Images depict actual final placement and routed resource occupancy, not physical-board photographs.', '',
    '## Interpretation for the next integration step', '',
    '- Use the measured timing gains when budgeting the future MAC clock, but remeasure the combined multiplier/accumulator design.',
    '- Account for additional register/clock energy; the current evidence does not support a blanket power-efficiency claim.',
    '- Reserve output storage and maintain per-lane valid/tag alignment when connecting a no-backpressure pipeline to RISC-V.',
    '- Keep accumulator feedback dependencies and result-bandwidth constraints separate from multiplier throughput.',
    '- Investigate waveform unknowns and incomplete annotation before using rejected configurations in a power comparison.', '',
    'The live comparison now contains seven simulation rows plus 570 FPGA rows. The earlier '
    '[archived snapshot](data/archive_2026-11-02/comparison_snapshot.csv) preserves older simulation evidence '
    'for the other designs. Neither the archive nor this documentation update inserts historical simulation '
    'rows into the live comparison or changes measured results.', '']
    (HERE/'PIPELINE_FPGA_RESULTS.md').write_text('\n'.join(lines))
    print('Updated pipeline FPGA report from',len(hardware),'existing configurations.')

if __name__=='__main__':build()
