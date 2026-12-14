#!/usr/bin/env python3
"""Compare recorded configurations; never runs simulation or implementation."""
import csv
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
LIVE=ROOT/'Results_Analysis/comparison.csv'
ARCHIVE=HERE/'data/archive_2026-11-02/comparison_snapshot.csv'
DESIGNS=['base','AMPPS','OPACT','PCTM','scaleTRIM','proposed','four-regions','four-computation','four-computation-pipeline']
FORMATS=['Unsigned_int','Signed_int','Fixed_point','FP8_E4M3','Floating_point']
LABELS={'base':'Baseline','proposed':'Proposed: single TEP','four-regions':'Proposed: selected regions','four-computation':'Proposed: four lanes','four-computation-pipeline':'Proposed: pipelined four lanes'}
SHORT={'Unsigned_int':'uint8','Signed_int':'sint8','Fixed_point':'Q4.4','FP8_E4M3':'FP8','Floating_point':'FP32'}


def val(r,k,default=math.inf):
    try:
        v=float(r.get(k,''))
        return v if math.isfinite(v) else default
    except (TypeError,ValueError):return default


def n(v):
    if v in ('',None):return '—'
    try:
        x=float(v)
        return f'{x:,.6g}' if math.isfinite(x) else '—'
    except ValueError:return str(v)


def table(rows,columns):
    return '\n'.join(['| '+' | '.join(t for t,_ in columns)+' |','| '+' | '.join('---' for _ in columns)+' |']+
        ['| '+' | '.join(str(fn(r)).replace('|','\\|').replace('\n',' ') for _,fn in columns)+' |' for r in rows])


def family(d):return LABELS.get(d,d)


def level(job):
    match=re.search(r'(?:_L|/level)(\d+)',job)
    return 'L'+match[1] if match else 'single mode'


def config(r):return family(r['design'])+' / '+level(r.get('source_job') or r['job'])


def throughput(r):return val(r,'hardware_fmax_mhz',0)*int(r.get('fpga_products_per_cycle') or r.get('fpga_parallel_lanes') or 1)


def power_ok(r):return r.get('fpga_status')=='passed' and math.isfinite(val(r,'fpga_dynamic_energy_pj_per_product'))


def main():
    current=list(csv.DictReader(LIVE.open(newline='')))
    historical=list(csv.DictReader(ARCHIVE.open(newline='')))
    numerical={r['job']:dict(r,_evidence='2 November archived simulation') for r in historical if r.get('record_type')!='fpga'}
    numerical.update({r['job']:dict(r,_evidence='Current simulation') for r in current if r.get('record_type')!='fpga'})
    hardware=[dict(r) for r in current if r.get('record_type')=='fpga']
    for r in hardware:
        assert r['source_job'] in numerical,r['source_job']
        r['_sim']=numerical[r['source_job']]
    full=[r for r in hardware if r['design'] in DESIGNS and r['format'] in FORMATS]
    boards=sorted({r['fpga_board'] for r in full})
    sim=[r for r in numerical.values() if r['design'] in DESIGNS and r['format'] in FORMATS]
    best={}
    for d in DESIGNS:
        for fmt in FORMATS:
            candidates=[r for r in sim if r['design']==d and r['format']==fmt]
            assert candidates,(d,fmt)
            # Entire source job is retained. Mismatch is a secondary accuracy
            # tie-break, never a replacement for the MAPE objective.
            best[d,fmt]=min(candidates,key=lambda r:(val(r,'rounded_mape_pct'),val(r,'rounded_mismatch_pct'),r['job']))
    selections=[]
    def remember(r,criterion):
        selections.append(dict(criterion=criterion,board=r['fpga_board'],format=r['format'],design=r['design'],
            source_job=r['source_job'],simulation_evidence=r['_sim']['_evidence'],
            rounded_mape_pct=r['_sim'].get('rounded_mape_pct',''),rounded_mismatch_pct=r['_sim'].get('rounded_mismatch_pct',''),
            fmax_mhz=r['hardware_fmax_mhz'],ideal_mproducts_s=throughput(r),luts=r['fpga_luts'],flip_flops=r['fpga_flip_flops'],
            dynamic_energy_pj_product=r['fpga_dynamic_energy_pj_per_product'] if power_ok(r) else '',
            fpga_status=r['fpga_status'],search_status=r['fpga_search_status'],fpga_job=r['job'],
            report_directory=r['fpga_report_dir'],image=r['fpga_image']))
    def winner(rs,key,criterion,reverse=False):
        if not rs:return 'Unavailable'
        r=sorted(rs,key=lambda r:(-key(r) if reverse else key(r),val(r['_sim'],'rounded_mape_pct'),r['source_job']))[0]
        remember(r,criterion)
        return f"{config(r)}: {n(key(r))}; error {n(r['_sim']['rounded_mape_pct'])}%"
    def accuracy_cell(d,fmt):
        r=best[d,fmt]
        return f"{n(r['rounded_mape_pct'])}% ({level(r['job'])})"
    lines=['# Best recorded results: baseline, SOTA and proposed multipliers','',
        '**Prepared 3 November 2026 from existing measurements.** This report compares all nine full-format '
        'design families and their available configuration levels. No simulation or FPGA implementation was launched. '
        '“Best” is defined separately for accuracy, area, throughput and accepted dynamic energy; '
        'there is no assumed universal winner.','',
        'The most useful findings are: **selected-region has the lowest proposed FP32 error; '
        'all three newer proposed families tie for small-format rounded accuracy; the pipelined '
        'four-lane implementation has the highest recorded ideal throughput in every target/format '
        'at a rounded-MAPE budget of 0.1%.** Its power advantage is not established: accepted '
        'unsigned energy/product is higher than in the unpipelined quad. Detailed tables below '
        'retain the area, register and validation costs of each choice.','',
        '## 1. Evidence and selection rules','',
        '- Current evidence: [live comparison](../Results_Analysis/comparison.csv), with seven pipeline simulation rows and 570 FPGA rows.',
        '- Earlier numerical evidence: [archived comparison](data/archive_2026-11-02/comparison_snapshot.csv), with 183 older simulation rows. Current simulation jobs override matching historical identities; the combined numerical evidence contains 190 distinct jobs.',
        '- All 570 FPGA rows join to a numerical source job. Full-format comparisons use 170 numerical configurations and 510 FPGA configurations; normalized-core comparisons are separate.',
        '- FPGA values are compared only within the same target and format. Every table entry retains its actual source configuration; the report never combines one level’s error with another level’s hardware.',
        '- Accuracy-first selection minimizes rounded-reference MAPE, then rounded mismatch rate, then source-job name for reproducible ties. No hardware-speed or power benefit is implied by winning that accuracy objective.',
        '- Speed uses ideal products/s, accounting for one versus four lanes. Clock MHz is also reported. Throughput assumes full lane occupancy and excludes data movement, CPU/accumulator overhead and stalls.',
        '- Area means total implemented LUTs, with FF counts shown separately. Throughput/LUT is an optional steady-state utilization metric, not a complete silicon-area or energy model.',
        '- Energy rankings require a passed FPGA flow with a recorded energy value. Rejected or missing power is never zero. Timing/resources remain usable when an activity-validation stage fails.',
        '- All targets are DSP-free out-of-context implementations. Fmax is the highest passing tested clock; budget-limited searches remain labeled. Power is a tool estimate at each design’s own achieved clock, not common-frequency or physical-board measurement.',
        '',
        'FP32 is sampled (65,536 common pairs per lane); 8-bit formats are exhaustive (65,536 pairs per lane). '
        'Four-lane evaluations repeat the same common domain per lane, not four times as many unique operand pairs. '
        'Older scalar and newer quad/pipeline trace hashes differ; this report relies on the documented datasets '
        'and model checks rather than pretending all serialized traces are identical. Pipeline bubbles and register '
        'activity also prevent a direct unqualified comparison of RTL switching factors.','',
        '## 2. Design coverage and FPGA acceptance','',
        table(DESIGNS,[('Family',family),
            ('Full-format numerical configurations',lambda d:sum(r['design']==d for r in sim)),
            ('Full-format FPGA configurations',lambda d:sum(r['design']==d for r in full)),
            ('Power-valid FPGA flows',lambda d:sum(r['design']==d and power_ok(r) for r in full)),
            ('Other FPGA flows',lambda d:sum(r['design']==d and not power_ok(r) for r in full)),
        ]),'',
        'The overall matrix has 256 passed and 314 failed FPGA flows, including core-only jobs. '
        'Six missing routed timing results occur in PCTM FP32 levels L0/L4/L5 on both Artix targets. '
        'The pipeline contributes 21 FPGA rows (15 wrappers and six cores), with five accepted power results and 16 activity failures.','',
        '## 3. Best accuracy available within each family','',
        'Values are **rounded-reference MAPE in percent**. Different formats can choose different levels. '
        'These rows are collections of per-format winners, not one all-purpose hardware configuration.','',
        table(DESIGNS,[('Family',family)]+[(SHORT[f],lambda d,f=f:accuracy_cell(d,f)) for f in FORMATS]),'',
        'Selected-region, independent-lane and pipelined independent-lane designs tie at zero rounded-reference '
        'MAPE for all four small formats. This does not mean zero mathematical error for fixed-point/FP8: '
        'output quantization/saturation remains. PCTM has the lowest repository-SOTA MAPE for unsigned and signed '
        'integers; AMPPS has the lowest SOTA MAPE for fixed point. These statements concern tested repository '
        'implementations, not an independent reproduction claim about the original papers.','',
        'Legacy FP32 errors are extremely large and involve wrapper/format limitations. Their small or fast '
        'hardware must not be called an equal-quality alternative to the corrected proposed FP32 wrappers. '
        'FP8 wrapper conventions also differ. Interpret cross-family values as end-to-end implementation '
        'results; they do not isolate core approximation quality.','',
        '### Proposed FP32 distinctions','',
        '| Implementation | Rounded MAPE | Numerical interpretation |',
        '| --- | --- | --- |',
        '| Selected-region | 0.00955893% | Selects the nearby center for each pair |',
        '| Four independent lanes | 0.0256505% | Fixed-center lanes each tested over the full common domain |',
        '| Pipelined four independent lanes | 0.0256505% | Preserves the same fixed-lane arithmetic |','',
        'Four-lane full-domain evaluation includes out-of-region inputs; it is a different workload contract '
        'from nearest-region selection. Region-aware scheduling can change utilization and accuracy but is '
        'not measured as part of these hardware results.','',
        '## 4. Hardware of each accuracy-winning configuration','',
        'Each row below uses exactly the level selected in Section 3. A power failure does not cause the '
        'report to silently switch to a less accurate level. An em dash means unavailable. '
        '`budget` means the period search hit its trial limit; `bracketed` means a passing/failing bracket was established.','']
    for board in boards:
        lines += [f'### Target: {board}','']
        for fmt in FORMATS:
            chosen=[]
            for d in DESIGNS:
                r=next(r for r in full if r['fpga_board']==board and r['source_job']==best[d,fmt]['job'])
                chosen.append(r);remember(r,'accuracy-first')
            lines += [f'#### {SHORT[fmt]}','',table(chosen,[
                ('Configuration',config),('MAPE %',lambda r:n(r['_sim']['rounded_mape_pct'])),
                ('MHz',lambda r:n(r['hardware_fmax_mhz'])),('Ideal Mproducts/s',lambda r:n(throughput(r)) if r['hardware_fmax_mhz'] else '—'),
                ('LUTs / FFs',lambda r:n(r['fpga_luts'])+' / '+n(r['fpga_flip_flops'])),
                ('Dynamic W',lambda r:n(r['fpga_dynamic_power_w']) if power_ok(r) else '—'),
                ('Dynamic pJ/product',lambda r:n(r['fpga_dynamic_energy_pj_per_product']) if power_ok(r) else '—'),
                ('Flow / search',lambda r:r['fpga_status']+' / '+('budget' if r['fpga_search_status']=='trial_budget_reached' else r['fpga_search_status'] or 'no passing result')),
            ]),'']
    lines += ['## 5. Best results subject to an explicit accuracy requirement','',
        'The following considers **every tested level**, not only the accuracy-first level. Each winning cell '
        'shows the actual family/level, metric and its rounded MAPE. These are separate choices, not a '
        'single design with all winning metrics. Thresholds of 0%, 0.1% and 1% are illustrative acceptance '
        'budgets, not application requirements or worst-case-error guarantees. MAPE alone does not bound '
        'individual outliers, exceptional behavior or bit mismatches.','',
        'Within a target/format/budget: minimize total LUTs, maximize ideal Mproducts/s, maximize '
        'Mproducts/s per LUT, or minimize accepted dynamic pJ/product. A missing energy winner means no '
        'qualifying accepted power measurement, not that the designs consume no energy.','']
    for board in boards:
        lines += [f'### {board}','']
        for budget in (0,.1,1):
            values=[]
            for fmt in FORMATS:
                candidates=[r for r in full if r['fpga_board']==board and r['format']==fmt and val(r['_sim'],'rounded_mape_pct')<=budget and r['hardware_fmax_mhz'] and r['fpga_luts']]
                tag=f'error<={budget}%'
                values.append(dict(format=SHORT[fmt],area=winner(candidates,lambda r:val(r,'fpga_luts'),tag+' / min LUTs'),
                    speed=winner(candidates,throughput,tag+' / max throughput',True),
                    efficiency=winner(candidates,lambda r:throughput(r)/val(r,'fpga_luts'),tag+' / max throughput per LUT',True),
                    energy=winner([r for r in candidates if power_ok(r)],lambda r:val(r,'fpga_dynamic_energy_pj_per_product'),tag+' / min dynamic energy')))
            lines += [f'#### Rounded MAPE ≤ {budget}%','',table(values,[('Format',lambda r:r['format']),('Fewest LUTs',lambda r:r['area']),('Highest ideal Mproducts/s',lambda r:r['speed']),('Highest Mproducts/s per LUT',lambda r:r['efficiency']),('Lowest accepted pJ/product',lambda r:r['energy'])]),'']
    lines += ['## 6. Independent best-metric configurations within each family','',
        'This appendix answers which level to use when the objective is purely speed, LUT count or accepted '
        'energy. It imposes **no accuracy threshold**, so inspect the attached MAPE before using a winner. '
        'In particular, a fast legacy FP32 result with millions of percent error is not a useful '
        'accuracy-preserving replacement. All actual chosen rows are retained in the selection CSV.','']
    for board in boards:
        lines += [f'### {board}','']
        values=[]
        for fmt in FORMATS:
            for d in DESIGNS:
                candidates=[r for r in full if r['fpga_board']==board and r['format']==fmt and r['design']==d and r['hardware_fmax_mhz'] and r['fpga_luts']]
                values.append(dict(format=SHORT[fmt],design=family(d),
                    area=winner(candidates,lambda r:val(r,'fpga_luts'),'unconstrained min LUTs'),
                    speed=winner(candidates,throughput,'unconstrained max throughput',True),
                    energy=winner([r for r in candidates if power_ok(r)],lambda r:val(r,'fpga_dynamic_energy_pj_per_product'),'unconstrained min dynamic energy')))
        lines += [table(values,[('Format',lambda r:r['format']),('Family',lambda r:r['design']),('Minimum LUTs / level / error',lambda r:r['area']),('Maximum Mproducts/s / level / error',lambda r:r['speed']),('Minimum pJ/product / level / error',lambda r:r['energy'])]),'']
    lines += ['## 7. Core-only comparison: keep it separate from wrappers','',
        'Only the baseline and proposed families have this normalized-core benchmark matrix. SOTA full-format '
        'wrappers cannot be substituted into it. Core MAPE uses the truncated normalized reference, '
        'not the rounded full-format reference. Baseline’s best level is selected independently at each width.','']
    core_designs=['base-core','proposed-core','four-regions-core','four-computation-core','four-computation-pipeline-core']
    for width in (8,24):
        chosen={}
        for d in core_designs:
            candidates=[r for r in numerical.values() if r['design']==d and f'/w{width}/' in r['job']]
            chosen[d]=min(candidates,key=lambda r:(val(r,'mape_pct'),r['job']))
        lines += [f'### Normalized WIDTH={width}','',table(core_designs,[('Family',lambda d:d),('Best level',lambda d:level(chosen[d]['job'])),('Core MAPE %',lambda d:n(chosen[d]['mape_pct']))]),'']
        for board in boards:
            values=[r for r in hardware if r['fpga_board']==board and r['design'] in chosen and r['source_job']==chosen[r['design']]['job']]
            for r in values:remember(r,'core accuracy-first')
            lines += [f'{board}:','',table(values,[('Configuration',config),('MHz',lambda r:n(r['hardware_fmax_mhz'])),('Ideal Mproducts/s',lambda r:n(throughput(r)) if r['hardware_fmax_mhz'] else '—'),('LUTs / FFs',lambda r:n(r['fpga_luts'])+' / '+n(r['fpga_flip_flops'])),('Accepted pJ/product',lambda r:n(r['fpga_dynamic_energy_pj_per_product']) if power_ok(r) else '—'),('Flow',lambda r:r['fpga_status'])]),'']
    lines += ['Baseline L5 WIDTH=24 has an anomalous MAPE of approximately 436,649,475%; '
        'it is not selected as an accuracy winner. Its completed simulation is not evidence of numerical '
        'correctness. The cause remains unproven in the recorded results.','',
        '## 8. RTL switching at the accuracy-winning configurations','',
        'These values use the same selected numerical configurations as Section 3. '
        'No universal switching winner is declared: the pipeline includes clock/register/control '
        'activity and elapsed-cycle normalization, while combinational implementations use their '
        'input-step/hierarchy normalization. Toggles/product describes tracked RTL transitions '
        'without physical capacitance or glitch timing; neither column is FPGA watts.','']
    for fmt in FORMATS:
        values=[best[d,fmt] for d in DESIGNS]
        lines += [f'### {SHORT[fmt]}','',table(values,[
            ('Configuration',config),('MAPE %',lambda r:n(r['rounded_mape_pct'])),
            ('Recorded switching factor',lambda r:n(r.get('switching_factor',''))),
            ('DUT toggles/product',lambda r:n(r['dut_toggles_per_product']) if r.get('dut_toggles_per_product') else n(val(r,'dut_bit_toggles')/val(r,'recorded_samples'))),
            ('Evidence',lambda r:r['_evidence']),
        ]),'']
    lines += ['## 9. Findings and design choices','',
        '- **Highest recorded small-format accuracy:** selected-region, four independent lanes and pipelined lanes tie against the rounded reference. Select among them using actual throughput, total resources and accepted power rather than inventing an accuracy difference.',
        '- **Lowest proposed FP32 error:** selected-region wins under the current full-domain tests. Fixed-center quad and pipeline have identical numerical behavior with higher full-domain aggregate error.',
        '- **Pipeline throughput:** relative to the existing four-lane combinational wrappers, the measured clock/ideal-throughput ratio is approximately 1.22×–2.13×. Both already process four products per occupied cycle. A four-lane versus scalar comparison additionally includes replication and needs its area/operand-bandwidth cost.',
        '- **Pipeline cost:** total LUTs rise approximately 7.23%–30.85% relative to the corresponding combinational four-lane wrappers, with substantially more FFs. Higher throughput does not imply lower latency for dependent operations or lower energy.',
        '- **Unsigned energy:** accepted Artix quad energy is 15.0518 pJ/product versus pipeline 31.7604; ZCU106 values are 9.97234 versus 17.0690. Thus pipeline energy is approximately 2.11× and 1.71× higher in these comparable accepted results. Look at the budget tables for other families/levels that may offer lower energy.',
        '- **Repository SOTA:** PCTM is the small-format integer accuracy leader among these four SOTA implementations, while AMPPS leads their fixed-point accuracy. Neither observation makes one family best across all formats, levels and targets.',
        '- **Power gaps:** FP8 has no accepted power result within the proposed zero-error group; proposed quad/pipeline FP32 power is also rejected. A blanket FP8/FP32 energy-superiority claim is unsupported.',
        '- **Application decision:** choose an error budget first, then pick a configuration from the corresponding target/format table. For a future MAC, remeasure the accumulator, buffering and CPU interface; none of these peak-rate tables measures a complete RISC-V MAC system.',
        '',
        '## 10. Reproducibility and source-level audit','',
        'The [selection CSV](data/best_design_comparison_selections.csv) records every selected row with its '
        'criterion, exact source job, error, implementation metrics, validation status and report/image paths. '
        'The [comparison audit](data/best_design_comparison_audit.json) preserves the source hashes and join counts. '
        'Metric ties are resolved deterministically; near-ties at printed precision are not a statistical '
        'significance claim. Source-level historical hashes should be retained if any RTL has since changed.','',
        'Regenerate only this comparison report from existing evidence:','',
        '```bash','python3 Multiplier/Documentation/build_best_design_comparison.py','```','',
        'The script does not alter the live comparison, run testbenches, launch Vivado or regenerate other '
        'historical snapshots. See [PIPELINE_FPGA_RESULTS.md](PIPELINE_FPGA_RESULTS.md) and '
        '[ALL_RESULTS.md](ALL_RESULTS.md) for retained raw implementation diagnostics and evidence links.','']
    (HERE/'BEST_DESIGN_COMPARISON.md').write_text('\n'.join(lines))
    path=HERE/'data/best_design_comparison_selections.csv'
    with path.open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(selections[0]));writer.writeheader();writer.writerows(selections)
    audit=dict(documentation_date='2026-11-03',current_rows=len(current),archived_rows=len(historical),
        distinct_numerical_jobs=len(numerical),full_format_numerical_jobs=len(sim),fpga_rows=len(hardware),full_format_fpga_rows=len(full),
        joined_fpga_rows=len(hardware),families=DESIGNS,boards=boards,selected_rows=len(selections),
        source_sha256={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (LIVE,ARCHIVE)},
        selection_csv_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        fpga_status=dict(Counter(r['fpga_status'] for r in hardware)))
    (HERE/'data/best_design_comparison_audit.json').write_text(json.dumps(audit,indent=2)+'\n')
    print(f'Compared {len(sim)} full-format numerical configurations and {len(full)} FPGA configurations across {len(DESIGNS)} families; {len(selections)} auditable selections.')

if __name__=='__main__':main()
