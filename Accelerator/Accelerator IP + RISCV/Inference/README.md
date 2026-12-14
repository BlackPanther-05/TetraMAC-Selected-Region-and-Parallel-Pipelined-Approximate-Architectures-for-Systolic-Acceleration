> **Historical validation scope:** PicoRV32 references here describe the legacy
> flow. The current processor coupling uses [CVA6](../CVA6/README.md); use its
> runner and results for CVA6 measurements. Shared accelerator RTL/ABI details
> remain applicable.

# Fast exploratory inference-cost study (no FP32 accelerator experiments)

This workflow uses the saved LeNet, BERT, GPT-2 and HuBERT application selections
and the three proposed multiplier families. Formats are UINT8, INT8, Fixed8 and
FP8. It produces **operation-count projections**, not executed whole-model
RISC-V inference or actual tensor-trace replay. The user selected this fast
exploratory path instead of extending the processor platform and running new
physical timing searches.

## What is checked and measured

1. `prepare_plan.py` verifies every 8-bit operand pair against the accelerator's
   matching RTL and the saved application product tables: 12 variants, all real
   quad lanes included. It checks saved-result signatures, RTL identities,
   current job completion, layer names and held-out accuracy. The default hard
   quality limit is 3% relative held-out loss. Rejected or incomplete selections
   are recorded and excluded, rather than assigned successful speedup numbers.
2. `run_estimates.py` compiles exact software matrix kernels for the actual
   PicoRV32 **RV32I configuration without hardware multiply/divide or an FPU**.
   Twelve CPU-only RTL calibrations cover N=2/4/8 and the four formats, using
   eight matrices each. Every result is checked against an independent Python
   reference. FP8 product rounding is also checked exhaustively in host C.
3. Accelerator-side CPU/MMIO driver cycles come from the completed integration
   firmware tests. They include loading, polling, result reads and validation.
   This is conservative test-driver overhead, not an optimized inference driver.
4. CPU time is scaled at the requested **assumed 1 GHz**. Accelerator frequency
   is **estimated** as `1/(historical period - setup slack)` from the old ASAP7
   CSV. This is neither a verified maximum clock nor timing closure for the
   current design. No OpenROAD process is started.

The present hardware has a shared clock. The report models an unimplemented
separate-clock arrangement with two CPU cycles and two accelerator cycles for
start/done synchronization per matrix job. It brackets fully visible compute
savings versus compute savings hidden by CPU polling. These are modeling
assumptions, not CDC verification or measurements of a dual-clock SoC.

## Workload and time model

For each saved selected site, ideal tile count is `ceil(site MACs / N^3)`.
Counts come from the saved application reference. Real tensor shapes, tail
padding, external memory and K-block merge costs are not measured; ideal
packing can overstate speedup. The native fixed-array adapter still handles
one owned matrix at a time and has no DMA or large model memory.

Let S/T be selected/total multiplication counts, c be the measured software
kernel cycles per MAC, u the assumed unselected-site cost factor and q the
assumed fraction of other CPU work. Then:

```
CPU MAC work = S*c + (T-S)*c*u
Other CPU work = CPU MAC work * q/(1-q)
CPU estimate = (CPU MAC work + Other CPU work) / CPU frequency
Hybrid estimate = ((T-S)*c*u + Other CPU work) / CPU frequency
                  + selected tile count * modeled MMIO/accelerator job time
```

The default `u=1` is a cost assumption, **not measured FP32 software inference**
for the unselected sites. Default q scenarios are 0%, 25% and 50%. Bias,
activation, normalization, quantization, memory and full tensor reduction costs
need real profiling for credible end-to-end inference claims. Software exact
products and hardware approximate products differ; the displayed application
accuracy is the saved accuracy, not a new hardware-mapped accuracy check.

## Run

From the TetraMAC_OpenROAD checkout, with Python/NumPy, host C compiler,
Icarus Verilog and the existing RISC-V GNU toolchain installed:

```bash
APP_DATA=/path/to/Applications

python3 'Accelerator/Accelerator IP + RISCV/Inference/prepare_plan.py' \
  --results "$APP_DATA/Multiplier_Results" \
  --cache "$APP_DATA/multiplier_application_cache"

python3 'Accelerator/Accelerator IP + RISCV/Inference/run_estimates.py' \
  --cpu-ghz 1 --jobs 4 --other-work-fractions 0 0.25 0.5

cat 'Accelerator/Accelerator IP + RISCV/Inference/build/estimates/SUMMARY.md'
```

For subsequent reruns, the second command reuses unchanged CPU calibrations.
Changed software, CPU RTL, compiler identity or fixture inputs invalidate them.
Refresh the plan whenever application results change. On another machine,
replace `APP_DATA` with the existing application-results/cache location.
Nothing is downloaded or trained. The existing completed integration `build/full` fixtures, firmware logs and manifests are required; they are already present from the preceding validation run in this workspace.

To inspect sensitivity to more expensive unselected CPU work:

```bash
python3 'Accelerator/Accelerator IP + RISCV/Inference/run_estimates.py' \
  --cpu-ghz 1 --jobs 4 --unselected-cost-factor 2 \
  --other-work-fractions 0.25 0.5 0.75 \
  --out 'Accelerator/Accelerator IP + RISCV/Inference/build/sensitivity'
```

Outputs:

- `build/application_plan.json`: accepted/rejected/missing selections and product checks.
- `build/estimates/calibration/*/result.json`: measured software-kernel CPU cycles.
- `build/estimates/matrix_kernel_cycles.csv`: matching-input software versus accelerator matrix-cycle comparisons at the shared simulation clock. These are kernel results, not inference speedups.
- `build/estimates/estimates.csv`: every accepted architecture/size/format/scenario,
  with projected CPU/hybrid seconds and speedup ranges.
- `build/estimates/SUMMARY.md`: best estimated configurations at q=25%.
- `build/estimates/methodology.json`: assumptions, sources and skipped selections.

The saved current study has 41 accepted selections out of 48, 12 passing CPU
calibrations, and 369 projected rows. GPT-2 INT8 has no accepted saved selection
among the three families. One HuBERT/proposed FP8 result is incomplete. These
cases require application-result completion or a newly validated layer mask;
benchmarking does not repair an accuracy failure.
