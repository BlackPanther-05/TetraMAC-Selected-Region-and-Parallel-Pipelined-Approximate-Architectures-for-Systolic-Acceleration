# Proposed_1 TEP Bias Correction Report

## Goal

The earlier proposed design used a first-order residual plus two distance thresholds.
That helped some cases, but it did not directly model the real level-zero error
surface. The new solution adds a hardware-friendly estimate of the missing
second-order error bias directly to the level-zero Approx-T result.

## Error Model

For normalized Approx-T operands, `x` and `y` are the fractional mantissa fields
after the leading one has been removed. The level-zero expression is a tangent
plane around the Taylor expansion point:

```text
TEP = (1.5, 1.5)
```

In integer RTL coordinates this corresponds to:

```text
C = 2^(WIDTH-2)
Dx = x - C
Dy = y - C
```

The ideal normalized mantissa product contains the second-order residual:

```text
Error bias ~= (Dx * Dy) >> (WIDTH - 1)
```

The sign is determined by the TEP quadrant:

```text
same side of TEP  -> positive correction
opposite sides    -> negative correction
```

This is why a pure distance threshold was not enough. Distance gives magnitude,
but the correction also needs the quadrant sign and an approximate product of the
two distances.

## Hardware-Friendly Approximation

A full `WIDTH x WIDTH` correction multiplier would be too expensive. The new RTL
keeps only the top rounded distance magnitude bits:

```text
TEP_CORR_BITS = 6
q_Dx = round(abs(Dx) / 2^(WIDTH-1-TEP_CORR_BITS))
q_Dy = round(abs(Dy) / 2^(WIDTH-1-TEP_CORR_BITS))
```

Then it uses a small `6 x 6` unsigned product:

```text
q_prod = q_Dx * q_Dy
```

The product is shifted back to the Approx-T output scale and its sign is restored
from `Dx[sign] xor Dy[sign]`. The final corrected output is:

```text
f = delta_f0_base +/- scaled(q_prod)
```

This keeps the datapath simple:

- two subtractors from the TEP center
- two absolute-value blocks
- two rounding/right-shift quantizers
- one small 6-bit by 6-bit product
- one final signed add/subtract

No full mantissa multiplier or large lookup table is introduced.

## Why This Was Chosen

Several candidates were considered:

- fixed threshold bias from Manhattan distance
- signed Manhattan distance
- first-order Approx-T residual reuse
- direct TEP residual using quantized distance magnitudes

The first three did not follow the saddle-shaped error surface well. The residual
changes sign by quadrant and grows roughly as the product of the two distances.
The quantized TEP residual captures that shape while staying small in hardware.

`6` correction bits gave the best observed accuracy/cost point in the available
testbenches. Fewer bits reduced hardware further but left noticeably larger MAE
and MSE.

## Measured Results

The proposed RTL was compiled and simulated with:

```text
python3 run_approx_sim.py --designs proposed_2 --widths 8 24
```

The script also ran the proposed multiplier testbenches and regenerated:

```text
Simulation_Results/proposed_2/error_metrics.csv
```

Measured proposed_2 metrics:

| Multiplier | MAE | MSE | Average Relative Error % |
| --- | ---: | ---: | ---: |
| Fixed_point | 0.0299 | 0.0016 | 0.4852 |
| Floating_point | 14.2512 | 2596.2187 | -0.0019 |
| Signed_int | 5.3661 | 84.5268 | 0.1117 |
| Unsigned_int | 26.2793 | 1676.7305 | 0.1584 |
| FP8_E4M3 | 3.2127 | 589.3931 | -1.4015 |

Best previous base-level MAE values:

| Multiplier | Best Base Level | MAE | MSE |
| --- | ---: | ---: | ---: |
| Fixed_point | 5 | 0.0746 | 0.0118 |
| Floating_point | 5 | 37.7576 | 18340.5 |
| Signed_int | 5 | 17.3418 | 737.1515 |
| Unsigned_int | 5 | 78.3530 | 14768.3 |
| FP8_E4M3 | 1 | 3.6379 | 621.2312 |

The new correction improves every tested multiplier family over the best
available base Approx-T level in these result files, while using only one compact
correction path added to level zero.

