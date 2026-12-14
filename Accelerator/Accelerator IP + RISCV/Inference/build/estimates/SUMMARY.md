# Exploratory inference-cost estimates

These are layer-count projections, not executed RISC-V inference or measured accelerator maximum-frequency results.

CPU kernel cycles were measured on actual PicoRV32 RV32I RTL, without hardware multiply/divide or an FPU. Accelerator/MMIO driver cycles come from the passing PicoRV32 integration tests. Historical slack is extrapolated to an estimated clock. All model, memory, tiling and clock-domain assumptions are listed in [methodology.json](methodology.json).

Matrix-kernel cycle comparisons on matching input fixtures are in [matrix_kernel_cycles.csv](matrix_kernel_cycles.csv). Those compare software exact kernels with approximate hardware and include driver/result checks; they are not inference speedups.

The table selects the best estimated configuration per model/format at the 25% other-work scenario. These optimistic packing estimates are suitable for exploration, not paper claims of measured inference speedup.

| Model | Format | Design / tile size | Estimated accelerator GHz | Estimated speedup range |
|---|---|---|---:|---:|
| lenet | uint8 | four-computation-pipeline / 4 | 1.434 | 3.43–3.43× |
| lenet | int8 | four-computation-pipeline / 4 | 1.417 | 3.52–3.52× |
| lenet | fixed8 | four-computation-pipeline / 4 | 1.350 | 3.60–3.60× |
| lenet | fp8 | proposed / 8 | 1.181 | 3.63–3.63× |
| bert | uint8 | four-computation-pipeline / 4 | 1.434 | 3.43–3.44× |
| bert | int8 | four-computation-pipeline / 4 | 1.417 | 3.52–3.52× |
| bert | fixed8 | four-computation-pipeline / 4 | 1.350 | 1.40–1.40× |
| bert | fp8 | four-computation-pipeline / 4 | 1.098 | 3.63–3.63× |
| gpt2 | uint8 | four-computation-pipeline / 4 | 1.434 | 3.04–3.04× |
| gpt2 | int8 | No accepted completed application selection | — | — |
| gpt2 | fixed8 | proposed / 8 | 1.052 | 1.08–1.08× |
| gpt2 | fp8 | four-computation-pipeline / 4 | 1.098 | 3.63–3.63× |
| hubert | uint8 | four-computation-pipeline / 4 | 1.434 | 3.43–3.44× |
| hubert | int8 | four-computation-pipeline / 4 | 1.417 | 3.52–3.52× |
| hubert | fixed8 | four-computation-pipeline / 4 | 1.350 | 2.78–2.78× |
| hubert | fp8 | four-computation-pipeline / 4 | 1.098 | 3.63–3.63× |

All 0%, 25% and 50% other-work scenarios and every configuration are in [estimates.csv](estimates.csv). A speedup below 1× means the model predicts a slowdown.
