# MAC processing elements for the copied proposed multipliers

These synthesizable MAC wrappers target later systolic-array construction. They do not implement the complete array, memory interface or RISC-V controller. Original multiplier RTL and `Multiplier/Results_Analysis` are unchanged. No FPGA area, timing or power claim is made for these new MACs without implementation measurements.

## Designs and build isolation

| Runner design | Copied multiplier directory | Independent MAC lanes | Multiplier behavior |
| --- | --- | --- | --- |
| `proposed` | `../RTL_proposed_Approx_t` | 1 | Original approximate, combinational |
| `four-regions` | `../RTL_proposed_Approx_t_Parallel_four_regions` | 1 | Input selects nearest region, combinational |
| `four-computation` | `../RTL_proposed_Approx_t_Parallel_four_computation` | 4 | Independent fixed-center lanes, combinational |
| `four-computation-pipeline` | `../RTL_proposed_Approx_t_prallel_four_computation_pipeline` | 4 | Independent fixed-center lanes, four registered multiplier stages |

Each build uses exactly one copied multiplier directory. Their public module names overlap, so compiling all directories together is incorrect. The runner selects sources and defines automatically: `MAC_QUAD` for four lanes, additionally `MAC_PIPE` for the registered multiplier. The spelling `prallel` is the existing source directory name.

The common top is [accelerator_mac.v](RTL/accelerator_mac.v). Each of the four lanes has its own operands, accumulator, validity, initialization and completion controls. There is no cross-lane reduction or shared exponent alignment. Sharing one adder would serialize four simultaneous products; this implementation retains independent throughput.

## Datatypes and arithmetic contract

| FORMAT | Runner name | Inputs at default width | Product | Accumulator |
| --- | --- | --- | --- | --- |
| 0 | unsigned | Unsigned 8-bit | Unsigned 16-bit | Unsigned 24-bit at default MAX_TERMS=256 |
| 1 | signed | Signed two's-complement 8-bit | Signed 16-bit | Signed 24-bit |
| 2 | fixed | Signed Q4.4 | Existing signed 16-bit product with four fractional bits | Signed 24-bit, still four fractional bits |
| 3 | fp8 | E4M3FN 8-bit | Existing E4M3FN rounded product | Binary32, exact widening then FP32 addition |
| 4 | fp32 | Binary32 32-bit | Existing approximate binary32 product | Binary32 |

Set `FORMAT` at elaboration. Only the selected arithmetic is instantiated. `WIDTH` defaults to 32 for FP32 and 8 otherwise. Default integer/fixed accumulator width is

\[
AW=2\,WIDTH+\lceil\log_2(MAX\_TERMS)\rceil.
\]

This conservatively accommodates up to MAX_TERMS full-width products from zero. It does not enforce a term count or prevent overflow after longer sequences or a large externally supplied partial sum. `overflow` is sticky within a local accumulation, resets with `clear`, and reports the current operation in external mode. Integer overflow wraps modulo 2^AW; there is no silent saturation. AW must be at least the product width. For floating formats AW must be 32. The verified configurations use WIDTH=8 for integer/fixed/FP8 and WIDTH=32 for FP32; other legal parameterizations are not claimed exhaustively validated.

Fixed-point scale is preserved: add equal-scale raw signed integers. Do not add product bit patterns as Q8.8, since the copied fixed-point wrappers already round or truncate to four fractional bits. This preserves each multiplier's existing semantics. It does not recover product bits discarded by that wrapper.

For floating formats, accumulation is **non-fused**:

\[
p_t=\operatorname{Multiplier}(a_t,b_t),\qquad
s_{t+1}=\operatorname{RNE}_{32}(s_t+\operatorname{Widen}(p_t)).
\]

For FP32, Widen is identity. For FP8, it maps finite E4M3FN values exactly into binary32, including subnormals and signed zero; FP8 NaNs become canonical binary32 NaN. Products that saturated to FP8's finite maximum remain saturated; widening cannot restore their true product. This is not an exact dot product or IEEE fused FMA. The original proposed multiplier's approximation and exceptional-value behavior remain inherited, not repaired by adding an accumulator.

### Exponent alignment and normalization

[mac_fp32_add.v](RTL/mac_fp32_add.v) uses one compact floating-point addition path per lane:

1. Decode hidden mantissa bits and effective exponents; subnormal effective exponent is one.
2. Select the larger magnitude using exponent and significand comparison. Exponents are compared/subtracted for alignment; exponents are not simply added when adding floating values. Product exponent formation belongs to the copied multiplier.
3. Right-shift the smaller significand by the exponent difference, preserving a sticky bit. Three low guard/round/sticky bits support round-to-nearest, ties-to-even.
4. Add equal-sign magnitudes or subtract opposite-sign magnitudes. The larger magnitude supplies the result sign, except the defined exact-zero cases.
5. Handle addition carry with a one-bit shift. For cancellation, a balanced 16/8/4/2/1 leading-zero network finds the left shift; shifting stops at the minimum normal exponent to preserve gradual underflow.
6. Round once to binary32 and pack the result. NaNs are canonicalized; opposite infinities yield NaN; overflow yields signed infinity. No IEEE exception-flag vector is provided. The separate `overflow` signal marks a finite-input addition that overflows to infinity.

This uses a 32-bit feedback register per floating lane rather than a full-exponent-range superaccumulator. That reduces stored state, but accepts sequential rounding error. Normalizing only after an entire FP32 dot product would require a wider or block-scaled accumulator with a different precision/range contract. It is not a free substitution.

The current FP32 feedback addition is combinational between accumulator registers. Its alignment, addition and normalization are one feedback-stage timing path. Four-stage multiplier timing results do not establish this MAC's maximum clock. If timing fails at the intended array clock, use interleaved independent accumulation contexts or a carefully designed pipelined floating accumulator; simply registering the feedback adder would introduce dependencies or reduce initiation rate.

## Interfaces and systolic use

Packed buses put lane zero in the least significant slice. Operand lane i is `A[i*WIDTH +: WIDTH]`; partial sum/result lane i is `sum[i*AW +: AW]`. A scalar build uses LANES=1 and a quad build LANES=4.

| Port | Meaning |
| --- | --- |
| `clk`, `rst` | Common clock and synchronous active-high reset; reset flushes multiplier valid state and accumulators |
| `in_valid[i]`, `in_ready[i]` | Accept token when both are high at a rising edge; ready is high outside reset |
| `A`, `B` | Independent input pair per lane |
| `clear[i]` | Token starts a new sum: base=0, **including this token's product** |
| `last[i]` | Token is the final term; asserts `done[i]` when its sum commits |
| `partial_sum` | Token-associated external sum when LOCAL_ACCUM=0; ignored otherwise |
| `sum`, `out_valid` | Registered updated sum and one-cycle valid indication after each committed product |
| `done` | One-cycle final-result indication; does not automatically clear the sum |
| `overflow` | Integer wrap or finite-input floating-add overflow indication as described above |
| `A_forward`, `B_forward`, `forward_valid` | One-cycle registered operand forwarding; data holds during bubbles |
| `product_debug`, `product_valid_debug` | Copied multiplier boundary for checking arithmetic and token alignment; may be left unconnected by an array |

`LOCAL_ACCUM=1` is output-stationary behavior: each PE keeps a partial sum locally and a valid product updates it. Assert clear on the first token of each dot product. Arbitrary idle cycles retain state. A new dot product may immediately follow the last term; its first token must carry clear. Four lanes may have different boundaries and bubbles.

`LOCAL_ACCUM=0` computes a registered `partial_sum + product` for each token. This supports a spatial chain, but its input partial sum must already correspond to the same multiplication token. The pipelined wrapper delays that partial sum along with clear/last through the four multiplier registers. Local mode elaborates out this external-sum delay storage. Float partial sums are binary32 even for FP8 inputs; integer/fixed partial sums use AW and the matching scale.

### Timing convention

For a combinational multiplier, inputs stable before rising edge E0 produce a registered sum valid just after E0. For the pipelined quad, the multiplier accepts inputs at E0, advances through four stages at E0/E1/E2/E3, and the separate accumulator consumes that registered product at E4. The updated sum is valid just after E4. Inputs can be accepted on every edge on all four lanes. Invalid tokens create bubbles; controls and external sums remain aligned with their own products.

Operand forwarding is valid after E0 for the token accepted at E0; it is deliberately independent of MAC-result latency. An array scheduler must skew operands and partial sums accordingly. A full array must also define tile boundaries, result collection and fill/drain timing. No controller for those functions is included here.

There is **no output backpressure**. A downstream PE/controller must consume every out_valid result; sum can update on the next cycle. Do not connect a consumer that can stall without buffering or a coordinated array-level schedule. `in_ready` does not mean arbitrary downstream stalls can be absorbed. There are no instruction tags, branch flushes or processor retirement semantics.

## Hardware and activity choices

- One widened integer adder or compact FP32 adder per active lane; no redundant integer normalization or conversion to floating point.
- Register updates occur only on valid accumulation/operand tokens; invalid product inputs are isolated from the accumulation arithmetic.
- One adder design handles FP8-widened and FP32 sums; datatype selection is compile-time, not a large runtime arithmetic mux.
- Per-lane state preserves parallelism; no four-input reduction tree is added.
- Local mode removes external partial-sum pipeline storage at elaboration.
- Registers and operand isolation do not imply supply power gating. The existing copied multiplier internals may still switch during invalid cycles. Power reduction and area must be measured after synthesis/place-and-route; they are not established by functional tests.

## Verification and results

The completed validation is recorded in [Results_Analysis/VALIDATION.md](Results_Analysis/VALIDATION.md), with source hashes and tool versions. Optional [check_mac_structure.py](check_mac_structure.py) performs Yosys elaboration, process conversion and driver checks for all 40 configurations; it does not perform FPGA implementation.

[run_mac_testbenches.py](run_mac_testbenches.py) builds 40 configurations: four copied designs × five datatypes × local/external modes. It runs from any current directory using an absolute script path. It uses Icarus Verilog (`iverilog`, `vvp`) and only Python's standard library.

Each 8-bit test enumerates all 256×256 operand pairs **per lane**. Four-lane tests use independent permutations and bubbles so each lane covers all pairs without lockstep control. The tests cover clear/last alignment, independent validity, reset flushing, state retention, operand forwarding and integer overflow in external-add cases, full 256-term blocks, and directed overlength integer sequences that check local overflow/sticky behavior before reset. FP32 uses 65,536 deterministic cases per lane by default, including 361 special/corner pairs plus random values and cancellation-oriented inputs. This is sampling, not exhaustive 2^64 pair enumeration. Accumulation-state combinations are also not exhaustively enumerated.

The scoreboard independently accumulates the observed multiplier result using Python integers and an exact-integer dyadic binary32 rounding oracle. For the newer designs, small-format products are additionally checked against exact rounded integer/fixed/FP8 arithmetic. Original proposed products remain approximate; the test verifies their accumulation rather than falsely requiring exact multiplication. If both independent and pipelined quad designs are included in a run, per-lane product-stream hashes must match for each datatype/mode. This covers FP32 pipeline arithmetic equivalence as well as sum control.

[test_fp32_add.py](test_fp32_add.py) additionally checks 200,361 adder pairs by default: Cartesian special/corner combinations plus random full-range numbers, subnormals, cancellation and near-cancellation. The oracle uses exact Python integer units of 2^-149 and independent ties-to-even packing, not the RTL shift/add implementation. This is substantial functional testing, not formal IEEE certification.

Results are saved in [Results_Analysis/mac_comparison.csv](Results_Analysis/mac_comparison.csv). That CSV reports validation checks and runtime, not measured area or power. A run updates the selected jobs atomically and preserves other simulation and FPGA rows; it never updates the multiplier comparison CSV. Build logs remain under `build/<job>/run.log`. Successful large vector/trace files are deleted by default; functional `activity.vcd` and its source manifest are retained by default for FPGA replay. Use `--no-vcd` to disable VCD generation when FPGA characterization is not required; use `--keep-traces` to retain them. Failed traces remain for diagnosis. Avoid concurrent runner invocations selecting the same jobs, because build paths are shared.

## Commands from the repository root

Full validation with 18 workers:

```bash
python3 Accelerator/MAC/test_fp32_add.py
python3 Accelerator/MAC/run_mac_testbenches.py --jobs 18
```

Only the pipelined four-computation MAC, all formats and both modes:

```bash
python3 Accelerator/MAC/run_mac_testbenches.py --design four-computation-pipeline --jobs 18
```

Compile without simulation:

```bash
python3 Accelerator/MAC/run_mac_testbenches.py --compile-only --jobs 18
```

One selected-region FP32 local-accumulation test:

```bash
python3 Accelerator/MAC/run_mac_testbenches.py --design four-regions --format fp32 --accumulation local --fp32-samples 65536 --jobs 18
```

For execution from elsewhere, replace the relative script path with its absolute path. Eighteen jobs means up to eighteen independent build/test jobs concurrently, capped by the selected job count. Available RAM and CPU resources determine whether that improves elapsed time.

Optional structural validation (requires Yosys):

```bash
python3 Accelerator/MAC/check_mac_structure.py --jobs 18
```

## FPGA synthesis and VCD/SAIF power analysis

See [FPGA/README.md](FPGA/README.md) for targets, constraints, timing search, measurement and cleanup. Run the MAC testbenches with VCD enabled before synthesis. The MAC flow reuses the multiplier implementation engine and targets the same board/part profiles, but writes exclusively under this MAC directory. It does not write to the multiplier comparison CSV.

```bash
python3 Accelerator/MAC/run_mac_testbenches.py --jobs 18
python3 Accelerator/MAC/run_fpga_synthesis.py --jobs 18 --threads 1
```

This selects all 40 MAC configurations on all three targets: 120 FPGA configurations. For an output-stationary array using only local accumulation, add `--accumulation local` to both commands. To run only the pipeline, add `--design four-computation-pipeline` to both commands. FPGA runs require Vivado and its simulator on the configured installation path; details are in the FPGA guide. Do not reuse the old multiplier-only timing/energy values as MAC measurements.
