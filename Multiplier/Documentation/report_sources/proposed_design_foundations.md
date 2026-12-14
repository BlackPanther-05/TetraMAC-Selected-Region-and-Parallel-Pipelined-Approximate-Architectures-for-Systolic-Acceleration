# All proposed Approx-T multipliers: complete design, experiment and results report

**Documentation date: 7 November 2026.** This report explains the implemented designs first, then the experimental setup, numerical and FPGA results, comparisons and limitations. It was assembled from the current RTL, scripts, constraints and recorded result files. No simulation, synthesis, implementation or power rerun was launched to prepare it.

The report describes five RTL directories and six measured proposed operating configurations: original single-TEP, selected four-region, four independent computations, four independent pipelined computations, and high/low modes of one runtime-mode pipeline. Baseline and repository SOTA measurements provide comparison context; they are not silently treated as implementations with identical format semantics.

## Reading map

- [Paper framing](#paper-framing): research argument, supportable claims, fair comparisons, evaluation gaps and ISCA manuscript preparation.

- Part I: representation, mathematics, original design and the shared foundations.
- Part II: selected-region datapath, including both qualified widths and worked examples.
- Part III: independent lanes, true internal pipelining, runtime power modes and all datatype wrappers.
- Part IV: testbenches, reference models, FPGA targets, exact XDC and implementation/power procedures.
- Part V: all recorded proposed results, baseline/SOTA comparisons and interpretation.
- Part VI: integration decisions, unresolved issues and layperson explanation.
- Appendices: current proposed RTL source and definitions/evidence needed to audit the report.

The tables retain missing measurements as missing. A rejected power estimate is never zero power. Historical numerical evidence is identified separately from current simulation rows; corresponding job identities are matched before combining numerical and hardware results.

# Part I — Representation, mathematics and the original proposed design

## I.1 Design inventory and evolution

| Evolution | RTL folder | External data interface | Core center policy | Clocked behavior |
| --- | --- | --- | --- | --- |
| Original proposed | `RTL_proposed_Approx_t` | One pair / one result | One TEP at (1.5,1.5) | Combinational |
| Selected four-region | `RTL_proposed_Approx_t_Parallel_four_regions` | One pair / one result | Select one of four nearby centers | Combinational |
| Four independent computations | `RTL_proposed_Approx_t_Parallel_four_computation` | Four pairs / four results | One fixed TEP per independent lane | Combinational |
| Pipelined quad | `RTL_proposed_Approx_t_prallel_four_computation_pipeline` | Four pairs / four results plus per-lane valid | Same fixed TEPs | Four registered stages |
| Runtime power modes | `RTL_proposed_Approx_t_parallel_four_computation_pipeline_power_modes` | Same four channels plus mode and per-lane ready | Same fixed TEPs | All lanes advance, or alternating vertical pairs |

The `prallel` spelling in the original pipeline path is the actual directory name. Do not substitute a corrected spelling in commands without renaming the directory and all references. The selected-region directory's word “Parallel” does not mean four externally independent products: its public top is scalar and shares arithmetic. High and low power are two operating modes of the same newer hardware, not two independent multiplier circuits.

![Existing architecture variants](Documentation/figures/architecture_variants.svg)

## I.2 What the normalized input and result actually mean

For public normalized core width W, define S=2^(W−1). Each operand input has W−1 fractional bits:

```text
X = 1 + x/S,  Y = 1 + y/S,  0 <= x,y < S.
```

Thus X and Y lie in [1,2), with an implicit leading 1. `x=0` means normalized X=1, not mathematical zero. Actual zero operands are handled by the format wrappers. The standalone core result represents `floor(S·P_approx)` in a 2W-bit compatibility bus. Decode it as `f/S`. A 16-bit result bus at W=8 does not mean all 16 bits are useful product precision; the selected standalone cores return W+1 numerical bits with W−1 leading zeros.

W=8 gives seven fraction bits and S=128. W=24 gives 23 fraction bits and S=8,388,608. W=24 is the significand-core width used inside a 32-bit floating-point wrapper; it is not a 24-bit floating-point format. The guarded companion retains F additional output fraction bits and returns a product at scale `S·2^F`.

The raw integer helper has a different interpretation: its inputs are full W-bit unsigned integers A,B and its output is raw A·B. Do not connect those operands directly to the fractional public core and expect the same scale.

All unused `Conf_Bit_Mask` ports were removed from proposed RTL and live benches. Region selection uses operand bits or fixed lane parameters. Older measurement fingerprints and old textual comments may refer to the pre-cleanup interface. Baseline/SOTA configuration ports remain where functional.

## I.3 Exact multiplication identity and approximation source

Let the Taylor expansion point be `(c_x,c_y)`, and define `d_x=X−c_x`, `d_y=Y−c_y`. Then:

\[
XY=(c_x+d_x)(c_y+d_y)
  =c_yX+c_xY-c_xc_y+d_xd_y.
\]

The first-order Taylor base is `B=c_yX+c_xY−c_xc_y`. Unlike an arbitrary nonlinear function, multiplication needs only the mixed distance product to complete this identity. There are no omitted cubic or higher Taylor terms.

The architecture uses:

\[
P_{approx}=B+Q_x(d_x)Q_y(d_y).
\]

For an integer distance D=S·d and an integer quantization step h:

```text
q = floor(|D|/h + 1/2)
Q(d) = sign(D)·q·h/S.
```

Distance magnitudes round to nearest, with ties away from zero. If `Q_x=d_x+epsilon_x` and `Q_y=d_y+epsilon_y`, the pre-format error is exactly:

\[
P_{approx}-XY=d_x\epsilon_y+d_y\epsilon_x+\epsilon_x\epsilon_y.
\]

This equation explains why smaller distances and finer quantization help. With nearest steps h_x,h_y in normalized units, a conservative bound is `|d_x|h_y/2 + |d_y|h_x/2 + h_xh_y/4`, before output truncation/rounding. A smaller region alone does not eliminate quantization, exponent, saturation or rounding errors. The terms called “distances” are internal correction signals; the user-facing operation is multiplication of the original operands.

## I.4 Original proposed core: every arithmetic block

The original TEP is `(1.5,1.5)`. Its ideal base is `1.5(X+Y)−2.25`; exact signed integer distances are `x−S/2`, `y−S/2`. The fractional MSBs identify which side of the center each operand occupies, using `negative_x=~x[W−2]` and the analogous Y flag.

`SHIFT=W−7` gives distance step `2^SHIFT=S/64`. A six-bit quantized magnitude therefore spans 0–32. Rather than performing a full-width signed subtraction and absolute value, the implementation selects retained high bits, conditionally complements them, and adds a rounding increment. Positive distances use the guard bit. Negative distances use `~guard | ~sticky`, which handles the complement/borrow relation and ties correctly. Sticky is the OR of all discarded bits below the guard. W=8 uses SHIFT=1; W=24 uses SHIFT=17. The source retains a legacy small-width branch, but qualified results in this report concern widths 8 and 24.

The nominal six-bit magnitude does not require an unrestricted 6×6 correction multiplier. Magnitude 32 has its lower five bits zero. A 5×5 low-part product plus endpoint shifts reconstructs the bounded product. The endpoint contributions are disjoint under the 0–32 invariant, permitting bitwise OR. OR is not generally a substitute for adding partial products; it is valid only because of this restricted domain.

The product is rescaled using `OUT_SHIFT=W−13`, because the normalized step product is 1/4096 and output scale is S. A left shift implements nonnegative OUT_SHIFT. For negative OUT_SHIFT, the full product is right-shifted before narrowing to RW=W+1 bits; narrowing first would lose significant bits at small widths.

The base in output integer units is:

```text
base = (x+y) + floor((x+y)/2) + 3·2^(W−3).
```

The correction magnitude and base have their own flooring behavior in this original implementation. Therefore the ideal real-valued identity is not enough to reproduce its exact integer bits. Opposite distance signs require subtraction. The RTL complements the magnitude when `negative_x XOR negative_y` is one and inserts the corresponding +1 as a third operand. A 3:2 carry-save compressor produces a parity sum and shifted majority carry; one final carry-propagating addition resolves the result.

The CSA identity is `p+q+r = (p XOR q XOR r) + (((p&q)|(p&r)|(q&r))<<1)` modulo the chosen width. It preserves value while avoiding a serial carry chain for each three-input addition. It does not mean the entire multiplier contains only one adder: base generation and rounding increments also have arithmetic cost.

## I.5 Original format wrappers and why their results must be separated from core quality

The original unsigned wrapper finds each leading-one position p_a,p_b, normalizes A and B, uses the normalized core, then shifts the result according to the positions. Zero inputs are handled explicitly. Its loss of lower normalized-product information can affect the rescaled raw result. The signed wrapper extracts magnitudes, uses the unsigned wrapper and restores sign with two's complement. It also contains default-width helper instantiations; arbitrary parameter propagation should not be assumed qualified.

The original fixed-point wrapper computes the signed raw result and arithmetic-right-shifts it by DEC_POINT_POS. This truncates toward negative infinity for negative values; it is not the newer magnitude-RNE-then-sign rule. Consequently output-format handling contributes to the difference between original and corrected fixed-point results.

The original FP32 wrapper directly uses input fraction fields, derives product normalization from core bits, combines exponent fields, and applies its own overflow/underflow clamps. It does not contain the corrected wrapper's complete NaN/infinity/zero classification, subnormal normalization or final RNE path. Its very large recorded FP32 errors must not be interpreted solely as poor Taylor approximation or used as an equal-quality PPA reference.

The original FP8 wrapper pads the three fraction bits to seven core bits, extracts a truncated three-bit output fraction, detects zero/NaN and applies older exponent clamps. In particular its overflow encoding is exponent 14, fraction 7 (`0x77` magnitude), which represents 240 under E4M3FN, although a source comment calls it 448. The corrected E4M3FN wrapper uses magnitude `0x7e` for 448, supports subnormals and rounds to nearest-even. The code, not a legacy comment, defines the measured behavior.

The proposed evolution therefore changes both approximation hardware and numerical packaging. A paper comparison isolating the approximation algorithm would need a common validated wrapper contract.
