# Proposed four-region Approx-T: detailed design and operation

This report explains the current implementation in [RTL_proposed_Approx_t_Parallel_four_regions/approx_t.v](../RTL_proposed_Approx_t_Parallel_four_regions/approx_t.v), including the mathematical derivation, every datapath component, signal widths, rounding, correction arithmetic, format wrappers and worked examples. It documents the source as it exists; it does not propose a replacement architecture.

The central idea is to compute a cheap linear estimate of a product near a suitable center, then restore most or all of the missing contribution using a small multiplication of distances from that center. Four centers keep these distances small. Hardware sharing avoids building four complete multipliers merely to select one answer.

## 1. Scope: what “four-region computation” means here

The selected file describes **one normalized operand pair and one output**. It chooses among four regions internally. There is one shared correction multiplier and one selected result.

The separate directory [RTL_proposed_Approx_t_Parallel_four_computation](../RTL_proposed_Approx_t_Parallel_four_computation/approx_t.v) contains a different architecture: four independent operand pairs and four simultaneous outputs, each lane with a fixed center. Section 22 explains that distinction. The detailed signal walkthrough in this report refers to the selected `four_regions` file unless explicitly stated otherwise.

![Architecture variants](figures/architecture_variants.svg)

“Four regions” describes the partition of a two-dimensional operand domain. It does not imply four clock cycles, four externally available results or four fully replicated cores in this file.

## 2. Public interface and numerical representation

```verilog
module approx_t #(parameter WIDTH=8) (
    input  [WIDTH-2:0] x,y,
    output [2*WIDTH-1:0] f
);
```

Let `W=WIDTH` and `S=2^(W-1)`. The real normalized operands are:

```text
X = 1 + x/S
Y = 1 + y/S
```

The leading 1 is implicit. The input buses store only the fractional integers `x,y`, so each input contains `W-1` bits. The actual operands lie in `[1,2)`.

The standalone output represents:

```text
f = floor(S × P_approx)
```

where `P_approx` is the internally reconstructed normalized product. Decode `f` by dividing it by `S`. The output is not the raw integer product `x*y`. The declared `2W`-bit bus maintains interface compatibility; only `W+1` result bits are returned by these standalone implementations, with `W-1` leading zeros.

| Quantity | WIDTH=8 | WIDTH=24 |
| --- | --- | --- |
| Input fractional bus | 7 bits | 23 bits |
| Scale `S` | 128 | 8,388,608 |
| Example `x=S/2` | `X=1.5` | `X=1.5` |
| Output bus | 16 bits | 48 bits |
| Returned numerical result slice | 9 bits | 25 bits |

The unused `Conf_Bit_Mask` ports have been removed from the proposed RTL, wrappers and testbenches. Region selection uses operand bits; there is no configuration input. Historical result snapshots predate this interface cleanup.

The public core is combinational: no clock, reset, state, valid signal or handshake appears in the module. Inputs must remain stable long enough for the path to settle before a surrounding register captures the result.

## 3. Mathematical foundation: Taylor base plus correction

For a chosen Taylor expansion point, abbreviated TEP, `(c_x,c_y)`, define:

```text
d_x = X - c_x
d_y = Y - c_y.
```

Expanding the exact product gives:

```text
X·Y = (c_x+d_x)(c_y+d_y)
    = c_xc_y + c_yd_x + c_xd_y + d_xd_y
    = c_yX + c_xY - c_xc_y + d_xd_y.
```

The first three terms form the first-order Taylor base:

```text
B(X,Y) = c_yX + c_xY - c_xc_y.
```

The remaining term is the exact correction `d_xd_y`. In this design the correction uses quantized distances:

```text
P_approx = B(X,Y) + Q_x(d_x)Q_y(d_y).
```

There is no infinite Taylor series to evaluate for multiplication. The mixed quadratic term completes the identity exactly. Approximation enters when the distances are quantized and when the output representation discards precision.

The small multiplier multiplies **internal distances**, not the original application operands. The entire circuit still multiplies the original numbers after the base and correction are combined.

## 4. Four regions and their centers

![Normalized operand regions](figures/region_map.svg)

Each axis is split at `1.5`, forming four squares. Dots mark the four TEPs; the cross marks the original single TEP `(1.5,1.5)`. Upper domain edges at 2 are excluded.

| Region index | `rx ry` | X interval | Y interval | Center |
| --- | --- | --- | --- | --- |
| 0 | `00` | `[1,1.5)` | `[1,1.5)` | `(1.25,1.25)` |
| 1 | `01` | `[1,1.5)` | `[1.5,2)` | `(1.25,1.75)` |
| 2 | `10` | `[1.5,2)` | `[1,1.5)` | `(1.75,1.25)` |
| 3 | `11` | `[1.5,2)` | `[1.5,2)` | `(1.75,1.75)` |

The fractional MSB directly identifies each half:

```verilog
wire rx=x[WIDTH-2], ry=y[WIDTH-2];
```

The region index is `{rx,ry}`, or `2rx+ry`. Exactly `X=1.5` belongs to the upper-X region. These regions concern normalized significands, not positive/negative number quadrants or floating-point exponent ranges.

Compared with a single center at `(1.5,1.5)`, the selected region reduces the maximum absolute distance along either axis from `0.5` to `0.25`. The magnitude of the unquantized distance product is therefore at most `1/16`, rather than `1/4`.

## 5. Local coordinates: why the same correction hardware serves every region

The local fractional integers are:

```verilog
wire [WIDTH-3:0] u=x[WIDTH-3:0], v=y[WIDTH-3:0];
```

Removing the fractional MSB is equivalent to:

```text
x = rx·S/2 + u
y = ry·S/2 + v
0 ≤ u,v < S/2.
```

The center’s fractional integer is `rx·S/2+S/4` for X and `ry·S/2+S/4` for Y. Subtracting those centers cancels the region offset:

```text
D_x = S·d_x = u - S/4
D_y = S·d_y = v - S/4.
```

Thus all four regions use the same local midpoint `S/4`. Region selection changes the Taylor base and, at WIDTH=24, the quantization step, but the local-distance formula is shared.

The local MSB says which side of the midpoint the operand occupies:

```verilog
wire nx=~u[WIDTH-3], ny=~v[WIDTH-3];
```

`nx=1` means X is below its selected center. `ny` has the analogous meaning. At the center the sign flag is zero and the magnitude is zero. The correction sign is:

```text
sub = nx XOR ny.
```

| Position relative to center | Correction sign |
| --- | --- |
| Both operands below | Positive |
| Both above | Positive |
| Opposite sides | Negative |
| Either exactly at center | Zero magnitude; sign has no numerical effect |

## 6. Deriving all four base functions

With `A=5+2rx` and `B=5+2ry`, the centers are `c_x=A/4`, `c_y=B/4`. Therefore:

```text
B_region(X,Y) = (B·X + A·Y)/4 - A·B/16.
```

| Region | Taylor base |
| --- | --- |
| `00` | `1.25X + 1.25Y - 1.5625` |
| `01` | `1.75X + 1.25Y - 2.1875` |
| `10` | `1.25X + 1.75Y - 2.1875` |
| `11` | `1.75X + 1.75Y - 3.0625` |

Substituting the local coordinates and expressing the base in output integer units produces:

```text
S·B_region = 5(u+v)/4 + ry·u/2 + rx·v/2 + kS/16
k = 15 + 8rx + 8ry + 4rxry.
```

Consequently `k=15,23,23,35`. These are exact algebraic constants, not fitted error offsets. The factors `5/4` and `1/2` become shifts and additions rather than general coefficient multipliers.

For example, in region `01`, X remains near 1.25 while Y is near 1.75. The coefficient on X is 1.75, so the local X term receives the extra `u/2`. This explains why the RTL uses `ry` to gate the X contribution and `rx` to gate the Y contribution.

## 7. Elaboration: which circuit is actually built

The public top uses a constant generate condition:

```verilog
if (WIDTH != 24)
    approx_t_previous_precision #(WIDTH) core(...);
else
    approx_t_region_adaptive #(WIDTH) core(...);
```

This is an elaboration-time choice. It does not build both implementations and select between them at runtime.

- `WIDTH=8` builds the retained exact-distance implementation.
- `WIDTH=24` builds the region-adaptive quantization implementation.
- Other widths use the retained implementation, but the qualified configurations documented here are 8 and 24. The retained core explicitly rejects widths below 8.

The adaptive helper has width-dependent slices and shifts and should not be treated as a generally qualified standalone module at arbitrary widths merely because it declares a parameter.

## 8. WIDTH=24 parameters and signal inventory

![Adaptive datapath](figures/selected_region_datapath.svg)

| Parameter | Formula | WIDTH=24 value | Purpose |
| --- | --- | --- | --- |
| `SHIFT` | `W-9` | 15 | Fine distance step is `2^15` input units |
| `GUARD` | `(W<15)?17-W:2` | 2 | Extra fractional bits for internal accumulation |
| `IW` | `W+1+GUARD` | 27 | Internal aligned sum width |
| `CS` | `W-17+GUARD` | 9 | Correction product alignment shift |

| Signals | Width | Meaning |
| --- | --- | --- |
| `rx,ry` | 1 each | Region halves |
| `u,v` | 22 each | Local fractional integers |
| `nx,ny` | 1 each | Negative-distance flags |
| `sx,sy` | 1 each | Fine-rounding sticky bits, not distance signs |
| `fx,fy` | 7 each | Fine quantized magnitudes, 0–64 |
| `cx,cy` | 6 each | Coarse magnitudes, 0–32; these names are not center coordinates |
| `qx,qy` | 7 each | Selected magnitudes expressed in common fine-step units |
| `small_product` | 12 | 6×6 low-part product |
| `product` | 14 | Full endpoint-corrected magnitude product, at most 4096 |
| `pe,magnitude,correction` | 27 each | Extended, aligned and conditionally complemented correction |
| `ue,ve,uv` | 27 each | Extended local inputs and their sum |
| `t0…t3,offset` | 27 each | Base addends and aligned region constant |
| `a0…d1,result` | 27 each | Carry-save intermediate words and final sum |

The RTL deliberately extends values before left shifts. A shift does not automatically provide unlimited mathematical precision in Verilog; the destination/expression widths matter.

## 9. Fine quantizer: magnitude, guard and sticky logic

The fine integer step is:

```text
h_f = 2^SHIFT = S/256.
```

The desired magnitude is `round(|D_x|/h_f)` with ties away from zero. The RTL avoids a full-width signed subtract, absolute-value circuit and divider. It uses the local sign, selected high bits, complementing and rounding bits.

For WIDTH=24:

```text
u[20:15] = retained high portion
u[14]    = fine rounding guard bit
OR u[13:0] = fine sticky bit.
```

For a nonnegative distance, `u[21]=1`; its removal leaves the distance magnitude. Rounding increments whenever the guard bit is one. For a negative distance, the retained high portion is complemented and the increment must also account for the borrow/complement relationship:

```verilog
ax = nx ? (~u[SHIFT-1] | ~sx) : u[SHIFT-1];
fx = {1'b0, (u[WIDTH-4:SHIFT] ^ {6{nx}})} + ax;
```

| Distance sign | Guard | Sticky | Increment |
| --- | --- | --- | --- |
| Nonnegative | 0 | Either | 0 |
| Nonnegative | 1 | Either | 1 |
| Negative | 0 | Either | 1 |
| Negative | 1 | 0 | 1 |
| Negative | 1 | 1 | 0 |

The negative-side rule is not the positive guard rule copied to a complemented number. For local high field `H` and fractional remainder `r/h_f`, a negative magnitude equals `64-H-r/h_f`; complementing `H` yields `63-H`, so the increment is needed whenever the remainder is no greater than one half. The sticky bit distinguishes an exact half from a value beyond it.

At an exact half-step the magnitude rounds upward on both sides, hence the signed quantization is ties away from zero. This internal rule is separate from the final floating-point wrapper’s ties-to-even output rounding.

The `SHIFT==0` branch handles an integer-step specialization without referencing a negative guard index. It is not the branch used by WIDTH=24, where `SHIFT=15`.

## 10. Coarse quantizer and adaptive precision

The coarse step is twice the fine step:

```text
h_c = 2^(SHIFT+1) = S/128.
```

At WIDTH=24 the coarse retained high field is `u[20:16]`, guard is `u[15]`, and sticky is `OR u[14:0]`. The coarse sign/complement rounding follows the same principle as the fine quantizer.

The adaptive profile is:

| Region | X step | Y step | Selection |
| --- | --- | --- | --- |
| `00` | `1/256` | `1/256` | `fx, fy` |
| `01` | `1/256` | `1/128` | `fx, 2cy` |
| `10` | `1/128` | `1/256` | `2cx, fy` |
| `11` | `1/128` | `1/128` | `2cx, 2cy` |

```verilog
qx = rx ? {cx,1'b0} : fx;
qy = ry ? {cy,1'b0} : fy;
```

Appending a zero doubles the coarse count. Therefore every selected magnitude uses **fine-step units**, allowing one common multiplier and one rescaling path. A coarse magnitude of 10 and a fine magnitude of 20 denote the same distance after this conversion.

Refinement is directed toward lower-center axes, where equivalent absolute errors can represent a larger fraction of a smaller product. This is a precision-allocation policy, not a claim that it is globally optimal for every application distribution. No fitted per-region constant is added to the Taylor base.

## 11. Correction multiplier: why 6×6 can represent a 7-bit magnitude

The selected magnitudes satisfy `0≤qx,qy≤64`. Although each needs seven bits, its top bit can be one only for the endpoint 64, whose lower six bits are zero.

Write `qx=64a+b` and `qy=64c+d`, where `a,c` are endpoint flags. The ordinary product is:

```text
qx·qy = bd + 64ad + 64bc + 4096ac.
```

The RTL groups these as:

```text
low product              = qx[5:0] × qy[5:0]
first endpoint term      = (qx[6] ? qy : 0) << 6
second endpoint term     = (qy[6] ? qx[5:0] : 0) << 6.
```

The first endpoint term already includes the `4096` contribution when both inputs are 64. For valid bounded inputs the nonzero cases are disjoint:

- Neither endpoint: only the 6×6 product contributes.
- X endpoint only: only the first endpoint term contributes.
- Y endpoint only: only the second endpoint term contributes.
- Both endpoints: the first term produces `64<<6=4096`.

Consequently bitwise OR combines the three terms correctly. This is not a general replacement for adding arbitrary partial products; it relies on the endpoint invariant. Feeding a magnitude such as 65 would violate that reasoning.

The `use_dsp="no"` attribute expresses an implementation preference. The project’s DSP-free FPGA flow additionally constrains synthesis and checks mapped DSP usage. The attribute alone is not a universal resource guarantee across tools.

## 12. Scaling the correction into the accumulation domain

Each magnitude count denotes a real distance of `1/256`. Thus the real correction magnitude is:

```text
M_real = product / 256² = product / 65536.
```

The accumulation scale is `S·2^GUARD`. Therefore:

```text
M_internal = product · 2^(W-1+GUARD-16)
           = product << (W-17+GUARD)
           = product << CS.
```

For WIDTH=24, `CS=9`; every product count contributes 512 internal units. `pe` zero-extends the 14-bit product to `IW` before shifting. `magnitude` is the unsigned aligned correction magnitude.

## 13. Sign restoration without a separate subtractor

When `sub=0`, add `magnitude`. When `sub=1`, subtract it. Fixed-width two’s-complement arithmetic gives:

```text
-magnitude ≡ ~magnitude + 1  (modulo 2^IW).
```

The RTL conditionally complements all correction bits:

```verilog
correction = magnitude ^ {IW{sub}};
```

The missing `+1` is inserted into bit zero of the aligned region constant:

```verilog
offset = (ke << (WIDTH-5+GUARD)) | sub;
```

For WIDTH=24 that constant shifts left by 21 bits, so bit zero is guaranteed free. OR-ing `sub` therefore equals adding `sub` without disturbing the base constant. It is a two’s-complement carry-in, **not** an empirical error bias.

The correction words are unsigned buses carrying modular encodings. A negative correction appears as a complemented word plus its carry-in; the combined result remains a nonnegative product. Zero magnitude with a negative flag also works: all-ones plus one wraps back to zero in the aligned sum.

## 14. Generating the Taylor base with shifts and gates

The integer base derived earlier is encoded at the shared guard scale:

| Signal | RTL operation | Decoded contribution |
| --- | --- | --- |
| `uv` | `ue+ve` | `u+v` |
| `t0` | `uv<<GUARD` | `u+v` |
| `t1` | `uv<<(GUARD-2)` | `(u+v)/4` |
| `t2` | `ry ? ue<<(GUARD-1) : 0` | `ry·u/2` |
| `t3` | `rx ? ve<<(GUARD-1) : 0` | `rx·v/2` |
| Constant portion of `offset` | `ke<<(W-5+GUARD)` | `kS/16` |

Adding `t0+t1` forms `5(u+v)/4`. The conditional terms change the appropriate slope for the selected center. Two guard bits preserve the quarter-unit contributions rather than rounding each term independently.

This path does contain the ordinary addition `uv=ue+ve`. The statement “one final carry-propagating adder” refers to the final compression of the aligned base/correction operands; it does **not** mean the entire design has only one adder or only one carry-dependent operation. Quantizer increments, the multiplier implementation and shared input summation also have cost.

## 15. Carry-save compression: following every stage

A 3:2 compressor transforms three same-width operands without propagating a carry across the word:

```text
sum   = p XOR q XOR r
carry = ((p AND q) OR (p AND r) OR (q AND r)) << 1
p+q+r ≡ sum+carry  (modulo 2^IW).
```

The XOR produces the parity at each bit. The majority function produces the carry to the next bit. Unlike an ordinary three-operand expression synthesized as serial adders, these per-bit operations do not need to wait for a carry to ripple across the word at each compression stage.

The six initial operands are `t0,t1,t2,t3,offset,correction`:

| Stage | Inputs | Outputs | Meaning |
| --- | --- | --- | --- |
| A | `t0,t1,t2` | `a0,a1` | Compress three base terms |
| B, parallel with A | `t3,offset,correction` | `b0,b1` | Compress remaining base/sign/correction terms |
| C | `a0,a1,b0` | `c0,c1` | Reduce three of the four remaining words |
| D | `c0,c1,b1` | `d0,d1` | Reduce to two words |
| Final CPA | `d0+d1` | `result` | Resolve all carries into one conventional binary number |

Every stage preserves the arithmetic sum modulo the internal width. Carry-save compression changes how the sum is computed, not its intended value. A and B operate in parallel; C and D follow them; the final CPA settles the remaining carry chain. The longest physical path depends on mapping and routing as well as these logical dependencies.

## 16. Guard-bit removal and output interpretation

The standalone assignment is:

```verilog
assign f={{(WIDTH-1){1'b0}},result[IW-1:GUARD]};
```

For WIDTH=24 it keeps `result[26:2]` and prepends 23 zeros. Removing the two low guard bits floors the positive reconstructed value at scale `S`. It does not perform round-to-nearest-even.

All base and correction terms are combined before this final removal. For a subtraction, dropping fractional portions from the base and correction independently could produce a different integer answer. Keeping the terms aligned until the end avoids that premature rounding error.

`GUARD` describes the internal accumulation representation. It should not be confused with a floating-point rounding guard bit extracted later by a wrapper.

## 17. WIDTH=8 retained implementation, component by component

The public WIDTH=8 top selects `approx_t_previous_precision`. Its parameters become:

| Parameter | Value | Purpose |
| --- | --- | --- |
| `SHIFT` | 0 | Local distances are exact integers |
| `GUARD` | 7 | Retains the full correction’s fractional output precision internally |
| `IW` | 16 | Aligned accumulation width |
| `BW` | 11 | Width of quarter-output-unit base expressions |
| `CORR_SHIFT` | 0 | Distance product already has the correct internal scale |

Here `S=128`, `u,v∈[0,63]`, and the local midpoint is 32. The desired magnitudes are exactly `|u-32|` and `|v-32|`:

```verilog
qx = negative_x ? ({1'b0,~u[4:0]} + 6'd1) : {1'b0,u[4:0]};
```

For `u<32`, `~u[4:0]+1` gives `32-u`. For `u≥32`, the lower five bits give `u-32`. Thus the six-bit magnitude spans 0–32 without distance quantization error.

The correction uses a 5×5 low-part product and endpoint terms at magnitude 32. The proof is the same as Section 11 with endpoint `2^5` instead of `2^6`. This is why a 5×5 multiplier can suffice even though the full normalized inputs have seven fractional bits.

The base is constructed in **four times output-integer units**, denoted `base4`:

```text
base4[0] = 5(u+v) + 15S/4
base4[1] = base4[0] + 2u + 2S
base4[2] = base4[0] + 2v + 2S
base4[3] = base4[0] + 2(u+v) + 5S.
```

The source constants implement these scales:

- `OFFSET00 = 15<<(W-3) = 15S/4`.
- `OFFSET_HALF = 1<<W = 2S`.
- `OFFSET_BOTH = 5<<(W-1) = 5S`.

The region bits select one `base4` value. Extending and shifting it by `GUARD-2` converts quarter-output units into internal guard units. At WIDTH=8 that shift is 5.

The sign-restored correction, the selected base and a separate one-bit subtraction carry enter one 3:2 compressor. A final CPA adds its sum and shifted carry. Removing seven guard bits gives the public result.

The exact integer distance product divided by `S=128` can contain seven fractional output-integer bits, explaining the retained seven guard bits. The result is the **exact truncated normalized product** for the qualified WIDTH=8 core. It is not an untruncated real product on the public integer output bus.

For retained widths above 8, `SHIFT>0` enables quantization with step `S/128`; exact WIDTH=8 behavior should not be generalized to those widths.

## 18. Worked WIDTH=8 example: a negative correction

Choose encoded inputs `x=16`, `y=48`. Then:

```text
S = 128
X = 1+16/128 = 1.125
Y = 1+48/128 = 1.375.
```

Both fractional MSBs are zero, so region `00` selects center `(1.25,1.25)`. Local distances are `D_x=16-32=-16` and `D_y=48-32=+16`. Therefore `qx=qy=16` and `subtract_bias=1`.

```text
Real Taylor base = 1.25(1.125+1.375)-1.5625 = 1.5625
Real correction  = (-16/128)(16/128) = -0.015625
Reconstructed P  = 1.546875
Scaled output    = 128 × 1.546875 = 198.
```

Following the implementation:

| Step | Value |
| --- | --- |
| `sum_uv` | 64 |
| `base4[0]` | `5×64+480 = 800` |
| Internal base | `800<<5 = 25,600` |
| Correction magnitude | `16×16 = 256` |
| Internal corrected result | `25,600−256 = 25,344` |
| Public output | `25,344>>7 = 198` |

The exact product is also `1.125×1.375=1.546875`. The small distance multiplier repairs the linear estimate exactly for this example.

## 19. Worked WIDTH=24 example: quantization causes a small residual

Choose region-00 operands:

```text
X = 1 + 129/1024 = 1.1259765625
Y = 1 + 385/1024 = 1.3759765625
x = 1,056,768
y = 3,153,920
S = 8,388,608.
```

Their exact center distances are `d_x=-127/1024` and `d_y=129/1024`. Region `00` uses the fine step `1/256=4/1024`. Both magnitudes round to 32 counts, corresponding to `128/1024`; the correction is negative.

```text
Taylor base       = 3205/2048
Quantized product = −(32/256)(32/256) = −1/64
Approximate P     = 3173/2048
Exact X·Y         = 1624577/1048576.
```

The normalized error is `−1/1048576`. In the public output scale:

| Quantity | Value |
| --- | --- |
| Scaled Taylor base | 13,127,680 |
| Scaled quantized correction | −131,072 |
| Approximate output | 12,996,608 |
| Exact scaled product | 12,996,616 |
| Difference | −8 output units |

In the actual internal domain, `product=1024`, `magnitude=1024<<9=524,288`, and `GUARD=2` keeps four internal units per public output unit. The correction sign is applied before the final sum. This example has no final truncation ambiguity: the eight-unit discrepancy is caused by distance quantization.

## 20. Companion modules and full-format operation

The selected `approx_t.v` handles normalized fractions. Application wrappers add sign, normalization, exponents and format rounding. They are not optional details when comparing full-format accuracy.

### Guard-preserving companion

[approx_t_guarded.v](../RTL_proposed_Approx_t_Parallel_four_regions/approx_t_guarded.v) mirrors the selected-region arithmetic and adds `OUTPUT_FRAC`. It returns the normalized result at scale `S·2^OUTPUT_FRAC` rather than discarding all additional fractional precision at the public core boundary. Its guard width is at least both the implementation minimum and the requested output fraction count. The output shifts right by `GUARD-OUTPUT_FRAC`.

FP32 uses WIDTH=24 with `OUTPUT_FRAC=2`. These extra bits support later product normalization and format rounding. They cannot recover information already lost by distance quantization, nor do they make the approximate core an exact 24×24 significand multiplier.

### Exact small-integer specialization

`approx_t_integer_product` in the companion file applies the four-region identity directly to raw integer operands. At WIDTH=8 the raw centers are 64 and 192. Local distances are exact, and the low correction multiplication is 6×6 with endpoint support. This avoids normalizing small integers and then losing bits when shifting the normalized output back to raw product scale.

This helper and the public normalized WIDTH=8 core have different input interpretations and correction widths. The public normalized core’s 5×5 claim does not describe every wrapper’s elaborated circuit.

### Unsigned, signed and fixed-point wrappers

- [unsigned_int_mul.v](../RTL_proposed_Approx_t_Parallel_four_regions/unsigned_int_mul.v) uses the exact raw helper at WIDTH=8. The wider path uses leading-one detection, normalization, a guarded core and rescaling; zero inputs are handled explicitly.
- [signed_int_mul.v](../RTL_proposed_Approx_t_Parallel_four_regions/signed_int_mul.v) forms unsigned magnitudes, multiplies them and restores the XOR of operand signs. The magnitude representation supports the most-negative 8-bit input, −128.
- [fixed_point_mul.v](../RTL_proposed_Approx_t_Parallel_four_regions/fixed_point_mul.v) similarly multiplies magnitudes, then performs one final round-to-nearest-even after shifting by the fractional-bit count. With the default 8-bit Q4.4 inputs, the 16-bit result retains four fractional bits, giving Q12.4 rather than Q8.8. Its rounding increment uses the discarded guard bit and either sticky bits or an odd retained least-significant bit.

### Floating-point wrappers

[four_region_float_mul.v](../RTL_proposed_Approx_t_Parallel_four_regions/four_region_float_mul.v) supplies common finite arithmetic and format packaging. [four_region_normalize.v](../RTL_proposed_Approx_t_Parallel_four_regions/four_region_normalize.v) normalizes significands, including subnormals. The processing sequence is:

1. Extract sign, exponent and fraction; identify zero, NaN and infinity where the format supports infinity.
2. Form and normalize the significand; adjust a signed exponent for any normalization shift.
3. Feed fractional significand fields into the selected-region core or guarded companion.
4. Normalize a product that reaches `[2,4)` and increment the result exponent.
5. Shift and jam low bits for underflow so lost nonzero information contributes to sticky rounding.
6. Round to the destination significand with ties to even, and handle rounding carry.
7. Apply exponent overflow/underflow and exceptional-value rules; package the result sign and fields.

The FP8 wrapper uses E4M3FN with bias 7, signed zero, subnormals, finite saturation at ±448 and canonical NaN `0x7f`. It has no infinity encoding. The FP32 wrapper uses the binary32 encoding, gradual underflow, overflow to infinity and canonical NaN `0x7fc00000`. It exposes no exception flags. Correct exceptional encodings and final rounding are separate from the finite mantissa’s approximation error.

## 21. Error behavior, implementation cost and evidence

If quantized signed distances differ from exact distances by `ε_x,ε_y`, then before output truncation:

```text
P_approx−XY = d_xε_y + d_yε_x + ε_xε_y.
```

For nearest-step quantization with steps `h_x,h_y` in normalized units, a conservative bound is:

```text
|error| ≤ |d_x|h_y/2 + |d_y|h_x/2 + h_xh_y/4.
```

For selected regions `|d_x|,|d_y|≤1/4`. Finer steps reduce this residual; smaller regions alone do not eliminate it. The public output also floors to units of `1/S`. Full-format rounding, subnormal handling and saturation contribute separate error relative to mathematical multiplication.

Hardware economy comes from shared local coordinates, bounded correction operands, shift-based constant coefficients, a single correction multiplier, aligned guard bits and carry-save accumulation. It does not mean multiplication, quantization and selection are free. The adaptive 6×6 product is wider than the retained 5×5 product. Whether the overall design uses less area depends on the rest of the optimized circuit and the target implementation. A source comment about historical mapped cost is not a technology-independent guarantee that every wrapper is smaller than the original.

The captured results in [RESULTS_REPORT.md](RESULTS_REPORT.md) provide the following context:

| Measured quantity | Original proposed | Selected four-region |
| --- | --- | --- |
| Normalized WIDTH=8 MAPE | 0.127460% | 0% against truncated reference |
| Normalized WIDTH=24 MAPE | 0.0704205% | 0.0126891% |
| FP32 rounded-reference MAPE | Legacy wrapper has severe format-related errors | 0.00955893% |

The WIDTH=24 normalized improvement is approximately 81.98%. FP32 remains approximate: low mean relative error coexists with many nonidentical exact-reference bit patterns. Current selected-region FP32 FPGA power results failed activity validation; do not claim validated power superiority for those cases. See the complete results report for methodology, failures and equal-quality comparison limits.

The main runner exhausts the 65,536 raw 8-bit input combinations per format. Normalized WIDTH=8 exhausts 16,384 fractional input pairs. FP32 and WIDTH=24 core tests use deterministic 65,536-pair sampled datasets, not exhaustive domains. Independent approximate models check implementation agreement separately from exact multiplication error. This report was prepared by source inspection and arithmetic checks; it does not claim a new simulation or synthesis run.

## 22. How the separate four-output computation design differs

The sibling `RTL_proposed_Approx_t_Parallel_four_computation` exposes four operand pairs and four outputs. Its four lanes use centers 00, 01, 10 and 11 permanently. Each lane receives full normalized input fields, computes signed distances to its own fixed center, quantizes them, forms its own base/correction and produces its own result.

Unlike this selected-region circuit, it has no common output mux and does not automatically send a pair to its closest center. A lane can evaluate out-of-region operands, requiring wider distance handling than the selected core’s bounded endpoint representation. Its guarded fixed-lane implementation uses a general quantized product rather than assuming every input pair satisfies the selected-region distance bound. Reusing the endpoint OR trick outside its valid range would be incorrect.

Four occupied lanes can deliver four products per benchmark clock, with greater total area. A dispatcher could send pairs to their matching centers, but would introduce queues/routing and utilization constraints. Those components are not present. The full-domain per-lane FP32 test therefore has a different accuracy profile from the selected-region test.

If the application needs one pair with automatic nearest-region selection, use the design explained in Sections 2–21. If it needs four independent simultaneous pairs, use the sibling interface and account for fixed-center behavior and occupancy.

## 23. Component checklist for future changes

| Component or invariant | What must stay consistent |
| --- | --- |
| Fractional input encoding | The implicit leading 1 and scale `S` |
| Region bits | Half-domain selection and region ordering `2rx+ry` |
| Local coordinates | Removing the correct MSB and midpoint `S/4` |
| Quantizer | Sign complement, guard/sticky treatment and tie convention |
| Common fine-step units | Doubling coarse counts before multiplication |
| Endpoint multiplier | Magnitudes bounded by exactly 32 or 64 as appropriate |
| Correction scale | `CORR_SHIFT` or `CS` must match distance and guard units |
| Taylor coefficients | Cross-axis region gates and exact region constants |
| Two’s-complement restoration | Complement and inserted `+1` must remain paired |
| Carry-save tree | Carry words shifted once; all operands aligned to one scale |
| Final output | Public truncation versus guarded fractional preservation |
| Wrappers | Raw-product, fixed-point and floating-point contracts differ |
| Verification | Exact/model references, boundary cases, endpoint cases and coverage labels |

Useful boundary checks include the normalized minimum, maximum encoded fraction, both region edges, each TEP, one unit on either side of a TEP, fine/coarse half-step ties, zero correction and both endpoint magnitudes. Changing a quantizer width requires revisiting the endpoint proof, product scaling, output guards and all applicable independent models.

## 24. Layperson’s explanation

Imagine a map with two directions. One direction tells us the first number, and the other tells us the second number. We divide the map into four small neighborhoods. Each neighborhood has a familiar meeting point in its middle.

When two numbers arrive, the circuit first finds their neighborhood. It starts with a quick estimate based on that neighborhood’s meeting point. Because the meeting point is nearby, the estimate is already fairly close.

Next it asks: “How far is the first number from the middle? How far is the second?” These two small distances tell it how to fix the estimate. It multiplies the distances and either adds or subtracts the answer. If the numbers are on the same side of their middle points, it adds; if they are on opposite sides, it subtracts.

The clever part is that multiplying these small distances needs a much smaller multiplication circuit than multiplying every original bit directly. The four neighborhoods share that little correction circuit. The hardware uses simple wiring shifts, small additions and a carefully organized final sum to keep the work economical.

For the tested small normalized inputs, it keeps the distances exactly, so the correction reconstructs the product exactly up to the output’s allowed precision. For large significands, it measures distances with a ruler that has a limited number of marks. Rounding a distance to a nearby mark saves hardware but can leave a tiny error. The 24-bit version puts closer ruler marks in selected regions to reduce that error.

The current file handles one multiplication at a time through one output. Having four neighborhoods does not mean it gives four different answers at once. The separate four-output design is like having four workers, each with a permanent meeting point, each receiving its own pair of numbers. Those workers can work simultaneously, but together need more hardware and must be given suitable work to obtain the intended accuracy and throughput.

The complete operation is: **pick a nearby center, make a quick estimate, measure two short distances, multiply those distances, and use that small correction to improve the answer.**
