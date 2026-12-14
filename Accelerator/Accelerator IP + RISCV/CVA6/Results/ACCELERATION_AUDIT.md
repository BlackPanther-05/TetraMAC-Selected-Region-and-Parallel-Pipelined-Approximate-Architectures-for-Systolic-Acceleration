# CVA6 acceleration audit

## Findings

The repeated whole-model ratios are caused by the MAC-count estimator. The repeated array-family timings come from equal scheduled latency or CPU/MMIO polling that hides small latency differences. Neither result establishes equal real application performance.

The audit reran all 36 configurations and checked all 576 matrices. It verified the requested multiplier-family source files in each build, observed eight real launches and completions per accelerator run, and confirmed zero accelerator activity in CPU-only runs. Every firmware hash, timed cycle count and retired-instruction count matches the original run. The audit added observation only; accelerator RTL and benchmark firmware were unchanged.

## Native compute versus CPU/MMIO time

The following results use effective N=8 and a shared assumed 1GHz. Native busy time is per matrix; the timed CPU/MMIO path covers eight matrices. Status-read counts are also across eight matrices.

| Family | Format | Native busy cycles/matrix | Timed path cycles | Status reads | Busy reads | Native busy / timed path |
|---|---|---:|---:|---:|---:|---:|
| Pipeline | fp8 | 33 | 13622 | 31 | 23 | 1.94% |
| Pipeline | int8 | 30 | 13524 | 24 | 16 | 1.77% |
| Four-region | fp8 | 29 | 13524 | 24 | 16 | 1.72% |
| Four-region | int8 | 26 | 13524 | 24 | 16 | 1.54% |
| Proposed | fp8 | 29 | 13524 | 24 | 16 | 1.72% |
| Proposed | int8 | 26 | 13524 | 24 | 16 | 1.54% |

Proposed and four-region have the same schedule at the same PE count. Pipeline compute is four cycles longer. The observed status-read count explains whether the extra delay changes the driver path: if completion falls between the same two polls, the total measured time remains unchanged. FP8 pipeline can cross another polling boundary and adds status reads. These measurements do not test a streaming/DMA path or its sustained array throughput.

The 32-bit MMIO driver writes both input matrices and reads every result. For N=8 the full benchmark, including untimed validation, performs 1,056 MMIO writes. Compute occupies only a small fraction of timed CPU/MMIO cycles in this experiment. This is a property of this driver/platform, not a claim that all accelerator integrations have that overhead.

## Why model ratios repeat

For full offload with ideal packing, let C be total MACs, c the measured CPU cycles/MAC, a the measured accelerator-driver cycles/tile, V=N³ MACs/tile and q the assumed other-work fraction. Then:

```text
CPU cycles    = C*c/(1-q)
Hybrid cycles = C*a/V + C*c*q/(1-q)
Speedup       = 1 / [q + (1-q)/K], where K=c*V/a
```

C cancels. The same format, effective N and q therefore predict almost the same ratio for LeNet, BERT and HuBERT despite very different predicted runtimes. The estimator only introduces workload variation through offloaded MAC fraction and per-site tile rounding. Actual M/N/K layer shapes, non-MAC operators and memory traffic were not measured.

For INT8 effective 8×8, K=60,192/13,524=4.450754. At q=25%, the full-offload projection is 2.389425× before tile rounding. Repeating approximately 2.39× across fully selected models follows directly from the formula. It is not an independent model measurement.

## Reporting corrections

- The current summary keeps CPU and accelerator at the same assumed 1GHz. Historical maximum-frequency extrapolation and hypothetical CDC surcharges were removed.
- Tied array configurations are reported together instead of selecting an arbitrary family based on old frequency extrapolation.
- Each model CSV row explicitly records `model_specific_latency_measured=False` and identifies itself as a MAC-count projection.
- Native compute cycles and polling counters are now available separately from CPU/MMIO timing.
- Original pre-audit tables are retained in `before_audit/`.
- FP32 physical PPA completion does not add a CVA6 FP32 kernel or inference measurement.

A real comparison across inference applications requires shape-aware layer replay with padding and K-reduction, measured or modeled data movement, and calibrated non-offloaded operators; complete model execution is another way to obtain those costs. Artificially changing ratios without those measurements would not improve this result.

See [SUMMARY.md](SUMMARY.md), [kernel_cycles.csv](kernel_cycles.csv) and [verification.json](verification.json).
