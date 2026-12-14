# Pipelined four-computation: measured FPGA results

**Documentation updated 3 November 2026.** This report reads the existing comparison CSV; no simulation, FPGA synthesis or power rerun was launched for this update.

The design has now been implemented on all three configured target parts. **All 21 configurations have timing, resources and retained physical images. Five flows passed power validation; 16 failed activity validation.** A failed power flow is not a numerical simulation failure, and an absent power value is not zero.

Latest pipeline completion: `2026-11-02T18:18:29.461823+00:00` (02 November 2026, 23:48:29 IST).

Read the [architecture and interface README](../RTL_proposed_Approx_t_prallel_four_computation_pipeline/README.md) for the four-stage latency contract. [ALL_RESULTS.md](ALL_RESULTS.md) includes all current configurations; [the frozen CSV](data/comparison_snapshot.csv) retains full precision and diagnostic fields.

## Coverage and validation

| Target | Configurations | Power flow passed | Power flow failed |
| --- | --- | --- | --- |
| artix35t | 7 | 1 | 6 |
| artix50t | 7 | 1 | 6 |
| zcu106 | 7 | 3 | 4 |

All mappings are DSP-free. Frequency is the highest passing tested routed clock under the existing constraints, not proof of a global maximum. Pipeline search states: {'bracketed': 19, 'trial_budget_reached': 2}. These are implemented out-of-context estimates, not measurements from a programmed physical board.

## Full-format FPGA results

Four lanes produce an ideal four products per cycle when all lanes are occupied. The rate below is therefore four times clock MHz in millions of products/s. It excludes data movement, queueing, MAC accumulation and CPU overhead.

### artix35t

| Format | MHz | Ideal Mproducts/s | LUTs | FFs | Dynamic W | Dynamic pJ/product | Flow |
| --- | --- | --- | --- | --- | --- | --- | --- |
| FP8_E4M3 | 96.5997 | 386.399 | 832 | 390 | — | — | failed |
| Fixed_point | 176.741 | 706.964 | 771 | 461 | — | — | failed |
| Floating_point | 60.9533 | 243.813 | 3,362 | 1,363 | — | — | failed |
| Signed_int | 174.459 | 697.837 | 727 | 477 | — | — | failed |
| Unsigned_int | 179.083 | 716.332 | 628 | 484 | 0.022751 | 31.7604 | passed |

### artix50t

| Format | MHz | Ideal Mproducts/s | LUTs | FFs | Dynamic W | Dynamic pJ/product | Flow |
| --- | --- | --- | --- | --- | --- | --- | --- |
| FP8_E4M3 | 96.5997 | 386.399 | 832 | 390 | — | — | failed |
| Fixed_point | 176.741 | 706.964 | 771 | 461 | — | — | failed |
| Floating_point | 60.9533 | 243.813 | 3,362 | 1,363 | — | — | failed |
| Signed_int | 174.459 | 697.837 | 727 | 477 | — | — | failed |
| Unsigned_int | 179.083 | 716.332 | 628 | 484 | 0.022751 | 31.7604 | passed |

### zcu106

| Format | MHz | Ideal Mproducts/s | LUTs | FFs | Dynamic W | Dynamic pJ/product | Flow |
| --- | --- | --- | --- | --- | --- | --- | --- |
| FP8_E4M3 | 346.021 | 1,384.08 | 814 | 390 | — | — | failed |
| Fixed_point | 578.035 | 2,312.14 | 777 | 457 | 0.0461457 | 19.958 | passed |
| Floating_point | 207.297 | 829.187 | 3,276 | 1,429 | — | — | failed |
| Signed_int | 589.623 | 2,358.49 | 720 | 473 | 0.0432293 | 18.3292 | passed |
| Unsigned_int | 566.251 | 2,265.01 | 632 | 472 | 0.0386614 | 17.069 | passed |

## Normalized-core FPGA results

| Core configuration | Target | MHz | LUTs / FFs | Flow |
| --- | --- | --- | --- | --- |
| four-computation-pipeline-core/w24/level0 | artix35t | 170.068 | 1,120 / 918 | failed |
| four-computation-pipeline-core/w24/level0 | artix50t | 170.068 | 1,120 / 918 | failed |
| four-computation-pipeline-core/w24/level0 | zcu106 | 566.251 | 1,121 / 918 | failed |
| four-computation-pipeline-core/w8/level0 | artix35t | 179.083 | 580 / 450 | failed |
| four-computation-pipeline-core/w8/level0 | artix50t | 179.083 | 580 / 450 | failed |
| four-computation-pipeline-core/w8/level0 | zcu106 | 615.764 | 580 / 471 | failed |

All six normalized-core flows failed activity validation, so their timing/resources can be assessed but their power is unavailable. WIDTH=8 reaches 615.764 MHz on ZCU106; WIDTH=24 reaches 566.251 MHz. These standalone-core values must not be substituted for full-format wrapper measurements.

## Direct comparison with four independent combinational lanes

Both designs already have four lanes. Pipelining does not multiply that lane count again; the ideal throughput ratio equals the clock ratio at full occupancy. The following compares the current retained FPGA configurations on the same target and format.

| Target / format | Old → pipeline MHz | Clock ratio | LUT change | Old → pipeline FFs |
| --- | --- | --- | --- | --- |
| artix35t / FP8_E4M3 | 69.5604 → 96.5997 | 1.38872× | 8.61619% | 98 → 390 |
| artix35t / Fixed_point | 82.85 → 176.741 | 2.13326× | 13.8848% | 135 → 461 |
| artix35t / Floating_point | 35.1173 → 60.9533 | 1.73571× | 11.3245% | 384 → 1,363 |
| artix35t / Signed_int | 100.381 → 174.459 | 1.73796× | 7.22714% | 128 → 477 |
| artix35t / Unsigned_int | 140.017 → 179.083 | 1.27901× | 30.8333% | 128 → 484 |
| zcu106 / FP8_E4M3 | 246.914 → 346.021 | 1.40138× | 8.24468% | 100 → 390 |
| zcu106 / Fixed_point | 368.46 → 578.035 | 1.56879× | 18.9893% | 120 → 457 |
| zcu106 / Floating_point | 119.76 → 207.297 | 1.73093× | 11.7707% | 384 → 1,429 |
| zcu106 / Signed_int | 363.636 → 589.623 | 1.62146× | 12.3245% | 128 → 473 |
| zcu106 / Unsigned_int | 464.684 → 566.251 | 1.21857× | 30.8489% | 134 → 472 |

Artix-50T records currently match Artix-35T for these wrapper timing/resource configurations; the complete per-target evidence remains above. Full-format clock gains range from approximately **1.22× to 2.13×**, at approximately **7.23% to 30.85% more LUTs** and substantially more registers. These are gains for independent occupied streams, not latency reductions for dependent instruction chains.

**Energy did not improve in the valid unsigned comparisons.** Artix-35T/50T unsigned dynamic energy rises from 15.0518 to 31.7604 pJ/product (about 2.11×), while ZCU106 rises from 9.97234 to 17.0690 pJ/product (about 1.71×). Pipeline registers and clock activity add cost. Power is estimated at each design’s own achieved clock, so this is not a common-frequency experiment. Old signed/fixed ZCU106 power was rejected; the newly accepted pipeline values cannot establish an energy improvement against missing old values.

## Numerical behavior after pipelining

| Configuration | Recorded lane evaluations | Rounded MAPE % | Reference MAPE % | Model mismatches | Stages |
| --- | --- | --- | --- | --- | --- |
| four-computation-pipeline-core/w24/level0 | 262,144 | — | 0.0338199 | 0 | 4 |
| four-computation-pipeline-core/w8/level0 | 65,536 | — | 0 | 0 | 4 |
| four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0 | 262,144 | 0 | 17.9139 | 0 | 4 |
| four-computation-pipeline/Fixed_point/Fixed_point_L0 | 262,144 | 0 | 0.706575 | 0 | 4 |
| four-computation-pipeline/Floating_point/Floating_point_L0 | 262,144 | 0.0256505 | 7.93403 | 0 | 4 |
| four-computation-pipeline/Signed_int/Signed_int_L0 | 262,144 | 0 | 0 | 0 | 4 |
| four-computation-pipeline/Unsigned_int/Unsigned_int_L0 | 262,144 | 0 | 0 | 0 | 4 |

All seven simulation configurations passed, with zero independent-model mismatches. Unsigned/signed integer, fixed-point and FP8 rounded-reference MAPE remain zero on the exhaustive 8-bit datasets. FP32 rounded-reference MAPE is 0.0256505%, unchanged from the unpipelined four-computation reference; broad real-product MAPE is 7.93403%. Normalized WIDTH=24 MAPE remains 0.0338199%. WIDTH=8 normalized MAPE is zero against the truncated reference. Pipelining changes timing and storage, not the intended approximation function.

Each lane processes 65,536 common operand pairs for full formats (262,144 lane evaluations); FP32 is sampled, other 8-bit domains exhaustive. WIDTH=8 normalized tests evaluate 16,384 pairs per lane (65,536 total), and WIDTH=24 uses 65,536 per lane. Per-lane cyclic offsets do not make the fourfold evaluation count fourfold unique operand coverage. Valid bubbles and drain are checked separately from numerical reference agreement.

## Failed power validation and retained evidence

Ten pipeline flows exceeded the 0.1% unknown physical-net-time threshold; six failed the 95% SAIF coverage threshold. No pipeline configuration failed the routed timing search. FP8 fails coverage on all boards, FP32 fails unknown-time validation on all boards; signed/fixed Artix flows and WIDTH=8 core flows also fail unknown-time validation; WIDTH=24 core flows fail coverage. Thresholds were not relaxed to fill the tables.

| Configuration / target | Diagnostic | Evidence |
| --- | --- | --- |
| four-computation-pipeline-core/w24/level0 / artix35t | ValueError: SAIF annotated 2634/2885 nets (91.30%), below the required coverage | [reports](../FPGA/reports/artix35t/without_dsp/four-computation-pipeline-core/w24/level0/20261102T104446199345Z); [physical image](../FPGA/images/artix35t/without_dsp/four-computation-pipeline-core/w24/level0/20261102T104446199345Z/placed_and_routed.png) |
| four-computation-pipeline-core/w24/level0 / artix50t | ValueError: SAIF annotated 2634/2885 nets (91.30%), below the required coverage | [reports](../FPGA/reports/artix50t/without_dsp/four-computation-pipeline-core/w24/level0/20261102T112626848627Z); [physical image](../FPGA/images/artix50t/without_dsp/four-computation-pipeline-core/w24/level0/20261102T112626848627Z/placed_and_routed.png) |
| four-computation-pipeline-core/w24/level0 / zcu106 | ValueError: SAIF annotated 2560/2811 nets (91.07%), below the required coverage | [reports](../FPGA/reports/zcu106/without_dsp/four-computation-pipeline-core/w24/level0/20261102T104435961443Z); [physical image](../FPGA/images/zcu106/without_dsp/four-computation-pipeline-core/w24/level0/20261102T104435961443Z/placed_and_routed.png) |
| four-computation-pipeline-core/w8/level0 / artix35t | ValueError: Post-route waveform contains 0.240% unknown time | [reports](../FPGA/reports/artix35t/without_dsp/four-computation-pipeline-core/w8/level0/20261102T100826679615Z); [physical image](../FPGA/images/artix35t/without_dsp/four-computation-pipeline-core/w8/level0/20261102T100826679615Z/placed_and_routed.png) |
| four-computation-pipeline-core/w8/level0 / artix50t | ValueError: Post-route waveform contains 0.240% unknown time | [reports](../FPGA/reports/artix50t/without_dsp/four-computation-pipeline-core/w8/level0/20261102T100826680419Z); [physical image](../FPGA/images/artix50t/without_dsp/four-computation-pipeline-core/w8/level0/20261102T100826680419Z/placed_and_routed.png) |
| four-computation-pipeline-core/w8/level0 / zcu106 | ValueError: Post-route waveform contains 0.241% unknown time | [reports](../FPGA/reports/zcu106/without_dsp/four-computation-pipeline-core/w8/level0/20261102T100826678809Z); [physical image](../FPGA/images/zcu106/without_dsp/four-computation-pipeline-core/w8/level0/20261102T100826678809Z/placed_and_routed.png) |
| four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0 / artix35t | ValueError: SAIF annotated 1233/1477 nets (83.48%), below the required coverage | [reports](../FPGA/reports/artix35t/without_dsp/four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0/20261102T100826672264Z); [physical image](../FPGA/images/artix35t/without_dsp/four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0/20261102T100826672264Z/placed_and_routed.png) |
| four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0 / artix50t | ValueError: SAIF annotated 1233/1477 nets (83.48%), below the required coverage | [reports](../FPGA/reports/artix50t/without_dsp/four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0/20261102T100826672179Z); [physical image](../FPGA/images/artix50t/without_dsp/four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0/20261102T100826672179Z/placed_and_routed.png) |
| four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0 / zcu106 | ValueError: SAIF annotated 1203/1447 nets (83.14%), below the required coverage | [reports](../FPGA/reports/zcu106/without_dsp/four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0/20261102T100826671715Z); [physical image](../FPGA/images/zcu106/without_dsp/four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0/20261102T100826671715Z/placed_and_routed.png) |
| four-computation-pipeline/Fixed_point/Fixed_point_L0 / artix35t | ValueError: Post-route waveform contains 0.146% unknown time | [reports](../FPGA/reports/artix35t/without_dsp/four-computation-pipeline/Fixed_point/Fixed_point_L0/20261102T100826672788Z); [physical image](../FPGA/images/artix35t/without_dsp/four-computation-pipeline/Fixed_point/Fixed_point_L0/20261102T100826672788Z/placed_and_routed.png) |
| four-computation-pipeline/Fixed_point/Fixed_point_L0 / artix50t | ValueError: Post-route waveform contains 0.146% unknown time | [reports](../FPGA/reports/artix50t/without_dsp/four-computation-pipeline/Fixed_point/Fixed_point_L0/20261102T100826673173Z); [physical image](../FPGA/images/artix50t/without_dsp/four-computation-pipeline/Fixed_point/Fixed_point_L0/20261102T100826673173Z/placed_and_routed.png) |
| four-computation-pipeline/Fixed_point/Fixed_point_L0 / zcu106 | Passed timing, resources and activity-driven power validation | [reports](../FPGA/reports/zcu106/without_dsp/four-computation-pipeline/Fixed_point/Fixed_point_L0/20261102T100826672224Z); [physical image](../FPGA/images/zcu106/without_dsp/four-computation-pipeline/Fixed_point/Fixed_point_L0/20261102T100826672224Z/placed_and_routed.png) |
| four-computation-pipeline/Floating_point/Floating_point_L0 / artix35t | ValueError: Post-route waveform contains 0.751% unknown time | [reports](../FPGA/reports/artix35t/without_dsp/four-computation-pipeline/Floating_point/Floating_point_L0/20261102T100826673780Z); [physical image](../FPGA/images/artix35t/without_dsp/four-computation-pipeline/Floating_point/Floating_point_L0/20261102T100826673780Z/placed_and_routed.png) |
| four-computation-pipeline/Floating_point/Floating_point_L0 / artix50t | ValueError: Post-route waveform contains 0.751% unknown time | [reports](../FPGA/reports/artix50t/without_dsp/four-computation-pipeline/Floating_point/Floating_point_L0/20261102T100826674338Z); [physical image](../FPGA/images/artix50t/without_dsp/four-computation-pipeline/Floating_point/Floating_point_L0/20261102T100826674338Z/placed_and_routed.png) |
| four-computation-pipeline/Floating_point/Floating_point_L0 / zcu106 | ValueError: Post-route waveform contains 0.774% unknown time | [reports](../FPGA/reports/zcu106/without_dsp/four-computation-pipeline/Floating_point/Floating_point_L0/20261102T100826673354Z); [physical image](../FPGA/images/zcu106/without_dsp/four-computation-pipeline/Floating_point/Floating_point_L0/20261102T100826673354Z/placed_and_routed.png) |
| four-computation-pipeline/Signed_int/Signed_int_L0 / artix35t | ValueError: Post-route waveform contains 0.150% unknown time | [reports](../FPGA/reports/artix35t/without_dsp/four-computation-pipeline/Signed_int/Signed_int_L0/20261102T100826675875Z); [physical image](../FPGA/images/artix35t/without_dsp/four-computation-pipeline/Signed_int/Signed_int_L0/20261102T100826675875Z/placed_and_routed.png) |
| four-computation-pipeline/Signed_int/Signed_int_L0 / artix50t | ValueError: Post-route waveform contains 0.150% unknown time | [reports](../FPGA/reports/artix50t/without_dsp/four-computation-pipeline/Signed_int/Signed_int_L0/20261102T100826677697Z); [physical image](../FPGA/images/artix50t/without_dsp/four-computation-pipeline/Signed_int/Signed_int_L0/20261102T100826677697Z/placed_and_routed.png) |
| four-computation-pipeline/Signed_int/Signed_int_L0 / zcu106 | Passed timing, resources and activity-driven power validation | [reports](../FPGA/reports/zcu106/without_dsp/four-computation-pipeline/Signed_int/Signed_int_L0/20261102T100826675136Z); [physical image](../FPGA/images/zcu106/without_dsp/four-computation-pipeline/Signed_int/Signed_int_L0/20261102T100826675136Z/placed_and_routed.png) |
| four-computation-pipeline/Unsigned_int/Unsigned_int_L0 / artix35t | Passed timing, resources and activity-driven power validation | [reports](../FPGA/reports/artix35t/without_dsp/four-computation-pipeline/Unsigned_int/Unsigned_int_L0/20261102T100826677651Z); [physical image](../FPGA/images/artix35t/without_dsp/four-computation-pipeline/Unsigned_int/Unsigned_int_L0/20261102T100826677651Z/placed_and_routed.png) |
| four-computation-pipeline/Unsigned_int/Unsigned_int_L0 / artix50t | Passed timing, resources and activity-driven power validation | [reports](../FPGA/reports/artix50t/without_dsp/four-computation-pipeline/Unsigned_int/Unsigned_int_L0/20261102T100826678857Z); [physical image](../FPGA/images/artix50t/without_dsp/four-computation-pipeline/Unsigned_int/Unsigned_int_L0/20261102T100826678857Z/placed_and_routed.png) |
| four-computation-pipeline/Unsigned_int/Unsigned_int_L0 / zcu106 | Passed timing, resources and activity-driven power validation | [reports](../FPGA/reports/zcu106/without_dsp/four-computation-pipeline/Unsigned_int/Unsigned_int_L0/20261102T100826677022Z); [physical image](../FPGA/images/zcu106/without_dsp/four-computation-pipeline/Unsigned_int/Unsigned_int_L0/20261102T100826677022Z/placed_and_routed.png) |

All 21 workspaces have recorded cleanup status `deleted`. Reports and final physical maps are retained; transient checkpoints, post-route simulation waveforms and projects are not promised available. Images depict actual final placement and routed resource occupancy, not physical-board photographs.

## Interpretation for the next integration step

- Use the measured timing gains when budgeting the future MAC clock, but remeasure the combined multiplier/accumulator design.
- Account for additional register/clock energy; the current evidence does not support a blanket power-efficiency claim.
- Reserve output storage and maintain per-lane valid/tag alignment when connecting a no-backpressure pipeline to RISC-V.
- Keep accumulator feedback dependencies and result-bandwidth constraints separate from multiplier throughput.
- Investigate waveform unknowns and incomplete annotation before using rejected configurations in a power comparison.

The live comparison now contains seven simulation rows plus 570 FPGA rows. The earlier [archived snapshot](data/archive_2026-11-02/comparison_snapshot.csv) preserves older simulation evidence for the other designs. Neither the archive nor this documentation update inserts historical simulation rows into the live comparison or changes measured results.
