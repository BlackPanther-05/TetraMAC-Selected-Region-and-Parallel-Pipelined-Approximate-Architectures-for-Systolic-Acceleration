#!/usr/bin/env python3
"""Assemble a self-contained root-level proposed-design report from local evidence.

Reads sources/results only. Does not run any numerical or FPGA tools.
Interpretive prose describes the 7 November 2026 evidence; review it and the
documentation date before publishing a future refresh with changed results.
"""
import csv
import hashlib
import json
import math
import re
from collections import Counter
from pathlib import Path

DOC=Path(__file__).resolve().parent
ROOT=DOC.parent
PARTS=DOC/'report_sources'
DATA=DOC/'data'
REPORT=ROOT/'PROPOSED_MULTIPLIERS_COMPLETE_DESIGN_AND_RESULTS.md'
ARCHIVE=DATA/'archive_2026-11-02/comparison_snapshot.csv'
LIVE=ROOT/'Results_Analysis/comparison.csv'
PROPOSED=['proposed','four-regions','four-computation','four-computation-pipeline','four-computation-pipeline-power-high','four-computation-pipeline-power-low']
ALL=['base','AMPPS','OPACT','PCTM','scaleTRIM',*PROPOSED]
FORMATS=['Unsigned_int','Signed_int','Fixed_point','FP8_E4M3','Floating_point']
FOLDERS=['RTL_proposed_Approx_t','RTL_proposed_Approx_t_Parallel_four_regions','RTL_proposed_Approx_t_Parallel_four_computation','RTL_proposed_Approx_t_prallel_four_computation_pipeline','RTL_proposed_Approx_t_parallel_four_computation_pipeline_power_modes']
NAMES={'proposed':'Single TEP','four-regions':'Selected four-region','four-computation':'Four computations','four-computation-pipeline':'Pipelined quad','four-computation-pipeline-power-high':'Power-mode high','four-computation-pipeline-power-low':'Power-mode low','base':'Baseline'}

def n(v):
    if v in ('',None):return '—'
    try:
        f=float(v)
        return f'{f:,.8g}' if math.isfinite(f) else '—'
    except (ValueError,TypeError):return str(v)

def label(d):return NAMES.get(d,d)

def metric(r,k):
    try:return float(r.get(k,''))
    except (ValueError,TypeError):return math.inf

def table(rows,columns):
    return '\n'.join(['| '+' | '.join(t for t,_ in columns)+' |','| '+' | '.join('---' for _ in columns)+' |']+[
        '| '+' | '.join(str(fn(r)).replace('|','\\|').replace('\n',' ') for _,fn in columns)+' |' for r in rows])

def level(job):
    m=re.search(r'(?:_L|/level)(\d+)',job)
    return 'L'+m[1] if m else 'one mode'

def rate(r):
    return float(r['fpga_peak_products_per_second'])/1e6 if r.get('fpga_peak_products_per_second') else None

def accepted(r):return r.get('fpga_status')=='passed' and bool(r.get('fpga_dynamic_energy_pj_per_product'))

def evidence(value,text):
    if not value:return '—'
    p=Path(value)
    try:target=p.relative_to(ROOT).as_posix()
    except ValueError:return text+': external path'
    return f'[{text}]({target})' if p.exists() else text+': missing'

def rebase_doc(text):
    def sub(m):
        target=m[1]
        if target.startswith('../'):target=target[3:]
        elif not target.startswith(('http','#','/')):target='Documentation/'+target
        return ']('+target+')'
    return re.sub(r'\]\(([^)]+)\)',sub,text)

def main():
    current=list(csv.DictReader(LIVE.open(newline='')))
    archived=list(csv.DictReader(ARCHIVE.open(newline='')))
    numerical={r['job']:dict(r,report_evidence='Archived numerical run') for r in archived if r.get('record_type')!='fpga'}
    numerical.update({r['job']:dict(r,report_evidence='Current numerical run') for r in current if r.get('record_type')!='fpga'})
    hardware=[dict(r,report_evidence='Current FPGA record') for r in current if r.get('record_type')=='fpga']
    for r in hardware:
        if r['source_job'] not in numerical:raise ValueError('Unmatched FPGA row: '+r['source_job'])
    sim=[r for r in numerical.values() if r['design'].removesuffix('-core') in PROPOSED]
    fpga=[r for r in hardware if r['design'].removesuffix('-core') in PROPOSED]
    boards=sorted({r['fpga_board'] for r in hardware})
    foundations=(PARTS/'proposed_design_foundations.md').read_text()
    introduction, design=foundations.split('# Part I —',1)
    pieces=[introduction,(PARTS/'proposed_isca_framing.md').read_text(), '# Part I —'+design, '# Part II — Selected four-region implementation in full detail\n']
    selected=(DOC/'PROPOSED_FOUR_REGION_DETAILED_DESIGN_REPORT.md').read_text()
    selected=selected[selected.index('## 4. Four regions'):selected.index('## 21. Error behavior')]
    selected=rebase_doc(selected)
    selected=re.sub(r'^## (\d+)\.',r'### II.\1.',selected,flags=re.M)
    selected=re.sub(r'\bSection (\d+)',r'Section II.\1',selected)
    selected=selected.replace('Source fingerprints are preserved in the','Historical source fingerprints are preserved in the')
    pieces += [selected,(PARTS/'proposed_parallel_and_formats.md').read_text(),(PARTS/'proposed_experimental_setup.md').read_text()]
    profiles=json.loads((ROOT/'FPGA/boards.json').read_text())
    setup=['## IV.11 Exact FPGA profile table and XDC sources','',table(profiles.items(),[
        ('Profile',lambda t:t[0]),('Part',lambda t:t[1]['part']),('Starting period ns',lambda t:n(t[1]['initial_period_ns'])),('Constraint source',lambda t:f"[XDC](FPGA/{t[1]['xdc']})"),
    ]),'']
    for name,profile in profiles.items():
        p=ROOT/'FPGA'/profile['xdc']
        setup += [f'### {name}: `{p.relative_to(ROOT)}`','', '```tcl',p.read_text().rstrip(),'```','']
    setup += ['## IV.12 Implemented Tcl sequence and operating-condition source','',
              'The exact current implementation and power scripts are included here so that directives, '
              'DSP enforcement and activity hierarchy are reviewable without another file. They are '
              'the current flow source; each measurement retains its own historical fingerprint.','']
    for name in ('implement.tcl','power.tcl'):
        p=ROOT/'FPGA/tcl'/name
        setup += [f'### `{p.relative_to(ROOT)}`','', '```tcl',p.read_text().rstrip(),'```','']
    pieces.append('\n'.join(setup))
    status=Counter(r['fpga_status'] for r in hardware)
    failures=Counter('Unknown-time threshold' if 'unknown time' in r['fpga_error'] else 'SAIF coverage threshold' if 'SAIF annotated' in r['fpga_error'] else 'No passing routed period' if 'No fully routed' in r['fpga_error'] else 'Other implementation/export failure' for r in hardware if r['fpga_status']!='passed')
    lines=['# Part V — Recorded results and comparisons','',
        '## V.1 Evidence inventory and acceptance','',
        f'The current comparison has **{len(current)} rows**: {len(current)-len(hardware)} current simulation rows and {len(hardware)} FPGA rows. '
        f'Merging distinct numerical job identities with the archived snapshot gives **{len(numerical)} numerical configurations**. '
        f'This report includes **{len(sim)} proposed numerical configurations and {len(fpga)} proposed FPGA configurations**. '
        'Historical simulation context is labeled; no older FPGA duplicate was added to the current matrix.','',
        f'All-FPGA acceptance: **{status["passed"]} passed; {status["failed"]} failed**. '
        'Available timing and accepted power are separate evidence categories.','',
        table(PROPOSED,[('Proposed configuration',label),('Numerical jobs',lambda d:sum(r['design'].removesuffix('-core')==d for r in sim)),
            ('FPGA jobs including cores',lambda d:sum(r['design'].removesuffix('-core')==d for r in fpga)),
            ('Passed FPGA flows',lambda d:sum(r['design'].removesuffix('-core')==d and r['fpga_status']=='passed' for r in fpga)),
            ('Failed FPGA flows',lambda d:sum(r['design'].removesuffix('-core')==d and r['fpga_status']!='passed' for r in fpga)),]),'',
        table(failures.items(),[('All-design failure class',lambda t:t[0]),('Count',lambda t:t[1])]),'',
        'The six no-period failures are PCTM FP32 L0/L4/L5 on the Artix targets. '
        'The older image-export failure is baseline unsigned L2 on Artix-50T. '
        'Failure classifications summarize recorded diagnostics, not proven root causes. '
        f'Frequency-search status counts are `{dict(Counter(r["fpga_search_status"] for r in hardware))}`. '
        f'The latest recorded completion is `{max(r["fpga_completed_utc"] for r in hardware)}`.','',
        '## V.2 All proposed full-format numerical results','',
        'MAPE and mismatch are different statistics. Mathematical-reference error retains output '
        'quantization effects; rounded-reference error asks whether the output matches exact '
        'multiplication rounded to that format. Missing model counts on older scalar rows are '
        'not rewritten as zero. The evidence column distinguishes the source generation.','']
    for fmt in FORMATS:
        group=[next(r for r in sim if r['design']==d and r['format']==fmt) for d in PROPOSED]
        lines += [f'### {fmt}','',table(group,[('Design',lambda r:label(r['design'])),('Recorded evaluations',lambda r:n(r['recorded_samples'])),
            ('Rounded MAPE %',lambda r:n(r['rounded_mape_pct'])),('Rounded mismatch %',lambda r:n(r['rounded_mismatch_pct'])),
            ('Mathematical MAPE %',lambda r:n(r['mape_pct'])),('MAE',lambda r:n(r['mae'])),('Max abs error',lambda r:n(r['max_abs_error'])),
            ('Model mismatches',lambda r:n(r.get('model_mismatches',''))),('Evidence',lambda r:r['report_evidence'])]),'']
    lines += ['### Interpretation of the numerical improvements','',
        'The newer designs have zero small-format rounded-reference error, but fixed-point '
        'mathematical MAPE is approximately 0.706575% and FP8 approximately 17.913939% due to '
        'representation/rounding/saturation. Do not report either as zero mathematical error. '
        'The original proposed fixed/float packaging differs, so the gain is not purely a '
        'consequence of dividing the Taylor domain into four squares.','',
        'Selected-region FP32 rounded MAPE is approximately 0.00955893%, versus 0.0256505% '
        'for all fixed-lane variants. The relative ratio is about 2.68. All pipelined/mode '
        'variants retain the same recorded arithmetic error as the combinational fixed-lane '
        'specification. Broad FP32 real-product error remains around 7.92–7.93%, unlike the '
        'much lower normal-result subset error; these statistics must not be interchanged.','',
        '### FP32 subset and exception counters','']
    group=[r for r in sim if r['format']=='Floating_point']
    lines += [table(group,[('Design',lambda r:label(r['design'])),('Normal-result pairs',lambda r:n(r['normal_fp32_pairs'])),
        ('Normal-result real MAPE %',lambda r:n(r['normal_fp32_mape_pct'])),('Nonfinite references',lambda r:n(r['nonfinite_reference_rows'])),
        ('Nonfinite outputs',lambda r:n(r['nonfinite_output_rows'])),('Rounded invalid rows',lambda r:n(r['rounded_invalid_rows'])),
        ('Rounded zero-reference errors',lambda r:n(r['rounded_zero_reference_errors']))]),'',
        '## V.3 Independent format-validation records','',
        'The following small validation summaries are included where retained. They separately '
        'count approximate-model disagreement, exact rounded mismatch and exceptional-value '
        'failures. Model agreement does not imply exact FP32 arithmetic.','']
    for path in [ROOT/'Results_Analysis/format_fix/format_validation.csv',*(ROOT/'Results_Analysis'/d/'format_validation.csv' for d in ('four_computation','four_computation_pipeline','four_computation_pipeline_power_high','four_computation_pipeline_power_low'))]:
        if not path.exists():
            lines += [f'No retained validation file at `{path.relative_to(ROOT)}`; no validation result is invented.',''];continue
        rows=list(csv.DictReader(path.open(newline='')))
        lines += [f'### `{path.relative_to(ROOT)}`','',table(rows,[(k,lambda r,k=k:r.get(k,'')) for k in rows[0] if k!='first_errors']),'']
    lines += ['## V.4 All normalized-core numerical results','',
        'These rows use a truncated normalized reference and cannot be compared numerically '
        'as if they were full-format rounded MAPEs. The original selected W=8 core is exact '
        'against that truncated reference, not an unlimited-precision real multiplier.','',
        table(sorted([r for r in sim if '-core/' in r['job']],key=lambda r:r['job']),[
            ('Job',lambda r:r['job']),('Evaluations',lambda r:n(r['recorded_samples'])),('Core MAPE %',lambda r:n(r['mape_pct'])),
            ('MAE',lambda r:n(r['mae'])),('Max abs error',lambda r:n(r['max_abs_error'])),('Model mismatch',lambda r:n(r.get('model_mismatches','')))]),'',
        'W=24 selected-region MAPE improves from approximately 0.0704205% in the original '
        'to 0.0126891%, about 81.98% lower. Fixed-lane variants have approximately 0.0338199%, '
        'about 51.97% lower than original, under their full-domain per-lane evaluation. '
        'The baseline L5 W=24 anomaly (about 436,649,475% MAPE) is not a useful exactness '
        'reference and has not been given an unproven root-cause explanation.','',
        '## V.5 All retained per-lane numerical summaries','',
        'Each table comes from the canonical lane_report path stored in the corresponding '
        'numerical row. It prevents aggregate error from concealing one fixed center. All '
        'lanes see the common domain; own-region-only angle filtering is a separate analysis.','']
    for r in sorted(sim,key=lambda r:r['job']):
        if not r.get('lane_report'):continue
        path=Path(r['lane_report'])
        if not path.exists():lines += [f'Missing retained lane summary for `{r["job"]}`.',''];continue
        rows=list(csv.DictReader(path.open(newline='')))
        lines += [f'### `{r["job"]}`','',table(rows,[('Lane',lambda x:x['lane']),('TEP',lambda x:f"({x['center_x']},{x['center_y']})"),
            ('Count',lambda x:n(x.get('recorded_samples',''))),('Rounded MAPE %',lambda x:n(x.get('rounded_mape_pct',''))),
            ('Rounded mismatch %',lambda x:n(x.get('rounded_mismatch_pct',''))),('Reference MAPE %',lambda x:n(x.get('mape_pct','')))]),'']
    lines += ['## V.6 Retained distance/angle evidence','',
        'Only recorded angle results are shown. There is no new angle computation for '
        'pipeline/mode variants simply because their arithmetic is equivalent. Equal '
        'own-region angles do not establish equal full-domain aggregate error.','']
    angle=ROOT/'Results_Analysis/error_vs_distance/angle_comparison_all-points.csv'
    if angle.exists():
        rows=list(csv.DictReader(angle.open(newline='')))
        lines += [table(rows,[(k,lambda r,k=k:n(r[k]) if k.endswith('_deg') else r[k]) for k in rows[0]]),'']
    lines += ['## V.7 All proposed switching results','',
        'Do not rank different pipeline/hierarchy protocols as if this were physical power. '
        'The recorded denominator is shown where available. All values are under the '
        'specific fixtures; power-mode cycles include alternate-pair stalls and drain.','',
        table(sorted(sim,key=lambda r:r['job']),[('Job',lambda r:r['job']),('Tracked bits',lambda r:n(r['dut_bits'])),
            ('Transitions',lambda r:n(r['dut_bit_toggles'])),('Factor',lambda r:n(r['switching_factor'])),
            ('Toggles/product',lambda r:n(r['dut_toggles_per_product']) if r.get('dut_toggles_per_product') else n(metric(r,'dut_bit_toggles')/metric(r,'recorded_samples'))),
            ('Clock cycles',lambda r:n(r.get('pipeline_clock_cycles',''))),('Denominator',lambda r:r.get('switching_denominator','') or 'Scalar DUT bits × input steps')]),'',
        '## V.8 Complete proposed FPGA timing/resource/dynamic-energy results','',
        'Every proposed configuration is included, including standalone cores. Native physical '
        'lanes remain four for both power modes; low mode has two useful products/clock. '
        'Throughput is ideal peak Mproducts/s, not latency, simulation wall-time or measured '
        'application speed. All resource numbers include the registered benchmark boundary.','']
    for board in boards:
        for core in (False,True):
            group=sorted([r for r in fpga if r['fpga_board']==board and ('-core' in r['design'])==core],key=lambda r:(r['format'],r['source_job']))
            lines += [f'### {board}: {"normalized cores" if core else "full-format wrappers"}','',table(group,[
                ('Source job',lambda r:r['source_job']),('MHz',lambda r:n(r['hardware_fmax_mhz'])),('Mproducts/s',lambda r:n(rate(r))),
                ('LUT / FF',lambda r:n(r['fpga_luts'])+' / '+n(r['fpga_flip_flops'])),('DSP / BRAM / carry',lambda r:' / '.join(n(r[k]) for k in ('fpga_dsps','fpga_brams','fpga_carry_cells'))),
                ('Dynamic W',lambda r:n(r['fpga_dynamic_power_w'])),('Dynamic pJ/product',lambda r:n(r['fpga_dynamic_energy_pj_per_product'])),('Flow / search',lambda r:r['fpga_status']+' / '+(r['fpga_search_status'] or 'no passing result'))]),'']
    lines += ['## V.9 Static/total power, timing margins and power-acceptance detail','',
        'Static/total power are whole-design/device tool estimates under the reported operating '
        'conditions. Do not interpret them as isolated multiplier leakage. Detailed low-power '
        'eligibility is not inferred from dynamic power alone. Missing values remain missing.','']
    for board in boards:
        group=sorted([r for r in fpga if r['fpga_board']==board],key=lambda r:r['source_job'])
        lines += [f'### {board}','',table(group,[('Job',lambda r:r['source_job']),('Setup / hold / pulse slack ns',lambda r:' / '.join(n(r[k]) for k in ('fpga_wns_ns','fpga_whs_ns','fpga_wpws_ns'))),
            ('Core datapath ns',lambda r:n(r['hardware_delay_ns'])),('Total / static W',lambda r:n(r['fpga_total_power_w'])+' / '+n(r['fpga_static_power_w'])),
            ('SAIF coverage %',lambda r:n(r['fpga_saif_coverage_pct'])),('Unknown time %',lambda r:n(r['fpga_saif_unknown_time_pct'])),('Confidence',lambda r:r['fpga_power_confidence'] or '—')]),'']
    lines += ['## V.10 What each design change bought: same target and format','',
        'Ratios below compare recorded implementations with the same board/format. They '
        'are not common-frequency experiments. FPGA timing includes wrapper changes and '
        'implementation mapping as well as algorithmic changes.','']
    for old,new in [('proposed','four-regions'),('four-regions','four-computation'),('four-computation','four-computation-pipeline'),('four-computation-pipeline','four-computation-pipeline-power-high')]:
        pairs=[]
        for board in boards:
            for fmt in FORMATS:
                a=next(r for r in fpga if r['design']==old and r['fpga_board']==board and r['format']==fmt)
                b=next(r for r in fpga if r['design']==new and r['fpga_board']==board and r['format']==fmt)
                pairs.append((a,b))
        lines += [f'### {label(old)} → {label(new)}','',table(pairs,[('Target / format',lambda t:t[0]['fpga_board']+' / '+t[0]['format']),
            ('Clock ratio new/old',lambda t:n(float(t[1]['hardware_fmax_mhz'])/float(t[0]['hardware_fmax_mhz']))),
            ('Peak-rate ratio',lambda t:n(rate(t[1])/rate(t[0]))),('LUT change %',lambda t:n(100*(float(t[1]['fpga_luts'])/float(t[0]['fpga_luts'])-1))),
            ('FF change %',lambda t:n(100*(float(t[1]['fpga_flip_flops'])/float(t[0]['fpga_flip_flops'])-1))),
            ('Energy ratio new/old',lambda t:n(float(t[1]['fpga_dynamic_energy_pj_per_product'])/float(t[0]['fpga_dynamic_energy_pj_per_product'])) if accepted(t[0]) and accepted(t[1]) else 'Unavailable')]),'']
    lines += ['The selected scalar is often much smaller than four lanes because the latter '
        'replicate computation. Dividing quad area by four is useful per-lane accounting '
        'but is not a fair substitute for total system area or matched center-selection '
        'behavior. The unsigned ZCU106 quad has 483 LUTs versus selected scalar 135, yet '
        'about 4.07× peak throughput; the pipeline then raises quad throughput by about '
        '22% with additional LUTs/registers and roughly 71% higher accepted unsigned energy/product.','',
        '## V.11 High mode versus low mode: watts and energy are different','',
        'At a common frequency, the low/high energy ratio is `2·P_low/P_high`, since '
        'useful throughput is halved. If shared overhead is unchanged and lane dynamic '
        'power is merely halved, total dynamic power cannot fall below half unless some '
        'additional overhead or active computation cost also decreases. More than 50% '
        'power reduction is needed to improve this steady-state energy/product ratio.','']
    pairs=[]
    for board in boards:
        for fmt in FORMATS:
            a=next(r for r in fpga if r['design']=='four-computation-pipeline-power-high' and r['fpga_board']==board and r['format']==fmt)
            b=next(r for r in fpga if r['design']=='four-computation-pipeline-power-low' and r['fpga_board']==board and r['format']==fmt)
            pairs.append((a,b))
    lines += [table(pairs,[('Target / format',lambda t:t[0]['fpga_board']+' / '+t[0]['format']),('MHz high / low',lambda t:n(t[0]['hardware_fmax_mhz'])+' / '+n(t[1]['hardware_fmax_mhz'])),
        ('Dynamic mW high / low',lambda t:n(float(t[0]['fpga_dynamic_power_w'])*1000)+' / '+n(float(t[1]['fpga_dynamic_power_w'])*1000) if accepted(t[0]) and accepted(t[1]) else 'Unavailable'),
        ('Power reduction %',lambda t:n(100*(1-float(t[1]['fpga_dynamic_power_w'])/float(t[0]['fpga_dynamic_power_w']))) if accepted(t[0]) and accepted(t[1]) else 'Unavailable'),
        ('pJ/product high / low',lambda t:n(t[0]['fpga_dynamic_energy_pj_per_product'])+' / '+n(t[1]['fpga_dynamic_energy_pj_per_product']) if accepted(t[0]) and accepted(t[1]) else 'Unavailable'),
        ('Energy ratio low/high',lambda t:n(float(t[1]['fpga_dynamic_energy_pj_per_product'])/float(t[0]['fpga_dynamic_energy_pj_per_product'])) if accepted(t[0]) and accepted(t[1]) else 'Unavailable')]),'',
        'Accepted reductions are approximately 10.18% for unsigned Artix, 11.64% for '
        'signed ZCU106 and 4.71% for fixed ZCU106. Energy/product rises approximately '
        '1.80×, 1.77× and 1.91×. This is successful instantaneous-power throttling, '
        'not an established energy-per-work improvement. Do not infer the power '
        'breakdown or promise a future 50% reduction without additional measurement.','',
        'The unsigned ZCU106 energy calculation was independently checked against retained '
        'power metrics: unpipelined quad 0.01853595 W × 2.152 ns × 1000 / 4 = '
        '9.9723411 pJ/product; original pipeline 0.0386614 W × 1.766 ns × 1000 / 4 = '
        '17.0690081 pJ/product. Both already account for all four lanes and must not be '
        'divided by four again. Mode-design unsigned ZCU106 energy remains unavailable '
        'because its activity validation failed.','',
        '## V.12 Baseline/SOTA/proposed comparison at matched configurations','',
        'For each family/format choose the lowest rounded MAPE, then rounded mismatch '
        'rate, then source-job name as a deterministic tie-break. Hardware is taken '
        'from that exact job at each target. Different columns in the accuracy table '
        'can select different levels. This is not a design assembled from unrelated best metrics.','']
    best={}
    for d in ALL:
        for fmt in FORMATS:
            candidates=[r for r in numerical.values() if r['design']==d and r['format']==fmt]
            best[d,fmt]=min(candidates,key=lambda r:(metric(r,'rounded_mape_pct'),metric(r,'rounded_mismatch_pct'),r['job']))
    lines += [table(ALL,[('Family/configuration',label)]+[(fmt,lambda d,fmt=fmt:n(best[d,fmt]['rounded_mape_pct'])+'% / '+level(best[d,fmt]['job'])) for fmt in FORMATS]),'']
    for board in boards:
        for fmt in FORMATS:
            chosen=[next(r for r in hardware if r['fpga_board']==board and r['source_job']==best[d,fmt]['job']) for d in ALL]
            lines += [f'### {board} / {fmt}: accuracy-first hardware','',table(chosen,[('Family / level',lambda r:label(r['design'])+' / '+level(r['source_job'])),
                ('MAPE %',lambda r:n(numerical[r['source_job']]['rounded_mape_pct'])),('MHz',lambda r:n(r['hardware_fmax_mhz'])),('Peak Mproducts/s',lambda r:n(rate(r))),
                ('LUT / FF',lambda r:n(r['fpga_luts'])+' / '+n(r['fpga_flip_flops'])),('Accepted pJ/product',lambda r:n(r['fpga_dynamic_energy_pj_per_product']) if accepted(r) else 'Unavailable'),('Flow',lambda r:r['fpga_status'])]),'']
    lines += ['### Quality-constrained winners across every tested level','',
        'For each target/format and illustrative rounded-MAPE budget, select the fewest '
        'total LUTs, highest ideal throughput, or lowest accepted dynamic energy from '
        'all levels. Each is a separate winner with its own job, not a composite design. '
        'MAPE budgets are not worst-case error bounds or application-quality guarantees.','']
    def winner(candidates,key,maximize=False):
        if not candidates:return 'Unavailable'
        r=sorted(candidates,key=lambda r:((-key(r)) if maximize else key(r),r['source_job']))[0]
        return label(r['design'])+' / '+level(r['source_job'])+': '+n(key(r))+'; MAPE '+n(numerical[r['source_job']]['rounded_mape_pct'])+'%'
    for board in boards:
        for budget in (0,.1,1):
            rows=[]
            for fmt in FORMATS:
                group=[r for r in hardware if r['fpga_board']==board and r['format']==fmt and r['design'] in ALL and metric(numerical[r['source_job']],'rounded_mape_pct')<=budget and r['hardware_fmax_mhz'] and r['fpga_luts']]
                rows.append(dict(fmt=fmt,area=winner(group,lambda r:float(r['fpga_luts'])),speed=winner(group,rate,True),energy=winner([r for r in group if accepted(r)],lambda r:float(r['fpga_dynamic_energy_pj_per_product']))))
            lines += [f'### {board}, rounded MAPE <= {budget}%','',table(rows,[('Format',lambda r:r['fmt']),('Min total LUTs',lambda r:r['area']),('Max Mproducts/s',lambda r:r['speed']),('Min accepted pJ/product',lambda r:r['energy'])]),'']
    lines += ['## V.13 Complete proposed implementation diagnostics and evidence paths','',
        'Every proposed FPGA row is listed, including failures. A result directory may '
        'contain useful timing/resources/images even when power failed. Transient '
        'checkpoint/SAIF/workspace paths are not linked as retained evidence.','',
        table(sorted(fpga,key=lambda r:r['job']),[('Job',lambda r:r['job']),('Diagnostic',lambda r:r['fpga_error'] or 'Passed'),
            ('Retained reports',lambda r:evidence(r['fpga_report_dir'],'reports')),('Final physical image',lambda r:evidence(r['fpga_image'],'image')),('Cleanup',lambda r:r['fpga_cleanup_status'])]),'']
    pieces.append('\n'.join(lines))
    pieces.append('''# Part VI — Conclusions, limitations, integration and layperson explanation

## VI.1 Honest design selection

Selected-region is the strongest compact accuracy-oriented proposed scalar choice in these experiments. The unpipelined quad has the strongest accepted unsigned parallel energy efficiency among the proposed variants. The original pipeline is the strongest measured proposed throughput architecture at full occupancy. Runtime modes add throttling, but cost LUTs/registers and clock speed; the low mode's accepted energy/product is higher, not lower.

The baseline is an important reference. PCTM remains a strong approximate scalar integer option, AMPPS a strong SOTA fixed-point accuracy option, and OPACT a small/low-energy option when several-percent error is acceptable. scaleTRIM's tested accuracy is comparatively weak. These are observations about the repository implementations, not blanket claims about published algorithms or every possible approximation setting.

There is no single winner without an error tolerance, required throughput, occupancy and energy/area objective. A cheap but numerically deficient FP32 wrapper is not an equal-quality competitor; neither is a four-lane peak rate a fair substitute for measured scalar latency.

## VI.2 What remains unimplemented or unresolved

- No MAC accumulator or dot-product reduction is part of these multiplier measurements.
- No integrated RISC-V custom instruction, vector port, scoreboard, architectural exception/flush or writeback-bandwidth study is measured.
- No physical supply power gating, pair-level dedicated clock-buffer gating or compact-metadata redesign is included.
- Rejected unknown-time/annotation cases need investigation; thresholds were not relaxed and missing power is not filled with an estimate.
- Legacy FP32 wrappers and the baseline L5 normalized W=24 anomaly need separate debugging before stronger algorithmic comparison claims.
- Arbitrary widths beyond the qualified configurations, source changes after measurement and workload-specific region balance need fresh validation.

For a future four-lane MAC, carry a destination accumulator/job tag with every accepted product and account for the accumulator feedback latency. Region lanes and matrix-output indices are not the same thing: products for one output can arrive from different regions. Per-lane partial sums followed by a reduction can avoid simultaneous writes to one accumulator. Keep enough intermediate precision and define rounding; connecting these rounded multiplier outputs to addition does not automatically create a fused MAC.

In RISC-V integration, reserve result storage before accepting requests, buffer completed results and discard cancelled instructions before architectural updates. Four independent lanes still need eight operands per occupied cycle and enough result bandwidth. For short or bursty work, compare high-mode execution followed by idle against continuous low mode over the same completed job. Peak-rate and steady-state dynamic-energy figures alone do not answer that system question.

## VI.3 Layperson explanation: how all versions evolved

Imagine multiplying two numbers by starting near a familiar meeting point. The first design uses one meeting point for the whole map. It makes a quick estimate and then measures how far each number is from the point. Multiplying those small distances tells it how to repair the estimate.

The selected-region design divides the map into four neighborhoods and chooses a closer meeting point. Shorter distances make the correction easier to represent accurately. The neighborhoods share the correction machinery, so this version still accepts one pair and gives one answer.

The four-computation design builds four independent workers. Each worker has a permanent meeting point and its own input pair and output. Four workers can finish more independent work, but they occupy more hardware. If a worker receives numbers far from its own meeting point, its approximation can behave differently from a design that always chooses the closest point.

The pipeline puts stations inside each worker. One station prepares distances, another multiplies them, another combines the correction and estimate, and the last formats the answer. Several jobs can occupy different stations at once. Each job takes several steps, but a busy worker can keep finishing new jobs regularly.

The power-mode design lets either all four workers advance or only the left pair and right pair on alternating clocks. A paused worker remembers its unfinished job. This reduces some activity, but the building's clocks and shared equipment still consume energy. Completing half as much work per second with only a small power reduction can cost more energy per answer, even though the instantaneous wattage is lower.

The experiments therefore ask separate questions: is the answer accurate, how much hardware is used, how many answers arrive each second, and how much energy each answer costs? The present results favor different versions for those different questions.

## VI.4 Commands and reproducible report regeneration

Run from the repository root. These commands are instructions, not actions performed by generating this report:

```bash
# Canonical simulation, all registered designs:
python3 Multiplier/run_testbenches.py --jobs 18

# Power-mode design only:
python3 Multiplier/run_testbenches.py --filter four-computation-pipeline-power- --jobs 18
python3 Multiplier/validate_four_core_formats.py --design four-computation-pipeline-power-high --jobs 18
python3 Multiplier/validate_four_core_formats.py --design four-computation-pipeline-power-low --jobs 18
python3 Multiplier/run_fpga_synthesis.py --filter four-computation-pipeline-power- --jobs 18 --threads 1

# Rebuild only this complete Markdown report from existing files:
python3 Multiplier/Documentation/build_comprehensive_proposed_report.py
```

An absolute script path works from another directory. Do not prepend `Multiplier/` to a path while already deep inside a testbench folder unless that relative path actually exists. Compile-only checks syntax/elaboration but does not produce fresh error or power measurements. `--clean-only` is destructive to generated FPGA reports/images and summary rows and is not a prerequisite for report regeneration.
''')
    # Include every current proposed Verilog source as an audit appendix. Collapsed
    # source blocks keep the explanatory report readable without hiding content.
    appendix=['# Appendix A — Complete current proposed RTL source','',
        'These are the current source files copied verbatim into the report. They expose '
        'every helper, parameter, port and assignment without requiring another document. '
        'Recorded historical implementations retain their own fingerprints and may predate '
        'interface cleanups. Source comments are preserved as comments, including legacy '
        'claims corrected in the explanatory sections.','']
    sources=[]
    for folder in FOLDERS:
        for p in sorted((ROOT/folder).glob('*.v')):
            sources.append(p)
            appendix += [f'## `{p.relative_to(ROOT)}`','', '<details>',f'<summary>Expand complete source: {p.name}</summary>','', '```verilog',p.read_text().rstrip(),'```','', '</details>','']
    pieces.append('\n'.join(appendix))
    # Snapshot every numerical configuration and all current FPGA records, keeping
    # all original columns, not only the rounded values selected for Markdown.
    evidence_rows=list(numerical.values())+hardware
    fields=list(dict.fromkeys(k for r in evidence_rows for k in r))
    snapshot=DATA/'proposed_complete_report_evidence.csv'
    with snapshot.open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=fields);writer.writeheader();writer.writerows(evidence_rows)
    audit=dict(documentation_date='2026-11-07',live_rows=len(current),distinct_numerical_jobs=len(numerical),fpga_jobs=len(hardware),proposed_numerical_jobs=len(sim),proposed_fpga_jobs=len(fpga),
        sources={p.relative_to(ROOT).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in [*sources,ROOT/'FPGA/boards.json',*sorted((ROOT/'FPGA/constraints').glob('*.xdc')),*sorted((ROOT/'FPGA/tcl').glob('*.tcl')),*sorted(ROOT.glob('*.py')),*sorted((ROOT/'tests').glob('*.py')),*(p for p in (ROOT/'Test_Bench').rglob('*') if p.is_file() and p.suffix in ('.v','.vh')),LIVE,ARCHIVE]},
        evidence_csv_sha256=hashlib.sha256(snapshot.read_bytes()).hexdigest())
    (DATA/'proposed_complete_report_audit.json').write_text(json.dumps(audit,indent=2)+'\n')
    dictionary=(DOC/'DATA_DICTIONARY.md').read_text()
    dictionary=dictionary[dictionary.index('| Column family'):dictionary.index('## Artifact lifecycle')]
    pieces += ['# Appendix B — Result fields and complete evidence','',
        'The [complete evidence CSV](Documentation/data/proposed_complete_report_evidence.csv) '
        'preserves every original numerical/FPGA column at full precision. It contains '
        'distinct historical/current numerical jobs and the current FPGA matrix, with '
        'an added report_evidence field identifying origin. The '
        '[audit manifest](Documentation/data/proposed_complete_report_audit.json) records '
        'input/source/XDC/Tcl hashes and evidence counts. The live comparison is unchanged.','',dictionary]
    content='\n\n'.join(pieces)+'\n'
    for roman in ('I','II','III','IV','V','VI'):
        content=content.replace(f'- Part {roman}:',f'- [Part {roman}](#part-{roman.lower()}):',1)
        content=re.sub(rf'^# Part {roman} —',f'<a id="part-{roman.lower()}"></a>\n\n# Part {roman} —',content,flags=re.M)
    REPORT.write_text(content)
    print(f'Wrote {REPORT.name}: {len(REPORT.read_text().split()):,} words, {len(sim)} proposed numerical rows, {len(fpga)} proposed FPGA rows, {len(sources)} complete RTL files; evidence has {len(evidence_rows)} rows.')

if __name__=='__main__':main()
