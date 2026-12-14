# Image guide: four-region parallel pipelined MAC architecture

## Purpose and figure title

**Figure title:** Four-region parallel pipelined multiply–accumulate architecture.

Create a publication-quality architecture diagram of the implemented four-lane MAC. Show four independent operand pairs, four fixed-center multiplier pipelines and four independent accumulation outputs. The main panel shows the whole unit; a second panel expands one lane. A small timing panel explains the register boundaries.

This is a drawing specification for the existing RTL, not a proposal to change its behavior. The drawing must not claim measured area, power or frequency improvements. “Publication-quality” here means clear engineering presentation; no conference acceptance or prescribed ISCA diagram standard is implied.

## A. Whole-unit diagram

```mermaid
flowchart LR
    IN0["A0, B0, in_valid0"] --> M0["Lane 0 multiplier<br/>4 registered stages<br/>TEP: 1.25, 1.25"]
    IN1["A1, B1, in_valid1"] --> M1["Lane 1 multiplier<br/>4 registered stages<br/>TEP: 1.25, 1.75"]
    IN2["A2, B2, in_valid2"] --> M2["Lane 2 multiplier<br/>4 registered stages<br/>TEP: 1.75, 1.25"]
    IN3["A3, B3, in_valid3"] --> M3["Lane 3 multiplier<br/>4 registered stages<br/>TEP: 1.75, 1.75"]
    M0 --> C0["Lane 0 accumulator<br/>registered sum"] --> O0["sum0, out_valid0<br/>done0, overflow0"]
    M1 --> C1["Lane 1 accumulator<br/>registered sum"] --> O1["sum1, out_valid1<br/>done1, overflow1"]
    M2 --> C2["Lane 2 accumulator<br/>registered sum"] --> O2["sum2, out_valid2<br/>done2, overflow2"]
    M3 --> C3["Lane 3 accumulator<br/>registered sum"] --> O3["sum3, out_valid3<br/>done3, overflow3"]
    CT["Per-lane clear, last<br/>external partial_sum, if selected"] -. "four-register alignment" .-> C0
    CT -.-> C1
    CT -.-> C2
    CT -.-> C3
    CLK["Common clk<br/>synchronous active-high rst"] -.-> M0
    CLK -.-> M1
    CLK -.-> M2
    CLK -.-> M3
    CLK -.-> C0
    CLK -.-> C1
    CLK -.-> C2
    CLK -.-> C3
```

For the final artwork, use four aligned horizontal rows. Draw a single clock/reset rail beneath the rows instead of many crossing arrows. Draw control alignment once as a four-lane sideband bank. Each accumulator’s local feedback is independent and is expanded in panel B.

The public top-level interface uses packed vectors, not individually named ports. A0/A1/etc. above are conceptual lane slices. Label the left bus as `A[4W-1:0]`, `B[4W-1:0]`, `in_valid[3:0]`; lane i uses bits `i*W +: W`. The output bus is `sum[4AW-1:0]`, with the same per-lane slicing convention.

The four TEP labels describe normalized floating-point mantissa regions. Integer/fixed formats use their corresponding raw-domain implementation; do not label raw integer operands as numbers restricted to [1,2).

There is no automatic region dispatcher, output-selection multiplexer, cross-lane sum or horizontal reduction tree in this unit. Each lane receives its own data. A fixed-center lane also has defined extrapolation behavior; the RTL does not reject an operand because it lies outside the lane’s nominal region.

## B. Expanded lane diagram

This panel shows the floating-point path. Integer/fixed alternatives are listed below.

```mermaid
flowchart LR
    AB["Ai, Bi"] --> PRE["Decode / significand normalization"]
    PRE --> S1["S1 / E0<br/>Quantized distances<br/>Taylor base register"]
    S1 --> S2["S2 / E1<br/>Small correction multiply<br/>product register"]
    S2 --> S3["S3 / E2<br/>Signed correction + base<br/>core-result register"]
    S3 --> S4["S4 / E3<br/>Exponent/sign handling<br/>normalize, RNE, format pack<br/>product register"]
    AB -.-> META["Original Ai, Bi<br/>3-register alignment"]
    META -.-> S4
    S4 --> ISO["Valid-controlled<br/>product isolation"]
    ISO --> CONV["Product conversion<br/>FP8 to FP32, if needed"]
    CONV --> ADD["FP32 addition<br/>align, add/subtract<br/>normalize + RNE"]
    ADD --> ACC["S5 / E4<br/>sum register"]
    ACC --> OUT["sumi"]
    ACC -. "local feedback" .-> SEL["Base selection<br/>clear: zero<br/>local: previous sum<br/>external: aligned partial_sum"]
    SEL --> ADD
    PS["partial_sumi"] -.-> D4["4-register delay<br/>external mode only"] -.-> SEL
    CTRL["cleari, lasti"] -.-> CD4["4-register delay"]
    CD4 -.-> SEL
    CD4 -.-> FLAGS["Registered out_valid<br/>done and overflow"]
    ACC -.-> FLAGS
    IV["in_validi"] -. "valid through S1–S4" .-> ISO
    IV -.-> VREADY["in_readyi = !rst"]
```

For precise artwork, connect delayed `last` to `done` generation, delayed `clear` to base selection and sticky-overflow clearing, and product-valid to accumulator update enable plus registered output-valid. The dashed accumulator-to-flags line denotes a common update boundary, not an extra combinational dependence on the newly updated register.

### Accumulation equations

For each lane i, define Pi as the product actually produced by the approximate multiplier after destination-format rounding.

**Local accumulation:**

```
base_i = clear_i ? 0 : sum_i
sum_i_next = add(base_i, convert(P_i))
```

**External partial-sum accumulation:**

```
base_i = clear_i ? 0 : delayed_partial_sum_i
sum_i_next = add(base_i, convert(P_i))
```

The sum register updates only when the aligned product is valid. An invalid product is isolated to zero before entering the accumulator. `clear` includes the current valid product in the new dot product; it does not discard that product. `last` marks the final valid token and produces `done` with its accumulated result.

`LOCAL_ACCUM` selects separate elaborated local/external configurations. Do not draw a software-controlled runtime accumulation-mode port. The logical base selector in the explanatory diagram is simplified by synthesis for each configuration.

For floating formats, addition is **non-fused**: multiplication is rounded before addition, and addition is rounded again. FP8 multiplication uses E4M3FN; its rounded product is widened exactly to FP32 before accumulation. FP32 multiplication is approximate in the mantissa core and uses the wrapper’s rounding/special-value handling. The drawing must not label this unit as IEEE fused FMA.

## C. Systolic forwarding path

Draw a separate, thin lower path for each lane:

```mermaid
flowchart LR
    A["Ai, Bi"] --> F["Operand forwarding registers<br/>update when in_validi"] --> N["A_forward_i, B_forward_i<br/>forward_valid_i"]
```

This path has one registered forwarding stage. It is separate from the multiplier and accumulator pipeline. It supplies neighbor operands; it is not an accumulated-result bypass. Register operands hold their value on invalid inputs while `forward_valid` indicates validity. Do not draw neighboring processing elements or a complete systolic array as though they were already implemented inside this MAC.

## D. Register boundaries and timing labels

Use E0 to denote the rising edge at which an operand pair enters S1. Assuming no reset:

| Edge | Token position / visible registered value |
| --- | --- |
| E0 | S1 captures distances and base; forwarding registers capture operands |
| E1 | S2 captures correction multiplication and aligned base |
| E2 | S3 captures corrected core result |
| E3 | S4 captures packed product; multiplier output-valid becomes visible |
| E4 | S5 captures accumulated result; MAC out_valid/done become visible |

Thus there are **five register stages**, with the MAC result at E4 for a token captured at E0. This is four clock intervals from the sampling edge to the result edge; do not ambiguously label it “five cycles after acceptance.” The MAC testbench expresses this as a four-cycle index offset. The standalone multiplier output is visible at E3.

After filling, each lane can accept one valid operand pair per clock. Peak capacity is four MAC updates per clock when all lanes are valid and results are consumed. Independent valid signals allow bubbles in one lane without stopping the others. There is no downstream ready/backpressure port; the consumer must capture every valid output. The clock frequency that achieves this throughput must be established by timing closure.

Synchronous reset clears pipeline validity and sum/control registers. Show reset as common control, not a pipeline data block. `in_ready` is simply low during reset and high otherwise; there is no queue-full or downstream-stall logic.

## E. Number-format labels

Values below match the existing MAC testbench/package defaults.

| Format | Operand W | Product PW | Accumulator AW | Accumulator operation |
| --- | ---: | ---: | ---: | --- |
| Unsigned integer | 8 | 16 | 24 | Zero-extend product; integer addition |
| Signed integer | 8 | 16 | 24 | Sign-extend product; signed addition |
| Fixed point | 8 | 16 | 24 | Round/rescale product, sign-extend, fixed-scale integer addition |
| FP8 E4M3FN | 8 | 8 | 32 | Exact FP8-to-FP32 widening; FP32 addition |
| FP32 | 32 | 32 | 32 | FP32 addition of rounded approximate product |

The default fixed-point fractional position is 4. Integer/fixed accumulation width uses `2W + ceil(log2(MAX_TERMS))`, with MAX_TERMS=256 here. This guard-width choice is not a guarantee that arbitrarily long accumulation will never overflow; overflow is reported.

For integer/fixed lane detail, replace floating decode/pack labels with magnitude/sign preparation and sign restoration. Fixed-point product packing includes RNE rescaling. Replace FP32 addition with the corresponding extended integer adder. Keep the same lane-level pipeline and control-alignment concept.

## F. Drawing prompt for a designer or image tool

> Draw an academic computer-architecture block diagram titled “Four-region parallel pipelined MAC.” Use a white background, crisp vector-style lines, black labels, and restrained blue/teal accents. Panel (a): four horizontal independent lanes, numbered 0–3. Each lane has its own Ai/Bi input, a four-stage pipelined multiplier, its own accumulator register and local feedback, and its own sumi/out_validi/donei/overflowi output. Label normalized-mantissa TEPs in lane order: (1.25,1.25), (1.25,1.75), (1.75,1.25), (1.75,1.75). Show a shared clock/reset rail and independent valid controls. Panel (b): expand one floating-point lane as S1 distances/base register, S2 small correction product register, S3 signed correction/base result register, S4 normalization/rounding/format-packed product register, and S5 FP32 accumulator sum register. Show a three-register original-operand sideband into product packing, a four-register clear/last alignment path, and an optional four-register external partial-sum path. Show FP8-to-FP32 conversion only as an optional product conversion. Draw a separate one-register operand-forwarding path for systolic neighbors. Solid arrows mean data; dashed arrows mean control/metadata. Make four independent sums visually explicit. Use the equations and edge timing in this document as the source of truth. Do not add a lane selector, cross-lane adder tree, global shared accumulator, ready-out handshake, configuration mask, power-mode control or fused-FMA label.

## G. Publication layout and suggested caption

Prefer SVG/PDF for final artwork; use a raster preview only for inspection. At final printed size, use legible labels (approximately 8–10 pt), consistent register bars and arrowheads, and line widths around 0.6–1 pt. Use grayscale-distinguishable fills; color must not be the only way to identify a lane. Avoid decorative chip illustrations, gradients and pseudo-3D blocks. Draw the four-lane panel across the page, and place the single-lane expansion below it if a narrow column makes text too small. Export the timing panel separately if needed.

**Suggested caption:** Four-region parallel pipelined MAC. Four independent fixed-center multiplier lanes feed independent accumulators. Each multiplier contains three arithmetic register stages followed by a format-packing register; an additional accumulator register produces the MAC result. Per-lane validity, aligned clear/last controls and optional external partial sums preserve token correspondence. Registered operand forwarding supports integration into a systolic dataflow. FP8 products are widened to FP32 for accumulation; floating-point multiplication and addition are separately rounded.

## H. RTL source of truth

- `Accelerator/MAC/RTL/accelerator_mac.v`: four-lane composition, control alignment, product isolation and operand forwarding.
- `Accelerator/MAC/RTL/mac_accumulator.v`: local/external accumulation, sum register and flags.
- `Accelerator/MAC/RTL/mac_fp32_add.v`: FP32 addition and FP8 widening.
- `Accelerator/RTL_proposed_Approx_t_prallel_four_computation_pipeline/pipeline_lane.v`: four-stage multiplier composition and format conversion.
- `Accelerator/RTL_proposed_Approx_t_prallel_four_computation_pipeline/pipeline_kernel.v`: three arithmetic stages and compact FP32 specialization.
- `Accelerator/RTL_proposed_Approx_t_prallel_four_computation_pipeline/pipeline_float_codec.v`: floating-point decode/normalization and result packing.

The source directory intentionally spells `prallel` as shown. Use this existing spelling when referring to files. Genus export module names follow their matching package folder names.
