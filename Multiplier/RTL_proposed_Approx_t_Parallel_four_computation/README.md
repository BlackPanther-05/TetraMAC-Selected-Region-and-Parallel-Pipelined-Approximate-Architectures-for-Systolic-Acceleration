# Four independent computations

This folder implements four independent combinational multiplications. It is
not a drop-in replacement for the single-output interface in
`RTL_proposed_Approx_t_Parallel_four_regions`.

| Lane | Normalized Taylor center | Independent ports |
| --- | --- | --- |
| 0 | (1.25, 1.25) | x0/y0 -> f0, or A0/B0 -> R0 |
| 1 | (1.25, 1.75) | x1/y1 -> f1, or A1/B1 -> R1 |
| 2 | (1.75, 1.25) | x2/y2 -> f2, or A2/B2 -> R2 |
| 3 | (1.75, 1.75) | x3/y3 -> f3, or A3/B3 -> R3 |

Every public multiplier has four input pairs, four outputs, and separate
`Conf_Bit_Mask0` through `Conf_Bit_Mask3` compatibility inputs (ignored).
There is no selected single output, shared correction multiplier, input
scheduler, or arbitration between lanes. Each lane's REGION is a constant.
Private `_lane` modules and guarded helper modules have scalar outputs;
these are internal building blocks, not shared public outputs.

`approx_t` takes fractional codes for normalized X=1+x/2^(WIDTH-1), Y=1+y/2^(WIDTH-1).
For fixed lane center (cx,cy), it computes

    cx*Y + cy*X - cx*cy + Qx(X-cx)*Qy(Y-cy)

with the existing distance rounding (ties away from zero), final flooring,
and output scaling. Width 8 distances are exact. At width 24, lane 0 uses
fine/fine, lane 1 fine/coarse, lane 2 coarse/fine, and lane 3 coarse/coarse;
fine step = 1/256, coarse step = 1/128. Intermediate values retain guard bits.
Signed distances have been widened so an input outside its assigned region
still has a defined result, without wrapping its coordinates into that region.

For unsigned 8-bit integers, the exact raw Taylor identity uses centers 64 or
192 (equivalently normalized centers 1.25 or 1.75 under X=1+A/256). Signed and
fixed-point paths operate on magnitudes, then restore the sign. Fixed-point
uses Q4.4 inputs and Q12.4 output with round-to-nearest-even. FP8 is E4M3FN
with finite saturation and canonical NaN; FP32 retains approximate finite
multiplication with RNE, subnormal/zero/infinity/NaN handling. Floating-point
regions refer to normalized significands, not signed values or exponents.

No automatic routing is provided. For the smallest error, upstream logic must
send a pair to its corresponding region lane. Any pair can be evaluated by
any lane; FP32 error generally increases outside that lane's region. Four
arbitrary inputs do not necessarily occupy four different regions, so fixed
region assignment and unrestricted scheduling have different accuracy behavior.
The tests exercise the whole input domain of every lane, not only its region.

## Running from the repository root

    python3 Multiplier/run_testbenches.py --design four-computation --jobs 18 --analysis-dir Multiplier/Results_Analysis/four_computation
    python3 Multiplier/run_testbenches.py --design four-computation-core --jobs 18 --analysis-dir Multiplier/Results_Analysis/four_computation/core
    python3 Multiplier/validate_four_core_formats.py --design four-computation --jobs 18
    python3 Multiplier/plot_error_distance.py --include-parallel --jobs 18
    python3 Multiplier/report_four_core_area.py --include-parallel --jobs 18

Compile without simulation by adding `--compile-only` to the runner.
Run all designs together with `python3 Multiplier/run_testbenches.py --jobs 18`.
The runner's default job discovery includes the five new format benches and
two core benches. Chunked `--exhaustive` also supports each new lane; FP32
exhaustive enumeration remains impractical, so its default is 65,536 samples.

Full-format benches drive four different cyclic permutations of the same input
set simultaneously. Each small format covers 65,536 pairs per lane, or 262,144
recorded products. FP32 uses 65,536 shared deterministic pairs per lane,
including 20,736 selected corner pairs. Core width 8 covers 16,384 pairs per
lane; width 24 uses 65,536 shared pairs per lane, including boundary/center cases.
Python checks every result against an independent fixed-center lane model.
It also reports correctly rounded exact-reference errors separately.

The combined CSV contains a Lane column. Separate per-lane files and
`lane_comparison.csv` are written below the selected analysis directory's
`lanes/` subfolder. Switching factor uses input steps rather than product rows,
and activity totals cover all four lanes. Simulator products/second is not a
hardware frequency measurement. Per-lane accuracy reports contain the full
domain; error-distance plots filter each lane to its own region to compare
like-for-like with the selected-region architecture. Plots use the same
normalized input sets, scales, and angle calculation as the existing designs.

## Validation and cost

All seven benches passed independent-model validation. All small-format results
match the defined rounded/saturating reference. FP32 remains approximate:
full-domain per-lane testing produced aggregate rounded-reference MAPE 0.0256505%
and 65.4724% exact-output-bit mismatches. Its own-region approximation is
unchanged, as checked against the prior software model and matched-input plots.
The Python suite includes direct RTL isolation checks: changing one input lane
must leave the other three outputs unchanged, for all five formats and the core.

Identical Yosys/ABC LUT6 mapping of complete wrappers gave:

| Format | Existing single-output | Four-output total | Average per lane |
| --- | ---: | ---: | ---: |
| Unsigned | 166 | 811 | 202.75 |
| Signed | 173 | 877 | 219.25 |
| Fixed-point | 197 | 862 | 215.50 |
| FP8 | 129 | 591 | 147.75 |
| FP32 | 946 | 3767 | 941.75 |

These are mapping proxies, not physical silicon area or power. The earlier
no-total-area-increase goal is not met by four independent datapaths. Four
outputs establish parallel structure; actual throughput and timing require
synthesis with the target device/library and timing constraints.

The copied older TeX files and optimization reports describe the source design;
this README describes the new four-output implementation.

## Interface cleanup

Unused `Conf_Bit_Mask0` through `Conf_Bit_Mask3` ports were removed from all proposed cores and wrappers. Use only the independent operand and result ports. Earlier result snapshots describe the previous compatible interface; arithmetic is unchanged.
