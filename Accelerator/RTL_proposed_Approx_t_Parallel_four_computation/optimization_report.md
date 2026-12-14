# proposed_2 implementation optimization

The interface and combinational latency are unchanged. The original six-bit
TEP quantization, rounding ties, product precision, correction scaling, and
level-zero behavior are retained. `Conf_Bit_Mask` remains unused, as before.

The optimized distance quantizer uses the upper five fraction bits, a guard
bit, and a sticky-bit reduction. Negative distances use the complementary
rounding condition (`low <= half`). This removes full-width subtract,
absolute-value, and rounding carry chains. The base is evaluated as
`S + floor(S/2) + 3*2^(WIDTH-3)`, where `S=x+y`. The nonnegative corrected
output fits in `WIDTH+1` bits. The final three operands are reduced with an
explicit 3:2 carry-save compressor before the single carry-propagate adder.
This is an algebraically bit-exact restructuring of the former chained
addition; it removes a serial carry chain and reduces the opportunity for
carry-propagation glitches.

The quantized magnitudes are at most 32. Their top bit therefore indicates
an endpoint with all five lower bits zero. This permits an exact 5x5 product
plus disjoint endpoint terms joined by OR. The 5x5 product is inferred as a LUT multiplier, allowing synthesis to
balance its reduction instead of prescribing a serial six-row addition. No correction bits are approximated away.

## Accuracy verification

The latest carry-save change has not been run here. Run the proof below before
using new PPA or accuracy results; it checks every binary input combination
for the listed widths against the frozen pre-optimization reference.

`tests/rtl/proposed2_reference.v` freezes the original module. The Yosys SAT
regression proves output equality for **every binary input pair and every
mask**, separately at WIDTH=6,7,8,9,12,13,16,24,32. This covers the production
8-bit and 24-bit cores, rounding ties, endpoints, and both scaling directions.
Consequently all error metrics and application outputs using these cores
remain identical to the original RTL. This is a binary-input equivalence
claim; X/Z propagation is not covered.

```sh
python3 -m unittest discover -s tests -p test_proposed2_equivalence.py
```

All five datatype wrappers were also compiled with Icarus Verilog.

## FPGA comparison method

Vivado 2023.1, xczu7ev-ffvc1156-2-i, standalone combinational core, the repository's
`constraints/zcu106_multiplier.xdc` (1.290 ns virtual clock, 0.516 ns I/O
delays, maximum-process corner, 12.5% input toggle rate), Explore
optimization/placement/routing and AggressiveExplore physical optimization. Routed datapath delay includes FPGA input and
output buffers. Both versions use the same constraints and flow. Power is
Vivado's vectorless estimate under the same clock assumptions, not measured
board power. Neither implementation uses DSPs or registers.

Reproduce each width/version pair with:

```sh
vivado -mode batch -nojournal -nolog \
  -source scripts/measure_proposed2_core.tcl \
  -tclargs "$PWD" old 8 /tmp/proposed2_old8
vivado -mode batch -nojournal -nolog \
  -source scripts/measure_proposed2_core.tcl \
  -tclargs "$PWD" new 8 /tmp/proposed2_new8
```

Repeat with width 24. These isolated core results do not replace the existing
full-wrapper benchmark; surrounding normalization, shifting and datatype
logic also affect its area and timing. No claim
of beating baseline/SOTA is made without rerunning that complete comparison.

## Final standalone core results

| WIDTH | LUTs before → after | Routed datapath ns before → after | Estimated dynamic W before → after |
|---|---:|---:|---:|
| 8 | 97 → 104 | 6.708 → 6.607 | 0.083 → 0.061 |
| 24 | 168 → 160 | 7.278 → 6.555 | 0.506 → 0.355 |

The 24-bit core reduces LUTs by 4.8% and datapath delay by 9.9%.
The isolated 8-bit core improves delay by 1.5% but increases LUTs by 7.2%;
it is not a simultaneous area/timing improvement at this width under these
aggressive constraints. Physical optimization duplicates logic for timing.
Neither core meets the 1.290 ns target; these are relative improvements, not
a claim of operation at 775 MHz. The datapath delay excludes external I/O
delay constraints, so its reciprocal is not system clock frequency.

Raw final reports and the optimized RTL SHA-256 are under
`results/proposed2_optimization/`. Relaxed-constraint exploration was used
while selecting the arithmetic structure; the table above uses the final
repository constraints consistently for both versions.

## Complete 8-bit unsigned multiplier

Including the existing leading-one detectors, normalization and output shift
logic, with the same repository constraints and implementation directives:

| Metric | Original | Optimized | Reduction |
|---|---:|---:|---:|
| CLB LUTs | 217 | 198 | 8.8% |
| Routed datapath delay (ns) | 8.997 | 8.562 | 4.8% |
| Estimated dynamic power (W) | 0.094 | 0.086 | 8.5% |
| DSPs | 0 | 0 | — |

The complete unsigned design improves both area and delay even though the
isolated 8-bit core's aggressive physical optimization increases its LUT
count. Core-only and complete-wrapper metrics must not be interchanged.
Only the unsigned wrapper was implemented for this comparison; the other
four wrappers were compile-checked, not re-benchmarked for PPA.

To reproduce the unsigned comparison, append `unsigned` to the script:

```sh
vivado -mode batch -nojournal -nolog \
  -source scripts/measure_proposed2_core.tcl \
  -tclargs "$PWD" old 8 /tmp/proposed2_unsigned_old8 unsigned
vivado -mode batch -nojournal -nolog \
  -source scripts/measure_proposed2_core.tcl \
  -tclargs "$PWD" new 8 /tmp/proposed2_unsigned_new8 unsigned
```

Final validation: the nine-width SAT regression passed; all five datatype
wrappers compiled with Icarus Verilog. Icarus ignores the synthesis-only
`use_dsp` attribute; Vivado's utilization reports confirm zero DSP use.
