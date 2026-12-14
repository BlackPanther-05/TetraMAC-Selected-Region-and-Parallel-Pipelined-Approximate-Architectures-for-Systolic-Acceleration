# Systolic array PPA summary at a fixed 1 GHz

Updated 2026-11-17 from GitHub commit `e9a146c` (ASAP7 updated FP32 systolic array physical implementation results).

Source: [physical comparison CSV](OpenROAD/outputs/systolic_arrays/comparison.csv). Downloadable fixed-clock table: [systolic_ppa_at_1ghz.csv](OpenROAD/results/systolic_ppa_at_1ghz.csv).

## Completion and timing

All **45/45 physical runs completed** in the saved results. **42/45 meet setup and hold timing at the 1 ns target**. FP32 is **6/9 timing-pass**; UINT8, INT8, Fixed8 and FP8 are each **9/9 timing-pass**. All rows report retimed-netlist verification and GDS creation. Completion and GDS creation do not imply timing closure.

The latest commit updates six larger FP32 runs. The three smallest FP32 rows and the 36 non-FP32 rows retain their previously saved measurements. This is a summary of recorded runs, not a new uniform rerun or an independent source-to-layout equivalence audit.

## Conditions and metric definitions

- Technology: ASAP7 predictive research PDK, RVT, reported corner `TC`. All tabulated clocks are real clocks with a period of **1.0 ns**. No maximum-frequency extrapolation is used.
- Latest rerun settings: I/O delay fraction 0.02; setup/hold uncertainty 0.02 ns; setup margin 0.02 ns; hold margin 0.01 ns; utilization 35%; placement density 0.6; retiming and netlist validation enabled. These settings are saved in [settings.json](OpenROAD/outputs/systolic_arrays/settings.json).
- Power numbers are the saved RTL-activity-based estimates plus propagated/estimated internal activity. They are not silicon measurements. Total power includes leakage; dynamic power includes internal plus switching power.
- Effective scalar dimension is N=SIZE for proposed/four-region and N=2×SIZE for the four-computation pipeline. Scalar PE count is N².
- Target peak throughput is **N² GMAC/s at 1 GHz**, assuming one active update per scalar PE per clock and sufficient sustained input/result bandwidth. FP32 full-rate scheduling uses five independent accumulator contexts in the corrected RTL. This peak is distinct from finite-matrix or CPU/MMIO throughput.
- Target-normalized energy is **total power / (N² × 1 GHz)**, reported in fJ/MAC. One MAC is counted as one multiply-accumulate; if multiplication and addition are counted separately, fJ/arithmetic-op is half this value.
- For negative-slack rows, throughput and energy are **target-normalized figures only**: they are not demonstrated realizable operation at 1 GHz.
- This report does not add FP32 CVA6 acceleration measurements. The completed CVA6 speedup study covers the four non-FP32 formats only.

## FP32 results

| Family | Design size | Effective array | PEs | Area (µm²) | Dynamic (mW) | Total (mW) | Setup (ps) | Hold (ps) | 1 GHz timing |
|---|---|---|---:|---:|---:|---:|---:|---:|---|
| Proposed single-TEP | 2x2 | 2x2 | 4 | 2,226.96 | 9.354 | 9.356 | +32.02 | +12.15 | PASS |
| Proposed single-TEP | 4x4 | 4x4 | 16 | 9,509.98 | 43.921 | 43.930 | +52.78 | +5.22 | PASS |
| Proposed single-TEP | 8x8 | 8x8 | 64 | 38,049.00 | 166.886 | 166.921 | -9.59 | +6.75 | FAIL |
| Selected four-region | 2x2 | 2x2 | 4 | 3,212.29 | 15.187 | 15.190 | +25.49 | +6.68 | PASS |
| Selected four-region | 4x4 | 4x4 | 16 | 13,895.60 | 66.575 | 66.587 | +24.54 | +7.20 | PASS |
| Selected four-region | 8x8 | 8x8 | 64 | 55,389.00 | 252.981 | 253.032 | -39.33 | +3.93 | FAIL |
| Four-computation pipeline | 1x1 | 2x2 | 4 | 3,562.86 | 15.362 | 15.365 | +18.36 | +8.70 | PASS |
| Four-computation pipeline | 2x2 | 4x4 | 16 | 15,464.00 | 69.917 | 69.930 | +33.39 | +6.59 | PASS |
| Four-computation pipeline | 4x4 | 8x8 | 64 | 61,240.20 | 264.829 | 264.884 | -48.79 | +4.86 | FAIL |

The three remaining setup violations are proposed 8×8 (**−9.59 ps**), four-region 8×8 (**−39.33 ps**) and pipeline 4×4 / effective 8×8 (**−48.79 ps**). All three have positive hold slack. Their physical runs completed and their saved retimed-netlist checks passed; setup closure remains pending.

## All formats: remaining PPA parameters

Area/PE, instance count, setup/hold slack, dynamic/total power, target peak throughput and target-normalized energy are retained below. The downloadable CSV additionally includes internal, switching and leakage power, setup TNS, run signatures and verification flags.

### UINT8

| Family | Size | PEs | Instances | Area (µm²) | Area/PE (µm²) | Dynamic (mW) | Total (mW) | Setup / hold (ps) | Target GMAC/s | Target fJ/MAC | Timing |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---|
| Proposed single-TEP | 2x2 | 4 | 11,001 | 547.77 | 136.94 | 2.253 | 2.253 | +208.11 / +13.88 | 4 | 563.3 | PASS |
| Proposed single-TEP | 4x4 | 16 | 43,666 | 2,181.90 | 136.37 | 9.211 | 9.213 | +184.17 / +7.63 | 16 | 575.8 | PASS |
| Proposed single-TEP | 8x8 | 64 | 174,963 | 8,825.13 | 137.89 | 32.621 | 32.630 | +89.48 / +12.03 | 64 | 509.8 | PASS |
| Selected four-region | 2x2 | 4 | 10,357 | 529.15 | 132.29 | 2.225 | 2.226 | +282.55 / +16.43 | 4 | 556.4 | PASS |
| Selected four-region | 4x4 | 16 | 40,579 | 2,104.54 | 131.53 | 9.056 | 9.058 | +253.14 / +10.08 | 16 | 566.1 | PASS |
| Selected four-region | 8x8 | 64 | 164,962 | 8,501.66 | 132.84 | 31.416 | 31.424 | +106.28 / +16.08 | 64 | 491.0 | PASS |
| Four-computation pipeline | 1x1 | 4 | 14,359 | 787.52 | 196.88 | 3.841 | 3.842 | +456.25 / +8.77 | 4 | 960.5 | PASS |
| Four-computation pipeline | 2x2 | 16 | 56,492 | 3,068.35 | 191.77 | 14.726 | 14.728 | +451.02 / +11.37 | 16 | 920.5 | PASS |
| Four-computation pipeline | 4x4 | 64 | 215,012 | 11,847.90 | 185.12 | 50.545 | 50.556 | +302.55 / +9.56 | 64 | 789.9 | PASS |

### INT8

| Family | Size | PEs | Instances | Area (µm²) | Area/PE (µm²) | Dynamic (mW) | Total (mW) | Setup / hold (ps) | Target GMAC/s | Target fJ/MAC | Timing |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---|
| Proposed single-TEP | 2x2 | 4 | 12,967 | 648.55 | 162.14 | 2.690 | 2.690 | +241.17 / +15.18 | 4 | 672.6 | PASS |
| Proposed single-TEP | 4x4 | 16 | 49,541 | 2,494.99 | 155.94 | 10.893 | 10.895 | +193.75 / +9.67 | 16 | 680.9 | PASS |
| Proposed single-TEP | 8x8 | 64 | 201,647 | 10,246.50 | 160.10 | 39.161 | 39.170 | +107.13 / +9.80 | 64 | 612.0 | PASS |
| Selected four-region | 2x2 | 4 | 10,983 | 550.26 | 137.57 | 2.262 | 2.263 | +196.27 / +14.84 | 4 | 565.7 | PASS |
| Selected four-region | 4x4 | 16 | 45,455 | 2,299.51 | 143.72 | 9.668 | 9.670 | +165.64 / +2.48 | 16 | 604.3 | PASS |
| Selected four-region | 8x8 | 64 | 182,835 | 9,352.76 | 146.14 | 36.406 | 36.414 | +126.25 / +19.51 | 64 | 569.0 | PASS |
| Four-computation pipeline | 1x1 | 4 | 15,516 | 857.60 | 214.40 | 4.242 | 4.243 | +421.19 / +13.22 | 4 | 1060.7 | PASS |
| Four-computation pipeline | 2x2 | 16 | 62,022 | 3,390.39 | 211.90 | 16.317 | 16.320 | +339.69 / +10.97 | 16 | 1020.0 | PASS |
| Four-computation pipeline | 4x4 | 64 | 245,074 | 13,474.80 | 210.54 | 58.781 | 58.794 | +294.31 / +5.76 | 64 | 918.7 | PASS |

### Fixed8 / Q4.4

| Family | Size | PEs | Instances | Area (µm²) | Area/PE (µm²) | Dynamic (mW) | Total (mW) | Setup / hold (ps) | Target GMAC/s | Target fJ/MAC | Timing |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---|
| Proposed single-TEP | 2x2 | 4 | 12,379 | 617.46 | 154.37 | 2.598 | 2.599 | +233.49 / +11.59 | 4 | 649.7 | PASS |
| Proposed single-TEP | 4x4 | 16 | 47,626 | 2,381.18 | 148.82 | 10.251 | 10.253 | +165.89 / +8.84 | 16 | 640.8 | PASS |
| Proposed single-TEP | 8x8 | 64 | 193,411 | 9,679.81 | 151.25 | 35.070 | 35.080 | +49.23 / +10.93 | 64 | 548.1 | PASS |
| Selected four-region | 2x2 | 4 | 11,452 | 566.94 | 141.74 | 2.298 | 2.299 | +263.31 / +14.29 | 4 | 574.7 | PASS |
| Selected four-region | 4x4 | 16 | 45,021 | 2,271.30 | 141.96 | 9.328 | 9.330 | +180.32 / +15.22 | 16 | 583.1 | PASS |
| Selected four-region | 8x8 | 64 | 184,140 | 9,320.73 | 145.64 | 36.635 | 36.644 | +165.42 / +13.58 | 64 | 572.6 | PASS |
| Four-computation pipeline | 1x1 | 4 | 15,218 | 827.46 | 206.86 | 4.048 | 4.048 | +439.72 / +10.84 | 4 | 1012.1 | PASS |
| Four-computation pipeline | 2x2 | 16 | 59,617 | 3,236.12 | 202.26 | 15.462 | 15.465 | +340.97 / +13.40 | 16 | 966.5 | PASS |
| Four-computation pipeline | 4x4 | 64 | 238,716 | 12,992.00 | 203.00 | 58.792 | 58.804 | +259.23 / +7.24 | 64 | 918.8 | PASS |

### FP8 / E4M3

| Family | Size | PEs | Instances | Area (µm²) | Area/PE (µm²) | Dynamic (mW) | Total (mW) | Setup / hold (ps) | Target GMAC/s | Target fJ/MAC | Timing |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---|
| Proposed single-TEP | 2x2 | 4 | 12,540 | 621.52 | 155.38 | 2.062 | 2.062 | +122.13 / +12.85 | 4 | 515.5 | PASS |
| Proposed single-TEP | 4x4 | 16 | 59,179 | 3,087.40 | 192.96 | 13.238 | 13.241 | +195.73 / +12.99 | 16 | 827.6 | PASS |
| Proposed single-TEP | 8x8 | 64 | 234,928 | 12,293.20 | 192.08 | 55.333 | 55.344 | +153.11 / +8.52 | 64 | 864.8 | PASS |
| Selected four-region | 2x2 | 4 | 18,890 | 958.02 | 239.51 | 3.795 | 3.796 | +94.88 / +13.08 | 4 | 949.0 | PASS |
| Selected four-region | 4x4 | 16 | 75,169 | 3,901.08 | 243.82 | 16.548 | 16.552 | +56.87 / +13.19 | 16 | 1034.5 | PASS |
| Selected four-region | 8x8 | 64 | 300,836 | 15,667.90 | 244.81 | 61.826 | 61.841 | +5.51 / +9.08 | 64 | 966.3 | PASS |
| Four-computation pipeline | 1x1 | 4 | 18,129 | 939.01 | 234.75 | 3.981 | 3.981 | +120.05 / +10.75 | 4 | 995.4 | PASS |
| Four-computation pipeline | 2x2 | 16 | 87,652 | 4,772.94 | 298.31 | 23.065 | 23.069 | +277.83 / +7.18 | 16 | 1441.8 | PASS |
| Four-computation pipeline | 4x4 | 64 | 347,861 | 18,846.60 | 294.48 | 82.054 | 82.072 | +88.91 / +5.37 | 64 | 1282.4 | PASS |

### FP32

| Family | Size | PEs | Instances | Area (µm²) | Area/PE (µm²) | Dynamic (mW) | Total (mW) | Setup / hold (ps) | Target GMAC/s | Target fJ/MAC | Timing |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|---:|---|
| Proposed single-TEP | 2x2 | 4 | 43,095 | 2,226.96 | 556.74 | 9.354 | 9.356 | +32.02 / +12.15 | 4 | 2339.0 | PASS |
| Proposed single-TEP | 4x4 | 16 | 181,004 | 9,509.98 | 594.37 | 43.921 | 43.930 | +52.78 / +5.22 | 16 | 2745.6 | PASS |
| Proposed single-TEP | 8x8 | 64 | 721,977 | 38,049.00 | 594.52 | 166.886 | 166.921 | -9.59 / +6.75 | 64 | 2608.1 | FAIL |
| Selected four-region | 2x2 | 4 | 62,429 | 3,212.29 | 803.07 | 15.187 | 15.190 | +25.49 / +6.68 | 4 | 3797.5 | PASS |
| Selected four-region | 4x4 | 16 | 262,605 | 13,895.60 | 868.48 | 66.575 | 66.587 | +24.54 / +7.20 | 16 | 4161.7 | PASS |
| Selected four-region | 8x8 | 64 | 1,046,763 | 55,389.00 | 865.45 | 252.981 | 253.032 | -39.33 / +3.93 | 64 | 3953.6 | FAIL |
| Four-computation pipeline | 1x1 | 4 | 69,478 | 3,562.86 | 890.72 | 15.362 | 15.365 | +18.36 / +8.70 | 4 | 3841.2 | PASS |
| Four-computation pipeline | 2x2 | 16 | 294,025 | 15,464.00 | 966.50 | 69.917 | 69.930 | +33.39 / +6.59 | 16 | 4370.7 | PASS |
| Four-computation pipeline | 4x4 | 64 | 1,173,450 | 61,240.20 | 956.88 | 264.829 | 264.884 | -48.79 / +4.86 | 64 | 4138.8 | FAIL |

## Relation to older reports

[ASAP7_SYSTOLIC_ARRAY_FULL_PPA_EVALUATION.md](ASAP7_SYSTOLIC_ARRAY_FULL_PPA_EVALUATION.md) contains historical numbers and frequency-derived throughput. Its FP32 completion/timing table has not incorporated the six latest runs. Use this fixed-clock report and its source CSV for the current saved PPA summary. The earlier CVA6 kernel-speedup CSV remains a separate functional performance result; physical PPA does not supply an FP32 CPU/accelerator speedup.
