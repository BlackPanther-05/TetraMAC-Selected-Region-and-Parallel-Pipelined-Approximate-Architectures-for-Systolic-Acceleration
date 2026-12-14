#!/usr/bin/env python3
"""Fixed-1GHz MAC-count projections, not model-specific CVA6 inference measurements."""
import argparse,csv,hashlib,json,math
from pathlib import Path
HERE=Path(__file__).resolve().parent
SYSTEM=HERE.parent
MODES=('uint8','int8','fixed8','fp8')
NAMES={'proposed':'Proposed','four-regions':'Four-region','four-computation-pipeline':'Pipeline'}
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def project(total,selected,permac,tiles,tile_ns,fraction):
 cpu_mac_ns=total*permac
 other_ns=cpu_mac_ns*fraction/(1-fraction)
 return cpu_mac_ns+other_ns,(total-selected)*permac+other_ns+tiles*tile_ns

def make_summary(kernels,rows,out):
 lines=['# CVA6 acceleration: measured kernels and MAC-count projections','','CPU and accelerator both use an **assumed shared 1GHz** clock. No maximum-frequency extrapolation or CDC surcharge is used. The actual platform has ideal AXI RAM and scalar RV64IMAC firmware. Physical CPU timing closure is not established. For the same full matrix workload across every physical array size, including equal tile-grid comparisons, see [COMMON_WORKLOAD_COMPARISON.md](COMMON_WORKLOAD_COMPARISON.md). That tiled-driver benchmark is separate from the small-kernel calibration below.','','## Actual matrix-kernel measurements','','Each row compares eight matching input matrices. CPU arithmetic is exact and accelerator products are approximate; each path passes its own output checks. Operand transfers, polling and result stores are timed; boot and golden-output validation are excluded.','','| Family | Design size | Effective N | UINT8 speedup | INT8 speedup | Fixed8 speedup | FP8 speedup |','|---|---|---:|---:|---:|---:|---:|']
 for family,sizes in [('proposed',[2,4,8]),('four-regions',[2,4,8]),('four-computation-pipeline',[1,2,4])]:
  for size in sizes:
   rr=[k for k in kernels if k['design']==family and int(k['size'])==size]
   if not rr:continue
   speed={k['format']:float(k['speedup']) for k in rr}
   cells=[f"{speed[m]:.4f}×" if m in speed else '—' for m in MODES]
   lines.append(f"| {NAMES[family]} | {size}×{size} | {rr[0]['n']} | "+' | '.join(cells)+' |')
 lines+=['','### Why array families can have the same measured time','','At the same effective N, the proposed and four-region arrays have the same scheduled latency. The pipeline adds four compute cycles per matrix. All families use the same 32-bit register interface and polling driver. Different combinational multiplier implementations at the same clock need not produce different cycle counts. The audit observes native busy cycles, launches/completions and status polls; the source manifests identify the actual family compiled.','','The effective 8×8 comparison below separates native compute from the timed CPU/MMIO path. The timed path is not simply eight times native compute: it also contains input loading, polling and output transfers.','','| Family | Format | Native compute cycles/matrix | Timed cycles, 8 matrices | Status reads, 8 matrices | Busy status reads |','|---|---|---:|---:|---:|---:|']
 for k in kernels:
  if int(k['n'])==8 and k['format'] in ('int8','fp8'):
   lines.append(f"| {NAMES[k['design']]} | {k['format']} | {k['native_busy_cycles_per_matrix']} | {k['accelerated_cycles']} | {k['status_poll_reads']} | {k['busy_status_poll_reads']} |")
 lines+=['','## MAC-count projections: not measured model inference','','LeNet, BERT, GPT-2 and HuBERT were **not executed as complete inference workloads on CVA6**. These rows reuse the measured small-matrix cost and saved selected-site MAC counts. They do not model actual layer shapes, padding, K-reduction, attention/nonlinear kernels, cache/DRAM traffic or model-specific CPU overhead. Saved multiplier accuracy is not a new inference accuracy measurement.','','The table selects the highest projected speedup at 25% assumed other CPU work. Tied configurations are shown together; tiny differences caused only by old frequency extrapolation have been removed. Sites count multiplication locations, not necessarily network blocks.','','| Model | Format | Selected/total sites | Best projected configuration(s) | CPU estimate s | Hybrid estimate s | Projected ratio |','|---|---|---:|---|---:|---:|---:|']
 for model in ('lenet','bert','gpt2','hubert'):
  for mode in MODES:
   rr=[r for r in rows if r['model']==model and r['format']==mode and r['other_work_fraction']==.25]
   if not rr:lines.append(f'| {model} | {mode} | — | No accepted completed saved selection | — | — | — |');continue
   r=max(rr,key=lambda x:x['estimated_shared_1ghz_speedup'])
   ties=[v for v in rr if math.isclose(v['estimated_shared_1ghz_speedup'],r['estimated_shared_1ghz_speedup'],rel_tol=1e-12)]
   conf='; '.join(f"{NAMES[v['design']]} SIZE={v['size']}" for v in ties)
   lines.append(f"| {model} | {mode} | {r['selected_sites']}/{r['total_sites']} | {conf} | {r['estimated_cpu_seconds']:.6g} | {r['estimated_shared_1ghz_hybrid_seconds']:.6g} | {r['estimated_shared_1ghz_speedup']:.4f}× |")
 lines+=['','### Why projected ratios repeat across models','','With all MACs selected, ideal packing and the same assumed other-work fraction q, the model reduces to **speedup = 1 / [q + (1−q)/K]**, where K is the measured matrix-kernel speedup. Total model MAC count cancels. More MACs change projected runtime, not this ratio. Finite tile rounding causes small differences. Partial offload changes the ratio through the selected MAC fraction.','','Repeated projected values therefore reflect the estimator assumptions; they do not demonstrate equal real inference performance across these models. A workload-specific comparison needs actual layer dimensions, padding/reduction and data-movement costs, plus measured non-offloaded work or real model execution.','','All scenarios are in [inference_estimates.csv](inference_estimates.csv), assumptions in [methodology.json](methodology.json), and measured kernel/compute/polling counters in [kernel_cycles.csv](kernel_cycles.csv). FP32 physical PPA results do not supply an FP32 CVA6 speedup measurement.']
 (out/'SUMMARY.md').write_text('\n'.join(lines)+'\n')

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--kernels',type=Path,default=HERE/'Results/kernel_cycles.csv')
 p.add_argument('--plan',type=Path,default=SYSTEM/'Inference/build/application_plan.json')
 args=p.parse_args();kernels=list(csv.DictReader(args.kernels.open()));plan=json.loads(args.plan.read_text())
 rows=[];skipped=[r for r in plan['selections'] if not r['eligible']]
 for k in kernels:
  design,mode=k['design'],k['format'];size,n=int(k['size']),int(k['n']);cases=int(k['cases'])
  driver=int(k['accelerated_cycles'])/cases;sw=float(k['cpu_cycles_per_mac'])
  for s in plan['selections']:
   if not s['eligible'] or s['design']!=design or s['mode']!=mode:continue
   total=s['total_multiply_operations_per_sample'];selected=s['selected_multiply_operations_per_sample']
   tiles=sum(math.ceil(v/n**3) for v in s['selected_layer_macs'].values())
   for fraction in (0.,.25,.5):
    cpu,hybrid=project(total,selected,sw,tiles,driver,fraction)
    ideal=1/(fraction+(1-fraction)*((1-selected/total)+(selected/total)/float(k['speedup'])))
    rows.append(dict(model=s['model'],design=design,size=size,scalar_n=n,format=mode,selected_sites=len(s['selected_layers']),total_sites=s['total_sites'],saved_heldout_accuracy=s['heldout_accuracy'],selected_macs=selected,total_macs=total,selected_mac_fraction=selected/total,estimated_tiles=tiles,other_work_fraction=fraction,cpu_ghz_assumed=1,accelerator_ghz_assumed=1,cpu_kernel_cycles_per_mac=sw,measured_driver_cycles_per_tile=driver,native_busy_cycles=int(k['native_busy_cycles_per_matrix']),estimated_cpu_seconds=cpu*1e-9,estimated_shared_1ghz_hybrid_seconds=hybrid*1e-9,estimated_shared_1ghz_speedup=cpu/hybrid,ideal_mac_fraction_ratio_without_tile_rounding=ideal,model_specific_latency_measured=False,result_kind='MAC-count projection; actual model inference was not executed'))
 out=HERE/'Results'
 with (out/'inference_estimates.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 assumptions=[
 'CPU and accelerator are both at an assumed shared 1GHz. No physical CPU timing closure is established and no maximum-frequency extrapolation is used.',
 'Actual RTL matrix kernels use ideal 2MiB AXI RAM. No DRAM, DMA, operating system or multi-clock CDC is implemented.',
 'CVA6 configuration is cv64a6_imafdc_sv39. Firmware is scalar RV64IMAC, uses hardware MUL, and executes no F/D or vector instructions. This is not a tuned BLAS baseline.',
 'CPU performs exact integer/fixed/FP8 reference arithmetic; accelerator uses approximate products. Matching A/B fixtures are checked against their respective golden outputs.',
 'Timed regions exclude golden-output validation and boot, but include operand loading, polling and result stores. CSR measurement overhead is included. CPU inputs are volatile.',
 'These model rows multiply measured small-matrix costs by saved site MAC counts. No full neural network or model-specific layer tensors ran on CVA6; saved held-out accuracy was not remeasured.',
 'Unselected layers use the same mode-specific CPU MAC cost. Bias/activation/normalization/quantization/other memory costs use assumed 0%,25%,50% other-work fractions, shared across models.',
 'Tile count is sum(ceil(site MACs/N^3)); ideal packing ignores actual M/N/K shapes, padding, K-reduction, inter-tile accumulation and external data movement.',
 'For full offload and ideal packing, speedup=1/[q+(1-q)/K]. Model MAC count cancels, so repeated model ratios are an estimator artifact, not measured equal inference performance.',
 'FP32 is absent from the CVA6 kernel study. Standalone array physical FP32 results cannot be interpreted as CPU/accelerator speedup.'
 ]
 record=dict(scope='Fixed-clock MAC-count projections; no model-specific inference performance measured',assumptions=assumptions,maximum_frequency_used=False,model_specific_latency_measured=False,inputs_sha256={str(x):sha(x) for x in [args.kernels,args.plan,Path(__file__)]},rows=len(rows),skipped=skipped)
 (out/'methodology.json').write_text(json.dumps(record,indent=2)+'\n');make_summary(kernels,rows,out)
 print('Projected',len(rows),'rows;',len(skipped),'saved selections excluded; CPU and accelerator both at assumed 1GHz')
if __name__=='__main__':main()
