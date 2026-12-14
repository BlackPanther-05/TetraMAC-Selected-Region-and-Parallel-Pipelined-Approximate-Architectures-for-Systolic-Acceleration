# Compact RTL rewrite for MAC synthesis

This revision supersedes the earlier 2.0% and 3.95% generic-cell reductions. It makes additional arithmetic structural changes without changing the MAC interface or cycles. No Genus Tcl or constraints changes are introduced.

## Shared FP32 accumulator adder

`Accelerator/MAC/RTL/mac_fp32_add.v` previously selected between a separate magnitude sum and magnitude difference. It now uses one add/subtract datapath:

```
subtract = sign_large XOR sign_small
addend   = {0, aligned_small} XOR replicate(subtract)
total    = {0, large} + addend + subtract
```

This preserves the 28-bit two's-complement result and all existing alignment, normalization, IEEE special cases, gradual underflow and ties-to-even rounding. Formal equivalence proves identical outputs for every pair of 32-bit operands. This shared accumulator is used by all sixteen FP8/FP32 configurations across four architectures and two accumulation modes. Integer/fixed arithmetic is unchanged.

## Compact independent four-region FP32 kernel

`Accelerator/RTL_proposed_Approx_t_Parallel_four_computation/approx_t_guarded.v` specializes the qualified WIDTH=24, OUTPUT_FRAC=2 case. All other parameter sets use the preserved previous implementation.

For centers defined by Ax,Ay in {5,7}, quantized distance product p and correction sign sigma, the previous full-product expression was:

```
F = ((Ay*x + Ax*y)*2^21 + k*2^42 + sigma*p*2^(SX+SY)) >> 21
k = 4*Ax + 4*Ay - Ax*Ay
```

All terms are exactly divisible by 2^21 for this parameter set, so evaluate in output units directly:

```
F = Ay*x + Ax*y + k*2^21 + sigma*p*2^(SX+SY-21)
```

This introduces no extra rounding. Constant factors 5 and 7 use shifts and addition/subtraction. Intermediate result arithmetic is 32 bits instead of carrying a redundant 52-bit shifted expression. A sign extension restores the original 48-bit interface.

Distance quantization operates directly on retained high bits plus round/sticky information. Centers are exact multiples of each quantizer step. The XOR/complement and increment implement the same ties-away-from-zero absolute distance rounding as the previous wide subtract/absolute-value logic. The quantized magnitude bounds permit 8-bit and 7-bit operands instead of 9-bit and 8-bit operands; their maximum values are 192 and 96. Formal equivalence passed for the entire kernel for all x/y encodings in each of the four regions, not only sampled operands.

All four lanes remain independent with their own inputs and outputs. No folding, time multiplexing, lane sharing, pipeline stages or protocol changes are introduced. This compact-kernel specialization applies to the parallel four-computation FP32 local and external MACs. The shared-adder improvement also propagates to the other floating MACs.

## Validation

- Four complete fixed-region kernel equivalence proofs passed.
- Shared-adder equivalence proof passed for every binary32 input pair.
- 200,361 independent FP32 adder oracle tests passed.
- All 40 full MAC testbenches passed after the final changes.
- All 40 canonical activity VCDs regenerated and copied to their matching Genus paths.
- All 40 source-versus-export regressions passed.
- All package source/RTL/VCD hashes and hierarchy/driver/no-latch checks passed.

The waveform clock remains 10 ns, with the existing boundary-only VCD capture. This revision does not claim a 1 ns activity workload or fully annotated internal switching power.

## Measured complexity and remaining verification

Same Yosys flattened synthesis/ABC flow on the actual exported `MAC_proposed_Approx_t_Parallel_four_computation_Floating_point_external` bundle:

| Revision | Generic logic/register cells |
| --- | ---: |
| Original | 18,668 |
| Previous sticky/packing simplifications | 17,931 |
| Current compact rewrite | 16,087 |

Counts exclude 29 scope metadata objects in each design; register count remains 400. Reduction from the original is 13.83%. These are generic cells, not mapped TSMC area or Genus gtech nodes.

The package has not been rerun in Genus here because the tool is unavailable. The supplied guide's scheduler thresholds are heuristics, not verified guarantees. This rewrite reduces the RTL graph substantially, but avoidance of ST-120 and actual mapped timing/power/area require the next Genus run. Existing reports predate this revision.

Copy the current `rtl`, `vcd`, and `constraints` directories together. Preserve their per-design matching names. Detailed proof files, logs and validation JSON are under `Accelerator/MAC/Results_Analysis/rtl_complexity_optimization/compact_datapath/`.

## Reproduce locally from the repository root

```bash
python3 Accelerator/MAC/test_fp32_add.py --samples 200000
python3 Accelerator/MAC/run_mac_testbenches.py --jobs 18
python3 genus_cadence/MAC/build_mac_bundles.py
python3 genus_cadence/MAC/check_bundles.py
```
