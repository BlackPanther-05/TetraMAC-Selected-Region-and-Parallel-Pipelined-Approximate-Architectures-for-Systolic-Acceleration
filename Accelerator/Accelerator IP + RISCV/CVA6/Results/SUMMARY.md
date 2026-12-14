# CVA6 acceleration: measured kernels and MAC-count projections

CPU and accelerator both use an **assumed shared 1GHz** clock. No maximum-frequency extrapolation or CDC surcharge is used. The actual platform has ideal AXI RAM and scalar RV64IMAC firmware. Physical CPU timing closure is not established. For the same full matrix workload across every physical array size, including equal tile-grid comparisons, see [COMMON_WORKLOAD_COMPARISON.md](COMMON_WORKLOAD_COMPARISON.md). That tiled-driver benchmark is separate from the small-kernel calibration below.

## Actual matrix-kernel measurements

Each row compares eight matching input matrices. CPU arithmetic is exact and accelerator products are approximate; each path passes its own output checks. Operand transfers, polling and result stores are timed; boot and golden-output validation are excluded.

| Family | Design size | Effective N | UINT8 speedup | INT8 speedup | Fixed8 speedup | FP8 speedup |
|---|---|---:|---:|---:|---:|---:|
| Proposed | 2×2 | 2 | 0.7732× | 0.8749× | 0.9073× | 5.5441× |
| Proposed | 4×4 | 4 | 2.1086× | 2.3755× | 2.5081× | 10.8948× |
| Proposed | 8×8 | 8 | 3.8456× | 4.4508× | 4.7541× | 21.9749× |
| Four-region | 2×2 | 2 | 0.7732× | 0.8749× | 0.9073× | 5.5441× |
| Four-region | 4×4 | 4 | 2.1086× | 2.3755× | 2.5081× | 10.8948× |
| Four-region | 8×8 | 8 | 3.8456× | 4.4508× | 4.7541× | 21.9749× |
| Pipeline | 1×1 | 2 | 0.7732× | 0.8749× | 0.9073× | 5.5441× |
| Pipeline | 2×2 | 4 | 2.1086× | 2.3755× | 2.5081× | 10.5907× |
| Pipeline | 4×4 | 8 | 3.8456× | 4.4508× | 4.7541× | 21.8168× |

### Why array families can have the same measured time

At the same effective N, the proposed and four-region arrays have the same scheduled latency. The pipeline adds four compute cycles per matrix. All families use the same 32-bit register interface and polling driver. Different combinational multiplier implementations at the same clock need not produce different cycle counts. The audit observes native busy cycles, launches/completions and status polls; the source manifests identify the actual family compiled.

The effective 8×8 comparison below separates native compute from the timed CPU/MMIO path. The timed path is not simply eight times native compute: it also contains input loading, polling and output transfers.

| Family | Format | Native compute cycles/matrix | Timed cycles, 8 matrices | Status reads, 8 matrices | Busy status reads |
|---|---|---:|---:|---:|---:|
| Pipeline | fp8 | 33 | 13622 | 31 | 23 |
| Pipeline | int8 | 30 | 13524 | 24 | 16 |
| Four-region | fp8 | 29 | 13524 | 24 | 16 |
| Four-region | int8 | 26 | 13524 | 24 | 16 |
| Proposed | fp8 | 29 | 13524 | 24 | 16 |
| Proposed | int8 | 26 | 13524 | 24 | 16 |

## MAC-count projections: not measured model inference

LeNet, BERT, GPT-2 and HuBERT were **not executed as complete inference workloads on CVA6**. These rows reuse the measured small-matrix cost and saved selected-site MAC counts. They do not model actual layer shapes, padding, K-reduction, attention/nonlinear kernels, cache/DRAM traffic or model-specific CPU overhead. Saved multiplier accuracy is not a new inference accuracy measurement.

The table selects the highest projected speedup at 25% assumed other CPU work. Tied configurations are shown together; tiny differences caused only by old frequency extrapolation have been removed. Sites count multiplication locations, not necessarily network blocks.

| Model | Format | Selected/total sites | Best projected configuration(s) | CPU estimate s | Hybrid estimate s | Projected ratio |
|---|---|---:|---|---:|---:|---:|
| lenet | uint8 | 6/6 | Pipeline SIZE=4; Four-region SIZE=8; Proposed SIZE=8 | 0.00462506 | 0.00206068 | 2.2444× |
| lenet | int8 | 6/6 | Pipeline SIZE=4; Four-region SIZE=8; Proposed SIZE=8 | 0.00535286 | 0.00224263 | 2.3869× |
| lenet | fixed8 | 6/6 | Pipeline SIZE=4; Four-region SIZE=8 | 0.00571773 | 0.00233385 | 2.4499× |
| lenet | fp8 | 6/6 | Four-region SIZE=8; Proposed SIZE=8 | 0.0264288 | 0.00751163 | 3.5184× |
| bert | uint8 | 44/44 | Pipeline SIZE=4; Four-region SIZE=8 | 1.38494 | 0.616339 | 2.2470× |
| bert | int8 | 44/44 | Pipeline SIZE=4; Four-region SIZE=8; Proposed SIZE=8 | 1.60288 | 0.670822 | 2.3894× |
| bert | fixed8 | 24/44 | Pipeline SIZE=4; Four-region SIZE=8 | 1.71214 | 1.30901 | 1.3080× |
| bert | fp8 | 44/44 | Four-region SIZE=8 | 7.91394 | 2.24859 | 3.5195× |
| gpt2 | uint8 | 59/61 | Pipeline SIZE=4; Four-region SIZE=8 | 388.564 | 184.271 | 2.1087× |
| gpt2 | int8 | — | No accepted completed saved selection | — | — | — |
| gpt2 | fixed8 | 14/61 | Proposed SIZE=8 | 480.363 | 451.036 | 1.0650× |
| gpt2 | fp8 | 61/61 | Four-region SIZE=8 | 2220.36 | 630.871 | 3.5195× |
| hubert | uint8 | 93/93 | Pipeline SIZE=4; Four-region SIZE=8; Proposed SIZE=8 | 128.643 | 57.2497 | 2.2471× |
| hubert | int8 | 93/93 | Pipeline SIZE=4; Four-region SIZE=8; Proposed SIZE=8 | 148.886 | 62.3105 | 2.3894× |
| hubert | fixed8 | 83/93 | Pipeline SIZE=4; Four-region SIZE=8 | 159.035 | 75.5117 | 2.1061× |
| hubert | fp8 | 93/93 | Four-region SIZE=8 | 735.101 | 208.864 | 3.5195× |

### Why projected ratios repeat across models

With all MACs selected, ideal packing and the same assumed other-work fraction q, the model reduces to **speedup = 1 / [q + (1−q)/K]**, where K is the measured matrix-kernel speedup. Total model MAC count cancels. More MACs change projected runtime, not this ratio. Finite tile rounding causes small differences. Partial offload changes the ratio through the selected MAC fraction.

Repeated projected values therefore reflect the estimator assumptions; they do not demonstrate equal real inference performance across these models. A workload-specific comparison needs actual layer dimensions, padding/reduction and data-movement costs, plus measured non-offloaded work or real model execution.

All scenarios are in [inference_estimates.csv](inference_estimates.csv), assumptions in [methodology.json](methodology.json), and measured kernel/compute/polling counters in [kernel_cycles.csv](kernel_cycles.csv). FP32 physical PPA results do not supply an FP32 CVA6 speedup measurement.
