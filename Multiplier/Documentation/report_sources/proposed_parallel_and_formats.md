# Part III — Independent computations, pipeline stages, power modes and datatype details

## III.1 Selected-region versus fixed independent lanes

The selected-region circuit chooses `rx,ry` from one input pair and shares its correction hardware. Four-computation instead instantiates four simultaneous independent fixed-center lanes. Public normalized ports are `x0/y0→f0` through `x3/y3→f3`; wrappers expose `A0/B0→R0` through `A3/B3→R3`. There is no output selector, automatic region dispatcher or arbiter.

Lane 0 uses center (1.25,1.25), lane 1 (1.25,1.75), lane 2 (1.75,1.25), lane 3 (1.75,1.75). Each lane can evaluate full-domain normalized inputs, even outside its nominal quadrant. That requires general signed distances with larger magnitudes; the selected-region endpoint invariant cannot simply be assumed. Region-specific external routing is permitted, but was not included in measured resource counts.

## III.2 Fixed-center normalized kernel: parameters, widths and units

The combinational guarded kernel uses `N=2W+4`, `AX=5 or 7` from REGION/2 and `AY=5 or 7` from REGION%2. SCALE is the signed N-bit integer S. Fractional center integers are `CX=(AX−4)S/4`, `CY=(AY−4)S/4`. Inputs are zero-extended and interpreted as signed nonnegative values before center subtraction.

```text
xe = signed({0,x}); ye = signed({0,y})
dx = xe−CX; dy = ye−CY
mx = abs(dx); my = abs(dy)
```

At W=24, `SX=W−9+REGION/2` and `SY=W−9+REGION%2`: lower-center axes use S/256 and upper-center axes S/128. Other qualified W=8 uses SX=SY=0, hence exact integer distances. `QX=W−SX` and `QY=W−SY` size the magnitudes. Unlike the selected-region implementation, coarse counts remain in their native per-axis units; the correction rescales by `2^(SX+SY)` after multiplication.

```text
qx = (mx + (SX>0 ? 2^(SX−1) : 0)) >> SX
qy = (my + (SY>0 ? 2^(SY−1) : 0)) >> SY
small_product = qx*qy
magnitude = zero_extend(small_product) << (SX+SY)
```

The multiplication is unsigned magnitude multiplication, followed by a sign decision. The base numerator is represented at scale S²:

\[
N_B=(AY\,x+AX\,y)S/4 +(4AX+4AY-AX\,AY)S^2/16.
\]

AX/AY values 5 and 7 become shifts/additions or shifts/subtractions. The final numerator is `N_B ± magnitude`, with sign determined by the distance-sign XOR. Output shifting by `W−1−OUTPUT_FRAC` converts S² units to `S·2^OUTPUT_FRAC`. The wide N-bit intermediates preserve signed distances and constants; the result is nonnegative for the qualified operand domain, though some intermediate terms are negative.

W=8, OUTPUT_FRAC=0 returns the exact truncated normalized product for every tested input and center, including out-of-region values. W=24 retains quantization residual. This architecture intentionally supports full-domain fixed-center evaluation; independent lanes do not imply nearest-center accuracy for arbitrary incoming operands.

## III.3 Raw integer identity and exact small-format specialization

For raw unsigned W-bit operands let `C_A=(REGION/2 ? 3 : 1)2^(W−2)` and `C_B=(REGION%2 ? 3 : 1)2^(W−2)`. Then:

\[
AB=C_B A+C_A B-C_A C_B +(A-C_A)(B-C_B).
\]

For W=8 the raw centers are 64 or 192, not 32 or 96: the raw helper uses eight operand bits whereas the public normalized W=8 core stores seven fractional bits. Combinational quad helpers form exact signed distances and their product with adequate width, add the constant-coefficient base and return the low 2W bits of the exact nonnegative result. This avoids normalize-and-shift-back precision loss.

The selected-region raw helper uses the same identity in shared local coordinates, with a bounded 6×6 low-part product plus endpoints. The independent helper uses fixed signed raw distances, which must also cover out-of-region operands. The pipelined RAW kernel uses unsigned exact distance magnitudes, their sign XOR and the same raw base identity. None of these facts imply that every format wrapper contains a 5×5 multiplier: that size refers to a particular normalized correction path.

## III.4 Why and where the quad is pipelined

The pipelined directory creates real boundaries inside the arithmetic. It does not merely delay a combinational multiplier's output. Each lane has four registered stages:

| Stage | Combinational work before the register | State kept for this transaction |
| --- | --- | --- |
| S1 | Input magnitude/normalization as applicable; distances; quantization; fixed-coefficient base | `qx1,qy1,base1,sub1,v1` and first metadata copy |
| S2 | `qx1*qy1` | `p2,base2,sub2,v2` and second metadata copy |
| S3 | Scale product; restore correction sign; CSA; final CPA; normalized/raw rescaling | `product,out_valid` inside kernel and third metadata copy |
| S4 | Format-specific sign restoration, fixed rounding or float normalization/round/pack | Public `R`/`f` and public `out_valid` |

The kernel uses N=2W+4. In RAW mode, SX=SY=0 and QX=QY=W; in normalized mode the fixed-center steps described above remain unchanged. The aligned correction is conditionally complemented, with a one-bit carry-in representing subtraction. The base, correction and carry-in form the three CSA operands, and a final CPA resolves them within S3. The normalized lane simply registers the reconstructed product in S4; full formats use that stage for their final conversion.

A transaction stable before edge E0 is captured in S1 at E0, S2 at E1, S3 at E2 and the public result at E3 after nonblocking updates settle. A downstream synchronous consumer can capture that visible result at E4. “Four stages” refers to these four register captures, not an ambiguous claim of four extra cycles after an already registered request. Continuous valid input gives initiation interval one per lane, hence four products per clock at full quad occupancy after fill.

The arithmetic lane and kernel each carry matching valid state. A bubble shifts through the original pipeline without becoming a result. Reset is synchronous, active high, and clears valid and data registers. There is no output-ready input: downstream logic must accept every valid output or reserve storage before work is issued.

## III.5 Metadata alignment and actual current cost

The current pipeline stores operand arrays `ad[0:2]` and `bd[0:2]`. Their purpose is to let the finishing logic reconstruct sign/exponent/special-value information corresponding to the same transaction as the S3 product. Feeding current input signs into an older product would silently corrupt streaming results, so metadata delay is mandatory.

For integer/fixed outputs, the finishing sign is the XOR of the delayed operand sign bits. For float outputs, the current implementation uses a combinational codec preparation view and a finishing view. The preparation view supplies normalized fractions with a dummy product; its unused packed output can be removed by synthesis. The finishing view receives delayed operands and the actual pipelined product. Its unused normalized outputs can be removed, but exponent/classification reconstruction may still duplicate logic required for the finishing result.

This choice prioritizes bit-consistent reuse of existing format behavior; it is not necessarily minimal metadata hardware. Compact sign/exponent/classification registers were discussed as a future optimization, but **have not been implemented** in these measured designs. The source appendix shows the actual full operand delay arrays. Additional registers and clock activity explain why higher achieved frequency need not improve energy/product.

## III.6 Runtime power modes: one physical multiplier, not two designs

The power-mode directory retains all four arithmetic lanes. All top modules add `low_power_mode` and `in_ready0…3` to the original pipelined ports. A single shared `power_mode_control` generates the enables:

```text
ready = rst ? 0000 : (!low_power_mode ? 1111 : (phase ? 1100 : 0011))
phase_next = rst ? 0 : (low_power_mode ? ~phase : 0).
```

The phase register also has FPGA initialization to zero, defining startup for the OOC replay with reset tied inactive. Normal synchronous reset still has priority. X is the horizontal axis of the region map, so the left vertical pair is lanes 0 and 1; the right vertical pair is lanes 2 and 3.

| Edge in sustained low mode | Enabled pair | Disabled pair |
| --- | --- | --- |
| First after reset/high-mode entry | Left: 0,1 | Right: 2,3 |
| Next | Right: 2,3 | Left: 0,1 |
| Following | Left: 0,1 | Right: 2,3 |

The pair controls **all stages of its lanes**, not just input acceptance or final outputs. Kernel registers and metadata update only when ce is true. Inactive stages retain in-flight data until their next enabled edge. The public result register also holds. Thus a left-lane low-mode transaction goes through S1 at E0, S2 at E2, S3 at E4 and S4 at E6. A right-lane transaction can start at E1 and finish at E7. Runtime mode transitions change global-cycle latency while preserving the four-enabled-edge sequencing.

An input transfers only when `in_valid && in_ready` at the rising edge. The producer must hold an offered pair until acceptance. `in_ready` reflects the upcoming edge; after an edge the phase advances, so the post-edge ready pair need not be the pair that just produced results. Each public output valid is a one-global-cycle completion pulse. It is explicitly cleared on disabled edges even though data state holds, avoiding double-counting one result across two cycles. The internal kernel valid remains retained with its data.

There is no shared FIFO, region router, output arbiter or per-lane kill mechanism. Mode changes are synchronous controls that must meet timing; asynchronous mode synchronization is external. Reset cancels every lane's pending work and returns to the left pair. Output buffering and RISC-V cancellation/tag logic remain outside this multiplier.

## III.7 Operand isolation, clock enables and what is not power gating

A lane's frontend uses `aa=(ce && in_valid)?A:ad[0]` and the analogous bb. This reuses the retained operand instead of adding a second full holding-register bank. It prevents inactive changing input buses from continuously exciting normalization, magnitude, distance and base logic. Even an enabled bubble reuses a retained operand for frontend preparation, while older valid operations continue through the lane.

`if (ce)` inside synchronous register processes maps to FPGA register enables or equivalent mapped logic. It does **not** disconnect the supply or stop the global clock network. Leakage, shared clocks and measurement-wrapper overhead remain. Result-valid control still has the small amount of activity needed to emit pulses and clear them.

No generated fabric clocks, BUFGCE pair clocks, ASIC retention/isolation power cells or UPF power intent have been added. Dedicated clock-buffer gating, compressed metadata and run-fast-then-idle were recommendations only. Do not attribute their prospective benefits to the recorded power-mode results.

Four products per clock in high mode requires four physical arithmetic lanes at this clock. Low mode changes duty cycle and throughput, not instantiated lane count. One shared phase bit and reused operand storage limit added control hardware, but the measured LUT/FF overhead is still real.

## III.8 All datatype contracts and wrapper sequence

| Format | Input meaning | Output meaning | Current corrected finishing behavior |
| --- | --- | --- | --- |
| Unsigned | A,B are uint8 | 16-bit unsigned raw product | Exact small-format identity |
| Signed | A,B are int8 two's complement, −128…127 | 16-bit signed product | Unsigned magnitude multiplication then sign restoration |
| Fixed | Signed Q4.4, range −8…7.9375 | Signed 16-bit Q12.4, four fractional bits | Full raw product, one RNE shift by four, then sign restoration |
| FP8 | E4M3FN, sign/exponent/fraction = 1/4/3, bias 7 | E4M3FN | Subnormals, signed zero, finite saturation to ±448, canonical NaN 0x7f |
| FP32 | binary32 fields 1/8/23, bias 127 | Approximate finite binary32 arithmetic with corrected encoding | Subnormal normalization, product guards, jammed shifts, final RNE, infinity overflow, canonical NaN 0x7fc00000 |

For fixed inputs whose encoded signed integers are a,b, real operands are a/16,b/16. The exact raw product ab has eight fractional bits. A Q12.4 output therefore requires `R_encoded = RNE(ab/16)`, not simply returning ab as Q8.8. Rounding unsigned magnitude before restoring sign gives symmetric ties-to-even behavior. For shift D, increment is `discarded_guard && (discarded_sticky || retained_LSB)`. Example: magnitude 24 shifted by four is exactly 1.5, which rounds to even encoded 2; magnitude 40 is exactly 2.5 and also rounds to encoded 2. Restore the original product sign afterward.

FP8 E4M3FN uses exponent 15 fraction 0–6 as finite values; fraction 7 denotes NaN. It has no infinity encoding. Maximum magnitude encoding is 0x7e=448. Zero and subnormal exponents are not treated as implicit-leading-one normals. The corrected shared floating codec builds a significand from the exponent-nonzero bit and fraction, pads it to CW, and uses balanced normalization. Its shift detector pads to a power-of-two width and tests successively smaller upper blocks, sharing normalization and leading-zero information.

The signed exponent calculation starts with encoded exponent minus bias, adds the subnormal exponent adjustment and subtracts the normalization shift. Float wrappers use CW=8, CF=0 for FP8; CW=24, CF=2 for FP32. The product is normalized when its top significand bit indicates magnitude at least 2. Right shifts use jamming: all lost nonzero bits are OR-ed into the low sticky position. Underflow aligns the result to the minimum exponent before rounding, allowing gradual subnormal output. RNE increments on guard and either sticky or odd retained LSB; a rounding carry can renormalize and increment the exponent.

Special-value resolution then applies the format's NaN, infinity, zero and saturation rules. FP32 zero×infinity returns canonical NaN; NaN takes priority; result sign is the operand-sign XOR for ordinary finite/zero/infinity results. No floating exception flags are exposed. These are approximate multipliers, not fully exact IEEE fused operations: the quantized mantissa product can differ from exact multiplication even when final encoding logic is correct.

All public proposed interfaces are mask-free. Combinational quad channels have no clock/valid; pipeline channels add clock/reset/valid; power-mode channels additionally require ready-qualified inputs. Smaller formats do not need to be converted to FP32 to use their own wrappers. Parameter declarations beyond the qualified widths/formats are not evidence of complete verification at arbitrary widths.
