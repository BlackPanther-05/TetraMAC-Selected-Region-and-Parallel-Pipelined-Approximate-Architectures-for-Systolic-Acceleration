# CVA6 performance at assumed 1GHz

Actual kernel simulations: 36 configurations, 8 matrices each for CPU-only and CPU+accelerator. The CPU uses its hardware multiplier. Timed regions exclude output validation. These counts do not establish physical 1GHz closure.

The following table uses the effective 8x8 array (pipeline SIZE=4, TILE=2). Speedup is CPU-only cycles divided by CPU+accelerator cycles, with both at an assumed shared 1GHz. Times cover eight matrices.

| Design | Format | CPU µs | CPU+accelerator µs | Kernel speedup |
|---|---|---:|---:|---:|
| four-computation-pipeline | fixed8 | 64.295 | 13.524 | 4.75× |
| four-computation-pipeline | fp8 | 297.188 | 13.622 | 21.82× |
| four-computation-pipeline | int8 | 60.192 | 13.524 | 4.45× |
| four-computation-pipeline | uint8 | 52.008 | 13.524 | 3.85× |
| four-regions | fixed8 | 64.295 | 13.524 | 4.75× |
| four-regions | fp8 | 297.188 | 13.524 | 21.97× |
| four-regions | int8 | 60.192 | 13.524 | 4.45× |
| four-regions | uint8 | 52.008 | 13.524 | 3.85× |
| proposed | fixed8 | 64.295 | 13.524 | 4.75× |
| proposed | fp8 | 297.188 | 13.524 | 21.97× |
| proposed | int8 | 60.192 | 13.524 | 4.45× |
| proposed | uint8 | 52.008 | 13.524 | 3.85× |

## Exploratory whole-model projections

The table selects the best estimated configuration at 25% assumed other CPU work. Historical accelerator frequencies are old-report extrapolations, not measured Fmax. Whole models were not executed.

| Model | Format | Selected/total sites | Configuration | CPU estimate s | Hybrid estimate s | Estimated speedup |
|---|---|---:|---|---:|---:|---:|
| lenet | uint8 | 6/6 | four-computation-pipeline SIZE=4 (N=8) | 0.00462506 | 0.0020625 | 2.24–2.25× |
| lenet | int8 | 6/6 | four-computation-pipeline SIZE=4 (N=8) | 0.00535286 | 0.00224446 | 2.38–2.39× |
| lenet | fixed8 | 6/6 | four-computation-pipeline SIZE=4 (N=8) | 0.00571773 | 0.00233571 | 2.45–2.45× |
| lenet | fp8 | 6/6 | proposed SIZE=8 (N=8) | 0.0264288 | 0.0075136 | 3.52–3.52× |
| bert | uint8 | 44/44 | four-computation-pipeline SIZE=4 (N=8) | 1.38494 | 0.616881 | 2.25–2.25× |
| bert | int8 | 44/44 | four-computation-pipeline SIZE=4 (N=8) | 1.60288 | 0.671368 | 2.39–2.39× |
| bert | fixed8 | 24/44 | four-computation-pipeline SIZE=4 (N=8) | 1.71214 | 1.30924 | 1.31–1.31× |
| bert | fp8 | 44/44 | four-regions SIZE=8 (N=8) | 7.91394 | 2.24923 | 3.52–3.52× |
| gpt2 | uint8 | 59/61 | four-computation-pipeline SIZE=4 (N=8) | 388.564 | 184.415 | 2.11–2.11× |
| gpt2 | int8 | — | No accepted completed saved selection | — | — | — |
| gpt2 | fixed8 | 14/61 | proposed SIZE=8 (N=8) | 480.363 | 451.054 | 1.06–1.06× |
| gpt2 | fp8 | 61/61 | four-regions SIZE=8 (N=8) | 2220.36 | 631.05 | 3.52–3.52× |
| hubert | uint8 | 93/93 | four-computation-pipeline SIZE=4 (N=8) | 128.643 | 57.3 | 2.25–2.25× |
| hubert | int8 | 93/93 | four-computation-pipeline SIZE=4 (N=8) | 148.886 | 62.3611 | 2.39–2.39× |
| hubert | fixed8 | 83/93 | four-computation-pipeline SIZE=4 (N=8) | 159.035 | 75.5575 | 2.10–2.11× |
| hubert | fp8 | 93/93 | four-regions SIZE=8 (N=8) | 735.101 | 208.923 | 3.52–3.52× |

Every size, format, family and other-work scenario is in [inference_estimates.csv](inference_estimates.csv). Full assumptions and excluded saved application selections are in [methodology.json](methodology.json). All actual kernel counts and instruction/CPI statistics are in [kernel_cycles.csv](kernel_cycles.csv).

A kernel or projected speedup below 1× is a slowdown. The four arithmetic instances in each simulation binary are alternative test configurations, not a proposed four-format hardware implementation.
