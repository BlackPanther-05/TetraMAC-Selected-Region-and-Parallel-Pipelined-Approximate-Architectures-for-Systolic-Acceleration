#!/usr/bin/env python3
"""Freeze existing results and regenerate tables; never launches RTL/FPGA tools.

Interpretive paragraphs describe the November 2026 handover and pipeline update. Review and
update them before publishing a new snapshot with changed measured outcomes.
"""
import csv
import hashlib
import json
import re
import shutil
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = HERE / 'data'
SOURCE = ROOT / 'Results_Analysis/comparison.csv'


def number(value):
    if value in ('', None):
        return '—'
    try:
        n = float(value)
        return f'{n:,.6g}'
    except ValueError:
        return str(value)


def table(rows, columns):
    lines = ['| ' + ' | '.join(title for title, _ in columns) + ' |',
             '| ' + ' | '.join('---' for _ in columns) + ' |']
    for row in rows:
        lines.append('| ' + ' | '.join(str(fn(row)).replace('|', '\\|').replace('\n', ' ') for _, fn in columns) + ' |')
    return '\n'.join(lines)


def link(value, label):
    if not value:
        return '—'
    path = Path(value)
    try:
        relative = path.relative_to(ROOT)
        return f'[{label}](../{relative.as_posix()})' if path.exists() else f'{label}: missing'
    except ValueError:
        return f'{label}: external path'


def main():
    DATA.mkdir(exist_ok=True)
    shutil.copyfile(SOURCE, DATA / 'comparison_snapshot.csv')
    rows = list(csv.DictReader(SOURCE.open(newline='')))
    sim = [r for r in rows if r.get('record_type') != 'fpga']
    fpga = [r for r in rows if r.get('record_type') == 'fpga']
    supporting = [
        ('format_fix/format_validation.csv', 'selected_format_validation.csv'),
        ('four_computation/format_validation.csv', 'parallel_format_validation.csv'),
        ('error_vs_distance/angle_comparison_all-points.csv', 'angle_comparison.csv'),
        ('format_fix/wrapper_area/comparison.csv', 'historical_generic_area.csv'),
    ]
    for source, target in supporting:
        p = ROOT / 'Results_Analysis' / source
        if p.exists():
            shutil.copyfile(p, DATA / target)
    # Preserve the small canonical per-lane summary tables, not duplicated historical runs.
    for r in sim:
        if r.get('lane_report') and Path(r['lane_report']).is_file():
            target = 'lanes_' + re.sub(r'[^A-Za-z0-9_.-]', '_', r['job']) + '.csv'
            shutil.copyfile(r['lane_report'], DATA / target)

    groups = defaultdict(list)
    for r in sim:
        groups[r['design']].append(r)
    appendix = ['# Complete result appendix', '',
                'Generated from the frozen [full-precision CSV](data/comparison_snapshot.csv). '
                'An em dash means unavailable, never zero. Every current simulation and FPGA configuration is included. '
                'Long original paths and all additional columns remain in the snapshot.', '',
                f'Inventory: **{len(sim)} simulation rows; {len(fpga)} FPGA rows**.', '']
    for design, records in sorted(groups.items()):
        appendix += [f'## Simulation: {design}', '', table(sorted(records, key=lambda r:r['job']), [
            ('Configuration', lambda r:r['job']),
            ('Recorded pairs', lambda r:number(r['recorded_samples'])),
            ('Rounded MAPE (%)', lambda r:number(r['rounded_mape_pct'])),
            ('Real MAPE (%)', lambda r:number(r['mape_pct'])),
            ('Rounded mismatch (%)', lambda r:number(r['rounded_mismatch_pct'])),
            ('Switch factor', lambda r:number(r['switching_factor'])),
            ('Status', lambda r:r['status']),
        ]), '']
    for board in sorted({r['fpga_board'] for r in fpga}):
        for design in sorted({r['design'] for r in fpga if r['fpga_board']==board}):
            records = [r for r in fpga if r['fpga_board']==board and r['design']==design]
            appendix += [f'## FPGA: {board} / {design}', '', table(sorted(records,key=lambda r:r['job']), [
                ('Configuration',lambda r:r['source_job'] or r['job']),
                ('Fmax (MHz)',lambda r:number(r['hardware_fmax_mhz'])),
                ('LUT / FF',lambda r:number(r['fpga_luts'])+' / '+number(r['fpga_flip_flops'])),
                ('Dynamic (W)',lambda r:number(r['fpga_dynamic_power_w'])),
                ('Static / total (W)',lambda r:number(r['fpga_static_power_w'])+' / '+number(r['fpga_total_power_w'])),
                ('pJ/product',lambda r:number(r['fpga_dynamic_energy_pj_per_product'])),
                ('Flow status',lambda r:r['fpga_status']),
                ('Evidence',lambda r:link(r['fpga_report_dir'],'reports')+'; '+link(r['fpga_image'],'image')),
            ]), '']
    appendix += ['## FPGA failures', '',
                 'Power-validation failures do not erase available timing/resource evidence. '
                 'These configurations are not fully validated PPA results.', '',
                 table([r for r in fpga if r['fpga_status']!='passed'], [
                     ('Board',lambda r:r['fpga_board']), ('Configuration',lambda r:r['source_job'] or r['job']),
                     ('Diagnostic',lambda r:r['fpga_error']),
                 ]), '']
    (HERE / 'ALL_RESULTS.md').write_text('\n'.join(appendix))

    status = Counter(r['fpga_status'] for r in fpga)
    lines = ['# Results and interpretation', '',
             'This report describes the captured results, not a new simulation or synthesis run. '
             'Read the [design report](DESIGN_AND_TESTBENCH_REPORT.md) for metric definitions and implementation differences. '
             'The [complete appendix](ALL_RESULTS.md) contains every current configuration; '
             'the [snapshot](data/comparison_snapshot.csv) preserves every original column and full precision.', '',
             'For configuration-matched best results across all baseline, SOTA and proposed families, '
             'read [BEST_DESIGN_COMPARISON.md](BEST_DESIGN_COMPARISON.md). It separates accuracy-first choices '
             'from speed/area/energy winners under explicit error limits.', '',
             '## Evidence inventory', '',
             f'- {len(sim)} simulation configurations, all recorded with status `passed` (run completed; this is not a proof of exact arithmetic).',
             f'- {len(fpga)} DSP-free FPGA configurations: {status["passed"]} passed and {status["failed"]} failed.',
             f'- {sum(bool(r["hardware_fmax_mhz"]) for r in fpga)} have timing, '
             f'{sum(bool(r["fpga_dynamic_power_w"]) for r in fpga)} have accepted dynamic power, '
             f'{sum(bool(r["fpga_image"]) and Path(r["fpga_image"]).is_file() for r in fpga)} have retained images.',
             f'- Latest recorded FPGA completion: `{max(r["fpga_completed_utc"] for r in fpga)}`.',
             '- Every recorded FPGA workspace was cleaned after persistent reporting; original simulation CSVs/VCDs are separate.', '',
             '## Accuracy across the implemented designs', '',
             'The following table reports the **lowest rounded-reference MAPE** observed for each design and format. '
             'Each cell includes its configuration; different cells can use different levels. '
             'These minima are not one hardware configuration and must not be paired with another level’s PPA. '
             'Percentages omit zero reference denominators. Full mismatch counts and zero cases remain in the CSV.', '']
    # The filtered runner refreshed only pipeline simulation rows. Keep older
    # accuracy context explicitly sourced from the archived handover, never
    # insert historical rows into the live CSV or current appendix.
    archive = DATA/'archive_2026-11-02/comparison_snapshot.csv'
    if archive.exists():
        evidence = {r['job']:r for r in csv.DictReader(archive.open(newline='')) if r.get('record_type')!='fpga'}
        evidence.update({r['job']:r for r in sim})
        groups = defaultdict(list)
        for r in evidence.values():groups[r['design']].append(r)
        lines += ['The live CSV currently retains only the seven pipeline simulation rows. '
                  'Older simulation comparisons below come from the '
                  '[2 November archive](data/archive_2026-11-02/comparison_snapshot.csv); '
                  'pipeline numerical results come from the current snapshot. This is historical '
                  'comparison context, not a claim that all simulation configurations were rerun.', '']
    lines += ['See the [pipeline FPGA results report](PIPELINE_FPGA_RESULTS.md) for all 21 new '
              'configurations and a direct comparison with the unpipelined four-lane implementation.', '']
    formats = ['Unsigned_int' ,'Signed_int','Fixed_point','FP8_E4M3','Floating_point']
    def best(r, fmt):
        candidates = [x for x in groups[r] if x['format']==fmt and x['rounded_mape_pct']]
        if not candidates:
            return '—'
        x = min(candidates,key=lambda y:float(y['rounded_mape_pct']))
        level = re.search(r'_L\d+',x['job'])
        return number(x['rounded_mape_pct']) + (' ('+level.group()[1:]+')' if level else '')
    designs = [d for d in ['base','proposed','AMPPS','OPACT','PCTM','scaleTRIM','four-regions','four-computation','four-computation-pipeline'] if d in groups]
    lines += [table(designs,[('Design',lambda d:d)]+[(f,lambda d,f=f:best(d,f)) for f in formats]), '',
              'The selected-region and independent-lane implementations match the rounded reference for every tested '
              '8-bit input pair in unsigned, signed, Q4.4 and E4M3FN formats. For Q4.4 and FP8, '
              'zero rounded-reference error still includes unavoidable output quantization/saturation: '
              'their real-product MAPEs are approximately **0.706575%** and **17.913939%** respectively. '
              'The older FP8 wrappers do not all implement the same corrected format conventions.', '',
              'Legacy FP32 wrapper results have extremely large errors. This is a limitation of the repository’s '
              'tested implementations and format handling; it is not evidence that the published SOTA algorithms '
              'universally have these errors. Separate mantissa accuracy from special-value, exponent, rounding '
              'and underflow behavior before making a paper-level comparison.', '',
              '## Selected-region versus four independent lanes', '',
              '| FP32 metric | Selected-region | Four independent lanes |',
              '| --- | --- | --- |',
              '| Rounded-reference MAPE | 0.00955893% | 0.0256505% |',
              '| Real MAPE when target result is normal | 0.00968020% | 0.0259454% |',
              '| Rounded-bit mismatch rate | 59.9243% | 65.4724% |',
              '| Broad real-product MAPE | 7.91934% | 7.93403% |',
              '| Independent approximate-model mismatches | 0 | 0 |', '',
              'The four-lane FP32 aggregate rounded error is about **2.68×** the selected-region error. '
              'Each lane has a fixed TEP but receives the entire common operand domain, including out-of-region pairs. '
              'A selected-region core always chooses the nearby center. These are different workload contracts. '
              'Model agreement proves implementation consistency, not equality with an exact multiplier.', '',
              'Per-lane FP32 rounded MAPEs are 0.0151191%, 0.0249174%, 0.0246156% and 0.0379500% '
              'for lanes 0–3. Scheduling pairs into their matching regions can recover region-local behavior, '
              'but requires queues/routing and may leave lanes idle. No such scheduler is present in the measured RTL.', '',
              '## Normalized-core error and beam angle', '',
              '| Core | WIDTH=8 MAPE | WIDTH=24 MAPE |',
              '| --- | --- | --- |',
              '| Original proposed | 0.127460% | 0.0704205% |',
              '| Selected-region | 0% | 0.0126891% |',
              '| Independent lanes, full-domain aggregate | 0% | 0.0338199% |', '',
              'These core errors use the truncated normalized reference, not full-format rounded products. '
              'Selected-region WIDTH=24 reduces this MAPE by approximately **81.98%** relative to original proposed; '
              'the independent full-domain aggregate reduces it by approximately **51.97%**. '
              'Base L5 WIDTH=24 has an anomalous MAPE of approximately **436,649,475%**. '
              'Its run completed, but this magnitude needs a dedicated numerical/debug investigation; '
              'the current evidence does not establish the cause.', '',
              '| All-points beam span | Original | Selected-region | Quad, own-region filter |',
              '| --- | --- | --- | --- |',
              '| WIDTH=8, exhaustive | 157.144° | 88.814° | 88.814° |',
              '| WIDTH=24, sampled | 130.693° | 103.111° | 103.111° |', '',
              'Angles use signed error in percent versus Euclidean distance to each center. '
              'They depend on axis units and are descriptive envelopes, not a hardware property. '
              'The quad angle excludes out-of-region pairs, whereas its aggregate error table includes them. '
              'These different populations explain why equal beam angles do not imply equal aggregate FP32 accuracy.', '',
              '## FPGA execution and validation', '',
              table(sorted({r['design'] for r in fpga}), [
                  ('Design',lambda d:d),
                  ('Configurations',lambda d:sum(r['design']==d for r in fpga)),
                  ('Passed',lambda d:sum(r['design']==d and r['fpga_status']=='passed' for r in fpga)),
                  ('Failed',lambda d:sum(r['design']==d and r['fpga_status']!='passed' for r in fpga)),
              ]), '',
              'Of 314 failed flows, 219 exceeded the post-route waveform unknown-time threshold, '
              '88 had insufficient SAIF annotation coverage, six did not find a passing routed period, '
              'and one failed during image export (Vivado subprocess exit 139). '
              'The six timing failures are PCTM FP32 L0/L4/L5 on both Artix devices. '
              'The image-export failure is base unsigned L2 on Artix-50T. '
              'This classification follows retained diagnostics and is not a root-cause proof.', '',
              'The frequency search finished with a bracket for 532 configurations; 32 reached their trial budget '
              'and six have no passing timing result. Fmax means the highest passing **tested** frequency '
              'under the supplied constraints. It is not a guarantee of a mathematical global maximum.', '',
              '## Principal FPGA comparisons', '',
              'Each table includes all five wrappers for original proposed, selected-region, independent-lane and pipelined designs. '
              'A failed flow can still have valid timing/resources; its absent power must not be substituted with zero. '
              'MHz is clock frequency; ideal quad throughput is four products per cycle. Dynamic energy assumes full occupancy. '
              'Power is activity-driven post-route estimation at each design’s own achieved frequency, not measured board power.', '']
    for board in sorted({r['fpga_board'] for r in fpga}):
        principal = sorted([r for r in fpga if r['fpga_board']==board and r['design'] in ('proposed','four-regions','four-computation','four-computation-pipeline')],key=lambda r:(r['format'],r['design']))
        lines += [f'### {board}', '', table(principal,[
            ('Design / format',lambda r:r['design']+' / '+r['format']),
            ('Fmax MHz',lambda r:number(r['hardware_fmax_mhz'])),
            ('LUTs',lambda r:number(r['fpga_luts'])),
            ('FFs',lambda r:number(r['fpga_flip_flops'])),
            ('Dynamic W',lambda r:number(r['fpga_dynamic_power_w'])),
            ('pJ/product',lambda r:number(r['fpga_dynamic_energy_pj_per_product'])),
            ('Status',lambda r:r['fpga_status']),
        ]), '']
    lines += ['For unsigned Artix-35T, selected-region uses 149 LUTs at 124.471 MHz versus original '
              '171 LUTs at 88.574 MHz: about 12.9% fewer LUTs and 40.5% higher clock frequency. '
              'The quad uses 480 LUTs at 140.017 MHz, with ideal throughput 560.067 million products/s. '
              'That is about 4.50× selected-region throughput at 3.22× total LUTs; per-lane LUT cost is 120. '
              'Accepted dynamic energies are 26.407 pJ/product (original), 22.688 (selected) and 15.052 (quad). '
              'These benefits depend on full lane utilization and the measured workload.', '',
              'On ZCU106, unsigned selected-region reaches 457.038 MHz using 135 LUTs; quad reaches '
              '464.684 MHz using 483 LUTs, with ideal throughput 1.859 billion products/s. '
              'Accepted dynamic energies are 17.542 and 9.972 pJ/product respectively. '
              'FP32 selected/quad power is unavailable on every board because activity validation failed. '
              'Their larger arithmetic and corrected wrappers cost more than the numerically deficient original FP32 wrapper; '
              'a smaller but inaccurate design is not an equal-quality comparator.', '',
              '## Switching, historical results and practical conclusions', '',
              'Switching factor counts DUT signal transitions divided by tracked bits and input steps. '
              'It is sensitive to hierarchy and stimulus; it is not dynamic power. For example FP32 factors '
              'are approximately 0.331519, 0.343739 and 0.297090 for original, selected and quad. '
              'Their toggles/product are approximately 225.433, 583.325 and 500.002. '
              'A lower normalized factor can coexist with more total toggles and more hardware. '
              'Scalar normalized-core benches also reset operands between cases while quad benches run continuously.', '',
              'Earlier refinement/tailoring/format-fix directories and the historical generic LUT6 area snapshot '
              'document development stages. They are not extra current configurations and must not be merged into the '
              'current matrix. Generic Yosys LUT6 estimates are not Vivado placed-and-routed resources. '
              '“Before” columns in the format-fix study refer to an older four-region implementation, not the original single TEP.', '',
              '- Use selected-region when one product per cycle and lowest current normalized approximation error matter.',
              '- Use independent lanes for four simultaneous products when utilization and area budget justify replication; account for fixed-center scheduling.',
              '- Treat FP32 as approximate, and retain its exact special-value and format tests separately from numerical-error targets.',
              '- Resolve SAIF unknown/coverage failures before claiming full FPGA power superiority; retain missing values explicitly.',
              '- Investigate legacy FP32 wrappers and the base L5 WIDTH=24 anomaly before an equal-quality SOTA study.', '',
              '## Audit and reproducibility', '',
              'The [manifest](data/manifest.json) records snapshot/source hashes, row counts and evidence existence. '
              'Regenerate documentation tables only with `python3 Multiplier/Documentation/build_results_report.py`. '
              'This reads existing results and never launches simulation or FPGA tools. '
              'Historical source/stimulus provenance recorded inside the snapshot remains authoritative for each run.', '']
    (HERE / 'RESULTS_REPORT.md').write_text('\n'.join(lines))
    source_files = sorted({p for directory in ROOT.glob('RTL*') if directory.is_dir() for p in directory.rglob('*') if p.is_file() and p.suffix in ('.v','.sv')})
    source_files += sorted(ROOT.glob('*.py')) + sorted((ROOT/'FPGA/tcl').glob('*.tcl')) + sorted((ROOT/'FPGA/constraints').glob('*.xdc')) + [ROOT/'FPGA/boards.json']
    source_files += sorted(p for directory in ('Test_Bench', 'tests') for p in (ROOT/directory).rglob('*') if p.is_file() and p.suffix in ('.v','.sv','.py'))
    manifest = {
        'captured_utc':datetime.now(timezone.utc).isoformat(),
        'simulation_rows':len(sim), 'fpga_rows':len(fpga), 'fpga_status':dict(status),
        'fpga_search_status':dict(Counter(r['fpga_search_status'] for r in fpga)),
        'fpga_cleanup_status':dict(Counter(r['fpga_cleanup_status'] for r in fpga)),
        'retained_report_directories':sum(Path(r['fpga_report_dir']).is_dir() for r in fpga if r['fpga_report_dir']),
        'retained_images':sum(Path(r['fpga_image']).is_file() for r in fpga if r['fpga_image']),
        'hash_algorithm':'SHA-256',
        'snapshots':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(DATA.glob('*.csv'))},
        'current_sources':{p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in source_files},
    }
    (DATA/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    from build_pipeline_results_report import build as build_pipeline_report
    build_pipeline_report()
    print(f'Captured {len(sim)} simulations and {len(fpga)} FPGA results; wrote reports and manifest.')


if __name__ == '__main__':
    main()
