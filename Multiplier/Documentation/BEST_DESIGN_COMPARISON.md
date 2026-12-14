# Best recorded results: baseline, SOTA and proposed multipliers

**Prepared 3 November 2026 from existing measurements.** This report compares all nine full-format design families and their available configuration levels. No simulation or FPGA implementation was launched. “Best” is defined separately for accuracy, area, throughput and accepted dynamic energy; there is no assumed universal winner.

The most useful findings are: **selected-region has the lowest proposed FP32 error; all three newer proposed families tie for small-format rounded accuracy; the pipelined four-lane implementation has the highest recorded ideal throughput in every target/format at a rounded-MAPE budget of 0.1%.** Its power advantage is not established: accepted unsigned energy/product is higher than in the unpipelined quad. Detailed tables below retain the area, register and validation costs of each choice.

## 1. Evidence and selection rules

- Current evidence: [live comparison](../Results_Analysis/comparison.csv), with seven pipeline simulation rows and 570 FPGA rows.
- Earlier numerical evidence: [archived comparison](data/archive_2026-11-02/comparison_snapshot.csv), with 183 older simulation rows. Current simulation jobs override matching historical identities; the combined numerical evidence contains 190 distinct jobs.
- All 570 FPGA rows join to a numerical source job. Full-format comparisons use 170 numerical configurations and 510 FPGA configurations; normalized-core comparisons are separate.
- FPGA values are compared only within the same target and format. Every table entry retains its actual source configuration; the report never combines one level’s error with another level’s hardware.
- Accuracy-first selection minimizes rounded-reference MAPE, then rounded mismatch rate, then source-job name for reproducible ties. No hardware-speed or power benefit is implied by winning that accuracy objective.
- Speed uses ideal products/s, accounting for one versus four lanes. Clock MHz is also reported. Throughput assumes full lane occupancy and excludes data movement, CPU/accumulator overhead and stalls.
- Area means total implemented LUTs, with FF counts shown separately. Throughput/LUT is an optional steady-state utilization metric, not a complete silicon-area or energy model.
- Energy rankings require a passed FPGA flow with a recorded energy value. Rejected or missing power is never zero. Timing/resources remain usable when an activity-validation stage fails.
- All targets are DSP-free out-of-context implementations. Fmax is the highest passing tested clock; budget-limited searches remain labeled. Power is a tool estimate at each design’s own achieved clock, not common-frequency or physical-board measurement.

FP32 is sampled (65,536 common pairs per lane); 8-bit formats are exhaustive (65,536 pairs per lane). Four-lane evaluations repeat the same common domain per lane, not four times as many unique operand pairs. Older scalar and newer quad/pipeline trace hashes differ; this report relies on the documented datasets and model checks rather than pretending all serialized traces are identical. Pipeline bubbles and register activity also prevent a direct unqualified comparison of RTL switching factors.

## 2. Design coverage and FPGA acceptance

| Family | Full-format numerical configurations | Full-format FPGA configurations | Power-valid FPGA flows | Other FPGA flows |
| --- | --- | --- | --- | --- |
| Baseline | 30 | 90 | 31 | 59 |
| AMPPS | 30 | 90 | 56 | 34 |
| OPACT | 30 | 90 | 35 | 55 |
| PCTM | 30 | 90 | 51 | 39 |
| scaleTRIM | 30 | 90 | 27 | 63 |
| Proposed: single TEP | 5 | 15 | 9 | 6 |
| Proposed: selected regions | 5 | 15 | 9 | 6 |
| Proposed: four lanes | 5 | 15 | 7 | 8 |
| Proposed: pipelined four lanes | 5 | 15 | 5 | 10 |

The overall matrix has 256 passed and 314 failed FPGA flows, including core-only jobs. Six missing routed timing results occur in PCTM FP32 levels L0/L4/L5 on both Artix targets. The pipeline contributes 21 FPGA rows (15 wrappers and six cores), with five accepted power results and 16 activity failures.

## 3. Best accuracy available within each family

Values are **rounded-reference MAPE in percent**. Different formats can choose different levels. These rows are collections of per-format winners, not one all-purpose hardware configuration.

| Family | uint8 | sint8 | Q4.4 | FP8 | FP32 |
| --- | --- | --- | --- | --- | --- |
| Baseline | 0.534206% (L5) | 0.56806% (L5) | 1.3095% (L5) | 25.0443% (L1) | 4.57777e+06% (L4) |
| AMPPS | 0.102412% (L4) | 0.13659% (L4) | 0.160267% (L2) | 52.5567% (L0) | 4.44373e+06% (L0) |
| OPACT | 5.35791% (L0) | 4.64913% (L0) | 4.68585% (L0) | 51.2716% (L3) | 4.44374e+06% (L5) |
| PCTM | 0.0295162% (L0) | 0.0869991% (L0) | 0.282684% (L0) | 51.2716% (L2) | 4.44373e+06% (L0) |
| scaleTRIM | 6.42255% (L2) | 6.96796% (L2) | 6.97592% (L2) | 43.7296% (L4) | 3.70168e+06% (L5) |
| Proposed: single TEP | 0.159632% (L0) | 0.120228% (L0) | 1.00285% (L0) | 23.1792% (L0) | 4.44373e+06% (L0) |
| Proposed: selected regions | 0% (single mode) | 0% (single mode) | 0% (single mode) | 0% (single mode) | 0.00955893% (single mode) |
| Proposed: four lanes | 0% (L0) | 0% (L0) | 0% (L0) | 0% (L0) | 0.0256505% (L0) |
| Proposed: pipelined four lanes | 0% (L0) | 0% (L0) | 0% (L0) | 0% (L0) | 0.0256505% (L0) |

Selected-region, independent-lane and pipelined independent-lane designs tie at zero rounded-reference MAPE for all four small formats. This does not mean zero mathematical error for fixed-point/FP8: output quantization/saturation remains. PCTM has the lowest repository-SOTA MAPE for unsigned and signed integers; AMPPS has the lowest SOTA MAPE for fixed point. These statements concern tested repository implementations, not an independent reproduction claim about the original papers.

Legacy FP32 errors are extremely large and involve wrapper/format limitations. Their small or fast hardware must not be called an equal-quality alternative to the corrected proposed FP32 wrappers. FP8 wrapper conventions also differ. Interpret cross-family values as end-to-end implementation results; they do not isolate core approximation quality.

### Proposed FP32 distinctions

| Implementation | Rounded MAPE | Numerical interpretation |
| --- | --- | --- |
| Selected-region | 0.00955893% | Selects the nearby center for each pair |
| Four independent lanes | 0.0256505% | Fixed-center lanes each tested over the full common domain |
| Pipelined four independent lanes | 0.0256505% | Preserves the same fixed-lane arithmetic |

Four-lane full-domain evaluation includes out-of-region inputs; it is a different workload contract from nearest-region selection. Region-aware scheduling can change utilization and accuracy but is not measured as part of these hardware results.

## 4. Hardware of each accuracy-winning configuration

Each row below uses exactly the level selected in Section 3. A power failure does not cause the report to silently switch to a less accurate level. An em dash means unavailable. `budget` means the period search hit its trial limit; `bracketed` means a passing/failing bracket was established.

### Target: artix35t

#### uint8

| Configuration | MAPE % | MHz | Ideal Mproducts/s | LUTs / FFs | Dynamic W | Dynamic pJ/product | Flow / search |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline / L5 | 0.534206 | 84.488 | 84.488 | 238 / 32 | — | — | failed / bracketed |
| AMPPS / L4 | 0.102412 | 105.887 | 105.887 | 149 / 32 | 0.001955 | 18.463 | passed / bracketed |
| OPACT / L0 | 5.35791 | 183.959 | 183.959 | 79 / 32 | 0.00194 | 10.5458 | passed / bracketed |
| PCTM / L0 | 0.0295162 | 102.27 | 102.27 | 146 / 34 | 0.00241 | 23.565 | passed / bracketed |
| scaleTRIM / L2 | 6.42255 | 116.932 | 116.932 | 137 / 33 | — | — | failed / bracketed |
| Proposed: single TEP / L0 | 0.159632 | 88.574 | 88.574 | 171 / 32 | 0.002339 | 26.4073 | passed / bracketed |
| Proposed: selected regions / single mode | 0 | 124.471 | 124.471 | 149 / 37 | 0.002824 | 22.688 | passed / bracketed |
| Proposed: four lanes / L0 | 0 | 140.017 | 560.067 | 480 / 128 | 0.00843 | 15.0518 | passed / bracketed |
| Proposed: pipelined four lanes / L0 | 0 | 179.083 | 716.332 | 628 / 484 | 0.022751 | 31.7604 | passed / bracketed |

#### sint8

| Configuration | MAPE % | MHz | Ideal Mproducts/s | LUTs / FFs | Dynamic W | Dynamic pJ/product | Flow / search |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline / L5 | 0.56806 | 67.9071 | 67.9071 | 299 / 44 | — | — | failed / bracketed |
| AMPPS / L4 | 0.13659 | 83.654 | 83.654 | 202 / 45 | 0.002279 | 27.2432 | passed / bracketed |
| OPACT / L0 | 4.64913 | 134.409 | 134.409 | 130 / 54 | — | — | failed / bracketed |
| PCTM / L0 | 0.0869991 | 83.9349 | 83.9349 | 188 / 37 | 0.00238 | 28.3553 | passed / bracketed |
| scaleTRIM / L2 | 6.96796 | 86.4902 | 86.4902 | 180 / 32 | 0.001635 | 18.9039 | passed / bracketed |
| Proposed: single TEP / L0 | 0.120228 | 67.3673 | 67.3673 | 223 / 32 | 0.0024 | 35.6256 | passed / bracketed |
| Proposed: selected regions / single mode | 0 | 87.6732 | 87.6732 | 207 / 39 | 0.002547 | 29.0511 | passed / bracketed |
| Proposed: four lanes / L0 | 0 | 100.381 | 401.526 | 678 / 128 | 0.01112 | 27.6944 | passed / bracketed |
| Proposed: pipelined four lanes / L0 | 0 | 174.459 | 697.837 | 727 / 477 | — | — | failed / bracketed |

#### Q4.4

| Configuration | MAPE % | MHz | Ideal Mproducts/s | LUTs / FFs | Dynamic W | Dynamic pJ/product | Flow / search |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline / L5 | 1.3095 | 69.7545 | 69.7545 | 290 / 33 | — | — | failed / bracketed |
| AMPPS / L2 | 0.160267 | 83.9349 | 83.9349 | 195 / 28 | 0.001801 | 21.4571 | passed / bracketed |
| OPACT / L0 | 4.68585 | 130.514 | 130.514 | 95 / 28 | — | — | failed / bracketed |
| PCTM / L0 | 0.282684 | 80.7624 | 80.7624 | 183 / 37 | 0.002125 | 26.3118 | passed / bracketed |
| scaleTRIM / L2 | 6.97592 | 90.465 | 90.465 | 163 / 28 | — | — | failed / bracketed |
| Proposed: single TEP / L0 | 1.00285 | 67.1953 | 67.1953 | 228 / 32 | 0.002276 | 33.8714 | passed / bracketed |
| Proposed: selected regions / single mode | 0 | 76.1963 | 76.1963 | 209 / 40 | 0.002338 | 30.6839 | passed / bracketed |
| Proposed: four lanes / L0 | 0 | 82.85 | 331.4 | 677 / 135 | 0.009918 | 29.9276 | passed / bracketed |
| Proposed: pipelined four lanes / L0 | 0 | 176.741 | 706.964 | 771 / 461 | — | — | failed / bracketed |

#### FP8

| Configuration | MAPE % | MHz | Ideal Mproducts/s | LUTs / FFs | Dynamic W | Dynamic pJ/product | Flow / search |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline / L1 | 25.0443 | 150.966 | 150.966 | 42 / 24 | — | — | failed / bracketed |
| AMPPS / L0 | 52.5567 | 237.53 | 237.53 | 45 / 28 | — | — | failed / bracketed |
| OPACT / L3 | 51.2716 | 248.385 | 248.385 | 29 / 24 | 0.001468 | 5.91017 | passed / bracketed |
| PCTM / L2 | 51.2716 | 246.184 | 246.184 | 29 / 24 | 0.001477 | 5.99957 | passed / bracketed |
| scaleTRIM / L4 | 43.7296 | 114.443 | 114.443 | 94 / 25 | — | — | failed / bracketed |
| Proposed: single TEP / L0 | 23.1792 | 143.719 | 143.719 | 54 / 26 | — | — | failed / bracketed |
| Proposed: selected regions / single mode | 0 | 65.3937 | 65.3937 | 206 / 25 | — | — | failed / budget |
| Proposed: four lanes / L0 | 0 | 69.5604 | 278.242 | 766 / 98 | — | — | failed / bracketed |
| Proposed: pipelined four lanes / L0 | 0 | 96.5997 | 386.399 | 832 / 390 | — | — | failed / bracketed |

#### FP32

| Configuration | MAPE % | MHz | Ideal Mproducts/s | LUTs / FFs | Dynamic W | Dynamic pJ/product | Flow / search |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline / L4 | 4.57777e+06 | 81.7929 | 81.7929 | 310 / 100 | — | — | failed / bracketed |
| AMPPS / L0 | 4.44373e+06 | 67.0151 | 67.0151 | 806 / 111 | 0.019017 | 283.772 | passed / bracketed |
| OPACT / L5 | 4.44374e+06 | 38.9651 | 38.9651 | 609 / 105 | — | — | failed / budget |
| PCTM / L0 | 4.44373e+06 | — | — | — / — | — | — | failed / no passing result |
| scaleTRIM / L5 | 3.70168e+06 | 176.741 | 176.741 | 35 / 34 | — | — | failed / bracketed |
| Proposed: single TEP / L0 | 4.44373e+06 | 79.7448 | 79.7448 | 211 / 101 | 0.007731 | 96.9467 | passed / bracketed |
| Proposed: selected regions / single mode | 0.00955893 | 35.7782 | 35.7782 | 864 / 98 | — | — | failed / budget |
| Proposed: four lanes / L0 | 0.0256505 | 35.1173 | 140.469 | 3,020 / 384 | — | — | failed / budget |
| Proposed: pipelined four lanes / L0 | 0.0256505 | 60.9533 | 243.813 | 3,362 / 1,363 | — | — | failed / budget |

### Target: artix50t

#### uint8

| Configuration | MAPE % | MHz | Ideal Mproducts/s | LUTs / FFs | Dynamic W | Dynamic pJ/product | Flow / search |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline / L5 | 0.534206 | 84.488 | 84.488 | 238 / 32 | — | — | failed / bracketed |
| AMPPS / L4 | 0.102412 | 105.887 | 105.887 | 149 / 32 | 0.001955 | 18.463 | passed / bracketed |
| OPACT / L0 | 5.35791 | 183.959 | 183.959 | 79 / 32 | 0.00194 | 10.5458 | passed / bracketed |
| PCTM / L0 | 0.0295162 | 102.27 | 102.27 | 146 / 34 | 0.00241 | 23.565 | passed / bracketed |
| scaleTRIM / L2 | 6.42255 | 116.932 | 116.932 | 137 / 33 | — | — | failed / bracketed |
| Proposed: single TEP / L0 | 0.159632 | 88.574 | 88.574 | 171 / 32 | 0.002339 | 26.4073 | passed / bracketed |
| Proposed: selected regions / single mode | 0 | 124.471 | 124.471 | 149 / 37 | 0.002824 | 22.688 | passed / bracketed |
| Proposed: four lanes / L0 | 0 | 140.017 | 560.067 | 480 / 128 | 0.00843 | 15.0518 | passed / bracketed |
| Proposed: pipelined four lanes / L0 | 0 | 179.083 | 716.332 | 628 / 484 | 0.022751 | 31.7604 | passed / bracketed |

#### sint8

| Configuration | MAPE % | MHz | Ideal Mproducts/s | LUTs / FFs | Dynamic W | Dynamic pJ/product | Flow / search |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline / L5 | 0.56806 | 67.9071 | 67.9071 | 299 / 44 | — | — | failed / bracketed |
| AMPPS / L4 | 0.13659 | 83.654 | 83.654 | 202 / 45 | 0.002279 | 27.2432 | passed / bracketed |
| OPACT / L0 | 4.64913 | 134.409 | 134.409 | 130 / 54 | — | — | failed / bracketed |
| PCTM / L0 | 0.0869991 | 83.9349 | 83.9349 | 188 / 37 | 0.00238 | 28.3553 | passed / bracketed |
| scaleTRIM / L2 | 6.96796 | 86.4902 | 86.4902 | 180 / 32 | 0.001635 | 18.9039 | passed / bracketed |
| Proposed: single TEP / L0 | 0.120228 | 67.3673 | 67.3673 | 223 / 32 | 0.0024 | 35.6256 | passed / bracketed |
| Proposed: selected regions / single mode | 0 | 87.6732 | 87.6732 | 207 / 39 | 0.002547 | 29.0511 | passed / bracketed |
| Proposed: four lanes / L0 | 0 | 100.381 | 401.526 | 678 / 128 | 0.01112 | 27.6944 | passed / bracketed |
| Proposed: pipelined four lanes / L0 | 0 | 174.459 | 697.837 | 727 / 477 | — | — | failed / bracketed |

#### Q4.4

| Configuration | MAPE % | MHz | Ideal Mproducts/s | LUTs / FFs | Dynamic W | Dynamic pJ/product | Flow / search |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline / L5 | 1.3095 | 69.7545 | 69.7545 | 290 / 33 | — | — | failed / bracketed |
| AMPPS / L2 | 0.160267 | 83.9349 | 83.9349 | 195 / 28 | 0.001801 | 21.4571 | passed / bracketed |
| OPACT / L0 | 4.68585 | 130.514 | 130.514 | 95 / 28 | — | — | failed / bracketed |
| PCTM / L0 | 0.282684 | 80.7624 | 80.7624 | 183 / 37 | 0.002125 | 26.3118 | passed / bracketed |
| scaleTRIM / L2 | 6.97592 | 90.465 | 90.465 | 163 / 28 | — | — | failed / bracketed |
| Proposed: single TEP / L0 | 1.00285 | 67.1953 | 67.1953 | 228 / 32 | 0.002276 | 33.8714 | passed / bracketed |
| Proposed: selected regions / single mode | 0 | 76.1963 | 76.1963 | 209 / 40 | 0.002338 | 30.6839 | passed / bracketed |
| Proposed: four lanes / L0 | 0 | 82.85 | 331.4 | 677 / 135 | 0.009918 | 29.9276 | passed / bracketed |
| Proposed: pipelined four lanes / L0 | 0 | 176.741 | 706.964 | 771 / 461 | — | — | failed / bracketed |

#### FP8

| Configuration | MAPE % | MHz | Ideal Mproducts/s | LUTs / FFs | Dynamic W | Dynamic pJ/product | Flow / search |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline / L1 | 25.0443 | 150.966 | 150.966 | 42 / 24 | — | — | failed / bracketed |
| AMPPS / L0 | 52.5567 | 237.53 | 237.53 | 45 / 28 | — | — | failed / bracketed |
| OPACT / L3 | 51.2716 | 248.385 | 248.385 | 29 / 24 | 0.001468 | 5.91017 | passed / bracketed |
| PCTM / L2 | 51.2716 | 246.184 | 246.184 | 29 / 24 | 0.001477 | 5.99957 | passed / bracketed |
| scaleTRIM / L4 | 43.7296 | 114.443 | 114.443 | 94 / 25 | — | — | failed / bracketed |
| Proposed: single TEP / L0 | 23.1792 | 143.719 | 143.719 | 54 / 26 | — | — | failed / bracketed |
| Proposed: selected regions / single mode | 0 | 65.3937 | 65.3937 | 206 / 25 | — | — | failed / budget |
| Proposed: four lanes / L0 | 0 | 69.5604 | 278.242 | 766 / 98 | — | — | failed / bracketed |
| Proposed: pipelined four lanes / L0 | 0 | 96.5997 | 386.399 | 832 / 390 | — | — | failed / bracketed |

#### FP32

| Configuration | MAPE % | MHz | Ideal Mproducts/s | LUTs / FFs | Dynamic W | Dynamic pJ/product | Flow / search |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline / L4 | 4.57777e+06 | 81.7929 | 81.7929 | 310 / 100 | — | — | failed / bracketed |
| AMPPS / L0 | 4.44373e+06 | 67.0151 | 67.0151 | 806 / 111 | 0.019017 | 283.772 | passed / bracketed |
| OPACT / L5 | 4.44374e+06 | 38.9651 | 38.9651 | 609 / 105 | — | — | failed / budget |
| PCTM / L0 | 4.44373e+06 | — | — | — / — | — | — | failed / no passing result |
| scaleTRIM / L5 | 3.70168e+06 | 176.741 | 176.741 | 35 / 34 | — | — | failed / bracketed |
| Proposed: single TEP / L0 | 4.44373e+06 | 79.7448 | 79.7448 | 211 / 101 | 0.007731 | 96.9467 | passed / bracketed |
| Proposed: selected regions / single mode | 0.00955893 | 35.7782 | 35.7782 | 864 / 98 | — | — | failed / budget |
| Proposed: four lanes / L0 | 0.0256505 | 35.1173 | 140.469 | 3,020 / 384 | — | — | failed / budget |
| Proposed: pipelined four lanes / L0 | 0.0256505 | 60.9533 | 243.813 | 3,362 / 1,363 | — | — | failed / budget |

### Target: zcu106

#### uint8

| Configuration | MAPE % | MHz | Ideal Mproducts/s | LUTs / FFs | Dynamic W | Dynamic pJ/product | Flow / search |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline / L5 | 0.534206 | 322.373 | 322.373 | 222 / 32 | — | — | failed / bracketed |
| AMPPS / L4 | 0.102412 | 383.142 | 383.142 | 155 / 32 | 0.0043571 | 11.372 | passed / bracketed |
| OPACT / L0 | 5.35791 | 628.931 | 628.931 | 79 / 32 | 0.0038284 | 6.08716 | passed / bracketed |
| PCTM / L0 | 0.0295162 | 383.142 | 383.142 | 145 / 38 | 0.005865 | 15.3077 | passed / bracketed |
| scaleTRIM / L2 | 6.42255 | 399.361 | 399.361 | 144 / 32 | — | — | failed / bracketed |
| Proposed: single TEP / L0 | 0.159632 | 318.878 | 318.878 | 196 / 32 | — | — | failed / bracketed |
| Proposed: selected regions / single mode | 0 | 457.038 | 457.038 | 135 / 55 | 0.0080172 | 17.5416 | passed / bracketed |
| Proposed: four lanes / L0 | 0 | 464.684 | 1,858.74 | 483 / 134 | 0.0185359 | 9.97234 | passed / bracketed |
| Proposed: pipelined four lanes / L0 | 0 | 566.251 | 2,265.01 | 632 / 472 | 0.0386614 | 17.069 | passed / bracketed |

#### sint8

| Configuration | MAPE % | MHz | Ideal Mproducts/s | LUTs / FFs | Dynamic W | Dynamic pJ/product | Flow / search |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline / L5 | 0.56806 | 260.417 | 260.417 | 269 / 32 | — | — | failed / bracketed |
| AMPPS / L4 | 0.13659 | 301.932 | 301.932 | 198 / 32 | 0.004794 | 15.8777 | passed / bracketed |
| OPACT / L0 | 4.64913 | 488.759 | 488.759 | 119 / 48 | — | — | failed / bracketed |
| PCTM / L0 | 0.0869991 | 311.721 | 311.721 | 173 / 32 | 0.0060384 | 19.3712 | passed / bracketed |
| scaleTRIM / L2 | 6.96796 | 318.878 | 318.878 | 200 / 33 | 0.00382585 | 11.9979 | passed / bracketed |
| Proposed: single TEP / L0 | 0.120228 | 255.754 | 255.754 | 241 / 32 | — | — | failed / bracketed |
| Proposed: selected regions / single mode | 0 | 350.14 | 350.14 | 179 / 32 | 0.00739925 | 21.1323 | passed / bracketed |
| Proposed: four lanes / L0 | 0 | 363.636 | 1,454.55 | 641 / 128 | — | — | failed / bracketed |
| Proposed: pipelined four lanes / L0 | 0 | 589.623 | 2,358.49 | 720 / 473 | 0.0432293 | 18.3292 | passed / bracketed |

#### Q4.4

| Configuration | MAPE % | MHz | Ideal Mproducts/s | LUTs / FFs | Dynamic W | Dynamic pJ/product | Flow / search |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline / L5 | 1.3095 | 255.754 | 255.754 | 268 / 28 | — | — | failed / bracketed |
| AMPPS / L2 | 0.160267 | 286.697 | 286.697 | 195 / 28 | 0.00423215 | 14.7617 | passed / bracketed |
| OPACT / L0 | 4.68585 | 450.045 | 450.045 | 95 / 28 | — | — | failed / bracketed |
| PCTM / L0 | 0.282684 | 318.878 | 318.878 | 186 / 32 | — | — | failed / bracketed |
| scaleTRIM / L2 | 6.97592 | 326.158 | 326.158 | 184 / 37 | — | — | failed / bracketed |
| Proposed: single TEP / L0 | 1.00285 | 249.004 | 249.004 | 236 / 28 | — | — | failed / bracketed |
| Proposed: selected regions / single mode | 0 | 337.838 | 337.838 | 182 / 30 | 0.0078234 | 23.1573 | passed / bracketed |
| Proposed: four lanes / L0 | 0 | 368.46 | 1,473.84 | 653 / 120 | — | — | failed / bracketed |
| Proposed: pipelined four lanes / L0 | 0 | 578.035 | 2,312.14 | 777 / 457 | 0.0461457 | 19.958 | passed / bracketed |

#### FP8

| Configuration | MAPE % | MHz | Ideal Mproducts/s | LUTs / FFs | Dynamic W | Dynamic pJ/product | Flow / search |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline / L1 | 25.0443 | 602.41 | 602.41 | 43 / 30 | — | — | failed / bracketed |
| AMPPS / L0 | 52.5567 | 725.689 | 725.689 | 41 / 24 | — | — | failed / bracketed |
| OPACT / L3 | 51.2716 | 856.164 | 856.164 | 29 / 24 | 0.00234685 | 2.74112 | passed / bracketed |
| PCTM / L2 | 51.2716 | 830.565 | 830.565 | 29 / 24 | 0.00234175 | 2.81947 | passed / bracketed |
| scaleTRIM / L4 | 43.7296 | 388.5 | 388.5 | 117 / 28 | — | — | failed / bracketed |
| Proposed: single TEP / L0 | 23.1792 | 566.251 | 566.251 | 56 / 25 | — | — | failed / bracketed |
| Proposed: selected regions / single mode | 0 | 267.809 | 267.809 | 208 / 26 | — | — | failed / bracketed |
| Proposed: four lanes / L0 | 0 | 246.914 | 987.654 | 752 / 100 | — | — | failed / bracketed |
| Proposed: pipelined four lanes / L0 | 0 | 346.021 | 1,384.08 | 814 / 390 | — | — | failed / bracketed |

#### FP32

| Configuration | MAPE % | MHz | Ideal Mproducts/s | LUTs / FFs | Dynamic W | Dynamic pJ/product | Flow / search |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Baseline / L4 | 4.57777e+06 | 275.634 | 275.634 | 318 / 96 | — | — | failed / bracketed |
| AMPPS / L0 | 4.44373e+06 | 234.632 | 234.632 | 811 / 96 | 0.0468614 | 199.723 | passed / bracketed |
| OPACT / L5 | 4.44374e+06 | 135.465 | 135.465 | 644 / 96 | 0.0354051 | 261.36 | passed / bracketed |
| PCTM / L0 | 4.44373e+06 | 28.093 | 28.093 | 847 / 96 | 0.0188351 | 670.456 | passed / budget |
| scaleTRIM / L5 | 3.70168e+06 | 744.048 | 744.048 | 31 / 34 | — | — | failed / bracketed |
| Proposed: single TEP / L0 | 4.44373e+06 | 281.057 | 281.057 | 257 / 100 | 0.0224476 | 79.8687 | passed / bracketed |
| Proposed: selected regions / single mode | 0.00955893 | 122.339 | 122.339 | 772 / 98 | — | — | failed / bracketed |
| Proposed: four lanes / L0 | 0.0256505 | 119.76 | 479.042 | 2,931 / 384 | — | — | failed / bracketed |
| Proposed: pipelined four lanes / L0 | 0.0256505 | 207.297 | 829.187 | 3,276 / 1,429 | — | — | failed / bracketed |

## 5. Best results subject to an explicit accuracy requirement

The following considers **every tested level**, not only the accuracy-first level. Each winning cell shows the actual family/level, metric and its rounded MAPE. These are separate choices, not a single design with all winning metrics. Thresholds of 0%, 0.1% and 1% are illustrative acceptance budgets, not application requirements or worst-case-error guarantees. MAPE alone does not bound individual outliers, exceptional behavior or bit mismatches.

Within a target/format/budget: minimize total LUTs, maximize ideal Mproducts/s, maximize Mproducts/s per LUT, or minimize accepted dynamic pJ/product. A missing energy winner means no qualifying accepted power measurement, not that the designs consume no energy.

### artix35t

#### Rounded MAPE ≤ 0%

| Format | Fewest LUTs | Highest ideal Mproducts/s | Highest Mproducts/s per LUT | Lowest accepted pJ/product |
| --- | --- | --- | --- | --- |
| uint8 | Proposed: selected regions / single mode: 149; error 0% | Proposed: pipelined four lanes / L0: 716.332; error 0% | Proposed: four lanes / L0: 1.16681; error 0% | Proposed: four lanes / L0: 15.0518; error 0% |
| sint8 | Proposed: selected regions / single mode: 207; error 0% | Proposed: pipelined four lanes / L0: 697.837; error 0% | Proposed: pipelined four lanes / L0: 0.959885; error 0% | Proposed: four lanes / L0: 27.6944; error 0% |
| Q4.4 | Proposed: selected regions / single mode: 209; error 0% | Proposed: pipelined four lanes / L0: 706.964; error 0% | Proposed: pipelined four lanes / L0: 0.916944; error 0% | Proposed: four lanes / L0: 29.9276; error 0% |
| FP8 | Proposed: selected regions / single mode: 206; error 0% | Proposed: pipelined four lanes / L0: 386.399; error 0% | Proposed: pipelined four lanes / L0: 0.464422; error 0% | Unavailable |
| FP32 | Unavailable | Unavailable | Unavailable | Unavailable |

#### Rounded MAPE ≤ 0.1%

| Format | Fewest LUTs | Highest ideal Mproducts/s | Highest Mproducts/s per LUT | Lowest accepted pJ/product |
| --- | --- | --- | --- | --- |
| uint8 | PCTM / L0: 146; error 0.0295162% | Proposed: pipelined four lanes / L0: 716.332; error 0% | Proposed: four lanes / L0: 1.16681; error 0% | Proposed: four lanes / L0: 15.0518; error 0% |
| sint8 | PCTM / L0: 188; error 0.0869991% | Proposed: pipelined four lanes / L0: 697.837; error 0% | Proposed: pipelined four lanes / L0: 0.959885; error 0% | Proposed: four lanes / L0: 27.6944; error 0% |
| Q4.4 | Proposed: selected regions / single mode: 209; error 0% | Proposed: pipelined four lanes / L0: 706.964; error 0% | Proposed: pipelined four lanes / L0: 0.916944; error 0% | Proposed: four lanes / L0: 29.9276; error 0% |
| FP8 | Proposed: selected regions / single mode: 206; error 0% | Proposed: pipelined four lanes / L0: 386.399; error 0% | Proposed: pipelined four lanes / L0: 0.464422; error 0% | Unavailable |
| FP32 | Proposed: selected regions / single mode: 864; error 0.00955893% | Proposed: pipelined four lanes / L0: 243.813; error 0.0256505% | Proposed: pipelined four lanes / L0: 0.0725203; error 0.0256505% | Unavailable |

#### Rounded MAPE ≤ 1%

| Format | Fewest LUTs | Highest ideal Mproducts/s | Highest Mproducts/s per LUT | Lowest accepted pJ/product |
| --- | --- | --- | --- | --- |
| uint8 | AMPPS / L1: 139; error 0.272961% | Proposed: pipelined four lanes / L0: 716.332; error 0% | Proposed: four lanes / L0: 1.16681; error 0% | Proposed: four lanes / L0: 15.0518; error 0% |
| sint8 | AMPPS / L1: 177; error 0.632201% | Proposed: pipelined four lanes / L0: 697.837; error 0% | Proposed: pipelined four lanes / L0: 0.959885; error 0% | AMPPS / L4: 27.2432; error 0.13659% |
| Q4.4 | AMPPS / L1: 178; error 0.33239% | Proposed: pipelined four lanes / L0: 706.964; error 0% | Proposed: pipelined four lanes / L0: 0.916944; error 0% | AMPPS / L2: 21.4571; error 0.160267% |
| FP8 | Proposed: selected regions / single mode: 206; error 0% | Proposed: pipelined four lanes / L0: 386.399; error 0% | Proposed: pipelined four lanes / L0: 0.464422; error 0% | Unavailable |
| FP32 | Proposed: selected regions / single mode: 864; error 0.00955893% | Proposed: pipelined four lanes / L0: 243.813; error 0.0256505% | Proposed: pipelined four lanes / L0: 0.0725203; error 0.0256505% | Unavailable |

### artix50t

#### Rounded MAPE ≤ 0%

| Format | Fewest LUTs | Highest ideal Mproducts/s | Highest Mproducts/s per LUT | Lowest accepted pJ/product |
| --- | --- | --- | --- | --- |
| uint8 | Proposed: selected regions / single mode: 149; error 0% | Proposed: pipelined four lanes / L0: 716.332; error 0% | Proposed: four lanes / L0: 1.16681; error 0% | Proposed: four lanes / L0: 15.0518; error 0% |
| sint8 | Proposed: selected regions / single mode: 207; error 0% | Proposed: pipelined four lanes / L0: 697.837; error 0% | Proposed: pipelined four lanes / L0: 0.959885; error 0% | Proposed: four lanes / L0: 27.6944; error 0% |
| Q4.4 | Proposed: selected regions / single mode: 209; error 0% | Proposed: pipelined four lanes / L0: 706.964; error 0% | Proposed: pipelined four lanes / L0: 0.916944; error 0% | Proposed: four lanes / L0: 29.9276; error 0% |
| FP8 | Proposed: selected regions / single mode: 206; error 0% | Proposed: pipelined four lanes / L0: 386.399; error 0% | Proposed: pipelined four lanes / L0: 0.464422; error 0% | Unavailable |
| FP32 | Unavailable | Unavailable | Unavailable | Unavailable |

#### Rounded MAPE ≤ 0.1%

| Format | Fewest LUTs | Highest ideal Mproducts/s | Highest Mproducts/s per LUT | Lowest accepted pJ/product |
| --- | --- | --- | --- | --- |
| uint8 | PCTM / L0: 146; error 0.0295162% | Proposed: pipelined four lanes / L0: 716.332; error 0% | Proposed: four lanes / L0: 1.16681; error 0% | Proposed: four lanes / L0: 15.0518; error 0% |
| sint8 | PCTM / L0: 188; error 0.0869991% | Proposed: pipelined four lanes / L0: 697.837; error 0% | Proposed: pipelined four lanes / L0: 0.959885; error 0% | Proposed: four lanes / L0: 27.6944; error 0% |
| Q4.4 | Proposed: selected regions / single mode: 209; error 0% | Proposed: pipelined four lanes / L0: 706.964; error 0% | Proposed: pipelined four lanes / L0: 0.916944; error 0% | Proposed: four lanes / L0: 29.9276; error 0% |
| FP8 | Proposed: selected regions / single mode: 206; error 0% | Proposed: pipelined four lanes / L0: 386.399; error 0% | Proposed: pipelined four lanes / L0: 0.464422; error 0% | Unavailable |
| FP32 | Proposed: selected regions / single mode: 864; error 0.00955893% | Proposed: pipelined four lanes / L0: 243.813; error 0.0256505% | Proposed: pipelined four lanes / L0: 0.0725203; error 0.0256505% | Unavailable |

#### Rounded MAPE ≤ 1%

| Format | Fewest LUTs | Highest ideal Mproducts/s | Highest Mproducts/s per LUT | Lowest accepted pJ/product |
| --- | --- | --- | --- | --- |
| uint8 | AMPPS / L1: 139; error 0.272961% | Proposed: pipelined four lanes / L0: 716.332; error 0% | Proposed: four lanes / L0: 1.16681; error 0% | Proposed: four lanes / L0: 15.0518; error 0% |
| sint8 | AMPPS / L1: 177; error 0.632201% | Proposed: pipelined four lanes / L0: 697.837; error 0% | Proposed: pipelined four lanes / L0: 0.959885; error 0% | AMPPS / L4: 27.2432; error 0.13659% |
| Q4.4 | AMPPS / L1: 178; error 0.33239% | Proposed: pipelined four lanes / L0: 706.964; error 0% | Proposed: pipelined four lanes / L0: 0.916944; error 0% | AMPPS / L2: 21.4571; error 0.160267% |
| FP8 | Proposed: selected regions / single mode: 206; error 0% | Proposed: pipelined four lanes / L0: 386.399; error 0% | Proposed: pipelined four lanes / L0: 0.464422; error 0% | Unavailable |
| FP32 | Proposed: selected regions / single mode: 864; error 0.00955893% | Proposed: pipelined four lanes / L0: 243.813; error 0.0256505% | Proposed: pipelined four lanes / L0: 0.0725203; error 0.0256505% | Unavailable |

### zcu106

#### Rounded MAPE ≤ 0%

| Format | Fewest LUTs | Highest ideal Mproducts/s | Highest Mproducts/s per LUT | Lowest accepted pJ/product |
| --- | --- | --- | --- | --- |
| uint8 | Proposed: selected regions / single mode: 135; error 0% | Proposed: pipelined four lanes / L0: 2,265.01; error 0% | Proposed: four lanes / L0: 3.84831; error 0% | Proposed: four lanes / L0: 9.97234; error 0% |
| sint8 | Proposed: selected regions / single mode: 179; error 0% | Proposed: pipelined four lanes / L0: 2,358.49; error 0% | Proposed: pipelined four lanes / L0: 3.27568; error 0% | Proposed: pipelined four lanes / L0: 18.3292; error 0% |
| Q4.4 | Proposed: selected regions / single mode: 182; error 0% | Proposed: pipelined four lanes / L0: 2,312.14; error 0% | Proposed: pipelined four lanes / L0: 2.97573; error 0% | Proposed: pipelined four lanes / L0: 19.958; error 0% |
| FP8 | Proposed: selected regions / single mode: 208; error 0% | Proposed: pipelined four lanes / L0: 1,384.08; error 0% | Proposed: pipelined four lanes / L0: 1.70035; error 0% | Unavailable |
| FP32 | Unavailable | Unavailable | Unavailable | Unavailable |

#### Rounded MAPE ≤ 0.1%

| Format | Fewest LUTs | Highest ideal Mproducts/s | Highest Mproducts/s per LUT | Lowest accepted pJ/product |
| --- | --- | --- | --- | --- |
| uint8 | Proposed: selected regions / single mode: 135; error 0% | Proposed: pipelined four lanes / L0: 2,265.01; error 0% | Proposed: four lanes / L0: 3.84831; error 0% | Proposed: four lanes / L0: 9.97234; error 0% |
| sint8 | PCTM / L0: 173; error 0.0869991% | Proposed: pipelined four lanes / L0: 2,358.49; error 0% | Proposed: pipelined four lanes / L0: 3.27568; error 0% | Proposed: pipelined four lanes / L0: 18.3292; error 0% |
| Q4.4 | Proposed: selected regions / single mode: 182; error 0% | Proposed: pipelined four lanes / L0: 2,312.14; error 0% | Proposed: pipelined four lanes / L0: 2.97573; error 0% | Proposed: pipelined four lanes / L0: 19.958; error 0% |
| FP8 | Proposed: selected regions / single mode: 208; error 0% | Proposed: pipelined four lanes / L0: 1,384.08; error 0% | Proposed: pipelined four lanes / L0: 1.70035; error 0% | Unavailable |
| FP32 | Proposed: selected regions / single mode: 772; error 0.00955893% | Proposed: pipelined four lanes / L0: 829.187; error 0.0256505% | Proposed: pipelined four lanes / L0: 0.25311; error 0.0256505% | Unavailable |

#### Rounded MAPE ≤ 1%

| Format | Fewest LUTs | Highest ideal Mproducts/s | Highest Mproducts/s per LUT | Lowest accepted pJ/product |
| --- | --- | --- | --- | --- |
| uint8 | Proposed: selected regions / single mode: 135; error 0% | Proposed: pipelined four lanes / L0: 2,265.01; error 0% | Proposed: four lanes / L0: 3.84831; error 0% | Proposed: four lanes / L0: 9.97234; error 0% |
| sint8 | PCTM / L0: 173; error 0.0869991% | Proposed: pipelined four lanes / L0: 2,358.49; error 0% | Proposed: pipelined four lanes / L0: 3.27568; error 0% | AMPPS / L2: 14.2148; error 0.397682% |
| Q4.4 | Proposed: selected regions / single mode: 182; error 0% | Proposed: pipelined four lanes / L0: 2,312.14; error 0% | Proposed: pipelined four lanes / L0: 2.97573; error 0% | AMPPS / L2: 14.7617; error 0.160267% |
| FP8 | Proposed: selected regions / single mode: 208; error 0% | Proposed: pipelined four lanes / L0: 1,384.08; error 0% | Proposed: pipelined four lanes / L0: 1.70035; error 0% | Unavailable |
| FP32 | Proposed: selected regions / single mode: 772; error 0.00955893% | Proposed: pipelined four lanes / L0: 829.187; error 0.0256505% | Proposed: pipelined four lanes / L0: 0.25311; error 0.0256505% | Unavailable |

## 6. Independent best-metric configurations within each family

This appendix answers which level to use when the objective is purely speed, LUT count or accepted energy. It imposes **no accuracy threshold**, so inspect the attached MAPE before using a winner. In particular, a fast legacy FP32 result with millions of percent error is not a useful accuracy-preserving replacement. All actual chosen rows are retained in the selection CSV.

### artix35t

| Format | Family | Minimum LUTs / level / error | Maximum Mproducts/s / level / error | Minimum pJ/product / level / error |
| --- | --- | --- | --- | --- |
| uint8 | Baseline | Baseline / L0: 96; error 3.30507% | Baseline / L0: 129.87; error 3.30507% | Baseline / L0: 13.86; error 3.30507% |
| uint8 | AMPPS | AMPPS / L1: 139; error 0.272961% | AMPPS / L0: 131.165; error 0.410688% | AMPPS / L1: 17.3182; error 0.272961% |
| uint8 | OPACT | OPACT / L5: 29; error 15.4905% | OPACT / L3: 246.184; error 8.3159% | OPACT / L5: 6.76323; error 15.4905% |
| uint8 | PCTM | PCTM / L4: 29; error 15.4905% | PCTM / L2: 246.184; error 7.19147% | PCTM / L4: 6.77135; error 15.4905% |
| uint8 | scaleTRIM | scaleTRIM / L5: 95; error 114.163% | scaleTRIM / L5: 150.966; error 114.163% | scaleTRIM / L5: 7.29965; error 114.163% |
| uint8 | Proposed: single TEP | Proposed: single TEP / L0: 171; error 0.159632% | Proposed: single TEP / L0: 88.574; error 0.159632% | Proposed: single TEP / L0: 26.4073; error 0.159632% |
| uint8 | Proposed: selected regions | Proposed: selected regions / single mode: 149; error 0% | Proposed: selected regions / single mode: 124.471; error 0% | Proposed: selected regions / single mode: 22.688; error 0% |
| uint8 | Proposed: four lanes | Proposed: four lanes / L0: 480; error 0% | Proposed: four lanes / L0: 560.067; error 0% | Proposed: four lanes / L0: 15.0518; error 0% |
| uint8 | Proposed: pipelined four lanes | Proposed: pipelined four lanes / L0: 628; error 0% | Proposed: pipelined four lanes / L0: 716.332; error 0% | Proposed: pipelined four lanes / L0: 31.7604; error 0% |
| sint8 | Baseline | Baseline / L0: 163; error 3.49521% | Baseline / L0: 96.9744; error 3.49521% | Baseline / L0: 24.1816; error 3.49521% |
| sint8 | AMPPS | AMPPS / L0: 175; error 1.0818% | AMPPS / L0: 96.9744; error 1.0818% | AMPPS / L4: 27.2432; error 0.13659% |
| sint8 | OPACT | OPACT / L5: 78; error 14.4968% | OPACT / L4: 205.002; error 14.4968% | Unavailable |
| sint8 | PCTM | PCTM / L4: 73; error 14.4968% | PCTM / L3: 205.002; error 14.4968% | PCTM / L0: 28.3553; error 0.0869991% |
| sint8 | scaleTRIM | scaleTRIM / L5: 147; error 133.058% | scaleTRIM / L5: 106.315; error 133.058% | scaleTRIM / L5: 10.3842; error 133.058% |
| sint8 | Proposed: single TEP | Proposed: single TEP / L0: 223; error 0.120228% | Proposed: single TEP / L0: 67.3673; error 0.120228% | Proposed: single TEP / L0: 35.6256; error 0.120228% |
| sint8 | Proposed: selected regions | Proposed: selected regions / single mode: 207; error 0% | Proposed: selected regions / single mode: 87.6732; error 0% | Proposed: selected regions / single mode: 29.0511; error 0% |
| sint8 | Proposed: four lanes | Proposed: four lanes / L0: 678; error 0% | Proposed: four lanes / L0: 401.526; error 0% | Proposed: four lanes / L0: 27.6944; error 0% |
| sint8 | Proposed: pipelined four lanes | Proposed: pipelined four lanes / L0: 727; error 0% | Proposed: pipelined four lanes / L0: 697.837; error 0% | Unavailable |
| Q4.4 | Baseline | Baseline / L0: 160; error 3.90325% | Baseline / L0: 97.3331; error 3.90325% | Baseline / L0: 22.911; error 3.90325% |
| Q4.4 | AMPPS | AMPPS / L1: 178; error 0.33239% | AMPPS / L0: 91.4244; error 1.33956% | AMPPS / L2: 21.4571; error 0.160267% |
| Q4.4 | OPACT | OPACT / L4: 56; error 14.5046% | OPACT / L5: 243.902; error 14.5046% | Unavailable |
| Q4.4 | PCTM | PCTM / L4: 69; error 14.5046% | PCTM / L3: 174.459; error 14.5046% | PCTM / L0: 26.3118; error 0.282684% |
| Q4.4 | scaleTRIM | scaleTRIM / L5: 136; error 132.909% | scaleTRIM / L5: 117.426; error 132.909% | Unavailable |
| Q4.4 | Proposed: single TEP | Proposed: single TEP / L0: 228; error 1.00285% | Proposed: single TEP / L0: 67.1953; error 1.00285% | Proposed: single TEP / L0: 33.8714; error 1.00285% |
| Q4.4 | Proposed: selected regions | Proposed: selected regions / single mode: 209; error 0% | Proposed: selected regions / single mode: 76.1963; error 0% | Proposed: selected regions / single mode: 30.6839; error 0% |
| Q4.4 | Proposed: four lanes | Proposed: four lanes / L0: 677; error 0% | Proposed: four lanes / L0: 331.4; error 0% | Proposed: four lanes / L0: 29.9276; error 0% |
| Q4.4 | Proposed: pipelined four lanes | Proposed: pipelined four lanes / L0: 771; error 0% | Proposed: pipelined four lanes / L0: 706.964; error 0% | Unavailable |
| FP8 | Baseline | Baseline / L0: 36; error 26.4367% | Baseline / L0: 180.31; error 26.4367% | Unavailable |
| FP8 | AMPPS | AMPPS / L0: 45; error 52.5567% | AMPPS / L0: 237.53; error 52.5567% | Unavailable |
| FP8 | OPACT | OPACT / L3: 29; error 51.2716% | OPACT / L2: 250.752; error 52.3044% | OPACT / L3: 5.91017; error 51.2716% |
| FP8 | PCTM | PCTM / L2: 29; error 51.2716% | PCTM / L0: 250.752; error 52.5567% | PCTM / L2: 5.99957; error 51.2716% |
| FP8 | scaleTRIM | scaleTRIM / L5: 89; error 53.6766% | scaleTRIM / L5: 132.45; error 53.6766% | Unavailable |
| FP8 | Proposed: single TEP | Proposed: single TEP / L0: 54; error 23.1792% | Proposed: single TEP / L0: 143.719; error 23.1792% | Unavailable |
| FP8 | Proposed: selected regions | Proposed: selected regions / single mode: 206; error 0% | Proposed: selected regions / single mode: 65.3937; error 0% | Unavailable |
| FP8 | Proposed: four lanes | Proposed: four lanes / L0: 766; error 0% | Proposed: four lanes / L0: 278.242; error 0% | Unavailable |
| FP8 | Proposed: pipelined four lanes | Proposed: pipelined four lanes / L0: 832; error 0% | Proposed: pipelined four lanes / L0: 386.399; error 0% | Unavailable |
| FP32 | Baseline | Baseline / L0: 104; error 4.60744e+06% | Baseline / L0: 126.231; error 4.60744e+06% | Baseline / L0: 54.0043; error 4.60744e+06% |
| FP32 | AMPPS | AMPPS / L0: 806; error 4.44373e+06% | AMPPS / L0: 67.0151; error 4.44373e+06% | AMPPS / L0: 283.772; error 4.44373e+06% |
| FP32 | OPACT | OPACT / L5: 609; error 4.44374e+06% | OPACT / L5: 38.9651; error 4.44374e+06% | Unavailable |
| FP32 | PCTM | PCTM / L3: 391; error 4.5747e+06% | PCTM / L3: 16.2075; error 4.5747e+06% | PCTM / L3: 349.284; error 4.5747e+06% |
| FP32 | scaleTRIM | scaleTRIM / L5: 35; error 3.70168e+06% | scaleTRIM / L5: 176.741; error 3.70168e+06% | Unavailable |
| FP32 | Proposed: single TEP | Proposed: single TEP / L0: 211; error 4.44373e+06% | Proposed: single TEP / L0: 79.7448; error 4.44373e+06% | Proposed: single TEP / L0: 96.9467; error 4.44373e+06% |
| FP32 | Proposed: selected regions | Proposed: selected regions / single mode: 864; error 0.00955893% | Proposed: selected regions / single mode: 35.7782; error 0.00955893% | Unavailable |
| FP32 | Proposed: four lanes | Proposed: four lanes / L0: 3,020; error 0.0256505% | Proposed: four lanes / L0: 140.469; error 0.0256505% | Unavailable |
| FP32 | Proposed: pipelined four lanes | Proposed: pipelined four lanes / L0: 3,362; error 0.0256505% | Proposed: pipelined four lanes / L0: 243.813; error 0.0256505% | Unavailable |

### artix50t

| Format | Family | Minimum LUTs / level / error | Maximum Mproducts/s / level / error | Minimum pJ/product / level / error |
| --- | --- | --- | --- | --- |
| uint8 | Baseline | Baseline / L0: 96; error 3.30507% | Baseline / L0: 129.87; error 3.30507% | Baseline / L0: 13.86; error 3.30507% |
| uint8 | AMPPS | AMPPS / L1: 139; error 0.272961% | AMPPS / L0: 131.165; error 0.410688% | AMPPS / L1: 17.3182; error 0.272961% |
| uint8 | OPACT | OPACT / L5: 29; error 15.4905% | OPACT / L3: 246.184; error 8.3159% | OPACT / L5: 6.76323; error 15.4905% |
| uint8 | PCTM | PCTM / L4: 29; error 15.4905% | PCTM / L2: 246.184; error 7.19147% | PCTM / L4: 6.77135; error 15.4905% |
| uint8 | scaleTRIM | scaleTRIM / L5: 95; error 114.163% | scaleTRIM / L5: 150.966; error 114.163% | scaleTRIM / L5: 7.29965; error 114.163% |
| uint8 | Proposed: single TEP | Proposed: single TEP / L0: 171; error 0.159632% | Proposed: single TEP / L0: 88.574; error 0.159632% | Proposed: single TEP / L0: 26.4073; error 0.159632% |
| uint8 | Proposed: selected regions | Proposed: selected regions / single mode: 149; error 0% | Proposed: selected regions / single mode: 124.471; error 0% | Proposed: selected regions / single mode: 22.688; error 0% |
| uint8 | Proposed: four lanes | Proposed: four lanes / L0: 480; error 0% | Proposed: four lanes / L0: 560.067; error 0% | Proposed: four lanes / L0: 15.0518; error 0% |
| uint8 | Proposed: pipelined four lanes | Proposed: pipelined four lanes / L0: 628; error 0% | Proposed: pipelined four lanes / L0: 716.332; error 0% | Proposed: pipelined four lanes / L0: 31.7604; error 0% |
| sint8 | Baseline | Baseline / L0: 163; error 3.49521% | Baseline / L0: 96.9744; error 3.49521% | Baseline / L0: 24.1816; error 3.49521% |
| sint8 | AMPPS | AMPPS / L0: 175; error 1.0818% | AMPPS / L0: 96.9744; error 1.0818% | AMPPS / L4: 27.2432; error 0.13659% |
| sint8 | OPACT | OPACT / L5: 78; error 14.4968% | OPACT / L4: 205.002; error 14.4968% | Unavailable |
| sint8 | PCTM | PCTM / L4: 73; error 14.4968% | PCTM / L3: 205.002; error 14.4968% | PCTM / L0: 28.3553; error 0.0869991% |
| sint8 | scaleTRIM | scaleTRIM / L5: 147; error 133.058% | scaleTRIM / L5: 106.315; error 133.058% | scaleTRIM / L5: 10.3842; error 133.058% |
| sint8 | Proposed: single TEP | Proposed: single TEP / L0: 223; error 0.120228% | Proposed: single TEP / L0: 67.3673; error 0.120228% | Proposed: single TEP / L0: 35.6256; error 0.120228% |
| sint8 | Proposed: selected regions | Proposed: selected regions / single mode: 207; error 0% | Proposed: selected regions / single mode: 87.6732; error 0% | Proposed: selected regions / single mode: 29.0511; error 0% |
| sint8 | Proposed: four lanes | Proposed: four lanes / L0: 678; error 0% | Proposed: four lanes / L0: 401.526; error 0% | Proposed: four lanes / L0: 27.6944; error 0% |
| sint8 | Proposed: pipelined four lanes | Proposed: pipelined four lanes / L0: 727; error 0% | Proposed: pipelined four lanes / L0: 697.837; error 0% | Unavailable |
| Q4.4 | Baseline | Baseline / L0: 160; error 3.90325% | Baseline / L0: 97.3331; error 3.90325% | Baseline / L0: 22.911; error 3.90325% |
| Q4.4 | AMPPS | AMPPS / L1: 178; error 0.33239% | AMPPS / L0: 91.4244; error 1.33956% | AMPPS / L2: 21.4571; error 0.160267% |
| Q4.4 | OPACT | OPACT / L4: 56; error 14.5046% | OPACT / L5: 243.902; error 14.5046% | Unavailable |
| Q4.4 | PCTM | PCTM / L4: 69; error 14.5046% | PCTM / L3: 174.459; error 14.5046% | PCTM / L0: 26.3118; error 0.282684% |
| Q4.4 | scaleTRIM | scaleTRIM / L5: 136; error 132.909% | scaleTRIM / L5: 117.426; error 132.909% | Unavailable |
| Q4.4 | Proposed: single TEP | Proposed: single TEP / L0: 228; error 1.00285% | Proposed: single TEP / L0: 67.1953; error 1.00285% | Proposed: single TEP / L0: 33.8714; error 1.00285% |
| Q4.4 | Proposed: selected regions | Proposed: selected regions / single mode: 209; error 0% | Proposed: selected regions / single mode: 76.1963; error 0% | Proposed: selected regions / single mode: 30.6839; error 0% |
| Q4.4 | Proposed: four lanes | Proposed: four lanes / L0: 677; error 0% | Proposed: four lanes / L0: 331.4; error 0% | Proposed: four lanes / L0: 29.9276; error 0% |
| Q4.4 | Proposed: pipelined four lanes | Proposed: pipelined four lanes / L0: 771; error 0% | Proposed: pipelined four lanes / L0: 706.964; error 0% | Unavailable |
| FP8 | Baseline | Baseline / L0: 36; error 26.4367% | Baseline / L0: 180.31; error 26.4367% | Unavailable |
| FP8 | AMPPS | AMPPS / L0: 45; error 52.5567% | AMPPS / L0: 237.53; error 52.5567% | Unavailable |
| FP8 | OPACT | OPACT / L3: 29; error 51.2716% | OPACT / L2: 250.752; error 52.3044% | OPACT / L3: 5.91017; error 51.2716% |
| FP8 | PCTM | PCTM / L2: 29; error 51.2716% | PCTM / L0: 250.752; error 52.5567% | PCTM / L2: 5.99957; error 51.2716% |
| FP8 | scaleTRIM | scaleTRIM / L5: 89; error 53.6766% | scaleTRIM / L5: 132.45; error 53.6766% | Unavailable |
| FP8 | Proposed: single TEP | Proposed: single TEP / L0: 54; error 23.1792% | Proposed: single TEP / L0: 143.719; error 23.1792% | Unavailable |
| FP8 | Proposed: selected regions | Proposed: selected regions / single mode: 206; error 0% | Proposed: selected regions / single mode: 65.3937; error 0% | Unavailable |
| FP8 | Proposed: four lanes | Proposed: four lanes / L0: 766; error 0% | Proposed: four lanes / L0: 278.242; error 0% | Unavailable |
| FP8 | Proposed: pipelined four lanes | Proposed: pipelined four lanes / L0: 832; error 0% | Proposed: pipelined four lanes / L0: 386.399; error 0% | Unavailable |
| FP32 | Baseline | Baseline / L0: 104; error 4.60744e+06% | Baseline / L0: 126.231; error 4.60744e+06% | Baseline / L0: 54.0043; error 4.60744e+06% |
| FP32 | AMPPS | AMPPS / L0: 806; error 4.44373e+06% | AMPPS / L0: 67.0151; error 4.44373e+06% | AMPPS / L0: 283.772; error 4.44373e+06% |
| FP32 | OPACT | OPACT / L5: 609; error 4.44374e+06% | OPACT / L5: 38.9651; error 4.44374e+06% | Unavailable |
| FP32 | PCTM | PCTM / L3: 391; error 4.5747e+06% | PCTM / L3: 16.2075; error 4.5747e+06% | PCTM / L3: 349.284; error 4.5747e+06% |
| FP32 | scaleTRIM | scaleTRIM / L5: 35; error 3.70168e+06% | scaleTRIM / L5: 176.741; error 3.70168e+06% | Unavailable |
| FP32 | Proposed: single TEP | Proposed: single TEP / L0: 211; error 4.44373e+06% | Proposed: single TEP / L0: 79.7448; error 4.44373e+06% | Proposed: single TEP / L0: 96.9467; error 4.44373e+06% |
| FP32 | Proposed: selected regions | Proposed: selected regions / single mode: 864; error 0.00955893% | Proposed: selected regions / single mode: 35.7782; error 0.00955893% | Unavailable |
| FP32 | Proposed: four lanes | Proposed: four lanes / L0: 3,020; error 0.0256505% | Proposed: four lanes / L0: 140.469; error 0.0256505% | Unavailable |
| FP32 | Proposed: pipelined four lanes | Proposed: pipelined four lanes / L0: 3,362; error 0.0256505% | Proposed: pipelined four lanes / L0: 243.813; error 0.0256505% | Unavailable |

### zcu106

| Format | Family | Minimum LUTs / level / error | Maximum Mproducts/s / level / error | Minimum pJ/product / level / error |
| --- | --- | --- | --- | --- |
| uint8 | Baseline | Baseline / L0: 99; error 3.30507% | Baseline / L0: 506.073; error 3.30507% | Baseline / L0: 7.7396; error 3.30507% |
| uint8 | AMPPS | AMPPS / L1: 138; error 0.272961% | AMPPS / L0: 442.87; error 0.410688% | AMPPS / L1: 10.2878; error 0.272961% |
| uint8 | OPACT | OPACT / L5: 29; error 15.4905% | OPACT / L3: 856.164; error 8.3159% | OPACT / L5: 3.2266; error 15.4905% |
| uint8 | PCTM | PCTM / L4: 29; error 15.4905% | PCTM / L2: 856.164; error 7.19147% | PCTM / L4: 3.44104; error 15.4905% |
| uint8 | scaleTRIM | scaleTRIM / L5: 106; error 114.163% | scaleTRIM / L5: 555.556; error 114.163% | scaleTRIM / L5: 3.61386; error 114.163% |
| uint8 | Proposed: single TEP | Proposed: single TEP / L0: 196; error 0.159632% | Proposed: single TEP / L0: 318.878; error 0.159632% | Unavailable |
| uint8 | Proposed: selected regions | Proposed: selected regions / single mode: 135; error 0% | Proposed: selected regions / single mode: 457.038; error 0% | Proposed: selected regions / single mode: 17.5416; error 0% |
| uint8 | Proposed: four lanes | Proposed: four lanes / L0: 483; error 0% | Proposed: four lanes / L0: 1,858.74; error 0% | Proposed: four lanes / L0: 9.97234; error 0% |
| uint8 | Proposed: pipelined four lanes | Proposed: pipelined four lanes / L0: 632; error 0% | Proposed: pipelined four lanes / L0: 2,265.01; error 0% | Proposed: pipelined four lanes / L0: 17.069; error 0% |
| sint8 | Baseline | Baseline / L0: 159; error 3.49521% | Baseline / L0: 358.938; error 3.49521% | Baseline / L0: 13.8155; error 3.49521% |
| sint8 | AMPPS | AMPPS / L0: 162; error 1.0818% | AMPPS / L0: 358.938; error 1.0818% | AMPPS / L2: 14.2148; error 0.397682% |
| sint8 | OPACT | OPACT / L5: 80; error 14.4968% | OPACT / L4: 657.895; error 14.4968% | OPACT / L5: 6.10728; error 14.4968% |
| sint8 | PCTM | PCTM / L4: 77; error 14.4968% | PCTM / L4: 707.214; error 14.4968% | PCTM / L3: 6.47938; error 14.4968% |
| sint8 | scaleTRIM | scaleTRIM / L5: 159; error 133.058% | scaleTRIM / L5: 405.186; error 133.058% | scaleTRIM / L5: 6.66261; error 133.058% |
| sint8 | Proposed: single TEP | Proposed: single TEP / L0: 241; error 0.120228% | Proposed: single TEP / L0: 255.754; error 0.120228% | Unavailable |
| sint8 | Proposed: selected regions | Proposed: selected regions / single mode: 179; error 0% | Proposed: selected regions / single mode: 350.14; error 0% | Proposed: selected regions / single mode: 21.1323; error 0% |
| sint8 | Proposed: four lanes | Proposed: four lanes / L0: 641; error 0% | Proposed: four lanes / L0: 1,454.55; error 0% | Unavailable |
| sint8 | Proposed: pipelined four lanes | Proposed: pipelined four lanes / L0: 720; error 0% | Proposed: pipelined four lanes / L0: 2,358.49; error 0% | Proposed: pipelined four lanes / L0: 18.3292; error 0% |
| Q4.4 | Baseline | Baseline / L0: 156; error 3.90325% | Baseline / L0: 354.61; error 3.90325% | Baseline / L0: 13.1691; error 3.90325% |
| Q4.4 | AMPPS | AMPPS / L0: 176; error 1.33956% | AMPPS / L0: 329.815; error 1.33956% | AMPPS / L2: 14.7617; error 0.160267% |
| Q4.4 | OPACT | OPACT / L4: 56; error 14.5046% | OPACT / L5: 830.565; error 14.5046% | Unavailable |
| Q4.4 | PCTM | PCTM / L4: 81; error 14.5046% | PCTM / L3: 589.623; error 14.5046% | Unavailable |
| Q4.4 | scaleTRIM | scaleTRIM / L5: 133; error 132.909% | scaleTRIM / L5: 423.012; error 132.909% | Unavailable |
| Q4.4 | Proposed: single TEP | Proposed: single TEP / L0: 236; error 1.00285% | Proposed: single TEP / L0: 249.004; error 1.00285% | Unavailable |
| Q4.4 | Proposed: selected regions | Proposed: selected regions / single mode: 182; error 0% | Proposed: selected regions / single mode: 337.838; error 0% | Proposed: selected regions / single mode: 23.1573; error 0% |
| Q4.4 | Proposed: four lanes | Proposed: four lanes / L0: 653; error 0% | Proposed: four lanes / L0: 1,473.84; error 0% | Unavailable |
| Q4.4 | Proposed: pipelined four lanes | Proposed: pipelined four lanes / L0: 777; error 0% | Proposed: pipelined four lanes / L0: 2,312.14; error 0% | Proposed: pipelined four lanes / L0: 19.958; error 0% |
| FP8 | Baseline | Baseline / L0: 36; error 26.4367% | Baseline / L0: 764.526; error 26.4367% | Unavailable |
| FP8 | AMPPS | AMPPS / L0: 41; error 52.5567% | AMPPS / L0: 725.689; error 52.5567% | Unavailable |
| FP8 | OPACT | OPACT / L3: 29; error 51.2716% | OPACT / L3: 856.164; error 51.2716% | OPACT / L3: 2.74112; error 51.2716% |
| FP8 | PCTM | PCTM / L2: 29; error 51.2716% | PCTM / L1: 856.164; error 52.3044% | PCTM / L2: 2.81947; error 51.2716% |
| FP8 | scaleTRIM | scaleTRIM / L5: 72; error 53.6766% | scaleTRIM / L5: 566.251; error 53.6766% | Unavailable |
| FP8 | Proposed: single TEP | Proposed: single TEP / L0: 56; error 23.1792% | Proposed: single TEP / L0: 566.251; error 23.1792% | Unavailable |
| FP8 | Proposed: selected regions | Proposed: selected regions / single mode: 208; error 0% | Proposed: selected regions / single mode: 267.809; error 0% | Unavailable |
| FP8 | Proposed: four lanes | Proposed: four lanes / L0: 752; error 0% | Proposed: four lanes / L0: 987.654; error 0% | Unavailable |
| FP8 | Proposed: pipelined four lanes | Proposed: pipelined four lanes / L0: 814; error 0% | Proposed: pipelined four lanes / L0: 1,384.08; error 0% | Unavailable |
| FP32 | Baseline | Baseline / L0: 111; error 4.60744e+06% | Baseline / L0: 405.186; error 4.60744e+06% | Baseline / L0: 33.9571; error 4.60744e+06% |
| FP32 | AMPPS | AMPPS / L0: 811; error 4.44373e+06% | AMPPS / L0: 234.632; error 4.44373e+06% | AMPPS / L0: 199.723; error 4.44373e+06% |
| FP32 | OPACT | OPACT / L5: 644; error 4.44374e+06% | OPACT / L5: 135.465; error 4.44374e+06% | OPACT / L5: 261.36; error 4.44374e+06% |
| FP32 | PCTM | PCTM / L3: 414; error 4.5747e+06% | PCTM / L3: 50.5663; error 4.5747e+06% | PCTM / L3: 218.088; error 4.5747e+06% |
| FP32 | scaleTRIM | scaleTRIM / L5: 31; error 3.70168e+06% | scaleTRIM / L5: 744.048; error 3.70168e+06% | Unavailable |
| FP32 | Proposed: single TEP | Proposed: single TEP / L0: 257; error 4.44373e+06% | Proposed: single TEP / L0: 281.057; error 4.44373e+06% | Proposed: single TEP / L0: 79.8687; error 4.44373e+06% |
| FP32 | Proposed: selected regions | Proposed: selected regions / single mode: 772; error 0.00955893% | Proposed: selected regions / single mode: 122.339; error 0.00955893% | Unavailable |
| FP32 | Proposed: four lanes | Proposed: four lanes / L0: 2,931; error 0.0256505% | Proposed: four lanes / L0: 479.042; error 0.0256505% | Unavailable |
| FP32 | Proposed: pipelined four lanes | Proposed: pipelined four lanes / L0: 3,276; error 0.0256505% | Proposed: pipelined four lanes / L0: 829.187; error 0.0256505% | Unavailable |

## 7. Core-only comparison: keep it separate from wrappers

Only the baseline and proposed families have this normalized-core benchmark matrix. SOTA full-format wrappers cannot be substituted into it. Core MAPE uses the truncated normalized reference, not the rounded full-format reference. Baseline’s best level is selected independently at each width.

### Normalized WIDTH=8

| Family | Best level | Core MAPE % |
| --- | --- | --- |
| base-core | L5 | 0.393495 |
| proposed-core | L0 | 0.12746 |
| four-regions-core | L0 | 0 |
| four-computation-core | L0 | 0 |
| four-computation-pipeline-core | L0 | 0 |

artix35t:

| Configuration | MHz | Ideal Mproducts/s | LUTs / FFs | Accepted pJ/product | Flow |
| --- | --- | --- | --- | --- | --- |
| base-core / L5 | 124.471 | 124.471 | 146 / 30 | — | failed |
| proposed-core / L0 | 131.165 | 131.165 | 82 / 24 | 39.4237 | passed |
| four-regions-core / L0 | 128.041 | 128.041 | 128 / 24 | 64.0654 | passed |
| four-computation-core / L0 | 115.929 | 463.714 | 512 / 130 | 19.1109 | passed |
| four-computation-pipeline-core / L0 | 179.083 | 716.332 | 580 / 450 | — | failed |

artix50t:

| Configuration | MHz | Ideal Mproducts/s | LUTs / FFs | Accepted pJ/product | Flow |
| --- | --- | --- | --- | --- | --- |
| base-core / L5 | 124.471 | 124.471 | 146 / 30 | — | failed |
| proposed-core / L0 | 131.165 | 131.165 | 82 / 24 | 39.4237 | passed |
| four-regions-core / L0 | 128.041 | 128.041 | 128 / 24 | 64.0654 | passed |
| four-computation-core / L0 | 115.929 | 463.714 | 512 / 130 | 19.1109 | passed |
| four-computation-pipeline-core / L0 | 179.083 | 716.332 | 580 / 450 | — | failed |

zcu106:

| Configuration | MHz | Ideal Mproducts/s | LUTs / FFs | Accepted pJ/product | Flow |
| --- | --- | --- | --- | --- | --- |
| base-core / L5 | 488.759 | 488.759 | 127 / 34 | — | failed |
| proposed-core / L0 | 524.659 | 524.659 | 101 / 36 | 30.9747 | passed |
| four-regions-core / L0 | 464.684 | 464.684 | 168 / 31 | — | failed |
| four-computation-core / L0 | 393.701 | 1,574.8 | 504 / 104 | 11.8373 | passed |
| four-computation-pipeline-core / L0 | 615.764 | 2,463.05 | 580 / 471 | — | failed |

### Normalized WIDTH=24

| Family | Best level | Core MAPE % |
| --- | --- | --- |
| base-core | L4 | 0.189316 |
| proposed-core | L0 | 0.0704205 |
| four-regions-core | L0 | 0.0126891 |
| four-computation-core | L0 | 0.0338199 |
| four-computation-pipeline-core | L0 | 0.0338199 |

artix35t:

| Configuration | MHz | Ideal Mproducts/s | LUTs / FFs | Accepted pJ/product | Flow |
| --- | --- | --- | --- | --- | --- |
| proposed-core / L0 | 112.994 | 112.994 | 163 / 71 | 82.4908 | passed |
| base-core / L4 | 109.769 | 109.769 | 419 / 94 | — | failed |
| four-regions-core / L0 | 98.0777 | 98.0777 | 295 / 71 | — | failed |
| four-computation-core / L0 | 87.6732 | 350.693 | 1,017 / 296 | — | failed |
| four-computation-pipeline-core / L0 | 170.068 | 680.272 | 1,120 / 918 | — | failed |

artix50t:

| Configuration | MHz | Ideal Mproducts/s | LUTs / FFs | Accepted pJ/product | Flow |
| --- | --- | --- | --- | --- | --- |
| proposed-core / L0 | 112.994 | 112.994 | 163 / 71 | 82.4908 | passed |
| base-core / L4 | 109.769 | 109.769 | 419 / 94 | — | failed |
| four-regions-core / L0 | 98.0777 | 98.0777 | 295 / 71 | — | failed |
| four-computation-core / L0 | 87.6732 | 350.693 | 1,017 / 296 | — | failed |
| four-computation-pipeline-core / L0 | 170.068 | 680.272 | 1,120 / 918 | — | failed |

zcu106:

| Configuration | MHz | Ideal Mproducts/s | LUTs / FFs | Accepted pJ/product | Flow |
| --- | --- | --- | --- | --- | --- |
| proposed-core / L0 | 436.3 | 436.3 | 198 / 71 | 63.1295 | passed |
| base-core / L4 | 373.134 | 373.134 | 419 / 94 | — | failed |
| four-regions-core / L0 | 326.158 | 326.158 | 275 / 71 | — | failed |
| four-computation-core / L0 | 301.932 | 1,207.73 | 1,018 / 296 | — | failed |
| four-computation-pipeline-core / L0 | 566.251 | 2,265.01 | 1,121 / 918 | — | failed |

Baseline L5 WIDTH=24 has an anomalous MAPE of approximately 436,649,475%; it is not selected as an accuracy winner. Its completed simulation is not evidence of numerical correctness. The cause remains unproven in the recorded results.

## 8. RTL switching at the accuracy-winning configurations

These values use the same selected numerical configurations as Section 3. No universal switching winner is declared: the pipeline includes clock/register/control activity and elapsed-cycle normalization, while combinational implementations use their input-step/hierarchy normalization. Toggles/product describes tracked RTL transitions without physical capacitance or glitch timing; neither column is FPGA watts.

### uint8

| Configuration | MAPE % | Recorded switching factor | DUT toggles/product | Evidence |
| --- | --- | --- | --- | --- |
| Baseline / L5 | 0.534206 | 0.0901498 | 56.7944 | 2 November archived simulation |
| AMPPS / L4 | 0.102412 | 0.124578 | 22.6731 | 2 November archived simulation |
| OPACT / L0 | 5.35791 | 0.16325 | 18.7738 | 2 November archived simulation |
| PCTM / L0 | 0.0295162 | 0.148299 | 18.6856 | 2 November archived simulation |
| scaleTRIM / L2 | 6.42255 | 0.0720738 | 17.0815 | 2 November archived simulation |
| Proposed: single TEP / L0 | 0.159632 | 0.140223 | 37.159 | 2 November archived simulation |
| Proposed: selected regions / single mode | 0 | 0.140733 | 58.967 | 2 November archived simulation |
| Proposed: four lanes / L0 | 0 | 0.15346 | 37.1374 | 2 November archived simulation |
| Proposed: pipelined four lanes / L0 | 0 | 0.150212 | 94.4075 | Current simulation |

### sint8

| Configuration | MAPE % | Recorded switching factor | DUT toggles/product | Evidence |
| --- | --- | --- | --- | --- |
| Baseline / L5 | 0.56806 | 0.12614 | 88.4241 | 2 November archived simulation |
| AMPPS / L4 | 0.13659 | 0.133457 | 33.7646 | 2 November archived simulation |
| OPACT / L0 | 4.64913 | 0.16018 | 29.7934 | 2 November archived simulation |
| PCTM / L0 | 0.0869991 | 0.152036 | 29.951 | 2 November archived simulation |
| scaleTRIM / L2 | 6.96796 | 0.0955264 | 29.4221 | 2 November archived simulation |
| Proposed: single TEP / L0 | 0.120228 | 0.157495 | 52.9184 | 2 November archived simulation |
| Proposed: selected regions / single mode | 0 | 0.136431 | 66.7147 | 2 November archived simulation |
| Proposed: four lanes / L0 | 0 | 0.154132 | 48.0892 | 2 November archived simulation |
| Proposed: pipelined four lanes / L0 | 0 | 0.144142 | 90.5924 | Current simulation |

### Q4.4

| Configuration | MAPE % | Recorded switching factor | DUT toggles/product | Evidence |
| --- | --- | --- | --- | --- |
| Baseline / L5 | 1.3095 | 0.126793 | 90.9109 | 2 November archived simulation |
| AMPPS / L2 | 0.160267 | 0.133964 | 43.2704 | 2 November archived simulation |
| OPACT / L0 | 4.68585 | 0.169211 | 36.888 | 2 November archived simulation |
| PCTM / L0 | 0.282684 | 0.162564 | 43.4047 | 2 November archived simulation |
| scaleTRIM / L2 | 6.97592 | 0.0966693 | 32.8676 | 2 November archived simulation |
| Proposed: single TEP / L0 | 1.00285 | 0.157244 | 55.35 | 2 November archived simulation |
| Proposed: selected regions / single mode | 0 | 0.134239 | 68.059 | 2 November archived simulation |
| Proposed: four lanes / L0 | 0 | 0.143841 | 47.4674 | 2 November archived simulation |
| Proposed: pipelined four lanes / L0 | 0 | 0.132455 | 83.529 | Current simulation |

### FP8

| Configuration | MAPE % | Recorded switching factor | DUT toggles/product | Evidence |
| --- | --- | --- | --- | --- |
| Baseline / L1 | 25.0443 | 0.198953 | 126.932 | 2 November archived simulation |
| AMPPS / L0 | 52.5567 | 0.131014 | 32.8846 | 2 November archived simulation |
| OPACT / L3 | 51.2716 | 0.115744 | 21.2968 | 2 November archived simulation |
| PCTM / L2 | 51.2716 | 0.107735 | 21.0083 | 2 November archived simulation |
| scaleTRIM / L4 | 43.7296 | 0.102865 | 31.4766 | 2 November archived simulation |
| Proposed: single TEP / L0 | 23.1792 | 0.182987 | 49.9554 | 2 November archived simulation |
| Proposed: selected regions / single mode | 0 | 0.156785 | 89.3672 | 2 November archived simulation |
| Proposed: four lanes / L0 | 0 | 0.116385 | 73.9046 | 2 November archived simulation |
| Proposed: pipelined four lanes / L0 | 0 | 0.107778 | 117.669 | Current simulation |

### FP32

| Configuration | MAPE % | Recorded switching factor | DUT toggles/product | Evidence |
| --- | --- | --- | --- | --- |
| Baseline / L4 | 4.57777e+06 | 0.380404 | 707.932 | 2 November archived simulation |
| AMPPS / L0 | 4.44373e+06 | 0.331798 | 213.678 | 2 November archived simulation |
| OPACT / L5 | 4.44374e+06 | 0.34252 | 177.425 | 2 November archived simulation |
| PCTM / L0 | 4.44373e+06 | 0.32319 | 166.12 | 2 November archived simulation |
| scaleTRIM / L5 | 3.70168e+06 | 0.163318 | 136.861 | 2 November archived simulation |
| Proposed: single TEP / L0 | 4.44373e+06 | 0.331519 | 225.433 | 2 November archived simulation |
| Proposed: selected regions / single mode | 0.00955893 | 0.343739 | 583.325 | 2 November archived simulation |
| Proposed: four lanes / L0 | 0.0256505 | 0.29709 | 500.002 | 2 November archived simulation |
| Proposed: pipelined four lanes / L0 | 0.0256505 | 0.275363 | 824.945 | Current simulation |

## 9. Findings and design choices

- **Highest recorded small-format accuracy:** selected-region, four independent lanes and pipelined lanes tie against the rounded reference. Select among them using actual throughput, total resources and accepted power rather than inventing an accuracy difference.
- **Lowest proposed FP32 error:** selected-region wins under the current full-domain tests. Fixed-center quad and pipeline have identical numerical behavior with higher full-domain aggregate error.
- **Pipeline throughput:** relative to the existing four-lane combinational wrappers, the measured clock/ideal-throughput ratio is approximately 1.22×–2.13×. Both already process four products per occupied cycle. A four-lane versus scalar comparison additionally includes replication and needs its area/operand-bandwidth cost.
- **Pipeline cost:** total LUTs rise approximately 7.23%–30.85% relative to the corresponding combinational four-lane wrappers, with substantially more FFs. Higher throughput does not imply lower latency for dependent operations or lower energy.
- **Unsigned energy:** accepted Artix quad energy is 15.0518 pJ/product versus pipeline 31.7604; ZCU106 values are 9.97234 versus 17.0690. Thus pipeline energy is approximately 2.11× and 1.71× higher in these comparable accepted results. Look at the budget tables for other families/levels that may offer lower energy.
- **Repository SOTA:** PCTM is the small-format integer accuracy leader among these four SOTA implementations, while AMPPS leads their fixed-point accuracy. Neither observation makes one family best across all formats, levels and targets.
- **Power gaps:** FP8 has no accepted power result within the proposed zero-error group; proposed quad/pipeline FP32 power is also rejected. A blanket FP8/FP32 energy-superiority claim is unsupported.
- **Application decision:** choose an error budget first, then pick a configuration from the corresponding target/format table. For a future MAC, remeasure the accumulator, buffering and CPU interface; none of these peak-rate tables measures a complete RISC-V MAC system.

## 10. Reproducibility and source-level audit

The [selection CSV](data/best_design_comparison_selections.csv) records every selected row with its criterion, exact source job, error, implementation metrics, validation status and report/image paths. The [comparison audit](data/best_design_comparison_audit.json) preserves the source hashes and join counts. Metric ties are resolved deterministically; near-ties at printed precision are not a statistical significance claim. Source-level historical hashes should be retained if any RTL has since changed.

Regenerate only this comparison report from existing evidence:

```bash
python3 Multiplier/Documentation/build_best_design_comparison.py
```

The script does not alter the live comparison, run testbenches, launch Vivado or regenerate other historical snapshots. See [PIPELINE_FPGA_RESULTS.md](PIPELINE_FPGA_RESULTS.md) and [ALL_RESULTS.md](ALL_RESULTS.md) for retained raw implementation diagnostics and evidence links.
