# All proposed Approx-T multipliers: complete design, experiment and results report

**Documentation date: 7 November 2026.** This report explains the implemented designs first, then the experimental setup, numerical and FPGA results, comparisons and limitations. It was assembled from the current RTL, scripts, constraints and recorded result files. No simulation, synthesis, implementation or power rerun was launched to prepare it.

The report describes five RTL directories and six measured proposed operating configurations: original single-TEP, selected four-region, four independent computations, four independent pipelined computations, and high/low modes of one runtime-mode pipeline. Baseline and repository SOTA measurements provide comparison context; they are not silently treated as implementations with identical format semantics.

## Reading map

- [Paper framing](#paper-framing): research argument, supportable claims, fair comparisons, evaluation gaps and ISCA manuscript preparation.

- [Part I](#part-i): representation, mathematics, original design and the shared foundations.
- [Part II](#part-ii): selected-region datapath, including both qualified widths and worked examples.
- [Part III](#part-iii): independent lanes, true internal pipelining, runtime power modes and all datatype wrappers.
- [Part IV](#part-iv): testbenches, reference models, FPGA targets, exact XDC and implementation/power procedures.
- [Part V](#part-v): all recorded proposed results, baseline/SOTA comparisons and interpretation.
- [Part VI](#part-vi): integration decisions, unresolved issues and layperson explanation.
- Appendices: current proposed RTL source and definitions/evidence needed to audit the report.

The tables retain missing measurements as missing. A rejected power estimate is never zero power. Historical numerical evidence is identified separately from current simulation rows; corresponding job identities are matched before combining numerical and hardware results.



<a id="paper-framing"></a>

# Paper framing — Research argument, evidence and reviewer questions

This document is a technical reference for preparing a paper, not the submission manuscript. Its complete RTL and results appendices intentionally exceed a conference paper's length. The manuscript should select a coherent architectural argument from this evidence, preserve the limitations, and cite relevant prior work. Clear writing helps reviewers assess a contribution; it cannot establish novelty or guarantee acceptance.

## Research question and scope

**Research question:** How do center selection, correction precision, independent execution lanes and pipeline boundaries change the accuracy–resource–throughput tradeoff of a Taylor-based approximate multiplier, and does alternating lane activity improve energy per completed multiplication?

The architectural tension is concrete. Selecting a nearby center reduces the range of the correction distances, but additional precision and selection logic have a hardware cost. Replicating independent lanes raises peak service capacity, but consumes resources and requires enough independent input traffic. Registers shorten combinational paths, but add clock activity and latency. Alternating lane enables reduces activity, but also reduces service capacity. The evaluation must measure each tradeoff rather than assuming that more regions, higher frequency or lower watts automatically improves the complete design.

The current artifact evaluates arithmetic blocks and datatype wrappers through numerical testing and FPGA implementation. It does not evaluate a processor, cache hierarchy, instruction scheduler, memory system, complete MAC engine or application. RISC-V and MAC integration are prospective uses. An architecture paper can use FPGA evidence, but any claimed benefit at those larger system boundaries requires evidence at the corresponding boundary.

## A supportable abstract draft

Approximate multiplication trades arithmetic fidelity for implementation cost, but local approximation accuracy alone does not determine execution throughput or energy efficiency. We study a family of Taylor-based multiplier implementations comprising a single-center reference, a selected four-region datapath, four independent fixed-center lanes, a four-stage pipeline and runtime alternating-lane activity control. We separate normalized-core error from datatype conversion error and report FPGA resources, routed timing and activity-qualified power estimates. On the recorded ZCU106 unsigned configuration, the selected four-region design has zero error against the integer reference and uses 135 LUTs. Four independent combinational lanes provide a peak 1.859 billion products/s using 483 LUTs; pipelining increases peak throughput to 2.265 billion products/s using 632 LUTs. Their accepted dynamic energy estimates are 9.97 and 17.07 pJ/product, respectively, at their own evaluated clock frequencies. Alternating lane activity reduces measured dynamic power in accepted matched-mode cases, but does not improve energy/product because throughput is halved. These results identify distinct accuracy, throughput and activity-control tradeoffs rather than a universally dominant implementation. Wrapper differences and incomplete accepted power coverage limit comparisons with repository baselines.

This is a draft based on the present artifact. It is not a novelty claim, an application speedup claim or a declaration that every compared implementation implements the same floating-point contract. Revise it if controlled experiments change the conclusions.

## Candidate contributions and what remains to establish

| Candidate contribution | Present evidence | Required qualification before claiming novelty |
| --- | --- | --- |
| Region-dependent correction precision with guarded arithmetic and shared carry-save accumulation | RTL, derivation, normalized-core tests and mapped results | Compare against published piecewise/Taylor multipliers, compensation schemes and quantization policies; explain the architectural difference beyond changing centers |
| Independent fixed-center lanes and internal pipeline decomposition | Four channels, stage boundaries, validity behavior and implementation results | Replication and pipelining themselves are established techniques; identify a new mechanism or insight, and quantify its advantage under matched budgets |
| Runtime alternating vertical-pair activity control | One runtime-mode RTL implementation and high/low measurements | Call it register-enable/operand-isolation activity control; it is not transistor-level power gating and does not currently improve energy/product |
| Cross-format evaluation separating arithmetic and representation effects | Integer, signed, Q4.4, FP8 and FP32 tests with multiple references | Demonstrate comparable contracts for baseline claims and report sampling scope; supporting methodology is not automatically a standalone novel contribution |

The exact expansion

\[
XY=c_yX+c_xY-c_xc_y+(X-c_x)(Y-c_y)
\]

is a mathematical identity, not a newly discovered multiplication formula. The design question is how to represent, quantize, share, schedule and pipeline its terms. The paper must locate its original contribution relative to primary publications. Repository names such as “proposed” or “SOTA” do not establish that relationship. A literature review and verified citations remain necessary; no bibliographic priority claim is inferred here.

## Explain the mechanism before the implementation history

A reviewer should first see the computation contract: one selected-center result versus four independently supplied fixed-center results. Draw these as separate architectures. Do not depict the four independent outputs as competing candidates followed by an output selector. In the selected design, the input region selects a nearby center; in the independent design, each lane's center is fixed and its incoming operands are independent. Those are different workload contracts.

Then introduce the exact base and correction, the error produced by distance quantization, and the reason for different precisions. With quantized distances \(Q(d_x)=d_x+\epsilon_x\) and \(Q(d_y)=d_y+\epsilon_y\), the approximation error before final representation is

\[
\widehat{XY}-XY=d_x\epsilon_y+d_y\epsilon_x+\epsilon_x\epsilon_y.
\]

This equation explains why smaller distances can reduce error, but also why region subdivision alone does not guarantee a proportional reduction: quantizer steps, truncation and final representation still matter. Exact distances would recover the exact product regardless of center. Separate that reasoning from measured whole-format errors, especially FP32 exception handling and FP8 saturation.

Finally show the pipeline register boundaries and the metadata that crosses each boundary. The implementation uses four stages per lane: distance/base formation, correction multiplication, correction/base combination, and output packing. Validity and operand metadata must follow the arithmetic. A cycle diagram must define the acceptance edge and result-valid edge, not simply state “four cycles.” Low mode advances each lane on alternating eligible edges, so its wall-clock latency differs. Refer to Part III for the exact implemented edge convention and mode-transition behavior.

## Claim-to-evidence boundaries

| Proposed manuscript statement | Assessment | Defensible wording or required experiment |
| --- | --- | --- |
| “Four regions eliminate multiplication error.” | Too broad | New small-format configurations match their specified rounded references in the tested domain; FP32 remains approximate, and mathematical-reference errors can remain after representation |
| “The selected core improves normalized error.” | Supported within tested widths/domains | WIDTH=24 truncated-reference MAPE falls from approximately 0.07042% to 0.01269% against the original core; give sample scope and reference |
| “Pipelining improves throughput.” | Supported as peak block capacity | ZCU106 unsigned peak capacity increases by about 21.9% versus the unpipelined quad; report lane count, resource increase and latency alongside it |
| “The pipelined quad is more energy efficient.” | Unsupported as a general statement | In that unsigned case, accepted estimated energy rises from 9.97 to 17.07 pJ/product despite higher throughput |
| “Low mode saves energy.” | Contradicted by accepted current matched-mode cases | It reduces dynamic watts but increases dynamic energy/product at half throughput |
| “Power gating switches off two regions.” | Incorrect mechanism description | Clock-enable state freezing and operand isolation reduce switching; supply rails remain powered |
| “FPGA board measurements show…” | Incorrect measurement boundary | These are post-route tool estimates for target FPGA parts, not measured board power or executed board throughput |
| “The design accelerates a RISC-V MAC.” | Not evaluated | Treat as an integration proposal until processor/MAC and workload measurements exist |
| “It beats all SOTA multipliers.” | Not established | Compare named local configurations under explicit error and resource constraints; wrapper semantics and failed power records restrict conclusions |

The detailed tables later in this report retain the evidence needed to check these statements. A missing or rejected measurement cannot establish a win or a loss. In particular, unavailable energy for the original proposed or scaleTRIM design is not evidence that their energy is worse.

## Fair comparisons and selection rules

A paper should define its configuration-selection rule before presenting winners. A defensible rule is to choose the lowest accepted energy configuration satisfying a declared error limit on the same target and datatype, while separately reporting configurations with missing energy. For throughput comparisons, define the resource budget and accuracy constraint; do not choose the fastest baseline level and the most accurate proposed level without explaining the mismatch. Keep all evaluated levels in an artifact table, including failed runs.

Use three distinct comparison groups:

1. **Arithmetic ablations:** same external format contract, wrapper, inputs and reference; vary center policy, quantizer precision or correction structure. These isolate arithmetic effects.
2. **Execution ablations:** same arithmetic and datatype contract; compare one lane, four combinational lanes and four pipelined lanes. Report total resources and useful products/s, not only clock frequency.
3. **Activity-control ablations:** the same runtime-capable hardware at the same clock, voltage assumptions, inputs and offered/accepted work. Compare dynamic power, completed work and energy together. Own-maximum-clock results remain useful but answer a different question from common-frequency results.

Current tables contain useful observations across these groups, but do not provide every controlled ablation. Changing arithmetic and wrappers together prevents attributing the entire improvement to region selection. Record this confound rather than claiming isolated causality.

For \(k\) useful products per cycle and clock frequency \(f\), peak throughput is \(kf\). With frequency expressed in MHz and dynamic power in watts,

\[
E_{\rm dyn}\,[\mathrm{pJ/product}]=\frac{10^6 P_{\rm dyn}\,[\mathrm W]}{k f\,[\mathrm{MHz}]}.
\]

Use \(k=1\) for scalar, \(4\) for fully occupied quad/high mode and \(2\) for fully occupied alternating-pair mode. At partial occupancy, use actual completed products per measured second, including bubbles and drains consistently with the power interval. These are dynamic-energy estimates; they exclude static energy unless explicitly added. At equal frequency and half throughput, low mode improves dynamic energy/product only if its dynamic power drops by more than 50%.

## Evaluation gaps to resolve, in priority order

| Reviewer question | Current limitation | Experiment or analysis that would answer it |
| --- | --- | --- |
| What is new relative to previous approximate multiplier work? | Novelty has not been verified against primary literature | Construct a cited mechanism-level comparison: region policy, precision, multiplier size, correction, pipeline, format and evaluation boundary |
| Does the benefit come from four regions or from wrapper repairs? | Some old/new datatype semantics differ | Reuse one verified wrapper across arithmetic cores and repeat controlled comparisons; retain legacy comparisons separately |
| Is the accuracy gain worth its cost at equal quality? | Some “best” configurations optimize different objectives | Produce accuracy-constrained resource/throughput/energy Pareto plots per target and datatype with declared selection rules |
| Can the four lanes remain occupied? | Reported throughput assumes independent available work | Measure useful occupancy and center-distribution effects under representative operand streams; specify routing/queues if region-constrained dispatch is intended |
| Does the accelerator help a real task? | No complete MAC/application evaluation | Evaluate an appropriate dot-product/matrix kernel or system model with data movement, accumulation, dependencies and application-quality effects included; do not assume a specific processor is mandatory |
| Is power trustworthy across formats? | Many estimates fail annotation/unknown-activity acceptance | Diagnose failures, rerun with valid mapped activity, and compare common-frequency operation; do not relax quality thresholds to fill a table |
| Is the timing/power trend robust? | A single reported implementation does not establish variation | Repeat placement/implementation where supported, record seeds and variation, and report timing-search resolution and achieved slack |
| What error can occur beyond the tested samples? | FP32 uses samples/corners, not exhaustive bit-pair enumeration | Report exact counts, distributions and seeds; supplement with adversarial quantizer/region boundaries, formal properties or justified bounds |
| Can results be independently reproduced? | Some temporary implementation artifacts were deleted after collection | Preserve scripts, source hashes, references, accepted/rejected reports and commands; disclose tool/environment fields that were not captured |

These are recommended scientific checks, not claims that ISCA prescribes one particular evaluation methodology. The present report should not describe them as completed work.

## Paper organization and figure plan

A practical 11-page body allocation is: motivation and contributions (1 page), background/related work (1), arithmetic and contracts (2), parallel/pipeline/activity architecture (2), methodology (1), evaluation and ablations (3), limitations and conclusion (1). This totals 11 pages including figures; it is a planning budget, not permission to alter template spacing. References are separate. The complete source appendix in this report belongs in a suitably anonymized artifact, not outside the submission's body-page limit.

Use the following figure sequence to carry the argument:

- Operand-space geometry and centers, with the selected-center and fixed-lane contracts stated in the caption.
- Arithmetic datapath showing quantization, correction scaling, guard bits and the final carry-propagating addition. Distinguish combinational and registered boundaries.
- Four-lane pipeline with a cycle/validity diagram and the alternating left/right enable schedule. Mark the lack of output backpressure.
- Accuracy–cost and throughput–energy plots, grouped by datatype and FPGA target. Show missing power explicitly and distinguish own-frequency from common-frequency data.

Each caption should explain what is computed, what each visual encoding means and which conclusion the reader may draw. A placement image demonstrates implementation structure; it is not evidence of board execution or an architecture explanation by itself. Existing vector assets are starting points; inspect label readability at final ACM-template size.

## Submission preparation and responsible use of this document

For ISCA 2027, use the official ACM `sigconf` review template and preserve its formatting. The body limit is 11 pages excluding references; appendices count toward that body limit. Use US Letter PDF, page numbers, and the required submission/confidentiality banner. List every author in each bibliography entry. Apply double-blind anonymization to the PDF, metadata and artifact links; retain normal third-person citations to prior work. Figures must be legible, referenced in the text and distinguishable in grayscale. The venue also requires disclosure of generative-AI use in paper preparation beyond its stated editing exception; all authors remain responsible for the content. These requirements come from the [official ISCA 2027 submission guidelines](https://iscaconf.org/isca2027/submit/guidelines.php), checked on 7 November 2026; recheck them before submission.

This reference document contains repository-specific paths and verbatim sources that may identify authors. Do not submit it unchanged as an anonymous manuscript or artifact. Prepare an anonymized copy while retaining the internal audit evidence. AI assistance on this report included substantive organization and explanatory drafting; if incorporating that material into a paper, describe the actual assistance accurately under the venue's disclosure policy. Do not represent generated prose as experimental validation.

**Readiness assessment:** the repository supports a detailed implementation and measured tradeoff study. A stronger ISCA submission needs a verified original architectural contribution, controlled comparisons that isolate its effect, and an evaluation appropriate to the claimed scope. The current evidence does not justify a universal best-design claim. Honest negative results about activity throttling can strengthen the analysis when they explain a mechanism and are supported by matched measurements.


<a id="part-i"></a>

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


<a id="part-ii"></a>

# Part II — Selected four-region implementation in full detail


### II.4. Four regions and their centers

![Normalized operand regions](Documentation/figures/region_map.svg)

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

### II.5. Local coordinates: why the same correction hardware serves every region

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

### II.6. Deriving all four base functions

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

### II.7. Elaboration: which circuit is actually built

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

### II.8. WIDTH=24 parameters and signal inventory

![Adaptive datapath](Documentation/figures/selected_region_datapath.svg)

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

### II.9. Fine quantizer: magnitude, guard and sticky logic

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

### II.10. Coarse quantizer and adaptive precision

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

### II.11. Correction multiplier: why 6×6 can represent a 7-bit magnitude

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

### II.12. Scaling the correction into the accumulation domain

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

### II.13. Sign restoration without a separate subtractor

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

### II.14. Generating the Taylor base with shifts and gates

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

### II.15. Carry-save compression: following every stage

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

### II.16. Guard-bit removal and output interpretation

The standalone assignment is:

```verilog
assign f={{(WIDTH-1){1'b0}},result[IW-1:GUARD]};
```

For WIDTH=24 it keeps `result[26:2]` and prepends 23 zeros. Removing the two low guard bits floors the positive reconstructed value at scale `S`. It does not perform round-to-nearest-even.

All base and correction terms are combined before this final removal. For a subtraction, dropping fractional portions from the base and correction independently could produce a different integer answer. Keeping the terms aligned until the end avoids that premature rounding error.

`GUARD` describes the internal accumulation representation. It should not be confused with a floating-point rounding guard bit extracted later by a wrapper.

### II.17. WIDTH=8 retained implementation, component by component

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

The correction uses a 5×5 low-part product and endpoint terms at magnitude 32. The proof is the same as Section II.11 with endpoint `2^5` instead of `2^6`. This is why a 5×5 multiplier can suffice even though the full normalized inputs have seven fractional bits.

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

### II.18. Worked WIDTH=8 example: a negative correction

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

### II.19. Worked WIDTH=24 example: quantization causes a small residual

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

### II.20. Companion modules and full-format operation

The selected `approx_t.v` handles normalized fractions. Application wrappers add sign, normalization, exponents and format rounding. They are not optional details when comparing full-format accuracy.

### Guard-preserving companion

[approx_t_guarded.v](RTL_proposed_Approx_t_Parallel_four_regions/approx_t_guarded.v) mirrors the selected-region arithmetic and adds `OUTPUT_FRAC`. It returns the normalized result at scale `S·2^OUTPUT_FRAC` rather than discarding all additional fractional precision at the public core boundary. Its guard width is at least both the implementation minimum and the requested output fraction count. The output shifts right by `GUARD-OUTPUT_FRAC`.

FP32 uses WIDTH=24 with `OUTPUT_FRAC=2`. These extra bits support later product normalization and format rounding. They cannot recover information already lost by distance quantization, nor do they make the approximate core an exact 24×24 significand multiplier.

### Exact small-integer specialization

`approx_t_integer_product` in the companion file applies the four-region identity directly to raw integer operands. At WIDTH=8 the raw centers are 64 and 192. Local distances are exact, and the low correction multiplication is 6×6 with endpoint support. This avoids normalizing small integers and then losing bits when shifting the normalized output back to raw product scale.

This helper and the public normalized WIDTH=8 core have different input interpretations and correction widths. The public normalized core’s 5×5 claim does not describe every wrapper’s elaborated circuit.

### Unsigned, signed and fixed-point wrappers

- [unsigned_int_mul.v](RTL_proposed_Approx_t_Parallel_four_regions/unsigned_int_mul.v) uses the exact raw helper at WIDTH=8. The wider path uses leading-one detection, normalization, a guarded core and rescaling; zero inputs are handled explicitly.
- [signed_int_mul.v](RTL_proposed_Approx_t_Parallel_four_regions/signed_int_mul.v) forms unsigned magnitudes, multiplies them and restores the XOR of operand signs. The magnitude representation supports the most-negative 8-bit input, −128.
- [fixed_point_mul.v](RTL_proposed_Approx_t_Parallel_four_regions/fixed_point_mul.v) similarly multiplies magnitudes, then performs one final round-to-nearest-even after shifting by the fractional-bit count. With the default 8-bit Q4.4 inputs, the 16-bit result retains four fractional bits, giving Q12.4 rather than Q8.8. Its rounding increment uses the discarded guard bit and either sticky bits or an odd retained least-significant bit.

### Floating-point wrappers

[four_region_float_mul.v](RTL_proposed_Approx_t_Parallel_four_regions/four_region_float_mul.v) supplies common finite arithmetic and format packaging. [four_region_normalize.v](RTL_proposed_Approx_t_Parallel_four_regions/four_region_normalize.v) normalizes significands, including subnormals. The processing sequence is:

1. Extract sign, exponent and fraction; identify zero, NaN and infinity where the format supports infinity.
2. Form and normalize the significand; adjust a signed exponent for any normalization shift.
3. Feed fractional significand fields into the selected-region core or guarded companion.
4. Normalize a product that reaches `[2,4)` and increment the result exponent.
5. Shift and jam low bits for underflow so lost nonzero information contributes to sticky rounding.
6. Round to the destination significand with ties to even, and handle rounding carry.
7. Apply exponent overflow/underflow and exceptional-value rules; package the result sign and fields.

The FP8 wrapper uses E4M3FN with bias 7, signed zero, subnormals, finite saturation at ±448 and canonical NaN `0x7f`. It has no infinity encoding. The FP32 wrapper uses the binary32 encoding, gradual underflow, overflow to infinity and canonical NaN `0x7fc00000`. It exposes no exception flags. Correct exceptional encodings and final rounding are separate from the finite mantissa’s approximation error.



<a id="part-iii"></a>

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


<a id="part-iv"></a>

# Part IV — Experimental setup, verification, constraints and measurement contracts

## IV.1 What was actually measured

The experiments have two distinct layers. Icarus simulation checks RTL output values, coverage, pipeline behavior and behavioral switching. Vivado performs out-of-context synthesis, placement, routing, timing search and activity-driven power estimation on target FPGA parts. These are not photographs or rail measurements from a programmed board; no board-specific pinout, external bus integration, bitstream validation or complete RISC-V MAC measurement is claimed.

The runner registry now has 204 jobs: baseline 30 full-format + 12 cores; original proposed 5+2; four SOTA families 120 full-format; selected-region 5+2; combinational quad 5+2; pipeline 5+2; power-mode high/low each 5+2. Three targets give 612 FPGA configurations. The report's numerical evidence merges the older archived simulation snapshot with current simulation rows by exact job ID, preferring current rows. This recovers comparison context without inserting historical rows into the live CSV.

Older FPGA rows retain older RTL/stimulus hashes; current source code may postdate those measurements, notably the mask-port cleanup. The report retains per-row provenance and does not claim every stored hardware result was generated from the exact current source snapshot. Compact metadata or dedicated clock-gating suggestions are not measured revisions.

## IV.2 Numerical stimuli and exhaustive versus sampled coverage

Eight-bit full formats enumerate every 8-bit pattern pair: 256×256=65,536. Signed and fixed bits are reinterpreted under their format contracts; FP8 includes exceptional encodings. Four-lane fixtures supply a cyclic permutation of the same common set to each lane, offset by 16381 entries. Four lanes therefore produce 262,144 evaluations, but not 262,144 unique operand pairs. The simultaneous inputs can differ across lanes.

FP32 uses 65,536 deterministic pairs with seed 2026. The corner pool has 144 encodings built from both signs, 12 exponent values and six fraction patterns; its full cross-product contributes 20,736 pairs. The rest comprises 44,800 unique stratified random pairs. Raw encodings, normal ranges and balanced exponent pairs improve coverage beyond a sample dominated by overflow/underflow. This remains a sample from a 2^64 raw pair domain, not exhaustive FP32 verification.

Normalized WIDTH=8 inputs have seven fractional bits, so the core domain is 128×128=16,384 pairs per lane. WIDTH=24 uses a shared seeded pool of 65,536 per lane, with 121 region-boundary combinations followed by the established random sequence. Quad core streams offset by 4093 entries. Scalar benches additionally include directed rounding checks. Core stimulus is distinct from full FP32 stimulus.

Power-mode fixtures offer each pair until a ready-qualified transfer occurs, so lower acceptance rate does not drop input cases. Scoreboards advance per enabled lane edge and record each returned result once. Fixtures verify exact vertical-pair selection, independent bubbles, inactive result stability, final counts and pipeline drain. Regression tests additionally exercise runtime mode transitions, reset with in-flight work, signed extremes, random arithmetic and internal inactive-register hold.

The original pipelined fixtures use global-clock valid delay. Power-mode latency is four enabled stages, not a fixed four global clocks in low mode. Both preserve valid/data association. Functional correctness is checked separately from approximate numerical error: a zero independent-model mismatch count does not mean an exact FP32 product.

## IV.3 References, metrics and zero/nonfinite handling

The independent fixed-center model calculates the algebraic base, quantized distances and final scale without reusing the RTL netlist. A separate format reference calculates exact rounded products. Tests must distinguish disagreement with the approximate specification from disagreement with exact multiplication.

```text
signed relative error (%) = 100·(observed−reference)/reference
MAPE (%)                  = mean(abs(signed relative error)) over nonzero valid references
MAE                       = mean absolute error under the row's stated reference
mismatch rate (%)         = differing results / tested results × 100
```

Zero denominators are counted separately; they are not silently replaced by an arbitrary epsilon. Nonfinite references/outputs and invalid rows are explicit fields. Main rounded NaN comparison accepts both-NaN equivalence, whereas independent format validation can require the canonical output encoding. Core error compares with the truncated normalized reference. The broad mathematical MAPE, rounded-format MAPE, normal-result FP32 MAPE and exact-bit mismatch rate answer different questions and must not share one unlabeled “error” column.

Normal-result FP32 metrics select cases whose exact rounded result is normal; inputs may still be subnormal. High rounded-bit mismatch can coexist with low relative error because many finite outputs differ by a few low bits. Conversely broad real-product error can be influenced heavily by underflow, output rounding and saturation.

The distance/beam analysis uses distance to the appropriate TEP, normally Euclidean `hypot(X−cx,Y−cy)`, and signed relative error in percent. Its full-point span is the maximum angle above zero minus the minimum angle below zero, using atan2(error_percent,distance), converted to degrees. It depends on axis units and dataset coverage. It is not a physical angle or timing parameter. Quad/pipeline plots filter each lane to its own region for region-local comparison; their full-format aggregate error tables include full-domain lane evaluation. Percentile beams are optional descriptive alternatives, not confidence bounds.

The plot's exact reference is the untruncated normalized product: `error_percent=100·(f·S−(S+x)(S+y))/((S+x)(S+y))`. This deliberately differs from the core CSV's truncated `f_exact_bin` reference. A W=8 implementation can therefore have zero CSV core mismatch/MAPE yet a nonzero error beam against the real product; this is not a contradiction or evidence of failed pipelining.

## IV.4 RTL switching factor versus physical power

Behavioral VCD analysis deduplicates aliased signal IDs and tracks the selected DUT scope, excluding reference circuitry. It counts bit transitions, tracked bits, unknown changes and elapsed simulation time. The factor is transitions divided by tracked bits times input steps for combinational fixtures, or elapsed clock cycles for pipeline fixtures. Pipeline elapsed cycles include reset, bubbles and drain. Toggles/product divides by actual lane evaluations, not simultaneous input steps.

These quantities depend on hierarchy, widths, reset sequencing and workload. Scalar core benches reset inputs between pairs while quad streams run continuously. Clock/control and metadata registers add transitions in pipelines. A lower normalized RTL factor can coexist with more total transitions or more physical power. RTL VCD omits physical capacitance and post-route glitches; it is not a substitute for routed activity-driven power.

## IV.5 FPGA target profiles and tools

The exact part profiles and constraints are reproduced below from the live repository. The Artix labels identify chosen part/package/speed-grade profiles, not a verified pin-compatible physical board. ZCU106 uses its selected device profile. Initial periods are search starting values, not the final measured Fmax and not claims about on-board oscillator frequencies.

Recorded successful timing/resource captures identify Vivado 2023.1. The six configurations lacking a timing result do not contain a captured version string. Python 3, Icarus `iverilog`/`vvp`, NumPy/Matplotlib and configured Vivado simulator tools are workflow dependencies. The retained CSV does not provide a controlled CPU/RAM/host specification or every simulator version; those details must not be invented. Simulator wall-time is affected by worker concurrency and cannot be interpreted as circuit speed.

`--jobs 18` permits up to eighteen isolated configurations concurrently; `--threads 1` requests one thread per Vivado/xelab process. Those settings are host scheduling choices, not hardware lane counts. File locks and atomic CSV writes protect result persistence; each worker slot is reused after commit and cleanup.

## IV.6 Exact constraints and their meaning

Each XDC creates `benchmark_clk` with a trial-dependent PERIOD_NS. ZCU setup/hold uncertainties are 0.100/0.040 ns; Artix uses 0.150/0.050 ns. Data inputs launch relative to the falling edge with maximum delay 20% of the trial period and minimum delay 0.100 ns. Output constraints reference the rising clock with the same 20% maximum and 0.100 ns minimum assumptions. Output load is 0.050 in the design's capacitance units. These are reproducible OOC interface assumptions, not board trace measurements.

The `HD.CLK_SRC` property fixes an assumed global clock-buffer source for OOC delay analysis. The existing BUFGCE/BUFGCTRL location hint is **not** evidence that new dedicated pair clock gating was implemented. Power-mode register enables remain on the common clock. Runtime mode is included as a constrained input through the benchmark mode register. No general false paths or relaxed two-cycle exceptions are added to hide arithmetic timing failures.

There are no PACKAGE_PIN or board I/O-standard assignments. A physical system would additionally need its real clock source, pinout, clock-domain crossings, system timing and I/O constraints. The actual XDC text follows.

## IV.7 Registered benchmark boundary and mode fairness

Combinational DUTs are surrounded by input/output registers, giving a constrained register-to-register computation path. Native pipelines keep their internal stages in addition to those benchmark registers. Thus their reported resource totals include more than the arithmetic core, and native pipeline latency is not the same as the combinational benchmark's one-cycle transfer.

For power-mode jobs the generated benchmark exposes `low_power_mode` as a runtime input and registers it before the DUT. High/low synthesis wrappers are identical; the mode is selected in the post-route activity bench. Synthesis therefore cannot delete low-mode support from the high measurement by tying the control to a constant. Physical lane count is four for both, while useful steady-state products/clock is four or two.

Benchmark input/output registers continue to contribute activity and clock load. The report does not subtract them from power. No accumulator, instruction queue, memory system or CPU writeback interface is included.

## IV.8 Synthesis, routing and bounded frequency search

For every trial the flow creates an isolated project and runs OOC `synth_design` with hierarchy rebuilt, PerformanceOptimized and `-max_dsp 0`. Temporary RTL copies enforce `use_dsp=no` where relevant; originals are not rewritten. Optimization uses Explore; placement ExtraNetDelay_high; physical optimization AggressiveExplore; routing AggressiveExplore; post-route physical optimization ExploreWithAggressiveHoldFix; and a final Explore route.

The candidate must satisfy setup, hold and pulse-width checks, have no relevant unconstrained/no-clock or missing I/O-delay conditions, and have no partial/unrouted/conflicting nets. Missing paths are failures, not zero delay. Resource fields count implemented LUT/FF/DSP/BRAM/carry cells from the mapped primitive netlist.

The default clock-period search is bounded by 0.5–100 ns, ten trials and approximately 0.05 ns tolerance, with quantized periods. Fmax is `1000/period_ns` for the highest passing tested point. `bracketed` and `trial_budget_reached` are different confidence descriptions of the search. They do not establish a mathematical global maximum. The separately stored core datapath delay and core slack estimate must not be substituted for the full constrained period or its achieved throughput.

## IV.9 Post-route activity and power validation

The source RTL VCD is used to extract up to 65,536 changed known input states for replay. The routed netlist and maximum-delay SDF are simulated using xvlog/xelab/xsim with device primitive libraries and glbl. Inputs update on falling edges; the accepted implementation clock is used. Warm-up accounts for the 100 ns global startup plus extra clocks: eight for ordinary registered combinational cases, twelve for native pipelines and twenty for low-mode runs. Drain is extended to sixteen clocks for low mode, eight for normal pipelines and four for combinational benchmarks.

The gate-level VCD, not just the behavioral trace, becomes SAIF. The converter maps physical nets while avoiding primitive-model internals, preserves per-bit known/unknown time and toggle counts, and annotates the `fpga_top` hierarchy. Default acceptance requires at least 95% SAIF design-net coverage and at most 0.1% unknown physical-net time. Rejected cases remain rejected; their dynamic energy is unavailable.

Power Tcl reopens the routed checkpoint, sets maximum process and ambient 25°C, reads SAIF and emits hierarchical power, XML, switching and operating-condition reports. Dynamic rail power is refined from the XML supply table to preserve sub-mW precision rather than using only rounded headline values. Static/total headline power has different reporting precision; do not infer a core-only static value or reconstruct inconsistent totals from independently rounded quantities.

\[
\text{ideal products/s}=k/T,\qquad
E_{dynamic/product}[pJ]=P_{dynamic}[W]\,T[ns]\,1000/k.
\]

Use k=1 for scalar, k=4 for quad/pipeline/high mode and k=2 for alternating low mode. The divisor already accounts for simultaneous lanes; do not divide again by four or multiply by pipeline depth. This is full-utilization steady-state dynamic energy, not total job energy or measured rail energy. For short jobs include fill/drain, idle intervals and transitions; for MACs include accumulation and data movement.

## IV.10 Retention, images, cleanup and reproducibility limits

Before deleting a workspace, the runner retains reports and physical images and commits the CSV durably. Final images render actual placed primitives and routed-PIP occupancy; they are not board photographs or decorative architecture drawings. Checkpoints, generated timing netlists, SDF, simulation waveforms and projects are intentionally disposable. The source simulation CSV/VCD files are outside that cleanup scope. Recorded old paths can be provenance rather than currently available transient files.

Each FPGA row records source-job identity, board/part, mode, tool version, source/XDC/stimulus hashes, operating conditions, replay policy, resource/timing/power acceptance and permanent evidence paths. Current RTL per-file hashes use a different convention from the runner's aggregate generated-RTL/wrapper hash. Do not compare those hashes as if they were the same digest operation.

Filtered simulation and FPGA runs update matching jobs while preserving unrelated existing comparison rows. Earlier archives are retained separately. Numerical domains, wrapper semantics, exact source version, throughput occupancy and accepted-power status must accompany any publication comparison.


## IV.11 Exact FPGA profile table and XDC sources

| Profile | Part | Starting period ns | Constraint source |
| --- | --- | --- | --- |
| zcu106 | xczu7ev-ffvc1156-2-e | 5 | [XDC](FPGA/constraints/zcu106.xdc) |
| artix35t | xc7a35tcpg236-1 | 10 | [XDC](FPGA/constraints/artix35t.xdc) |
| artix50t | xc7a50tcsg324-1 | 10 | [XDC](FPGA/constraints/artix50t.xdc) |

### zcu106: `FPGA/constraints/zcu106.xdc`

```tcl
# ZCU106 / XCZU7EV-2: registered, out-of-context IP characterization.
# PERIOD_NS is set by the routed timing search. No board pin assumptions.
create_clock -name benchmark_clk -period $PERIOD_NS [get_ports clk]
set_clock_uncertainty -setup 0.100 [get_clocks benchmark_clk]
set_clock_uncertainty -hold 0.040 [get_clocks benchmark_clk]
# Inputs launch on the falling edge, matching the VCD-replay bench.
set data_in [get_ports -filter {DIRECTION == IN && NAME != clk}]
set_input_delay -clock benchmark_clk -clock_fall -max [expr {0.20*$PERIOD_NS}] $data_in
set_input_delay -clock benchmark_clk -clock_fall -min 0.100 $data_in
set_output_delay -clock benchmark_clk -max [expr {0.20*$PERIOD_NS}] [get_ports -filter {DIRECTION == OUT}]
set_output_delay -clock benchmark_clk -min 0.100 [get_ports -filter {DIRECTION == OUT}]
set_load 0.050 [get_ports -filter {DIRECTION == OUT}]

# Fixed, reproducible global clock-buffer source for OOC clock-delay analysis.
set_property HD.CLK_SRC BUFGCE_X0Y0 [get_ports clk]
```

### artix35t: `FPGA/constraints/artix35t.xdc`

```tcl
# XC7A35T: registered OOC benchmark, package/speed grade selected in boards.json.
create_clock -name benchmark_clk -period $PERIOD_NS [get_ports clk]
set_clock_uncertainty -setup 0.150 [get_clocks benchmark_clk]
set_clock_uncertainty -hold 0.050 [get_clocks benchmark_clk]
# Inputs launch on the falling edge, matching the VCD-replay bench.
set data_in [get_ports -filter {DIRECTION == IN && NAME != clk}]
set_input_delay -clock benchmark_clk -clock_fall -max [expr {0.20*$PERIOD_NS}] $data_in
set_input_delay -clock benchmark_clk -clock_fall -min 0.100 $data_in
set_output_delay -clock benchmark_clk -max [expr {0.20*$PERIOD_NS}] [get_ports -filter {DIRECTION == OUT}]
set_output_delay -clock benchmark_clk -min 0.100 [get_ports -filter {DIRECTION == OUT}]
set_load 0.050 [get_ports -filter {DIRECTION == OUT}]

# Fixed, reproducible global clock-buffer source for OOC clock-delay analysis.
set_property HD.CLK_SRC BUFGCTRL_X0Y0 [get_ports clk]
```

### artix50t: `FPGA/constraints/artix50t.xdc`

```tcl
# XC7A50T: registered OOC benchmark, package/speed grade selected in boards.json.
create_clock -name benchmark_clk -period $PERIOD_NS [get_ports clk]
set_clock_uncertainty -setup 0.150 [get_clocks benchmark_clk]
set_clock_uncertainty -hold 0.050 [get_clocks benchmark_clk]
# Inputs launch on the falling edge, matching the VCD-replay bench.
set data_in [get_ports -filter {DIRECTION == IN && NAME != clk}]
set_input_delay -clock benchmark_clk -clock_fall -max [expr {0.20*$PERIOD_NS}] $data_in
set_input_delay -clock benchmark_clk -clock_fall -min 0.100 $data_in
set_output_delay -clock benchmark_clk -max [expr {0.20*$PERIOD_NS}] [get_ports -filter {DIRECTION == OUT}]
set_output_delay -clock benchmark_clk -min 0.100 [get_ports -filter {DIRECTION == OUT}]
set_load 0.050 [get_ports -filter {DIRECTION == OUT}]

# Fixed, reproducible global clock-buffer source for OOC clock-delay analysis.
set_property HD.CLK_SRC BUFGCTRL_X0Y0 [get_ports clk]
```

## IV.12 Implemented Tcl sequence and operating-condition source

The exact current implementation and power scripts are included here so that directives, DSP enforcement and activity hierarchy are reviewable without another file. They are the current flow source; each measurement retains its own historical fingerprint.

### `FPGA/tcl/implement.tcl`

```tcl
# One independent synthesis/place/route trial. Python owns the frequency search.
if {$argc != 1} {error "Usage: implement.tcl config.tcl"}
source [lindex $argv 0]
if {$DSP_MODE ne "without_dsp"} {error "This flow supports DSP-free implementations only"}
set_param general.maxThreads $THREADS
file mkdir $TRIAL_DIR
create_project -force benchmark $TRIAL_DIR/project -part $PART
set_property target_language Verilog [current_project]
set_property source_mgmt_mode None [current_project]
add_files -norecurse $SOURCES
set_property file_type SystemVerilog [get_files $SOURCES]
set_property top fpga_top [current_fileset]
add_files -fileset constrs_1 -norecurse $XDC
set_property used_in_synthesis true [get_files $XDC]
update_compile_order -fileset sources_1
# Read timing before synthesis, with a real register-to-register clock domain.
read_xdc $XDC
set max_dsp 0
synth_design -top fpga_top -part $PART -mode out_of_context -flatten_hierarchy rebuilt -directive PerformanceOptimized -max_dsp $max_dsp
opt_design -directive Explore
place_design -directive ExtraNetDelay_high
phys_opt_design -directive AggressiveExplore
route_design -directive AggressiveExplore
phys_opt_design -directive ExploreWithAggressiveHoldFix
# Route again after post-route optimization to ensure no stale/unrouted nets.
route_design -directive Explore
report_timing_summary -delay_type min_max -report_unconstrained -check_timing_verbose -file $TRIAL_DIR/timing_summary.rpt
report_timing -delay_type max -max_paths 20 -path_type full_clock_expanded -file $TRIAL_DIR/setup_paths.rpt
report_timing -delay_type min -max_paths 20 -path_type full_clock_expanded -file $TRIAL_DIR/hold_paths.rpt
report_pulse_width -file $TRIAL_DIR/pulse_width.rpt
report_utilization -hierarchical -file $TRIAL_DIR/utilization.rpt
report_route_status -file $TRIAL_DIR/route_status.rpt
report_drc -file $TRIAL_DIR/drc.rpt
report_methodology -file $TRIAL_DIR/methodology.rpt
set nf [open $TRIAL_DIR/net_names.txt w]
foreach net [get_nets -hier] {puts $nf [get_property NAME $net]}
close $nf
write_checkpoint -force $TRIAL_DIR/routed.dcp
write_verilog -force -mode timesim -sdf_anno false $TRIAL_DIR/routed.v
write_sdf -force $TRIAL_DIR/routed.sdf
set setup [get_timing_paths -delay_type max -max_paths 1]
set hold [get_timing_paths -delay_type min -max_paths 1]
if {![llength $setup] || ![llength $hold]} {error "Missing constrained setup/hold paths"}
set fd [open $TRIAL_DIR/metrics.tsv w]
foreach {key value} [list period_ns $PERIOD_NS wns_ns [get_property SLACK $setup] whs_ns [get_property SLACK $hold] datapath_delay_ns [get_property DATAPATH_DELAY $setup]] {puts $fd "$key\t$value"}
foreach {key expression} {
 luts {REF_NAME =~ LUT*}
 flip_flops {REF_NAME =~ FD*}
 dsps {REF_NAME =~ DSP*}
 brams {REF_NAME =~ RAMB*}
 carry_cells {REF_NAME =~ CARRY*}
} {puts $fd "$key\t[llength [get_cells -hier -filter $expression]]"}
puts $fd "unrouted_nets\t[llength [get_nets -hier -filter {ROUTE_STATUS == UNROUTED || ROUTE_STATUS == PARTIAL || ROUTE_STATUS == CONFLICTS}]]"
set registers [all_registers -clock benchmark_clk]
set regpath [get_timing_paths -from $registers -to $registers -delay_type max -max_paths 1]
if {![llength $regpath]} {error "No register-to-register computation path"}
puts $fd "core_datapath_delay_ns\t[get_property DATAPATH_DELAY $regpath]"
puts $fd "core_wns_ns\t[get_property SLACK $regpath]"
puts $fd "vivado_version\t[version -short]"
close $fd
close_project
exit
```

### `FPGA/tcl/power.tcl`

```tcl
if {$argc != 1} {error "Usage: power.tcl config.tcl"}
source [lindex $argv 0]
open_checkpoint $CHECKPOINT
set nf [open $OUTPUT_DIR/net_names.txt w]
foreach net [get_nets -hier] {puts $nf [get_property NAME $net]}
close $nf
set_operating_conditions -process maximum -ambient_temp $AMBIENT_C
read_saif -strip_path fpga_top -out_file $OUTPUT_DIR/saif_annotation.rpt $SAIF
report_power -verbose -hier all -file $OUTPUT_DIR/power.rpt
report_power -format xml -file $OUTPUT_DIR/power.xml
report_switching_activity -static_probability -signal_rate -toggle_rate -file $OUTPUT_DIR/switching_activity.rpt [get_nets -hier]
report_operating_conditions -file $OUTPUT_DIR/operating_conditions.rpt
exit
```


<a id="part-v"></a>

# Part V — Recorded results and comparisons

## V.1 Evidence inventory and acceptance

The current comparison has **633 rows**: 21 current simulation rows and 612 FPGA rows. Merging distinct numerical job identities with the archived snapshot gives **204 numerical configurations**. This report includes **42 proposed numerical configurations and 126 proposed FPGA configurations**. Historical simulation context is labeled; no older FPGA duplicate was added to the current matrix.

All-FPGA acceptance: **264 passed; 348 failed**. Available timing and accepted power are separate evidence categories.

| Proposed configuration | Numerical jobs | FPGA jobs including cores | Passed FPGA flows | Failed FPGA flows |
| --- | --- | --- | --- | --- |
| Single TEP | 7 | 21 | 15 | 6 |
| Selected four-region | 7 | 21 | 11 | 10 |
| Four computations | 7 | 21 | 10 | 11 |
| Pipelined quad | 7 | 21 | 5 | 16 |
| Power-mode high | 7 | 21 | 4 | 17 |
| Power-mode low | 7 | 21 | 4 | 17 |

| All-design failure class | Count |
| --- | --- |
| SAIF coverage threshold | 96 |
| Unknown-time threshold | 245 |
| Other implementation/export failure | 1 |
| No passing routed period | 6 |

The six no-period failures are PCTM FP32 L0/L4/L5 on the Artix targets. The older image-export failure is baseline unsigned L2 on Artix-50T. Failure classifications summarize recorded diagnostics, not proven root causes. Frequency-search status counts are `{'bracketed': 570, 'trial_budget_reached': 36, '': 6}`. The latest recorded completion is `2026-11-07T00:43:48.256841+00:00`.

## V.2 All proposed full-format numerical results

MAPE and mismatch are different statistics. Mathematical-reference error retains output quantization effects; rounded-reference error asks whether the output matches exact multiplication rounded to that format. Missing model counts on older scalar rows are not rewritten as zero. The evidence column distinguishes the source generation.

### Unsigned_int

| Design | Recorded evaluations | Rounded MAPE % | Rounded mismatch % | Mathematical MAPE % | MAE | Max abs error | Model mismatches | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Single TEP | 65,536 | 0.15963242 | 83.59375 | 0.15963242 | 26.279297 | 186 | — | Archived numerical run |
| Selected four-region | 65,536 | 0 | 0 | 0 | 0 | 0 | — | Archived numerical run |
| Four computations | 262,144 | 0 | 0 | 0 | 0 | 0 | 0 | Archived numerical run |
| Pipelined quad | 262,144 | 0 | 0 | 0 | 0 | 0 | 0 | Current numerical run |
| Power-mode high | 262,144 | 0 | 0 | 0 | 0 | 0 | 0 | Current numerical run |
| Power-mode low | 262,144 | 0 | 0 | 0 | 0 | 0 | 0 | Current numerical run |

### Signed_int

| Design | Recorded evaluations | Rounded MAPE % | Rounded mismatch % | Mathematical MAPE % | MAE | Max abs error | Model mismatches | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Single TEP | 65,536 | 0.12022849 | 63.671875 | 0.12022849 | 5.8476562 | 31 | — | Archived numerical run |
| Selected four-region | 65,536 | 0 | 0 | 0 | 0 | 0 | — | Archived numerical run |
| Four computations | 262,144 | 0 | 0 | 0 | 0 | 0 | 0 | Archived numerical run |
| Pipelined quad | 262,144 | 0 | 0 | 0 | 0 | 0 | 0 | Current numerical run |
| Power-mode high | 262,144 | 0 | 0 | 0 | 0 | 0 | 0 | Current numerical run |
| Power-mode low | 262,144 | 0 | 0 | 0 | 0 | 0 | 0 | Current numerical run |

### Fixed_point

| Design | Recorded evaluations | Rounded MAPE % | Rounded mismatch % | Mathematical MAPE % | MAE | Max abs error | Model mismatches | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Single TEP | 65,536 | 1.0028481 | 42.749023 | 1.2929089 | 0.031518936 | 0.12109375 | — | Archived numerical run |
| Selected four-region | 65,536 | 0 | 0 | 0.70657525 | 0.014648438 | 0.03125 | — | Archived numerical run |
| Four computations | 262,144 | 0 | 0 | 0.70657525 | 0.014648438 | 0.03125 | 0 | Archived numerical run |
| Pipelined quad | 262,144 | 0 | 0 | 0.70657525 | 0.014648438 | 0.03125 | 0 | Current numerical run |
| Power-mode high | 262,144 | 0 | 0 | 0.70657525 | 0.014648438 | 0.03125 | 0 | Current numerical run |
| Power-mode low | 262,144 | 0 | 0 | 0.70657525 | 0.014648438 | 0.03125 | 0 | Current numerical run |

### FP8_E4M3

| Design | Recorded evaluations | Rounded MAPE % | Rounded mismatch % | Mathematical MAPE % | MAE | Max abs error | Model mismatches | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Single TEP | 65,536 | 23.179175 | 48.553467 | 32.438506 | 1,752.2226 | 200,464 | — | Archived numerical run |
| Selected four-region | 65,536 | 0 | 0 | 17.913939 | 1,716.297 | 200,256 | — | Archived numerical run |
| Four computations | 262,144 | 0 | 0 | 17.913939 | 1,716.297 | 200,256 | 0 | Archived numerical run |
| Pipelined quad | 262,144 | 0 | 0 | 17.913939 | 1,716.297 | 200,256 | 0 | Current numerical run |
| Power-mode high | 262,144 | 0 | 0 | 17.913939 | 1,716.297 | 200,256 | 0 | Current numerical run |
| Power-mode low | 262,144 | 0 | 0 | 17.913939 | 1,716.297 | 200,256 | 0 | Current numerical run |

### Floating_point

| Design | Recorded evaluations | Rounded MAPE % | Rounded mismatch % | Mathematical MAPE % | MAE | Max abs error | Model mismatches | Evidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Single TEP | 65,536 | 4,443,734.9 | 90.238953 | 3.8890572e+49 | 3.4326129e+74 | 1.1579208e+77 | — | Archived numerical run |
| Selected four-region | 65,536 | 0.0095589324 | 59.924316 | 7.9193373 | 5.1691409e+31 | 1.0866267e+35 | — | Archived numerical run |
| Four computations | 262,144 | 0.025650516 | 65.472412 | 7.9340348 | 1.4501683e+32 | 6.2900857e+35 | 0 | Archived numerical run |
| Pipelined quad | 262,144 | 0.025650516 | 65.472412 | 7.9340348 | 1.4501683e+32 | 6.2900857e+35 | 0 | Current numerical run |
| Power-mode high | 262,144 | 0.025650516 | 65.472412 | 7.9340348 | 1.4501683e+32 | 6.2900857e+35 | 0 | Current numerical run |
| Power-mode low | 262,144 | 0.025650516 | 65.472412 | 7.9340348 | 1.4501683e+32 | 6.2900857e+35 | 0 | Current numerical run |

### Interpretation of the numerical improvements

The newer designs have zero small-format rounded-reference error, but fixed-point mathematical MAPE is approximately 0.706575% and FP8 approximately 17.913939% due to representation/rounding/saturation. Do not report either as zero mathematical error. The original proposed fixed/float packaging differs, so the gain is not purely a consequence of dividing the Taylor domain into four squares.

Selected-region FP32 rounded MAPE is approximately 0.00955893%, versus 0.0256505% for all fixed-lane variants. The relative ratio is about 2.68. All pipelined/mode variants retain the same recorded arithmetic error as the combinational fixed-lane specification. Broad FP32 real-product error remains around 7.92–7.93%, unlike the much lower normal-result subset error; these statistics must not be interchanged.

### FP32 subset and exception counters

| Design | Normal-result pairs | Normal-result real MAPE % | Nonfinite references | Nonfinite outputs | Rounded invalid rows | Rounded zero-reference errors |
| --- | --- | --- | --- | --- | --- | --- |
| Single TEP | 49,271 | 1,225,833 | 3,441 | 0 | 0 | 4,862 |
| Selected four-region | 49,271 | 0.0096801996 | 3,441 | 5,950 | 0 | 0 |
| Four computations | 197,084 | 0.025945415 | 13,764 | 23,800 | 0 | 0 |
| Power-mode high | 197,084 | 0.025945415 | 13,764 | 23,800 | 0 | 0 |
| Power-mode low | 197,084 | 0.025945415 | 13,764 | 23,800 | 0 | 0 |
| Pipelined quad | 197,084 | 0.025945415 | 13,764 | 23,800 | 0 | 0 |

## V.3 Independent format-validation records

The following small validation summaries are included where retained. They separately count approximate-model disagreement, exact rounded mismatch and exceptional-value failures. Model agreement does not imply exact FP32 arithmetic.

### `Results_Analysis/format_fix/format_validation.csv`

| format | tested_pairs | model_mismatches | rounded_exact_mismatches | rounded_exact_mismatch_pct | special_pairs | special_mismatches | normal_fp32_pairs | normal_fp32_mape_pct | passed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Unsigned_int | 65536 | 0 | 0 | 0.0 | 0 | 0 | 0 |  | True |
| Signed_int | 65536 | 0 | 0 | 0.0 | 0 | 0 | 0 |  | True |
| Fixed_point | 65536 | 0 | 0 | 0.0 | 0 | 0 | 0 |  | True |
| FP8_E4M3 | 65536 | 0 | 0 | 0.0 | 2032 | 0 | 0 |  | True |
| Floating_point | 65536 | 0 | 39272 | 59.92431640625 | 3965 | 0 | 49271 | 0.009680199595854134 | True |

### `Results_Analysis/four_computation/format_validation.csv`

| design | format | tested_pairs | model_mismatches | rounded_exact_mismatches | rounded_exact_mismatch_pct | special_pairs | special_mismatches | normal_fp32_pairs | normal_fp32_mape_pct | passed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| four-computation | Unsigned_int | 262144 | 0 | 0 | 0.0 | 0 | 0 | 0 |  | True |
| four-computation | Signed_int | 262144 | 0 | 0 | 0.0 | 0 | 0 | 0 |  | True |
| four-computation | Fixed_point | 262144 | 0 | 0 | 0.0 | 0 | 0 | 0 |  | True |
| four-computation | FP8_E4M3 | 262144 | 0 | 0 | 0.0 | 8128 | 0 | 0 |  | True |
| four-computation | Floating_point | 262144 | 0 | 171632 | 65.472412109375 | 15860 | 0 | 197084 | 0.025945415406175773 | True |

### `Results_Analysis/four_computation_pipeline/format_validation.csv`

| design | format | tested_pairs | model_mismatches | rounded_exact_mismatches | rounded_exact_mismatch_pct | special_pairs | special_mismatches | normal_fp32_pairs | normal_fp32_mape_pct | passed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| four-computation-pipeline | Unsigned_int | 262144 | 0 | 0 | 0.0 | 0 | 0 | 0 |  | True |
| four-computation-pipeline | Signed_int | 262144 | 0 | 0 | 0.0 | 0 | 0 | 0 |  | True |
| four-computation-pipeline | Fixed_point | 262144 | 0 | 0 | 0.0 | 0 | 0 | 0 |  | True |
| four-computation-pipeline | FP8_E4M3 | 262144 | 0 | 0 | 0.0 | 8128 | 0 | 0 |  | True |
| four-computation-pipeline | Floating_point | 262144 | 0 | 171632 | 65.472412109375 | 15860 | 0 | 197084 | 0.025945415406175773 | True |

### `Results_Analysis/four_computation_pipeline_power_high/format_validation.csv`

| design | format | tested_pairs | model_mismatches | rounded_exact_mismatches | rounded_exact_mismatch_pct | special_pairs | special_mismatches | normal_fp32_pairs | normal_fp32_mape_pct | passed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| four-computation-pipeline-power-high | Unsigned_int | 262144 | 0 | 0 | 0.0 | 0 | 0 | 0 |  | True |
| four-computation-pipeline-power-high | Signed_int | 262144 | 0 | 0 | 0.0 | 0 | 0 | 0 |  | True |
| four-computation-pipeline-power-high | Fixed_point | 262144 | 0 | 0 | 0.0 | 0 | 0 | 0 |  | True |
| four-computation-pipeline-power-high | FP8_E4M3 | 262144 | 0 | 0 | 0.0 | 8128 | 0 | 0 |  | True |
| four-computation-pipeline-power-high | Floating_point | 262144 | 0 | 171632 | 65.472412109375 | 15860 | 0 | 197084 | 0.025945415406175773 | True |

### `Results_Analysis/four_computation_pipeline_power_low/format_validation.csv`

| design | format | tested_pairs | model_mismatches | rounded_exact_mismatches | rounded_exact_mismatch_pct | special_pairs | special_mismatches | normal_fp32_pairs | normal_fp32_mape_pct | passed |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| four-computation-pipeline-power-low | Unsigned_int | 262144 | 0 | 0 | 0.0 | 0 | 0 | 0 |  | True |
| four-computation-pipeline-power-low | Signed_int | 262144 | 0 | 0 | 0.0 | 0 | 0 | 0 |  | True |
| four-computation-pipeline-power-low | Fixed_point | 262144 | 0 | 0 | 0.0 | 0 | 0 | 0 |  | True |
| four-computation-pipeline-power-low | FP8_E4M3 | 262144 | 0 | 0 | 0.0 | 8128 | 0 | 0 |  | True |
| four-computation-pipeline-power-low | Floating_point | 262144 | 0 | 171632 | 65.472412109375 | 15860 | 0 | 197084 | 0.025945415406175773 | True |

## V.4 All normalized-core numerical results

These rows use a truncated normalized reference and cannot be compared numerically as if they were full-format rounded MAPEs. The original selected W=8 core is exact against that truncated reference, not an unlimited-precision real multiplier.

| Job | Evaluations | Core MAPE % | MAE | Max abs error | Model mismatch |
| --- | --- | --- | --- | --- | --- |
| four-computation-core/w24/level0 | 262,144 | 0.033819909 | 5,950.4634 | 43,598 | 0 |
| four-computation-core/w8/level0 | 65,536 | 0 | 0 | 0 | 0 |
| four-computation-pipeline-core/w24/level0 | 262,144 | 0.033819909 | 5,950.4634 | 43,598 | 0 |
| four-computation-pipeline-core/w8/level0 | 65,536 | 0 | 0 | 0 | 0 |
| four-computation-pipeline-power-high-core/w24/level0 | 262,144 | 0.033819909 | 5,950.4634 | 43,598 | 0 |
| four-computation-pipeline-power-high-core/w8/level0 | 65,536 | 0 | 0 | 0 | 0 |
| four-computation-pipeline-power-low-core/w24/level0 | 262,144 | 0.033819909 | 5,950.4634 | 43,598 | 0 |
| four-computation-pipeline-power-low-core/w8/level0 | 65,536 | 0 | 0 | 0 | 0 |
| four-regions-core/w24/level0 | 65,536 | 0.012689144 | 2,338.9259 | 14,098 | — |
| four-regions-core/w8/level0 | 16,384 | 0 | 0 | 0 | — |
| proposed-core/w24/level0 | 65,536 | 0.070420462 | 12,116.593 | 60,247 | — |
| proposed-core/w8/level0 | 16,384 | 0.12746046 | 0.34179688 | 1 | — |

W=24 selected-region MAPE improves from approximately 0.0704205% in the original to 0.0126891%, about 81.98% lower. Fixed-lane variants have approximately 0.0338199%, about 51.97% lower than original, under their full-domain per-lane evaluation. The baseline L5 W=24 anomaly (about 436,649,475% MAPE) is not a useful exactness reference and has not been given an unproven root-cause explanation.

## V.5 All retained per-lane numerical summaries

Each table comes from the canonical lane_report path stored in the corresponding numerical row. It prevents aggregate error from concealing one fixed center. All lanes see the common domain; own-region-only angle filtering is a separate analysis.

### `four-computation-core/w24/level0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 65,536 | — | — | 0.019888544 |
| 1 | (1.25,1.75) | 65,536 | — | — | 0.032652944 |
| 2 | (1.75,1.25) | 65,536 | — | — | 0.032874666 |
| 3 | (1.75,1.75) | 65,536 | — | — | 0.049863482 |

### `four-computation-core/w8/level0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 16,384 | — | — | 0 |
| 1 | (1.25,1.75) | 16,384 | — | — | 0 |
| 2 | (1.75,1.25) | 16,384 | — | — | 0 |
| 3 | (1.75,1.75) | 16,384 | — | — | 0 |

### `four-computation-pipeline-core/w24/level0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 65,536 | — | — | 0.019888544 |
| 1 | (1.25,1.75) | 65,536 | — | — | 0.032652944 |
| 2 | (1.75,1.25) | 65,536 | — | — | 0.032874666 |
| 3 | (1.75,1.75) | 65,536 | — | — | 0.049863482 |

### `four-computation-pipeline-core/w8/level0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 16,384 | — | — | 0 |
| 1 | (1.25,1.75) | 16,384 | — | — | 0 |
| 2 | (1.75,1.25) | 16,384 | — | — | 0 |
| 3 | (1.75,1.75) | 16,384 | — | — | 0 |

### `four-computation-pipeline-power-high-core/w24/level0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 65,536 | — | — | 0.019888544 |
| 1 | (1.25,1.75) | 65,536 | — | — | 0.032652944 |
| 2 | (1.75,1.25) | 65,536 | — | — | 0.032874666 |
| 3 | (1.75,1.75) | 65,536 | — | — | 0.049863482 |

### `four-computation-pipeline-power-high-core/w8/level0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 16,384 | — | — | 0 |
| 1 | (1.25,1.75) | 16,384 | — | — | 0 |
| 2 | (1.75,1.25) | 16,384 | — | — | 0 |
| 3 | (1.75,1.75) | 16,384 | — | — | 0 |

### `four-computation-pipeline-power-high/FP8_E4M3/FP8_E4M3_L0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 65,536 | 0 | 0 | 17.913939 |
| 1 | (1.25,1.75) | 65,536 | 0 | 0 | 17.913939 |
| 2 | (1.75,1.25) | 65,536 | 0 | 0 | 17.913939 |
| 3 | (1.75,1.75) | 65,536 | 0 | 0 | 17.913939 |

### `four-computation-pipeline-power-high/Fixed_point/Fixed_point_L0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 65,536 | 0 | 0 | 0.70657525 |
| 1 | (1.25,1.75) | 65,536 | 0 | 0 | 0.70657525 |
| 2 | (1.75,1.25) | 65,536 | 0 | 0 | 0.70657525 |
| 3 | (1.75,1.75) | 65,536 | 0 | 0 | 0.70657525 |

### `four-computation-pipeline-power-high/Floating_point/Floating_point_L0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 65,536 | 0.015119114 | 64.808655 | 7.9243415 |
| 1 | (1.25,1.75) | 65,536 | 0.024917383 | 65.487671 | 7.9333788 |
| 2 | (1.75,1.25) | 65,536 | 0.024615575 | 65.486145 | 7.9331371 |
| 3 | (1.75,1.75) | 65,536 | 0.037949991 | 66.107178 | 7.9452818 |

### `four-computation-pipeline-power-high/Signed_int/Signed_int_L0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 65,536 | 0 | 0 | 0 |
| 1 | (1.25,1.75) | 65,536 | 0 | 0 | 0 |
| 2 | (1.75,1.25) | 65,536 | 0 | 0 | 0 |
| 3 | (1.75,1.75) | 65,536 | 0 | 0 | 0 |

### `four-computation-pipeline-power-high/Unsigned_int/Unsigned_int_L0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 65,536 | 0 | 0 | 0 |
| 1 | (1.25,1.75) | 65,536 | 0 | 0 | 0 |
| 2 | (1.75,1.25) | 65,536 | 0 | 0 | 0 |
| 3 | (1.75,1.75) | 65,536 | 0 | 0 | 0 |

### `four-computation-pipeline-power-low-core/w24/level0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 65,536 | — | — | 0.019888544 |
| 1 | (1.25,1.75) | 65,536 | — | — | 0.032652944 |
| 2 | (1.75,1.25) | 65,536 | — | — | 0.032874666 |
| 3 | (1.75,1.75) | 65,536 | — | — | 0.049863482 |

### `four-computation-pipeline-power-low-core/w8/level0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 16,384 | — | — | 0 |
| 1 | (1.25,1.75) | 16,384 | — | — | 0 |
| 2 | (1.75,1.25) | 16,384 | — | — | 0 |
| 3 | (1.75,1.75) | 16,384 | — | — | 0 |

### `four-computation-pipeline-power-low/FP8_E4M3/FP8_E4M3_L0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 65,536 | 0 | 0 | 17.913939 |
| 1 | (1.25,1.75) | 65,536 | 0 | 0 | 17.913939 |
| 2 | (1.75,1.25) | 65,536 | 0 | 0 | 17.913939 |
| 3 | (1.75,1.75) | 65,536 | 0 | 0 | 17.913939 |

### `four-computation-pipeline-power-low/Fixed_point/Fixed_point_L0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 65,536 | 0 | 0 | 0.70657525 |
| 1 | (1.25,1.75) | 65,536 | 0 | 0 | 0.70657525 |
| 2 | (1.75,1.25) | 65,536 | 0 | 0 | 0.70657525 |
| 3 | (1.75,1.75) | 65,536 | 0 | 0 | 0.70657525 |

### `four-computation-pipeline-power-low/Floating_point/Floating_point_L0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 65,536 | 0.015119114 | 64.808655 | 7.9243415 |
| 1 | (1.25,1.75) | 65,536 | 0.024917383 | 65.487671 | 7.9333788 |
| 2 | (1.75,1.25) | 65,536 | 0.024615575 | 65.486145 | 7.9331371 |
| 3 | (1.75,1.75) | 65,536 | 0.037949991 | 66.107178 | 7.9452818 |

### `four-computation-pipeline-power-low/Signed_int/Signed_int_L0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 65,536 | 0 | 0 | 0 |
| 1 | (1.25,1.75) | 65,536 | 0 | 0 | 0 |
| 2 | (1.75,1.25) | 65,536 | 0 | 0 | 0 |
| 3 | (1.75,1.75) | 65,536 | 0 | 0 | 0 |

### `four-computation-pipeline-power-low/Unsigned_int/Unsigned_int_L0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 65,536 | 0 | 0 | 0 |
| 1 | (1.25,1.75) | 65,536 | 0 | 0 | 0 |
| 2 | (1.75,1.25) | 65,536 | 0 | 0 | 0 |
| 3 | (1.75,1.75) | 65,536 | 0 | 0 | 0 |

### `four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 65,536 | 0 | 0 | 17.913939 |
| 1 | (1.25,1.75) | 65,536 | 0 | 0 | 17.913939 |
| 2 | (1.75,1.25) | 65,536 | 0 | 0 | 17.913939 |
| 3 | (1.75,1.75) | 65,536 | 0 | 0 | 17.913939 |

### `four-computation-pipeline/Fixed_point/Fixed_point_L0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 65,536 | 0 | 0 | 0.70657525 |
| 1 | (1.25,1.75) | 65,536 | 0 | 0 | 0.70657525 |
| 2 | (1.75,1.25) | 65,536 | 0 | 0 | 0.70657525 |
| 3 | (1.75,1.75) | 65,536 | 0 | 0 | 0.70657525 |

### `four-computation-pipeline/Floating_point/Floating_point_L0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 65,536 | 0.015119114 | 64.808655 | 7.9243415 |
| 1 | (1.25,1.75) | 65,536 | 0.024917383 | 65.487671 | 7.9333788 |
| 2 | (1.75,1.25) | 65,536 | 0.024615575 | 65.486145 | 7.9331371 |
| 3 | (1.75,1.75) | 65,536 | 0.037949991 | 66.107178 | 7.9452818 |

### `four-computation-pipeline/Signed_int/Signed_int_L0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 65,536 | 0 | 0 | 0 |
| 1 | (1.25,1.75) | 65,536 | 0 | 0 | 0 |
| 2 | (1.75,1.25) | 65,536 | 0 | 0 | 0 |
| 3 | (1.75,1.75) | 65,536 | 0 | 0 | 0 |

### `four-computation-pipeline/Unsigned_int/Unsigned_int_L0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 65,536 | 0 | 0 | 0 |
| 1 | (1.25,1.75) | 65,536 | 0 | 0 | 0 |
| 2 | (1.75,1.25) | 65,536 | 0 | 0 | 0 |
| 3 | (1.75,1.75) | 65,536 | 0 | 0 | 0 |

### `four-computation/FP8_E4M3/FP8_E4M3_L0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 65,536 | 0 | 0 | 17.913939 |
| 1 | (1.25,1.75) | 65,536 | 0 | 0 | 17.913939 |
| 2 | (1.75,1.25) | 65,536 | 0 | 0 | 17.913939 |
| 3 | (1.75,1.75) | 65,536 | 0 | 0 | 17.913939 |

### `four-computation/Fixed_point/Fixed_point_L0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 65,536 | 0 | 0 | 0.70657525 |
| 1 | (1.25,1.75) | 65,536 | 0 | 0 | 0.70657525 |
| 2 | (1.75,1.25) | 65,536 | 0 | 0 | 0.70657525 |
| 3 | (1.75,1.75) | 65,536 | 0 | 0 | 0.70657525 |

### `four-computation/Floating_point/Floating_point_L0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 65,536 | 0.015119114 | 64.808655 | 7.9243415 |
| 1 | (1.25,1.75) | 65,536 | 0.024917383 | 65.487671 | 7.9333788 |
| 2 | (1.75,1.25) | 65,536 | 0.024615575 | 65.486145 | 7.9331371 |
| 3 | (1.75,1.75) | 65,536 | 0.037949991 | 66.107178 | 7.9452818 |

### `four-computation/Signed_int/Signed_int_L0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 65,536 | 0 | 0 | 0 |
| 1 | (1.25,1.75) | 65,536 | 0 | 0 | 0 |
| 2 | (1.75,1.25) | 65,536 | 0 | 0 | 0 |
| 3 | (1.75,1.75) | 65,536 | 0 | 0 | 0 |

### `four-computation/Unsigned_int/Unsigned_int_L0`

| Lane | TEP | Count | Rounded MAPE % | Rounded mismatch % | Reference MAPE % |
| --- | --- | --- | --- | --- | --- |
| 0 | (1.25,1.25) | 65,536 | 0 | 0 | 0 |
| 1 | (1.25,1.75) | 65,536 | 0 | 0 | 0 |
| 2 | (1.75,1.25) | 65,536 | 0 | 0 | 0 |
| 3 | (1.75,1.75) | 65,536 | 0 | 0 | 0 |

## V.6 Retained distance/angle evidence

Only recorded angle results are shown. There is no new angle computation for pipeline/mode variants simply because their arithmetic is equivalent. Equal own-region angles do not establish equal full-domain aggregate error.

| width | distance | beam_method | coverage_status | single_tep_angle_deg | four_regions_pooled_angle_deg | four_minus_single_deg | four_computation_pooled_angle_deg | parallel_minus_single_deg |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 8 | euclidean | all-points | exhaustive | 157.14412 | 88.813968 | -68.330156 | 88.813968 | -68.330156 |
| 24 | euclidean | all-points | sampled | 130.69257 | 103.11051 | -27.582062 | 103.11051 | -27.582062 |

## V.7 All proposed switching results

Do not rank different pipeline/hierarchy protocols as if this were physical power. The recorded denominator is shown where available. All values are under the specific fixtures; power-mode cycles include alternate-pair stalls and drain.

| Job | Tracked bits | Transitions | Factor | Toggles/product | Clock cycles | Denominator |
| --- | --- | --- | --- | --- | --- | --- |
| four-computation-core/w24/level0 | 4,024 | 72,079,994 | 0.27332342 | 274.96336 | — | DUT bits times simultaneous input steps |
| four-computation-core/w8/level0 | 1,520 | 2,953,394 | 0.11859267 | 45.065216 | — | DUT bits times simultaneous input steps |
| four-computation-pipeline-core/w24/level0 | 5,566 | 1.0549899e+08 | 0.27219336 | 402.44671 | 69,635 | DUT bits times elapsed clock cycles, including reset, bubbles and drain |
| four-computation-pipeline-core/w8/level0 | 2,222 | 4,955,033 | 0.12807925 | 75.607803 | 17,411 | DUT bits times elapsed clock cycles, including reset, bubbles and drain |
| four-computation-pipeline-power-high-core/w24/level0 | 5,760 | 1.115299e+08 | 0.27806174 | 425.45279 | 69,635 | DUT bits times elapsed clock cycles, including reset, bubbles and drain |
| four-computation-pipeline-power-high-core/w8/level0 | 2,288 | 5,086,121 | 0.12767532 | 77.608047 | 17,411 | DUT bits times elapsed clock cycles, including reset, bubbles and drain |
| four-computation-pipeline-power-high/FP8_E4M3/FP8_E4M3_L0 | 4,184 | 31,370,498 | 0.10767185 | 119.66895 | 69,635 | DUT bits times elapsed clock cycles, including reset, bubbles and drain |
| four-computation-pipeline-power-high/Fixed_point/Fixed_point_L0 | 2,448 | 22,420,936 | 0.13152695 | 85.529083 | 69,635 | DUT bits times elapsed clock cycles, including reset, bubbles and drain |
| four-computation-pipeline-power-high/Floating_point/Floating_point_L0 | 11,544 | 2.2328921e+08 | 0.27776904 | 851.78074 | 69,635 | DUT bits times elapsed clock cycles, including reset, bubbles and drain |
| four-computation-pipeline-power-high/Signed_int/Signed_int_L0 | 2,440 | 24,272,562 | 0.14285591 | 92.592476 | 69,635 | DUT bits times elapsed clock cycles, including reset, bubbles and drain |
| four-computation-pipeline-power-high/Unsigned_int/Unsigned_int_L0 | 2,440 | 25,272,679 | 0.14874209 | 96.407619 | 69,635 | DUT bits times elapsed clock cycles, including reset, bubbles and drain |
| four-computation-pipeline-power-low-core/w24/level0 | 5,760 | 1.1322385e+08 | 0.14996124 | 431.91472 | 131,080 | DUT bits times elapsed clock cycles, including reset, bubbles and drain |
| four-computation-pipeline-power-low-core/w8/level0 | 2,288 | 5,509,712 | 0.073471165 | 84.071533 | 32,776 | DUT bits times elapsed clock cycles, including reset, bubbles and drain |
| four-computation-pipeline-power-low/FP8_E4M3/FP8_E4M3_L0 | 4,184 | 33,064,453 | 0.060288327 | 126.13088 | 131,080 | DUT bits times elapsed clock cycles, including reset, bubbles and drain |
| four-computation-pipeline-power-low/Fixed_point/Fixed_point_L0 | 2,448 | 24,114,891 | 0.075151466 | 91.991009 | 131,080 | DUT bits times elapsed clock cycles, including reset, bubbles and drain |
| four-computation-pipeline-power-low/Floating_point/Floating_point_L0 | 11,544 | 2.2498321e+08 | 0.14868164 | 858.24283 | 131,080 | DUT bits times elapsed clock cycles, including reset, bubbles and drain |
| four-computation-pipeline-power-low/Signed_int/Signed_int_L0 | 2,440 | 25,966,517 | 0.081187177 | 99.054401 | 131,080 | DUT bits times elapsed clock cycles, including reset, bubbles and drain |
| four-computation-pipeline-power-low/Unsigned_int/Unsigned_int_L0 | 2,440 | 26,966,634 | 0.084314153 | 102.86954 | 131,080 | DUT bits times elapsed clock cycles, including reset, bubbles and drain |
| four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0 | 4,110 | 30,846,182 | 0.10777847 | 117.66885 | 69,635 | DUT bits times elapsed clock cycles, including reset, bubbles and drain |
| four-computation-pipeline/Fixed_point/Fixed_point_L0 | 2,374 | 21,896,628 | 0.13245518 | 83.529007 | 69,635 | DUT bits times elapsed clock cycles, including reset, bubbles and drain |
| four-computation-pipeline/Floating_point/Floating_point_L0 | 11,278 | 2.1625435e+08 | 0.27536274 | 824.94488 | 69,635 | DUT bits times elapsed clock cycles, including reset, bubbles and drain |
| four-computation-pipeline/Signed_int/Signed_int_L0 | 2,366 | 23,748,254 | 0.14414161 | 90.5924 | 69,635 | DUT bits times elapsed clock cycles, including reset, bubbles and drain |
| four-computation-pipeline/Unsigned_int/Unsigned_int_L0 | 2,366 | 24,748,371 | 0.15021189 | 94.407543 | 69,635 | DUT bits times elapsed clock cycles, including reset, bubbles and drain |
| four-computation/FP8_E4M3/FP8_E4M3_L0 | 2,540 | 19,373,651 | 0.11638522 | 73.904613 | — | DUT bits times simultaneous input steps |
| four-computation/Fixed_point/Fixed_point_L0 | 1,320 | 12,443,298 | 0.14384065 | 47.467415 | — | DUT bits times simultaneous input steps |
| four-computation/Floating_point/Floating_point_L0 | 6,732 | 1.3107252e+08 | 0.29708971 | 500.00198 | — | DUT bits times simultaneous input steps |
| four-computation/Signed_int/Signed_int_L0 | 1,248 | 12,606,291 | 0.154132 | 48.089184 | — | DUT bits times simultaneous input steps |
| four-computation/Unsigned_int/Unsigned_int_L0 | 968 | 9,735,340 | 0.15346023 | 37.137375 | — | DUT bits times simultaneous input steps |
| four-regions-core/w24/level0 | 906 | 42,888,992 | 0.72233342 | 654.43408 | — | Scalar DUT bits × input steps |
| four-regions-core/w8/level0 | 309 | 3,586,500 | 0.70842261 | 218.90259 | — | Scalar DUT bits × input steps |
| four-regions/FP8_E4M3/tb_fp8_e4m3 | 570 | 5,856,772 | 0.15678465 | 89.367249 | — | Scalar DUT bits × input steps |
| four-regions/Fixed_point/tb_fixed_point | 507 | 4,460,312 | 0.13423858 | 68.05896 | — | Scalar DUT bits × input steps |
| four-regions/Floating_point/tb_floating_point | 1,697 | 38,228,798 | 0.34373905 | 583.32516 | — | Scalar DUT bits × input steps |
| four-regions/Signed_int/tb_signed_int | 489 | 4,372,217 | 0.13643095 | 66.714737 | — | Scalar DUT bits × input steps |
| four-regions/Unsigned_int/tb_unsigned_int | 419 | 3,864,459 | 0.14073261 | 58.966965 | — | Scalar DUT bits × input steps |
| proposed-core/w24/level0 | 381 | 17,646,166 | 0.70671686 | 269.25912 | — | Scalar DUT bits × input steps |
| proposed-core/w8/level0 | 157 | 2,000,044 | 0.77753502 | 122.073 | — | Scalar DUT bits × input steps |
| proposed/FP8_E4M3/tb_fp8_e4m3_L0 | 273 | 3,273,878 | 0.18298686 | 49.955414 | — | Scalar DUT bits × input steps |
| proposed/Fixed_point/tb_fixed_point_L0 | 352 | 3,627,420 | 0.15724442 | 55.350037 | — | Scalar DUT bits × input steps |
| proposed/Floating_point/tb_floating_point_L0 | 680 | 14,773,952 | 0.33151855 | 225.43262 | — | Scalar DUT bits × input steps |
| proposed/Signed_int/tb_signed_int_L0 | 336 | 3,468,057 | 0.15749509 | 52.91835 | — | Scalar DUT bits × input steps |
| proposed/Unsigned_int/tb_unsigned_int_L0 | 265 | 2,435,254 | 0.14022274 | 37.159027 | — | Scalar DUT bits × input steps |

## V.8 Complete proposed FPGA timing/resource/dynamic-energy results

Every proposed configuration is included, including standalone cores. Native physical lanes remain four for both power modes; low mode has two useful products/clock. Throughput is ideal peak Mproducts/s, not latency, simulation wall-time or measured application speed. All resource numbers include the registered benchmark boundary.

### artix35t: full-format wrappers

| Source job | MHz | Mproducts/s | LUT / FF | DSP / BRAM / carry | Dynamic W | Dynamic pJ/product | Flow / search |
| --- | --- | --- | --- | --- | --- | --- | --- |
| four-computation-pipeline-power-high/FP8_E4M3/FP8_E4M3_L0 | 94.464387 | 377.85755 | 894 / 471 | 0 / 0 / 32 | — | — | failed / bracketed |
| four-computation-pipeline-power-low/FP8_E4M3/FP8_E4M3_L0 | 94.464387 | 188.92877 | 894 / 471 | 0 / 0 / 32 | — | — | failed / bracketed |
| four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0 | 96.599691 | 386.39876 | 832 / 390 | 0 / 0 / 32 | — | — | failed / bracketed |
| four-computation/FP8_E4M3/FP8_E4M3_L0 | 69.560378 | 278.24151 | 766 / 98 | 0 / 0 / 24 | — | — | failed / bracketed |
| four-regions/FP8_E4M3/tb_fp8_e4m3 | 65.39367 | 65.39367 | 206 / 25 | 0 / 0 / 10 | — | — | failed / trial_budget_reached |
| proposed/FP8_E4M3/tb_fp8_e4m3_L0 | 143.71946 | 143.71946 | 54 / 26 | 0 / 0 / 6 | — | — | failed / bracketed |
| four-computation-pipeline-power-high/Fixed_point/Fixed_point_L0 | 154.46401 | 617.85604 | 847 / 528 | 0 / 0 / 105 | — | — | failed / bracketed |
| four-computation-pipeline-power-low/Fixed_point/Fixed_point_L0 | 154.46401 | 308.92802 | 847 / 528 | 0 / 0 / 105 | — | — | failed / bracketed |
| four-computation-pipeline/Fixed_point/Fixed_point_L0 | 176.7409 | 706.96359 | 771 / 461 | 0 / 0 / 105 | — | — | failed / bracketed |
| four-computation/Fixed_point/Fixed_point_L0 | 82.850041 | 331.40017 | 677 / 135 | 0 / 0 / 108 | 0.009918 | 29.927565 | passed / bracketed |
| four-regions/Fixed_point/tb_fixed_point | 76.196282 | 76.196282 | 209 / 40 | 0 / 0 / 20 | 0.002338 | 30.683912 | passed / bracketed |
| proposed/Fixed_point/tb_fixed_point_L0 | 67.195269 | 67.195269 | 228 / 32 | 0 / 0 / 16 | 0.002276 | 33.871432 | passed / bracketed |
| four-computation-pipeline-power-high/Floating_point/Floating_point_L0 | 59.467174 | 237.8687 | 3,682 / 1,751 | 0 / 0 / 239 | — | — | failed / trial_budget_reached |
| four-computation-pipeline-power-low/Floating_point/Floating_point_L0 | 59.467174 | 118.93435 | 3,682 / 1,751 | 0 / 0 / 239 | — | — | failed / trial_budget_reached |
| four-computation-pipeline/Floating_point/Floating_point_L0 | 60.95331 | 243.81324 | 3,362 / 1,363 | 0 / 0 / 239 | — | — | failed / trial_budget_reached |
| four-computation/Floating_point/Floating_point_L0 | 35.117292 | 140.46917 | 3,020 / 384 | 0 / 0 / 222 | — | — | failed / trial_budget_reached |
| four-regions/Floating_point/tb_floating_point | 35.778175 | 35.778175 | 864 / 98 | 0 / 0 / 38 | — | — | failed / trial_budget_reached |
| proposed/Floating_point/tb_floating_point_L0 | 79.744817 | 79.744817 | 211 / 101 | 0 / 0 / 27 | 0.007731 | 96.94674 | passed / bracketed |
| four-computation-pipeline-power-high/Signed_int/Signed_int_L0 | 152.71839 | 610.87355 | 803 / 543 | 0 / 0 / 89 | — | — | failed / bracketed |
| four-computation-pipeline-power-low/Signed_int/Signed_int_L0 | 152.71839 | 305.43677 | 803 / 543 | 0 / 0 / 89 | — | — | failed / bracketed |
| four-computation-pipeline/Signed_int/Signed_int_L0 | 174.45918 | 697.83671 | 727 / 477 | 0 / 0 / 89 | — | — | failed / bracketed |
| four-computation/Signed_int/Signed_int_L0 | 100.38145 | 401.5258 | 678 / 128 | 0 / 0 / 88 | 0.01112 | 27.69436 | passed / bracketed |
| four-regions/Signed_int/tb_signed_int | 87.673154 | 87.673154 | 207 / 39 | 0 / 0 / 16 | 0.002547 | 29.051082 | passed / bracketed |
| proposed/Signed_int/tb_signed_int_L0 | 67.367286 | 67.367286 | 223 / 32 | 0 / 0 / 16 | 0.0024 | 35.6256 | passed / bracketed |
| four-computation-pipeline-power-high/Unsigned_int/Unsigned_int_L0 | 177.87264 | 711.49057 | 714 / 532 | 0 / 0 / 74 | 0.025087 | 35.259778 | passed / bracketed |
| four-computation-pipeline-power-low/Unsigned_int/Unsigned_int_L0 | 177.87264 | 355.74529 | 714 / 532 | 0 / 0 / 74 | 0.022534 | 63.343074 | passed / bracketed |
| four-computation-pipeline/Unsigned_int/Unsigned_int_L0 | 179.08309 | 716.33238 | 628 / 484 | 0 / 0 / 74 | 0.022751 | 31.760396 | passed / bracketed |
| four-computation/Unsigned_int/Unsigned_int_L0 | 140.0168 | 560.06721 | 480 / 128 | 0 / 0 / 72 | 0.00843 | 15.051765 | passed / bracketed |
| four-regions/Unsigned_int/tb_unsigned_int | 124.471 | 124.471 | 149 / 37 | 0 / 0 / 12 | 0.002824 | 22.688016 | passed / bracketed |
| proposed/Unsigned_int/tb_unsigned_int_L0 | 88.573959 | 88.573959 | 171 / 32 | 0 / 0 / 12 | 0.002339 | 26.40731 | passed / bracketed |

### artix35t: normalized cores

| Source job | MHz | Mproducts/s | LUT / FF | DSP / BRAM / carry | Dynamic W | Dynamic pJ/product | Flow / search |
| --- | --- | --- | --- | --- | --- | --- | --- |
| four-computation-core/w24/level0 | 87.673154 | 350.69262 | 1,017 / 296 | 0 / 0 / 148 | — | — | failed / bracketed |
| four-computation-core/w8/level0 | 115.92859 | 463.71435 | 512 / 130 | 0 / 0 / 68 | 0.008862 | 19.110903 | passed / bracketed |
| four-computation-pipeline-core/w24/level0 | 170.06803 | 680.27211 | 1,120 / 918 | 0 / 0 / 172 | — | — | failed / bracketed |
| four-computation-pipeline-core/w8/level0 | 179.08309 | 716.33238 | 580 / 450 | 0 / 0 / 81 | — | — | failed / bracketed |
| four-computation-pipeline-power-high-core/w24/level0 | 141.48274 | 565.93096 | 1,433 / 1,104 | 0 / 0 / 172 | — | — | failed / bracketed |
| four-computation-pipeline-power-high-core/w8/level0 | 167.89792 | 671.59167 | 649 / 500 | 0 / 0 / 81 | — | — | failed / bracketed |
| four-computation-pipeline-power-low-core/w24/level0 | 141.48274 | 282.96548 | 1,433 / 1,104 | 0 / 0 / 172 | — | — | failed / bracketed |
| four-computation-pipeline-power-low-core/w8/level0 | 167.89792 | 335.79584 | 649 / 500 | 0 / 0 / 81 | — | — | failed / bracketed |
| four-regions-core/w24/level0 | 98.077678 | 98.077678 | 295 / 71 | 0 / 0 / 19 | — | — | failed / bracketed |
| four-regions-core/w8/level0 | 128.04097 | 128.04097 | 128 / 24 | 0 / 0 / 22 | 0.008203 | 64.06543 | passed / bracketed |
| proposed-core/w24/level0 | 112.99435 | 112.99435 | 163 / 71 | 0 / 0 / 24 | 0.009321 | 82.49085 | passed / bracketed |
| proposed-core/w8/level0 | 131.16474 | 131.16474 | 82 / 24 | 0 / 0 / 12 | 0.005171 | 39.423704 | passed / bracketed |

### artix50t: full-format wrappers

| Source job | MHz | Mproducts/s | LUT / FF | DSP / BRAM / carry | Dynamic W | Dynamic pJ/product | Flow / search |
| --- | --- | --- | --- | --- | --- | --- | --- |
| four-computation-pipeline-power-high/FP8_E4M3/FP8_E4M3_L0 | 94.464387 | 377.85755 | 894 / 471 | 0 / 0 / 32 | — | — | failed / bracketed |
| four-computation-pipeline-power-low/FP8_E4M3/FP8_E4M3_L0 | 94.464387 | 188.92877 | 894 / 471 | 0 / 0 / 32 | — | — | failed / bracketed |
| four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0 | 96.599691 | 386.39876 | 832 / 390 | 0 / 0 / 32 | — | — | failed / bracketed |
| four-computation/FP8_E4M3/FP8_E4M3_L0 | 69.560378 | 278.24151 | 766 / 98 | 0 / 0 / 24 | — | — | failed / bracketed |
| four-regions/FP8_E4M3/tb_fp8_e4m3 | 65.39367 | 65.39367 | 206 / 25 | 0 / 0 / 10 | — | — | failed / trial_budget_reached |
| proposed/FP8_E4M3/tb_fp8_e4m3_L0 | 143.71946 | 143.71946 | 54 / 26 | 0 / 0 / 6 | — | — | failed / bracketed |
| four-computation-pipeline-power-high/Fixed_point/Fixed_point_L0 | 154.46401 | 617.85604 | 847 / 528 | 0 / 0 / 105 | — | — | failed / bracketed |
| four-computation-pipeline-power-low/Fixed_point/Fixed_point_L0 | 154.46401 | 308.92802 | 847 / 528 | 0 / 0 / 105 | — | — | failed / bracketed |
| four-computation-pipeline/Fixed_point/Fixed_point_L0 | 176.7409 | 706.96359 | 771 / 461 | 0 / 0 / 105 | — | — | failed / bracketed |
| four-computation/Fixed_point/Fixed_point_L0 | 82.850041 | 331.40017 | 677 / 135 | 0 / 0 / 108 | 0.009918 | 29.927565 | passed / bracketed |
| four-regions/Fixed_point/tb_fixed_point | 76.196282 | 76.196282 | 209 / 40 | 0 / 0 / 20 | 0.002338 | 30.683912 | passed / bracketed |
| proposed/Fixed_point/tb_fixed_point_L0 | 67.195269 | 67.195269 | 228 / 32 | 0 / 0 / 16 | 0.002276 | 33.871432 | passed / bracketed |
| four-computation-pipeline-power-high/Floating_point/Floating_point_L0 | 59.467174 | 237.8687 | 3,682 / 1,751 | 0 / 0 / 239 | — | — | failed / trial_budget_reached |
| four-computation-pipeline-power-low/Floating_point/Floating_point_L0 | 59.467174 | 118.93435 | 3,682 / 1,751 | 0 / 0 / 239 | — | — | failed / trial_budget_reached |
| four-computation-pipeline/Floating_point/Floating_point_L0 | 60.95331 | 243.81324 | 3,362 / 1,363 | 0 / 0 / 239 | — | — | failed / trial_budget_reached |
| four-computation/Floating_point/Floating_point_L0 | 35.117292 | 140.46917 | 3,020 / 384 | 0 / 0 / 222 | — | — | failed / trial_budget_reached |
| four-regions/Floating_point/tb_floating_point | 35.778175 | 35.778175 | 864 / 98 | 0 / 0 / 38 | — | — | failed / trial_budget_reached |
| proposed/Floating_point/tb_floating_point_L0 | 79.744817 | 79.744817 | 211 / 101 | 0 / 0 / 27 | 0.007731 | 96.94674 | passed / bracketed |
| four-computation-pipeline-power-high/Signed_int/Signed_int_L0 | 152.71839 | 610.87355 | 803 / 543 | 0 / 0 / 89 | — | — | failed / bracketed |
| four-computation-pipeline-power-low/Signed_int/Signed_int_L0 | 152.71839 | 305.43677 | 803 / 543 | 0 / 0 / 89 | — | — | failed / bracketed |
| four-computation-pipeline/Signed_int/Signed_int_L0 | 174.45918 | 697.83671 | 727 / 477 | 0 / 0 / 89 | — | — | failed / bracketed |
| four-computation/Signed_int/Signed_int_L0 | 100.38145 | 401.5258 | 678 / 128 | 0 / 0 / 88 | 0.01112 | 27.69436 | passed / bracketed |
| four-regions/Signed_int/tb_signed_int | 87.673154 | 87.673154 | 207 / 39 | 0 / 0 / 16 | 0.002547 | 29.051082 | passed / bracketed |
| proposed/Signed_int/tb_signed_int_L0 | 67.367286 | 67.367286 | 223 / 32 | 0 / 0 / 16 | 0.0024 | 35.6256 | passed / bracketed |
| four-computation-pipeline-power-high/Unsigned_int/Unsigned_int_L0 | 177.87264 | 711.49057 | 714 / 532 | 0 / 0 / 74 | 0.025087 | 35.259778 | passed / bracketed |
| four-computation-pipeline-power-low/Unsigned_int/Unsigned_int_L0 | 177.87264 | 355.74529 | 714 / 532 | 0 / 0 / 74 | 0.022534 | 63.343074 | passed / bracketed |
| four-computation-pipeline/Unsigned_int/Unsigned_int_L0 | 179.08309 | 716.33238 | 628 / 484 | 0 / 0 / 74 | 0.022751 | 31.760396 | passed / bracketed |
| four-computation/Unsigned_int/Unsigned_int_L0 | 140.0168 | 560.06721 | 480 / 128 | 0 / 0 / 72 | 0.00843 | 15.051765 | passed / bracketed |
| four-regions/Unsigned_int/tb_unsigned_int | 124.471 | 124.471 | 149 / 37 | 0 / 0 / 12 | 0.002824 | 22.688016 | passed / bracketed |
| proposed/Unsigned_int/tb_unsigned_int_L0 | 88.573959 | 88.573959 | 171 / 32 | 0 / 0 / 12 | 0.002339 | 26.40731 | passed / bracketed |

### artix50t: normalized cores

| Source job | MHz | Mproducts/s | LUT / FF | DSP / BRAM / carry | Dynamic W | Dynamic pJ/product | Flow / search |
| --- | --- | --- | --- | --- | --- | --- | --- |
| four-computation-core/w24/level0 | 87.673154 | 350.69262 | 1,017 / 296 | 0 / 0 / 148 | — | — | failed / bracketed |
| four-computation-core/w8/level0 | 115.92859 | 463.71435 | 512 / 130 | 0 / 0 / 68 | 0.008862 | 19.110903 | passed / bracketed |
| four-computation-pipeline-core/w24/level0 | 170.06803 | 680.27211 | 1,120 / 918 | 0 / 0 / 172 | — | — | failed / bracketed |
| four-computation-pipeline-core/w8/level0 | 179.08309 | 716.33238 | 580 / 450 | 0 / 0 / 81 | — | — | failed / bracketed |
| four-computation-pipeline-power-high-core/w24/level0 | 141.48274 | 565.93096 | 1,433 / 1,104 | 0 / 0 / 172 | — | — | failed / bracketed |
| four-computation-pipeline-power-high-core/w8/level0 | 167.89792 | 671.59167 | 649 / 500 | 0 / 0 / 81 | — | — | failed / bracketed |
| four-computation-pipeline-power-low-core/w24/level0 | 141.48274 | 282.96548 | 1,433 / 1,104 | 0 / 0 / 172 | — | — | failed / bracketed |
| four-computation-pipeline-power-low-core/w8/level0 | 167.89792 | 335.79584 | 649 / 500 | 0 / 0 / 81 | — | — | failed / bracketed |
| four-regions-core/w24/level0 | 98.077678 | 98.077678 | 295 / 71 | 0 / 0 / 19 | — | — | failed / bracketed |
| four-regions-core/w8/level0 | 128.04097 | 128.04097 | 128 / 24 | 0 / 0 / 22 | 0.008203 | 64.06543 | passed / bracketed |
| proposed-core/w24/level0 | 112.99435 | 112.99435 | 163 / 71 | 0 / 0 / 24 | 0.009321 | 82.49085 | passed / bracketed |
| proposed-core/w8/level0 | 131.16474 | 131.16474 | 82 / 24 | 0 / 0 / 12 | 0.005171 | 39.423704 | passed / bracketed |

### zcu106: full-format wrappers

| Source job | MHz | Mproducts/s | LUT / FF | DSP / BRAM / carry | Dynamic W | Dynamic pJ/product | Flow / search |
| --- | --- | --- | --- | --- | --- | --- | --- |
| four-computation-pipeline-power-high/FP8_E4M3/FP8_E4M3_L0 | 341.7635 | 1,367.054 | 890 / 470 | 0 / 0 / 20 | — | — | failed / bracketed |
| four-computation-pipeline-power-low/FP8_E4M3/FP8_E4M3_L0 | 341.7635 | 683.527 | 890 / 470 | 0 / 0 / 20 | — | — | failed / bracketed |
| four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0 | 346.02076 | 1,384.083 | 814 / 390 | 0 / 0 / 20 | — | — | failed / bracketed |
| four-computation/FP8_E4M3/FP8_E4M3_L0 | 246.91358 | 987.65432 | 752 / 100 | 0 / 0 / 16 | — | — | failed / bracketed |
| four-regions/FP8_E4M3/tb_fp8_e4m3 | 267.80932 | 267.80932 | 208 / 26 | 0 / 0 / 4 | — | — | failed / bracketed |
| proposed/FP8_E4M3/tb_fp8_e4m3_L0 | 566.25142 | 566.25142 | 56 / 25 | 0 / 0 / 3 | — | — | failed / bracketed |
| four-computation-pipeline-power-high/Fixed_point/Fixed_point_L0 | 514.93306 | 2,059.7322 | 891 / 532 | 0 / 0 / 41 | 0.04355825 | 21.14753 | passed / bracketed |
| four-computation-pipeline-power-low/Fixed_point/Fixed_point_L0 | 514.93306 | 1,029.8661 | 891 / 532 | 0 / 0 / 41 | 0.04150805 | 40.304317 | passed / bracketed |
| four-computation-pipeline/Fixed_point/Fixed_point_L0 | 578.03468 | 2,312.1387 | 777 / 457 | 0 / 0 / 41 | 0.04614565 | 19.957994 | passed / bracketed |
| four-computation/Fixed_point/Fixed_point_L0 | 368.45984 | 1,473.8394 | 653 / 120 | 0 / 0 / 46 | — | — | failed / bracketed |
| four-regions/Fixed_point/tb_fixed_point | 337.83784 | 337.83784 | 182 / 30 | 0 / 0 / 4 | 0.0078234 | 23.157264 | passed / bracketed |
| proposed/Fixed_point/tb_fixed_point_L0 | 249.00398 | 249.00398 | 236 / 28 | 0 / 0 / 4 | — | — | failed / bracketed |
| four-computation-pipeline-power-high/Floating_point/Floating_point_L0 | 192.45574 | 769.82294 | 3,570 / 1,752 | 0 / 0 / 126 | — | — | failed / bracketed |
| four-computation-pipeline-power-low/Floating_point/Floating_point_L0 | 192.45574 | 384.91147 | 3,570 / 1,752 | 0 / 0 / 126 | — | — | failed / bracketed |
| four-computation-pipeline/Floating_point/Floating_point_L0 | 207.29685 | 829.1874 | 3,276 / 1,429 | 0 / 0 / 126 | — | — | failed / bracketed |
| four-computation/Floating_point/Floating_point_L0 | 119.76048 | 479.04192 | 2,931 / 384 | 0 / 0 / 117 | — | — | failed / bracketed |
| four-regions/Floating_point/tb_floating_point | 122.33912 | 122.33912 | 772 / 98 | 0 / 0 / 17 | — | — | failed / bracketed |
| proposed/Floating_point/tb_floating_point_L0 | 281.05677 | 281.05677 | 257 / 100 | 0 / 0 / 11 | 0.02244765 | 79.868739 | passed / bracketed |
| four-computation-pipeline-power-high/Signed_int/Signed_int_L0 | 506.07287 | 2,024.2915 | 831 / 548 | 0 / 0 / 49 | 0.040919 | 20.213986 | passed / bracketed |
| four-computation-pipeline-power-low/Signed_int/Signed_int_L0 | 506.07287 | 1,012.1457 | 831 / 548 | 0 / 0 / 49 | 0.0361556 | 35.721733 | passed / bracketed |
| four-computation-pipeline/Signed_int/Signed_int_L0 | 589.62264 | 2,358.4906 | 720 / 473 | 0 / 0 / 49 | 0.0432293 | 18.329223 | passed / bracketed |
| four-computation/Signed_int/Signed_int_L0 | 363.63636 | 1,454.5455 | 641 / 128 | 0 / 0 / 46 | — | — | failed / bracketed |
| four-regions/Signed_int/tb_signed_int | 350.14006 | 350.14006 | 179 / 32 | 0 / 0 / 4 | 0.00739925 | 21.132258 | passed / bracketed |
| proposed/Signed_int/tb_signed_int_L0 | 255.75448 | 255.75448 | 241 / 32 | 0 / 0 / 4 | — | — | failed / bracketed |
| four-computation-pipeline-power-high/Unsigned_int/Unsigned_int_L0 | 514.93306 | 2,059.7322 | 721 / 532 | 0 / 0 / 41 | — | — | failed / bracketed |
| four-computation-pipeline-power-low/Unsigned_int/Unsigned_int_L0 | 514.93306 | 1,029.8661 | 721 / 532 | 0 / 0 / 41 | — | — | failed / bracketed |
| four-computation-pipeline/Unsigned_int/Unsigned_int_L0 | 566.25142 | 2,265.0057 | 632 / 472 | 0 / 0 / 41 | 0.0386614 | 17.069008 | passed / bracketed |
| four-computation/Unsigned_int/Unsigned_int_L0 | 464.68401 | 1,858.7361 | 483 / 134 | 0 / 0 / 46 | 0.01853595 | 9.9723411 | passed / bracketed |
| four-regions/Unsigned_int/tb_unsigned_int | 457.03839 | 457.03839 | 135 / 55 | 0 / 0 / 4 | 0.0080172 | 17.541634 | passed / bracketed |
| proposed/Unsigned_int/tb_unsigned_int_L0 | 318.87755 | 318.87755 | 196 / 32 | 0 / 0 / 4 | — | — | failed / bracketed |

### zcu106: normalized cores

| Source job | MHz | Mproducts/s | LUT / FF | DSP / BRAM / carry | Dynamic W | Dynamic pJ/product | Flow / search |
| --- | --- | --- | --- | --- | --- | --- | --- |
| four-computation-core/w24/level0 | 301.93237 | 1,207.7295 | 1,018 / 296 | 0 / 0 / 86 | — | — | failed / bracketed |
| four-computation-core/w8/level0 | 393.70079 | 1,574.8031 | 504 / 104 | 0 / 0 / 44 | 0.01864135 | 11.837257 | passed / bracketed |
| four-computation-pipeline-core/w24/level0 | 566.25142 | 2,265.0057 | 1,121 / 918 | 0 / 0 / 97 | — | — | failed / bracketed |
| four-computation-pipeline-core/w8/level0 | 615.76355 | 2,463.0542 | 580 / 471 | 0 / 0 / 51 | — | — | failed / bracketed |
| four-computation-pipeline-power-high-core/w24/level0 | 464.68401 | 1,858.7361 | 1,425 / 1,110 | 0 / 0 / 97 | — | — | failed / bracketed |
| four-computation-pipeline-power-high-core/w8/level0 | 566.25142 | 2,265.0057 | 653 / 509 | 0 / 0 / 51 | — | — | failed / bracketed |
| four-computation-pipeline-power-low-core/w24/level0 | 464.68401 | 929.36803 | 1,425 / 1,110 | 0 / 0 / 97 | — | — | failed / bracketed |
| four-computation-pipeline-power-low-core/w8/level0 | 566.25142 | 1,132.5028 | 653 / 509 | 0 / 0 / 51 | — | — | failed / bracketed |
| four-regions-core/w24/level0 | 326.15786 | 326.15786 | 275 / 71 | 0 / 0 / 9 | — | — | failed / bracketed |
| four-regions-core/w8/level0 | 464.68401 | 464.68401 | 168 / 31 | 0 / 0 / 8 | — | — | failed / bracketed |
| proposed-core/w24/level0 | 436.30017 | 436.30017 | 198 / 71 | 0 / 0 / 11 | 0.0275434 | 63.129473 | passed / bracketed |
| proposed-core/w8/level0 | 524.65897 | 524.65897 | 101 / 36 | 0 / 0 / 4 | 0.01625115 | 30.974692 | passed / bracketed |

## V.9 Static/total power, timing margins and power-acceptance detail

Static/total power are whole-design/device tool estimates under the reported operating conditions. Do not interpret them as isolated multiplier leakage. Detailed low-power eligibility is not inferred from dynamic power alone. Missing values remain missing.

### artix35t

| Job | Setup / hold / pulse slack ns | Core datapath ns | Total / static W | SAIF coverage % | Unknown time % | Confidence |
| --- | --- | --- | --- | --- | --- | --- |
| four-computation-core/w24/level0 | 0.024 / 0.142 / 5.203 | 11.223 | — / — | — | — | — |
| four-computation-core/w8/level0 | 0.012 / 0.517 / 3.813 | 8.465 | 0.113 / 0.104 | 99.587629 | 0 | High |
| four-computation-pipeline-core/w24/level0 | 0.063 / 0.058 / 2.44 | 5.705 | — / — | — | — | — |
| four-computation-pipeline-core/w8/level0 | 0.136 / 0.058 / 2.292 | 5.378 | — / — | — | — | — |
| four-computation-pipeline-power-high-core/w24/level0 | 0.072 / 0.053 / 3.034 | 6.728 | — / — | — | — | — |
| four-computation-pipeline-power-high-core/w8/level0 | 0.007 / 0.06 / 2.478 | 5.509 | — / — | — | — | — |
| four-computation-pipeline-power-high/FP8_E4M3/FP8_E4M3_L0 | 0.001 / 0.053 / 4.793 | 10.326 | — / — | — | — | — |
| four-computation-pipeline-power-high/Fixed_point/Fixed_point_L0 | 0.067 / 0.115 / 2.737 | 6.22 | — / — | — | — | — |
| four-computation-pipeline-power-high/Floating_point/Floating_point_L0 | 0.006 / 0.007 / 7.908 | 16.26 | — / — | — | — | — |
| four-computation-pipeline-power-high/Signed_int/Signed_int_L0 | 0.06 / 0.085 / 2.774 | 6.394 | — / — | — | — | — |
| four-computation-pipeline-power-high/Unsigned_int/Unsigned_int_L0 | 0.005 / 0.056 / 2.311 | 5.51 | 0.13 / 0.105 | 96.668723 | 0.095785441 | High |
| four-computation-pipeline-power-low-core/w24/level0 | 0.072 / 0.053 / 3.034 | 6.728 | — / — | — | — | — |
| four-computation-pipeline-power-low-core/w8/level0 | 0.007 / 0.06 / 2.478 | 5.509 | — / — | — | — | — |
| four-computation-pipeline-power-low/FP8_E4M3/FP8_E4M3_L0 | 0.001 / 0.053 / 4.793 | 10.326 | — / — | — | — | — |
| four-computation-pipeline-power-low/Fixed_point/Fixed_point_L0 | 0.067 / 0.115 / 2.737 | 6.22 | — / — | — | — | — |
| four-computation-pipeline-power-low/Floating_point/Floating_point_L0 | 0.006 / 0.007 / 7.908 | 16.26 | — / — | — | — | — |
| four-computation-pipeline-power-low/Signed_int/Signed_int_L0 | 0.06 / 0.085 / 2.774 | 6.394 | — / — | — | — | — |
| four-computation-pipeline-power-low/Unsigned_int/Unsigned_int_L0 | 0.005 / 0.056 / 2.311 | 5.51 | 0.127 / 0.105 | 96.668723 | 0.095785441 | High |
| four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0 | 0.018 / 0.066 / 4.196 | 10.141 | — / — | — | — | — |
| four-computation-pipeline/Fixed_point/Fixed_point_L0 | 0.029 / 0.057 / 1.849 | 5.515 | — / — | — | — | — |
| four-computation-pipeline/Floating_point/Floating_point_L0 | 0.006 / 0.041 / 7.223 | 15.745 | — / — | — | — | — |
| four-computation-pipeline/Signed_int/Signed_int_L0 | 0.037 / 0.053 / 1.886 | 5.533 | — / — | — | — | — |
| four-computation-pipeline/Unsigned_int/Unsigned_int_L0 | 0.048 / 0.089 / 2.292 | 5.369 | 0.127 / 0.105 | 96.769852 | 0 | High |
| four-computation/FP8_E4M3/FP8_E4M3_L0 | 0.017 / 0.121 / 6.688 | 13.638 | — / — | — | — | — |
| four-computation/Fixed_point/Fixed_point_L0 | 0.004 / 0.322 / 5.535 | 11.909 | 0.114 / 0.104 | 97.291196 | 0.077279753 | High |
| four-computation/Floating_point/Floating_point_L0 | 0.006 / 0.121 / 13.738 | 28.344 | — / — | — | — | — |
| four-computation/Signed_int/Signed_int_L0 | 0.016 / 0.275 / 4.481 | 9.762 | 0.116 / 0.104 | 97.299444 | 0.081566069 | High |
| four-computation/Unsigned_int/Unsigned_int_L0 | 0.122 / 0.248 / 3.071 | 6.915 | 0.113 / 0.104 | 97.975709 | 0 | High |
| four-regions-core/w24/level0 | 0.013 / 0.218 / 4.598 | 10.094 | — / — | — | — | — |
| four-regions-core/w8/level0 | 0.057 / 0.465 / 3.405 | 7.571 | 0.113 / 0.104 | 98.814229 | 0 | High |
| four-regions/FP8_E4M3/tb_fp8_e4m3 | 0.026 / 0.121 / 7.146 | 14.619 | — / — | — | — | — |
| four-regions/Fixed_point/tb_fixed_point | 0.037 / 0.507 / 6.062 | 13.001 | 0.107 / 0.104 | 95.415473 | 0 | High |
| four-regions/Floating_point/tb_floating_point | 0.02 / 0.127 / 13.475 | 27.664 | — / — | — | — | — |
| four-regions/Signed_int/tb_signed_int | 0.049 / 0.293 / 5.203 | 11.174 | 0.107 / 0.104 | 95.180723 | 0 | High |
| four-regions/Unsigned_int/tb_unsigned_int | 0.039 / 0.41 / 3.517 | 7.878 | 0.107 / 0.104 | 95.275591 | 0 | High |
| proposed-core/w24/level0 | 0.05 / 0.31 / 3.925 | 8.681 | 0.114 / 0.104 | 99.487179 | 0 | High |
| proposed-core/w8/level0 | 0.005 / 0.504 / 3.312 | 7.515 | 0.11 / 0.104 | 96.363636 | 0 | High |
| proposed/FP8_E4M3/tb_fp8_e4m3_L0 | 0.098 / 0.224 / 2.979 | 6.671 | — / — | — | — | — |
| proposed/Fixed_point/tb_fixed_point_L0 | 0.005 / 0.452 / 6.941 | 14.589 | 0.107 / 0.104 | 95.238095 | 0 | High |
| proposed/Floating_point/tb_floating_point_L0 | 0 / 0.122 / 5.77 | 12.353 | 0.112 / 0.104 | 99.598394 | 0 | High |
| proposed/Signed_int/tb_signed_int_L0 | 0.097 / 0.42 / 6.922 | 14.457 | 0.107 / 0.104 | 97.305389 | 0 | High |
| proposed/Unsigned_int/tb_unsigned_int_L0 | 0 / 0.55 / 5.145 | 11.097 | 0.107 / 0.104 | 97.727273 | 0 | High |

### artix50t

| Job | Setup / hold / pulse slack ns | Core datapath ns | Total / static W | SAIF coverage % | Unknown time % | Confidence |
| --- | --- | --- | --- | --- | --- | --- |
| four-computation-core/w24/level0 | 0.024 / 0.142 / 5.203 | 11.223 | — / — | — | — | — |
| four-computation-core/w8/level0 | 0.012 / 0.517 / 3.813 | 8.465 | 0.113 / 0.104 | 99.587629 | 0 | High |
| four-computation-pipeline-core/w24/level0 | 0.063 / 0.058 / 2.44 | 5.705 | — / — | — | — | — |
| four-computation-pipeline-core/w8/level0 | 0.136 / 0.058 / 2.292 | 5.378 | — / — | — | — | — |
| four-computation-pipeline-power-high-core/w24/level0 | 0.072 / 0.053 / 3.034 | 6.728 | — / — | — | — | — |
| four-computation-pipeline-power-high-core/w8/level0 | 0.007 / 0.06 / 2.478 | 5.509 | — / — | — | — | — |
| four-computation-pipeline-power-high/FP8_E4M3/FP8_E4M3_L0 | 0.001 / 0.053 / 4.793 | 10.326 | — / — | — | — | — |
| four-computation-pipeline-power-high/Fixed_point/Fixed_point_L0 | 0.067 / 0.115 / 2.737 | 6.22 | — / — | — | — | — |
| four-computation-pipeline-power-high/Floating_point/Floating_point_L0 | 0.006 / 0.007 / 7.908 | 16.26 | — / — | — | — | — |
| four-computation-pipeline-power-high/Signed_int/Signed_int_L0 | 0.06 / 0.085 / 2.774 | 6.394 | — / — | — | — | — |
| four-computation-pipeline-power-high/Unsigned_int/Unsigned_int_L0 | 0.005 / 0.056 / 2.311 | 5.51 | 0.13 / 0.105 | 96.668723 | 0.095785441 | High |
| four-computation-pipeline-power-low-core/w24/level0 | 0.072 / 0.053 / 3.034 | 6.728 | — / — | — | — | — |
| four-computation-pipeline-power-low-core/w8/level0 | 0.007 / 0.06 / 2.478 | 5.509 | — / — | — | — | — |
| four-computation-pipeline-power-low/FP8_E4M3/FP8_E4M3_L0 | 0.001 / 0.053 / 4.793 | 10.326 | — / — | — | — | — |
| four-computation-pipeline-power-low/Fixed_point/Fixed_point_L0 | 0.067 / 0.115 / 2.737 | 6.22 | — / — | — | — | — |
| four-computation-pipeline-power-low/Floating_point/Floating_point_L0 | 0.006 / 0.007 / 7.908 | 16.26 | — / — | — | — | — |
| four-computation-pipeline-power-low/Signed_int/Signed_int_L0 | 0.06 / 0.085 / 2.774 | 6.394 | — / — | — | — | — |
| four-computation-pipeline-power-low/Unsigned_int/Unsigned_int_L0 | 0.005 / 0.056 / 2.311 | 5.51 | 0.127 / 0.104 | 96.668723 | 0.095785441 | High |
| four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0 | 0.018 / 0.066 / 4.196 | 10.141 | — / — | — | — | — |
| four-computation-pipeline/Fixed_point/Fixed_point_L0 | 0.029 / 0.057 / 1.849 | 5.515 | — / — | — | — | — |
| four-computation-pipeline/Floating_point/Floating_point_L0 | 0.006 / 0.041 / 7.223 | 15.745 | — / — | — | — | — |
| four-computation-pipeline/Signed_int/Signed_int_L0 | 0.037 / 0.053 / 1.886 | 5.533 | — / — | — | — | — |
| four-computation-pipeline/Unsigned_int/Unsigned_int_L0 | 0.048 / 0.089 / 2.292 | 5.369 | 0.127 / 0.104 | 96.769852 | 0 | High |
| four-computation/FP8_E4M3/FP8_E4M3_L0 | 0.017 / 0.121 / 6.688 | 13.638 | — / — | — | — | — |
| four-computation/Fixed_point/Fixed_point_L0 | 0.004 / 0.322 / 5.535 | 11.909 | 0.114 / 0.104 | 97.291196 | 0.077279753 | High |
| four-computation/Floating_point/Floating_point_L0 | 0.006 / 0.121 / 13.738 | 28.344 | — / — | — | — | — |
| four-computation/Signed_int/Signed_int_L0 | 0.016 / 0.275 / 4.481 | 9.762 | 0.116 / 0.104 | 97.299444 | 0.081566069 | High |
| four-computation/Unsigned_int/Unsigned_int_L0 | 0.122 / 0.248 / 3.071 | 6.915 | 0.113 / 0.104 | 97.975709 | 0 | High |
| four-regions-core/w24/level0 | 0.013 / 0.218 / 4.598 | 10.094 | — / — | — | — | — |
| four-regions-core/w8/level0 | 0.057 / 0.465 / 3.405 | 7.571 | 0.113 / 0.104 | 98.814229 | 0 | High |
| four-regions/FP8_E4M3/tb_fp8_e4m3 | 0.026 / 0.121 / 7.146 | 14.619 | — / — | — | — | — |
| four-regions/Fixed_point/tb_fixed_point | 0.037 / 0.507 / 6.062 | 13.001 | 0.107 / 0.104 | 95.415473 | 0 | High |
| four-regions/Floating_point/tb_floating_point | 0.02 / 0.127 / 13.475 | 27.664 | — / — | — | — | — |
| four-regions/Signed_int/tb_signed_int | 0.049 / 0.293 / 5.203 | 11.174 | 0.107 / 0.104 | 95.180723 | 0 | High |
| four-regions/Unsigned_int/tb_unsigned_int | 0.039 / 0.41 / 3.517 | 7.878 | 0.107 / 0.104 | 95.275591 | 0 | High |
| proposed-core/w24/level0 | 0.05 / 0.31 / 3.925 | 8.681 | 0.114 / 0.104 | 99.487179 | 0 | High |
| proposed-core/w8/level0 | 0.005 / 0.504 / 3.312 | 7.515 | 0.11 / 0.104 | 96.363636 | 0 | High |
| proposed/FP8_E4M3/tb_fp8_e4m3_L0 | 0.098 / 0.224 / 2.979 | 6.671 | — / — | — | — | — |
| proposed/Fixed_point/tb_fixed_point_L0 | 0.005 / 0.452 / 6.941 | 14.589 | 0.107 / 0.104 | 95.238095 | 0 | High |
| proposed/Floating_point/tb_floating_point_L0 | 0 / 0.122 / 5.77 | 12.353 | 0.112 / 0.104 | 99.598394 | 0 | High |
| proposed/Signed_int/tb_signed_int_L0 | 0.097 / 0.42 / 6.922 | 14.457 | 0.107 / 0.104 | 97.305389 | 0 | High |
| proposed/Unsigned_int/tb_unsigned_int_L0 | 0 / 0.55 / 5.145 | 11.097 | 0.107 / 0.104 | 97.727273 | 0 | High |

### zcu106

| Job | Setup / hold / pulse slack ns | Core datapath ns | Total / static W | SAIF coverage % | Unknown time % | Confidence |
| --- | --- | --- | --- | --- | --- | --- |
| four-computation-core/w24/level0 | 0.011 / 0.06 / 1.381 | 3.183 | — / — | — | — | — |
| four-computation-core/w8/level0 | 0.018 / 0.095 / 0.995 | 2.401 | 0.829 / 0.81 | 99.561404 | 0 | High |
| four-computation-pipeline-core/w24/level0 | 0.001 / 0.024 / 0.608 | 1.647 | — / — | — | — | — |
| four-computation-pipeline-core/w8/level0 | 0.025 / 0.01 / 0.537 | 1.478 | — / — | — | — | — |
| four-computation-pipeline-power-high-core/w24/level0 | 0.012 / 0.02 / 0.801 | 2.02 | — / — | — | — | — |
| four-computation-pipeline-power-high-core/w8/level0 | 0.004 / 0.028 / 0.608 | 1.644 | — / — | — | — | — |
| four-computation-pipeline-power-high/FP8_E4M3/FP8_E4M3_L0 | 0.01 / 0.024 / 1.188 | 2.798 | — / — | — | — | — |
| four-computation-pipeline-power-high/Fixed_point/Fixed_point_L0 | 0.005 / 0.032 / 0.696 | 1.818 | 0.854 / 0.811 | 96.186682 | 0.045351474 | High |
| four-computation-pipeline-power-high/Floating_point/Floating_point_L0 | 0.008 / 0.016 / 2.323 | 4.971 | — / — | — | — | — |
| four-computation-pipeline-power-high/Signed_int/Signed_int_L0 | 0.015 / 0.02 / 0.713 | 1.843 | 0.852 / 0.811 | 96.238069 | 0.044385264 | High |
| four-computation-pipeline-power-high/Unsigned_int/Unsigned_int_L0 | 0.056 / 0.026 / 0.696 | 1.767 | — / — | — | — | — |
| four-computation-pipeline-power-low-core/w24/level0 | 0.012 / 0.02 / 0.801 | 2.02 | — / — | — | — | — |
| four-computation-pipeline-power-low-core/w8/level0 | 0.004 / 0.028 / 0.608 | 1.644 | — / — | — | — | — |
| four-computation-pipeline-power-low/FP8_E4M3/FP8_E4M3_L0 | 0.01 / 0.024 / 1.188 | 2.798 | — / — | — | — | — |
| four-computation-pipeline-power-low/Fixed_point/Fixed_point_L0 | 0.005 / 0.032 / 0.696 | 1.818 | 0.852 / 0.811 | 96.186682 | 0.045351474 | High |
| four-computation-pipeline-power-low/Floating_point/Floating_point_L0 | 0.008 / 0.016 / 2.323 | 4.971 | — / — | — | — | — |
| four-computation-pipeline-power-low/Signed_int/Signed_int_L0 | 0.015 / 0.02 / 0.713 | 1.843 | 0.847 / 0.811 | 96.238069 | 0.044385264 | High |
| four-computation-pipeline-power-low/Unsigned_int/Unsigned_int_L0 | 0.056 / 0.026 / 0.696 | 1.767 | — / — | — | — | — |
| four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0 | 0 / 0.024 / 0.913 | 2.772 | — / — | — | — | — |
| four-computation-pipeline/Fixed_point/Fixed_point_L0 | 0 / 0.032 / 0.333 | 1.609 | 0.857 / 0.811 | 96.442186 | 0 | High |
| four-computation-pipeline/Floating_point/Floating_point_L0 | 0.002 / 0.027 / 1.88 | 4.603 | — / — | — | — | — |
| four-computation-pipeline/Signed_int/Signed_int_L0 | 0.003 / 0.02 / 0.316 | 1.572 | 0.854 / 0.811 | 96.502186 | 0 | High |
| four-computation-pipeline/Unsigned_int/Unsigned_int_L0 | 0.008 / 0.022 / 0.608 | 1.638 | 0.849 / 0.811 | 96.729297 | 0.056053812 | High |
| four-computation/FP8_E4M3/FP8_E4M3_L0 | 0.012 / 0.042 / 1.75 | 3.821 | — / — | — | — | — |
| four-computation/Fixed_point/Fixed_point_L0 | 0.026 / 0.054 / 1.082 | 2.568 | — / — | — | — | — |
| four-computation/Floating_point/Floating_point_L0 | 0 / 0.048 / 3.9 | 8.13 | — / — | — | — | — |
| four-computation/Signed_int/Signed_int_L0 | 0.008 / 0.082 / 1.1 | 2.622 | — / — | — | — | — |
| four-computation/Unsigned_int/Unsigned_int_L0 | 0.003 / 0.061 / 0.801 | 2.03 | 0.829 / 0.81 | 97.923157 | 2.2607815e-05 | High |
| four-regions-core/w24/level0 | 0.092 / 0.079 / 1.258 | 2.854 | — / — | — | — | — |
| four-regions-core/w8/level0 | 0.013 / 0.11 / 0.801 | 2.019 | — / — | — | — | — |
| four-regions/FP8_E4M3/tb_fp8_e4m3 | 0.027 / 0.091 / 1.592 | 3.487 | — / — | — | — | — |
| four-regions/Fixed_point/tb_fixed_point | 0.024 / 0.097 / 1.205 | 2.818 | 0.818 / 0.81 | 95.719844 | 0 | High |
| four-regions/Floating_point/tb_floating_point | 0 / 0.055 / 3.812 | 8.054 | — / — | — | — | — |
| four-regions/Signed_int/tb_signed_int | 0.022 / 0.11 / 1.153 | 2.714 | 0.818 / 0.81 | 95.703125 | 0 | High |
| four-regions/Unsigned_int/tb_unsigned_int | 0.031 / 0.095 / 0.819 | 2.039 | 0.818 / 0.81 | 96.170213 | 0 | High |
| proposed-core/w24/level0 | 0.03 / 0.111 / 0.871 | 2.141 | 0.838 / 0.81 | 99.748744 | 0 | High |
| proposed-core/w8/level0 | 0.012 / 0.11 / 0.678 | 1.775 | 0.826 / 0.81 | 98.837209 | 0 | High |
| proposed/FP8_E4M3/tb_fp8_e4m3_L0 | 0.015 / 0.091 / 0.608 | 1.632 | — / — | — | — | — |
| proposed/Fixed_point/tb_fixed_point_L0 | 0.078 / 0.111 / 1.733 | 3.817 | — / — | — | — | — |
| proposed/Floating_point/tb_floating_point_L0 | 0.01 / 0.044 / 1.504 | 3.328 | 0.833 / 0.81 | 99.206349 | 0 | High |
| proposed/Signed_int/tb_signed_int_L0 | 0.061 / 0.111 / 1.68 | 3.729 | — / — | — | — | — |
| proposed/Unsigned_int/tb_unsigned_int_L0 | 0.052 / 0.111 / 1.293 | 2.965 | — / — | — | — | — |

## V.10 What each design change bought: same target and format

Ratios below compare recorded implementations with the same board/format. They are not common-frequency experiments. FPGA timing includes wrapper changes and implementation mapping as well as algorithmic changes.

### Single TEP → Selected four-region

| Target / format | Clock ratio new/old | Peak-rate ratio | LUT change % | FF change % | Energy ratio new/old |
| --- | --- | --- | --- | --- | --- |
| artix35t / Unsigned_int | 1.4052776 | 1.4052776 | -12.865497 | 15.625 | 0.85915665 |
| artix35t / Signed_int | 1.3014203 | 1.3014203 | -7.1748879 | 21.875 | 0.81545523 |
| artix35t / Fixed_point | 1.1339531 | 1.1339531 | -8.3333333 | 25 | 0.90589356 |
| artix35t / FP8_E4M3 | 0.45500916 | 0.45500916 | 281.48148 | -3.8461538 | Unavailable |
| artix35t / Floating_point | 0.44865832 | 0.44865832 | 309.47867 | -2.970297 | Unavailable |
| artix50t / Unsigned_int | 1.4052776 | 1.4052776 | -12.865497 | 15.625 | 0.85915665 |
| artix50t / Signed_int | 1.3014203 | 1.3014203 | -7.1748879 | 21.875 | 0.81545523 |
| artix50t / Fixed_point | 1.1339531 | 1.1339531 | -8.3333333 | 25 | 0.90589356 |
| artix50t / FP8_E4M3 | 0.45500916 | 0.45500916 | 281.48148 | -3.8461538 | Unavailable |
| artix50t / Floating_point | 0.44865832 | 0.44865832 | 309.47867 | -2.970297 | Unavailable |
| zcu106 / Unsigned_int | 1.4332724 | 1.4332724 | -31.122449 | 71.875 | Unavailable |
| zcu106 / Signed_int | 1.3690476 | 1.3690476 | -25.726141 | 0 | Unavailable |
| zcu106 / Fixed_point | 1.3567568 | 1.3567568 | -22.881356 | 7.1428571 | Unavailable |
| zcu106 / FP8_E4M3 | 0.47295126 | 0.47295126 | 271.42857 | 4 | Unavailable |
| zcu106 / Floating_point | 0.4352826 | 0.4352826 | 200.38911 | -2 | Unavailable |

### Selected four-region → Four computations

| Target / format | Clock ratio new/old | Peak-rate ratio | LUT change % | FF change % | Energy ratio new/old |
| --- | --- | --- | --- | --- | --- |
| artix35t / Unsigned_int | 1.124895 | 4.4995799 | 222.14765 | 245.94595 | 0.66342359 |
| artix35t / Signed_int | 1.1449508 | 4.5798033 | 227.53623 | 228.20513 | 0.95329874 |
| artix35t / Fixed_point | 1.0873239 | 4.3492958 | 223.92344 | 237.5 | 0.97535037 |
| artix35t / FP8_E4M3 | 1.0637173 | 4.2548692 | 271.84466 | 292 | Unavailable |
| artix35t / Floating_point | 0.9815283 | 3.9261132 | 249.53704 | 291.83673 | Unavailable |
| artix50t / Unsigned_int | 1.124895 | 4.4995799 | 222.14765 | 245.94595 | 0.66342359 |
| artix50t / Signed_int | 1.1449508 | 4.5798033 | 227.53623 | 228.20513 | 0.95329874 |
| artix50t / Fixed_point | 1.0873239 | 4.3492958 | 223.92344 | 237.5 | 0.97535037 |
| artix50t / FP8_E4M3 | 1.0637173 | 4.2548692 | 271.84466 | 292 | Unavailable |
| artix50t / Floating_point | 0.9815283 | 3.9261132 | 249.53704 | 291.83673 | Unavailable |
| zcu106 / Unsigned_int | 1.0167286 | 4.0669145 | 257.77778 | 143.63636 | 0.56849558 |
| zcu106 / Signed_int | 1.0385455 | 4.1541818 | 258.10056 | 300 | Unavailable |
| zcu106 / Fixed_point | 1.0906411 | 4.3625645 | 258.79121 | 300 | Unavailable |
| zcu106 / FP8_E4M3 | 0.92197531 | 3.6879012 | 261.53846 | 284.61538 | Unavailable |
| zcu106 / Floating_point | 0.97892216 | 3.9156886 | 279.66321 | 291.83673 | Unavailable |

### Four computations → Pipelined quad

| Target / format | Clock ratio new/old | Peak-rate ratio | LUT change % | FF change % | Energy ratio new/old |
| --- | --- | --- | --- | --- | --- |
| artix35t / Unsigned_int | 1.2790115 | 1.2790115 | 30.833333 | 278.125 | 2.1100779 |
| artix35t / Signed_int | 1.7379623 | 1.7379623 | 7.2271386 | 272.65625 | Unavailable |
| artix35t / Fixed_point | 2.1332626 | 2.1332626 | 13.884786 | 241.48148 | Unavailable |
| artix35t / FP8_E4M3 | 1.3887172 | 1.3887172 | 8.616188 | 297.95918 | Unavailable |
| artix35t / Floating_point | 1.7357064 | 1.7357064 | 11.324503 | 254.94792 | Unavailable |
| artix50t / Unsigned_int | 1.2790115 | 1.2790115 | 30.833333 | 278.125 | 2.1100779 |
| artix50t / Signed_int | 1.7379623 | 1.7379623 | 7.2271386 | 272.65625 | Unavailable |
| artix50t / Fixed_point | 2.1332626 | 2.1332626 | 13.884786 | 241.48148 | Unavailable |
| artix50t / FP8_E4M3 | 1.3887172 | 1.3887172 | 8.616188 | 297.95918 | Unavailable |
| artix50t / Floating_point | 1.7357064 | 1.7357064 | 11.324503 | 254.94792 | Unavailable |
| zcu106 / Unsigned_int | 1.218573 | 1.218573 | 30.848861 | 252.23881 | 1.711635 |
| zcu106 / Signed_int | 1.6214623 | 1.6214623 | 12.324493 | 269.53125 | Unavailable |
| zcu106 / Fixed_point | 1.5687861 | 1.5687861 | 18.98928 | 280.83333 | Unavailable |
| zcu106 / FP8_E4M3 | 1.4013841 | 1.4013841 | 8.2446809 | 290 | Unavailable |
| zcu106 / Floating_point | 1.7309287 | 1.7309287 | 11.770727 | 272.13542 | Unavailable |

### Pipelined quad → Power-mode high

| Target / format | Clock ratio new/old | Peak-rate ratio | LUT change % | FF change % | Energy ratio new/old |
| --- | --- | --- | --- | --- | --- |
| artix35t / Unsigned_int | 0.99324084 | 0.99324084 | 13.694268 | 9.9173554 | 1.1101807 |
| artix35t / Signed_int | 0.8753818 | 0.8753818 | 10.45392 | 13.836478 | Unavailable |
| artix35t / Fixed_point | 0.87395737 | 0.87395737 | 9.8573281 | 14.533623 | Unavailable |
| artix35t / FP8_E4M3 | 0.97789533 | 0.97789533 | 7.4519231 | 20.769231 | Unavailable |
| artix35t / Floating_point | 0.97561846 | 0.97561846 | 9.518144 | 28.466618 | Unavailable |
| artix50t / Unsigned_int | 0.99324084 | 0.99324084 | 13.694268 | 9.9173554 | 1.1101807 |
| artix50t / Signed_int | 0.8753818 | 0.8753818 | 10.45392 | 13.836478 | Unavailable |
| artix50t / Fixed_point | 0.87395737 | 0.87395737 | 9.8573281 | 14.533623 | Unavailable |
| artix50t / FP8_E4M3 | 0.97789533 | 0.97789533 | 7.4519231 | 20.769231 | Unavailable |
| artix50t / Floating_point | 0.97561846 | 0.97561846 | 9.518144 | 28.466618 | Unavailable |
| zcu106 / Unsigned_int | 0.90937178 | 0.90937178 | 14.082278 | 12.711864 | Unavailable |
| zcu106 / Signed_int | 0.8582996 | 0.8582996 | 15.416667 | 15.856237 | 1.1028283 |
| zcu106 / Fixed_point | 0.89083419 | 0.89083419 | 14.671815 | 16.411379 | 1.059602 |
| zcu106 / FP8_E4M3 | 0.98769651 | 0.98769651 | 9.3366093 | 20.512821 | Unavailable |
| zcu106 / Floating_point | 0.92840647 | 0.92840647 | 8.974359 | 22.603219 | Unavailable |

The selected scalar is often much smaller than four lanes because the latter replicate computation. Dividing quad area by four is useful per-lane accounting but is not a fair substitute for total system area or matched center-selection behavior. The unsigned ZCU106 quad has 483 LUTs versus selected scalar 135, yet about 4.07× peak throughput; the pipeline then raises quad throughput by about 22% with additional LUTs/registers and roughly 71% higher accepted unsigned energy/product.

## V.11 High mode versus low mode: watts and energy are different

At a common frequency, the low/high energy ratio is `2·P_low/P_high`, since useful throughput is halved. If shared overhead is unchanged and lane dynamic power is merely halved, total dynamic power cannot fall below half unless some additional overhead or active computation cost also decreases. More than 50% power reduction is needed to improve this steady-state energy/product ratio.

| Target / format | MHz high / low | Dynamic mW high / low | Power reduction % | pJ/product high / low | Energy ratio low/high |
| --- | --- | --- | --- | --- | --- |
| artix35t / Unsigned_int | 177.87264 / 177.87264 | 25.087 / 22.534 | 10.176585 | 35.259778 / 63.343074 | 1.7964683 |
| artix35t / Signed_int | 152.71839 / 152.71839 | Unavailable | Unavailable | Unavailable | Unavailable |
| artix35t / Fixed_point | 154.46401 / 154.46401 | Unavailable | Unavailable | Unavailable | Unavailable |
| artix35t / FP8_E4M3 | 94.464387 / 94.464387 | Unavailable | Unavailable | Unavailable | Unavailable |
| artix35t / Floating_point | 59.467174 / 59.467174 | Unavailable | Unavailable | Unavailable | Unavailable |
| artix50t / Unsigned_int | 177.87264 / 177.87264 | 25.087 / 22.534 | 10.176585 | 35.259778 / 63.343074 | 1.7964683 |
| artix50t / Signed_int | 152.71839 / 152.71839 | Unavailable | Unavailable | Unavailable | Unavailable |
| artix50t / Fixed_point | 154.46401 / 154.46401 | Unavailable | Unavailable | Unavailable | Unavailable |
| artix50t / FP8_E4M3 | 94.464387 / 94.464387 | Unavailable | Unavailable | Unavailable | Unavailable |
| artix50t / Floating_point | 59.467174 / 59.467174 | Unavailable | Unavailable | Unavailable | Unavailable |
| zcu106 / Unsigned_int | 514.93306 / 514.93306 | Unavailable | Unavailable | Unavailable | Unavailable |
| zcu106 / Signed_int | 506.07287 / 506.07287 | 40.919 / 36.1556 | 11.641047 | 20.213986 / 35.721733 | 1.7671791 |
| zcu106 / Fixed_point | 514.93306 / 514.93306 | 43.55825 / 41.50805 | 4.7068007 | 21.14753 / 40.304317 | 1.905864 |
| zcu106 / FP8_E4M3 | 341.7635 / 341.7635 | Unavailable | Unavailable | Unavailable | Unavailable |
| zcu106 / Floating_point | 192.45574 / 192.45574 | Unavailable | Unavailable | Unavailable | Unavailable |

Accepted reductions are approximately 10.18% for unsigned Artix, 11.64% for signed ZCU106 and 4.71% for fixed ZCU106. Energy/product rises approximately 1.80×, 1.77× and 1.91×. This is successful instantaneous-power throttling, not an established energy-per-work improvement. Do not infer the power breakdown or promise a future 50% reduction without additional measurement.

The unsigned ZCU106 energy calculation was independently checked against retained power metrics: unpipelined quad 0.01853595 W × 2.152 ns × 1000 / 4 = 9.9723411 pJ/product; original pipeline 0.0386614 W × 1.766 ns × 1000 / 4 = 17.0690081 pJ/product. Both already account for all four lanes and must not be divided by four again. Mode-design unsigned ZCU106 energy remains unavailable because its activity validation failed.

## V.12 Baseline/SOTA/proposed comparison at matched configurations

For each family/format choose the lowest rounded MAPE, then rounded mismatch rate, then source-job name as a deterministic tie-break. Hardware is taken from that exact job at each target. Different columns in the accuracy table can select different levels. This is not a design assembled from unrelated best metrics.

| Family/configuration | Unsigned_int | Signed_int | Fixed_point | FP8_E4M3 | Floating_point |
| --- | --- | --- | --- | --- | --- |
| Baseline | 0.53420636% / L5 | 0.56805988% / L5 | 1.3095027% / L5 | 25.044298% / L1 | 4,577,766.3% / L4 |
| AMPPS | 0.10241205% / L4 | 0.13659% / L4 | 0.16026727% / L2 | 52.556686% / L0 | 4,443,734.8% / L0 |
| OPACT | 5.3579103% / L0 | 4.6491285% / L0 | 4.6858537% / L0 | 51.271608% / L3 | 4,443,741% / L5 |
| PCTM | 0.029516229% / L0 | 0.086999136% / L0 | 0.28268431% / L0 | 51.271608% / L2 | 4,443,734.8% / L0 |
| scaleTRIM | 6.4225468% / L2 | 6.9679567% / L2 | 6.9759187% / L2 | 43.729616% / L4 | 3,701,675.7% / L5 |
| Single TEP | 0.15963242% / L0 | 0.12022849% / L0 | 1.0028481% / L0 | 23.179175% / L0 | 4,443,734.9% / L0 |
| Selected four-region | 0% / one mode | 0% / one mode | 0% / one mode | 0% / one mode | 0.0095589324% / one mode |
| Four computations | 0% / L0 | 0% / L0 | 0% / L0 | 0% / L0 | 0.025650516% / L0 |
| Pipelined quad | 0% / L0 | 0% / L0 | 0% / L0 | 0% / L0 | 0.025650516% / L0 |
| Power-mode high | 0% / L0 | 0% / L0 | 0% / L0 | 0% / L0 | 0.025650516% / L0 |
| Power-mode low | 0% / L0 | 0% / L0 | 0% / L0 | 0% / L0 | 0.025650516% / L0 |

### artix35t / Unsigned_int: accuracy-first hardware

| Family / level | MAPE % | MHz | Peak Mproducts/s | LUT / FF | Accepted pJ/product | Flow |
| --- | --- | --- | --- | --- | --- | --- |
| Baseline / L5 | 0.53420636 | 84.488003 | 84.488003 | 238 / 32 | Unavailable | failed |
| AMPPS / L4 | 0.10241205 | 105.88734 | 105.88734 | 149 / 32 | 18.46302 | passed |
| OPACT / L0 | 5.3579103 | 183.95879 | 183.95879 | 79 / 32 | 10.54584 | passed |
| PCTM / L0 | 0.029516229 | 102.2704 | 102.2704 | 146 / 34 | 23.56498 | passed |
| scaleTRIM / L2 | 6.4225468 | 116.93171 | 116.93171 | 137 / 33 | Unavailable | failed |
| Single TEP / L0 | 0.15963242 | 88.573959 | 88.573959 | 171 / 32 | 26.40731 | passed |
| Selected four-region / one mode | 0 | 124.471 | 124.471 | 149 / 37 | 22.688016 | passed |
| Four computations / L0 | 0 | 140.0168 | 560.06721 | 480 / 128 | 15.051765 | passed |
| Pipelined quad / L0 | 0 | 179.08309 | 716.33238 | 628 / 484 | 31.760396 | passed |
| Power-mode high / L0 | 0 | 177.87264 | 711.49057 | 714 / 532 | 35.259778 | passed |
| Power-mode low / L0 | 0 | 177.87264 | 355.74529 | 714 / 532 | 63.343074 | passed |

### artix35t / Signed_int: accuracy-first hardware

| Family / level | MAPE % | MHz | Peak Mproducts/s | LUT / FF | Accepted pJ/product | Flow |
| --- | --- | --- | --- | --- | --- | --- |
| Baseline / L5 | 0.56805988 | 67.907103 | 67.907103 | 299 / 44 | Unavailable | failed |
| AMPPS / L4 | 0.13659 | 83.654007 | 83.654007 | 202 / 45 | 27.243166 | passed |
| OPACT / L0 | 4.6491285 | 134.4086 | 134.4086 | 130 / 54 | Unavailable | failed |
| PCTM / L0 | 0.086999136 | 83.934867 | 83.934867 | 188 / 37 | 28.35532 | passed |
| scaleTRIM / L2 | 6.9679567 | 86.490227 | 86.490227 | 180 / 32 | 18.90387 | passed |
| Single TEP / L0 | 0.12022849 | 67.367286 | 67.367286 | 223 / 32 | 35.6256 | passed |
| Selected four-region / one mode | 0 | 87.673154 | 87.673154 | 207 / 39 | 29.051082 | passed |
| Four computations / L0 | 0 | 100.38145 | 401.5258 | 678 / 128 | 27.69436 | passed |
| Pipelined quad / L0 | 0 | 174.45918 | 697.83671 | 727 / 477 | Unavailable | failed |
| Power-mode high / L0 | 0 | 152.71839 | 610.87355 | 803 / 543 | Unavailable | failed |
| Power-mode low / L0 | 0 | 152.71839 | 305.43677 | 803 / 543 | Unavailable | failed |

### artix35t / Fixed_point: accuracy-first hardware

| Family / level | MAPE % | MHz | Peak Mproducts/s | LUT / FF | Accepted pJ/product | Flow |
| --- | --- | --- | --- | --- | --- | --- |
| Baseline / L5 | 1.3095027 | 69.754464 | 69.754464 | 290 / 33 | Unavailable | failed |
| AMPPS / L2 | 0.16026727 | 83.934867 | 83.934867 | 195 / 28 | 21.457114 | passed |
| OPACT / L0 | 4.6858537 | 130.51423 | 130.51423 | 95 / 28 | Unavailable | failed |
| PCTM / L0 | 0.28268431 | 80.762397 | 80.762397 | 183 / 37 | 26.31175 | passed |
| scaleTRIM / L2 | 6.9759187 | 90.46499 | 90.46499 | 163 / 28 | Unavailable | failed |
| Single TEP / L0 | 1.0028481 | 67.195269 | 67.195269 | 228 / 32 | 33.871432 | passed |
| Selected four-region / one mode | 0 | 76.196282 | 76.196282 | 209 / 40 | 30.683912 | passed |
| Four computations / L0 | 0 | 82.850041 | 331.40017 | 677 / 135 | 29.927565 | passed |
| Pipelined quad / L0 | 0 | 176.7409 | 706.96359 | 771 / 461 | Unavailable | failed |
| Power-mode high / L0 | 0 | 154.46401 | 617.85604 | 847 / 528 | Unavailable | failed |
| Power-mode low / L0 | 0 | 154.46401 | 308.92802 | 847 / 528 | Unavailable | failed |

### artix35t / FP8_E4M3: accuracy-first hardware

| Family / level | MAPE % | MHz | Peak Mproducts/s | LUT / FF | Accepted pJ/product | Flow |
| --- | --- | --- | --- | --- | --- | --- |
| Baseline / L1 | 25.044298 | 150.96618 | 150.96618 | 42 / 24 | Unavailable | failed |
| AMPPS / L0 | 52.556686 | 237.52969 | 237.52969 | 45 / 28 | Unavailable | failed |
| OPACT / L3 | 51.271608 | 248.38549 | 248.38549 | 29 / 24 | 5.910168 | passed |
| PCTM / L2 | 51.271608 | 246.18415 | 246.18415 | 29 / 24 | 5.999574 | passed |
| scaleTRIM / L4 | 43.729616 | 114.44266 | 114.44266 | 94 / 25 | Unavailable | failed |
| Single TEP / L0 | 23.179175 | 143.71946 | 143.71946 | 54 / 26 | Unavailable | failed |
| Selected four-region / one mode | 0 | 65.39367 | 65.39367 | 206 / 25 | Unavailable | failed |
| Four computations / L0 | 0 | 69.560378 | 278.24151 | 766 / 98 | Unavailable | failed |
| Pipelined quad / L0 | 0 | 96.599691 | 386.39876 | 832 / 390 | Unavailable | failed |
| Power-mode high / L0 | 0 | 94.464387 | 377.85755 | 894 / 471 | Unavailable | failed |
| Power-mode low / L0 | 0 | 94.464387 | 188.92877 | 894 / 471 | Unavailable | failed |

### artix35t / Floating_point: accuracy-first hardware

| Family / level | MAPE % | MHz | Peak Mproducts/s | LUT / FF | Accepted pJ/product | Flow |
| --- | --- | --- | --- | --- | --- | --- |
| Baseline / L4 | 4,577,766.3 | 81.7929 | 81.7929 | 310 / 100 | Unavailable | failed |
| AMPPS / L0 | 4,443,734.8 | 67.015145 | 67.015145 | 806 / 111 | 283.77167 | passed |
| OPACT / L5 | 4,443,741 | 38.965087 | 38.965087 | 609 / 105 | Unavailable | failed |
| PCTM / L0 | 4,443,734.8 | — | — | — / — | Unavailable | failed |
| scaleTRIM / L5 | 3,701,675.7 | 176.7409 | 176.7409 | 35 / 34 | Unavailable | failed |
| Single TEP / L0 | 4,443,734.9 | 79.744817 | 79.744817 | 211 / 101 | 96.94674 | passed |
| Selected four-region / one mode | 0.0095589324 | 35.778175 | 35.778175 | 864 / 98 | Unavailable | failed |
| Four computations / L0 | 0.025650516 | 35.117292 | 140.46917 | 3,020 / 384 | Unavailable | failed |
| Pipelined quad / L0 | 0.025650516 | 60.95331 | 243.81324 | 3,362 / 1,363 | Unavailable | failed |
| Power-mode high / L0 | 0.025650516 | 59.467174 | 237.8687 | 3,682 / 1,751 | Unavailable | failed |
| Power-mode low / L0 | 0.025650516 | 59.467174 | 118.93435 | 3,682 / 1,751 | Unavailable | failed |

### artix50t / Unsigned_int: accuracy-first hardware

| Family / level | MAPE % | MHz | Peak Mproducts/s | LUT / FF | Accepted pJ/product | Flow |
| --- | --- | --- | --- | --- | --- | --- |
| Baseline / L5 | 0.53420636 | 84.488003 | 84.488003 | 238 / 32 | Unavailable | failed |
| AMPPS / L4 | 0.10241205 | 105.88734 | 105.88734 | 149 / 32 | 18.46302 | passed |
| OPACT / L0 | 5.3579103 | 183.95879 | 183.95879 | 79 / 32 | 10.54584 | passed |
| PCTM / L0 | 0.029516229 | 102.2704 | 102.2704 | 146 / 34 | 23.56498 | passed |
| scaleTRIM / L2 | 6.4225468 | 116.93171 | 116.93171 | 137 / 33 | Unavailable | failed |
| Single TEP / L0 | 0.15963242 | 88.573959 | 88.573959 | 171 / 32 | 26.40731 | passed |
| Selected four-region / one mode | 0 | 124.471 | 124.471 | 149 / 37 | 22.688016 | passed |
| Four computations / L0 | 0 | 140.0168 | 560.06721 | 480 / 128 | 15.051765 | passed |
| Pipelined quad / L0 | 0 | 179.08309 | 716.33238 | 628 / 484 | 31.760396 | passed |
| Power-mode high / L0 | 0 | 177.87264 | 711.49057 | 714 / 532 | 35.259778 | passed |
| Power-mode low / L0 | 0 | 177.87264 | 355.74529 | 714 / 532 | 63.343074 | passed |

### artix50t / Signed_int: accuracy-first hardware

| Family / level | MAPE % | MHz | Peak Mproducts/s | LUT / FF | Accepted pJ/product | Flow |
| --- | --- | --- | --- | --- | --- | --- |
| Baseline / L5 | 0.56805988 | 67.907103 | 67.907103 | 299 / 44 | Unavailable | failed |
| AMPPS / L4 | 0.13659 | 83.654007 | 83.654007 | 202 / 45 | 27.243166 | passed |
| OPACT / L0 | 4.6491285 | 134.4086 | 134.4086 | 130 / 54 | Unavailable | failed |
| PCTM / L0 | 0.086999136 | 83.934867 | 83.934867 | 188 / 37 | 28.35532 | passed |
| scaleTRIM / L2 | 6.9679567 | 86.490227 | 86.490227 | 180 / 32 | 18.90387 | passed |
| Single TEP / L0 | 0.12022849 | 67.367286 | 67.367286 | 223 / 32 | 35.6256 | passed |
| Selected four-region / one mode | 0 | 87.673154 | 87.673154 | 207 / 39 | 29.051082 | passed |
| Four computations / L0 | 0 | 100.38145 | 401.5258 | 678 / 128 | 27.69436 | passed |
| Pipelined quad / L0 | 0 | 174.45918 | 697.83671 | 727 / 477 | Unavailable | failed |
| Power-mode high / L0 | 0 | 152.71839 | 610.87355 | 803 / 543 | Unavailable | failed |
| Power-mode low / L0 | 0 | 152.71839 | 305.43677 | 803 / 543 | Unavailable | failed |

### artix50t / Fixed_point: accuracy-first hardware

| Family / level | MAPE % | MHz | Peak Mproducts/s | LUT / FF | Accepted pJ/product | Flow |
| --- | --- | --- | --- | --- | --- | --- |
| Baseline / L5 | 1.3095027 | 69.754464 | 69.754464 | 290 / 33 | Unavailable | failed |
| AMPPS / L2 | 0.16026727 | 83.934867 | 83.934867 | 195 / 28 | 21.457114 | passed |
| OPACT / L0 | 4.6858537 | 130.51423 | 130.51423 | 95 / 28 | Unavailable | failed |
| PCTM / L0 | 0.28268431 | 80.762397 | 80.762397 | 183 / 37 | 26.31175 | passed |
| scaleTRIM / L2 | 6.9759187 | 90.46499 | 90.46499 | 163 / 28 | Unavailable | failed |
| Single TEP / L0 | 1.0028481 | 67.195269 | 67.195269 | 228 / 32 | 33.871432 | passed |
| Selected four-region / one mode | 0 | 76.196282 | 76.196282 | 209 / 40 | 30.683912 | passed |
| Four computations / L0 | 0 | 82.850041 | 331.40017 | 677 / 135 | 29.927565 | passed |
| Pipelined quad / L0 | 0 | 176.7409 | 706.96359 | 771 / 461 | Unavailable | failed |
| Power-mode high / L0 | 0 | 154.46401 | 617.85604 | 847 / 528 | Unavailable | failed |
| Power-mode low / L0 | 0 | 154.46401 | 308.92802 | 847 / 528 | Unavailable | failed |

### artix50t / FP8_E4M3: accuracy-first hardware

| Family / level | MAPE % | MHz | Peak Mproducts/s | LUT / FF | Accepted pJ/product | Flow |
| --- | --- | --- | --- | --- | --- | --- |
| Baseline / L1 | 25.044298 | 150.96618 | 150.96618 | 42 / 24 | Unavailable | failed |
| AMPPS / L0 | 52.556686 | 237.52969 | 237.52969 | 45 / 28 | Unavailable | failed |
| OPACT / L3 | 51.271608 | 248.38549 | 248.38549 | 29 / 24 | 5.910168 | passed |
| PCTM / L2 | 51.271608 | 246.18415 | 246.18415 | 29 / 24 | 5.999574 | passed |
| scaleTRIM / L4 | 43.729616 | 114.44266 | 114.44266 | 94 / 25 | Unavailable | failed |
| Single TEP / L0 | 23.179175 | 143.71946 | 143.71946 | 54 / 26 | Unavailable | failed |
| Selected four-region / one mode | 0 | 65.39367 | 65.39367 | 206 / 25 | Unavailable | failed |
| Four computations / L0 | 0 | 69.560378 | 278.24151 | 766 / 98 | Unavailable | failed |
| Pipelined quad / L0 | 0 | 96.599691 | 386.39876 | 832 / 390 | Unavailable | failed |
| Power-mode high / L0 | 0 | 94.464387 | 377.85755 | 894 / 471 | Unavailable | failed |
| Power-mode low / L0 | 0 | 94.464387 | 188.92877 | 894 / 471 | Unavailable | failed |

### artix50t / Floating_point: accuracy-first hardware

| Family / level | MAPE % | MHz | Peak Mproducts/s | LUT / FF | Accepted pJ/product | Flow |
| --- | --- | --- | --- | --- | --- | --- |
| Baseline / L4 | 4,577,766.3 | 81.7929 | 81.7929 | 310 / 100 | Unavailable | failed |
| AMPPS / L0 | 4,443,734.8 | 67.015145 | 67.015145 | 806 / 111 | 283.77167 | passed |
| OPACT / L5 | 4,443,741 | 38.965087 | 38.965087 | 609 / 105 | Unavailable | failed |
| PCTM / L0 | 4,443,734.8 | — | — | — / — | Unavailable | failed |
| scaleTRIM / L5 | 3,701,675.7 | 176.7409 | 176.7409 | 35 / 34 | Unavailable | failed |
| Single TEP / L0 | 4,443,734.9 | 79.744817 | 79.744817 | 211 / 101 | 96.94674 | passed |
| Selected four-region / one mode | 0.0095589324 | 35.778175 | 35.778175 | 864 / 98 | Unavailable | failed |
| Four computations / L0 | 0.025650516 | 35.117292 | 140.46917 | 3,020 / 384 | Unavailable | failed |
| Pipelined quad / L0 | 0.025650516 | 60.95331 | 243.81324 | 3,362 / 1,363 | Unavailable | failed |
| Power-mode high / L0 | 0.025650516 | 59.467174 | 237.8687 | 3,682 / 1,751 | Unavailable | failed |
| Power-mode low / L0 | 0.025650516 | 59.467174 | 118.93435 | 3,682 / 1,751 | Unavailable | failed |

### zcu106 / Unsigned_int: accuracy-first hardware

| Family / level | MAPE % | MHz | Peak Mproducts/s | LUT / FF | Accepted pJ/product | Flow |
| --- | --- | --- | --- | --- | --- | --- |
| Baseline / L5 | 0.53420636 | 322.37266 | 322.37266 | 222 / 32 | Unavailable | failed |
| AMPPS / L4 | 0.10241205 | 383.14176 | 383.14176 | 155 / 32 | 11.372031 | passed |
| OPACT / L0 | 5.3579103 | 628.93082 | 628.93082 | 79 / 32 | 6.087156 | passed |
| PCTM / L0 | 0.029516229 | 383.14176 | 383.14176 | 145 / 38 | 15.30765 | passed |
| scaleTRIM / L2 | 6.4225468 | 399.36102 | 399.36102 | 144 / 32 | Unavailable | failed |
| Single TEP / L0 | 0.15963242 | 318.87755 | 318.87755 | 196 / 32 | Unavailable | failed |
| Selected four-region / one mode | 0 | 457.03839 | 457.03839 | 135 / 55 | 17.541634 | passed |
| Four computations / L0 | 0 | 464.68401 | 1,858.7361 | 483 / 134 | 9.9723411 | passed |
| Pipelined quad / L0 | 0 | 566.25142 | 2,265.0057 | 632 / 472 | 17.069008 | passed |
| Power-mode high / L0 | 0 | 514.93306 | 2,059.7322 | 721 / 532 | Unavailable | failed |
| Power-mode low / L0 | 0 | 514.93306 | 1,029.8661 | 721 / 532 | Unavailable | failed |

### zcu106 / Signed_int: accuracy-first hardware

| Family / level | MAPE % | MHz | Peak Mproducts/s | LUT / FF | Accepted pJ/product | Flow |
| --- | --- | --- | --- | --- | --- | --- |
| Baseline / L5 | 0.56805988 | 260.41667 | 260.41667 | 269 / 32 | Unavailable | failed |
| AMPPS / L4 | 0.13659 | 301.93237 | 301.93237 | 198 / 32 | 15.877728 | passed |
| OPACT / L0 | 4.6491285 | 488.75855 | 488.75855 | 119 / 48 | Unavailable | failed |
| PCTM / L0 | 0.086999136 | 311.7207 | 311.7207 | 173 / 32 | 19.371187 | passed |
| scaleTRIM / L2 | 6.9679567 | 318.87755 | 318.87755 | 200 / 33 | 11.997866 | passed |
| Single TEP / L0 | 0.12022849 | 255.75448 | 255.75448 | 241 / 32 | Unavailable | failed |
| Selected four-region / one mode | 0 | 350.14006 | 350.14006 | 179 / 32 | 21.132258 | passed |
| Four computations / L0 | 0 | 363.63636 | 1,454.5455 | 641 / 128 | Unavailable | failed |
| Pipelined quad / L0 | 0 | 589.62264 | 2,358.4906 | 720 / 473 | 18.329223 | passed |
| Power-mode high / L0 | 0 | 506.07287 | 2,024.2915 | 831 / 548 | 20.213986 | passed |
| Power-mode low / L0 | 0 | 506.07287 | 1,012.1457 | 831 / 548 | 35.721733 | passed |

### zcu106 / Fixed_point: accuracy-first hardware

| Family / level | MAPE % | MHz | Peak Mproducts/s | LUT / FF | Accepted pJ/product | Flow |
| --- | --- | --- | --- | --- | --- | --- |
| Baseline / L5 | 1.3095027 | 255.75448 | 255.75448 | 268 / 28 | Unavailable | failed |
| AMPPS / L2 | 0.16026727 | 286.69725 | 286.69725 | 195 / 28 | 14.761739 | passed |
| OPACT / L0 | 4.6858537 | 450.045 | 450.045 | 95 / 28 | Unavailable | failed |
| PCTM / L0 | 0.28268431 | 318.87755 | 318.87755 | 186 / 32 | Unavailable | failed |
| scaleTRIM / L2 | 6.9759187 | 326.15786 | 326.15786 | 184 / 37 | Unavailable | failed |
| Single TEP / L0 | 1.0028481 | 249.00398 | 249.00398 | 236 / 28 | Unavailable | failed |
| Selected four-region / one mode | 0 | 337.83784 | 337.83784 | 182 / 30 | 23.157264 | passed |
| Four computations / L0 | 0 | 368.45984 | 1,473.8394 | 653 / 120 | Unavailable | failed |
| Pipelined quad / L0 | 0 | 578.03468 | 2,312.1387 | 777 / 457 | 19.957994 | passed |
| Power-mode high / L0 | 0 | 514.93306 | 2,059.7322 | 891 / 532 | 21.14753 | passed |
| Power-mode low / L0 | 0 | 514.93306 | 1,029.8661 | 891 / 532 | 40.304317 | passed |

### zcu106 / FP8_E4M3: accuracy-first hardware

| Family / level | MAPE % | MHz | Peak Mproducts/s | LUT / FF | Accepted pJ/product | Flow |
| --- | --- | --- | --- | --- | --- | --- |
| Baseline / L1 | 25.044298 | 602.40964 | 602.40964 | 43 / 30 | Unavailable | failed |
| AMPPS / L0 | 52.556686 | 725.6894 | 725.6894 | 41 / 24 | Unavailable | failed |
| OPACT / L3 | 51.271608 | 856.16438 | 856.16438 | 29 / 24 | 2.7411208 | passed |
| PCTM / L2 | 51.271608 | 830.56478 | 830.56478 | 29 / 24 | 2.819467 | passed |
| scaleTRIM / L4 | 43.729616 | 388.50039 | 388.50039 | 117 / 28 | Unavailable | failed |
| Single TEP / L0 | 23.179175 | 566.25142 | 566.25142 | 56 / 25 | Unavailable | failed |
| Selected four-region / one mode | 0 | 267.80932 | 267.80932 | 208 / 26 | Unavailable | failed |
| Four computations / L0 | 0 | 246.91358 | 987.65432 | 752 / 100 | Unavailable | failed |
| Pipelined quad / L0 | 0 | 346.02076 | 1,384.083 | 814 / 390 | Unavailable | failed |
| Power-mode high / L0 | 0 | 341.7635 | 1,367.054 | 890 / 470 | Unavailable | failed |
| Power-mode low / L0 | 0 | 341.7635 | 683.527 | 890 / 470 | Unavailable | failed |

### zcu106 / Floating_point: accuracy-first hardware

| Family / level | MAPE % | MHz | Peak Mproducts/s | LUT / FF | Accepted pJ/product | Flow |
| --- | --- | --- | --- | --- | --- | --- |
| Baseline / L4 | 4,577,766.3 | 275.63396 | 275.63396 | 318 / 96 | Unavailable | failed |
| AMPPS / L0 | 4,443,734.8 | 234.63163 | 234.63163 | 811 / 96 | 199.72307 | passed |
| OPACT / L5 | 4,443,741 | 135.46464 | 135.46464 | 644 / 96 | 261.36008 | passed |
| PCTM / L0 | 4,443,734.8 | 28.093044 | 28.093044 | 847 / 96 | 670.456 | passed |
| scaleTRIM / L5 | 3,701,675.7 | 744.04762 | 744.04762 | 31 / 34 | Unavailable | failed |
| Single TEP / L0 | 4,443,734.9 | 281.05677 | 281.05677 | 257 / 100 | 79.868739 | passed |
| Selected four-region / one mode | 0.0095589324 | 122.33912 | 122.33912 | 772 / 98 | Unavailable | failed |
| Four computations / L0 | 0.025650516 | 119.76048 | 479.04192 | 2,931 / 384 | Unavailable | failed |
| Pipelined quad / L0 | 0.025650516 | 207.29685 | 829.1874 | 3,276 / 1,429 | Unavailable | failed |
| Power-mode high / L0 | 0.025650516 | 192.45574 | 769.82294 | 3,570 / 1,752 | Unavailable | failed |
| Power-mode low / L0 | 0.025650516 | 192.45574 | 384.91147 | 3,570 / 1,752 | Unavailable | failed |

### Quality-constrained winners across every tested level

For each target/format and illustrative rounded-MAPE budget, select the fewest total LUTs, highest ideal throughput, or lowest accepted dynamic energy from all levels. Each is a separate winner with its own job, not a composite design. MAPE budgets are not worst-case error bounds or application-quality guarantees.

### artix35t, rounded MAPE <= 0%

| Format | Min total LUTs | Max Mproducts/s | Min accepted pJ/product |
| --- | --- | --- | --- |
| Unsigned_int | Selected four-region / one mode: 149; MAPE 0% | Pipelined quad / L0: 716.33238; MAPE 0% | Four computations / L0: 15.051765; MAPE 0% |
| Signed_int | Selected four-region / one mode: 207; MAPE 0% | Pipelined quad / L0: 697.83671; MAPE 0% | Four computations / L0: 27.69436; MAPE 0% |
| Fixed_point | Selected four-region / one mode: 209; MAPE 0% | Pipelined quad / L0: 706.96359; MAPE 0% | Four computations / L0: 29.927565; MAPE 0% |
| FP8_E4M3 | Selected four-region / one mode: 206; MAPE 0% | Pipelined quad / L0: 386.39876; MAPE 0% | Unavailable |
| Floating_point | Unavailable | Unavailable | Unavailable |

### artix35t, rounded MAPE <= 0.1%

| Format | Min total LUTs | Max Mproducts/s | Min accepted pJ/product |
| --- | --- | --- | --- |
| Unsigned_int | PCTM / L0: 146; MAPE 0.029516229% | Pipelined quad / L0: 716.33238; MAPE 0% | Four computations / L0: 15.051765; MAPE 0% |
| Signed_int | PCTM / L0: 188; MAPE 0.086999136% | Pipelined quad / L0: 697.83671; MAPE 0% | Four computations / L0: 27.69436; MAPE 0% |
| Fixed_point | Selected four-region / one mode: 209; MAPE 0% | Pipelined quad / L0: 706.96359; MAPE 0% | Four computations / L0: 29.927565; MAPE 0% |
| FP8_E4M3 | Selected four-region / one mode: 206; MAPE 0% | Pipelined quad / L0: 386.39876; MAPE 0% | Unavailable |
| Floating_point | Selected four-region / one mode: 864; MAPE 0.0095589324% | Pipelined quad / L0: 243.81324; MAPE 0.025650516% | Unavailable |

### artix35t, rounded MAPE <= 1%

| Format | Min total LUTs | Max Mproducts/s | Min accepted pJ/product |
| --- | --- | --- | --- |
| Unsigned_int | AMPPS / L1: 139; MAPE 0.27296116% | Pipelined quad / L0: 716.33238; MAPE 0% | Four computations / L0: 15.051765; MAPE 0% |
| Signed_int | AMPPS / L1: 177; MAPE 0.6322008% | Pipelined quad / L0: 697.83671; MAPE 0% | AMPPS / L4: 27.243166; MAPE 0.13659% |
| Fixed_point | AMPPS / L1: 178; MAPE 0.33238984% | Pipelined quad / L0: 706.96359; MAPE 0% | AMPPS / L2: 21.457114; MAPE 0.16026727% |
| FP8_E4M3 | Selected four-region / one mode: 206; MAPE 0% | Pipelined quad / L0: 386.39876; MAPE 0% | Unavailable |
| Floating_point | Selected four-region / one mode: 864; MAPE 0.0095589324% | Pipelined quad / L0: 243.81324; MAPE 0.025650516% | Unavailable |

### artix50t, rounded MAPE <= 0%

| Format | Min total LUTs | Max Mproducts/s | Min accepted pJ/product |
| --- | --- | --- | --- |
| Unsigned_int | Selected four-region / one mode: 149; MAPE 0% | Pipelined quad / L0: 716.33238; MAPE 0% | Four computations / L0: 15.051765; MAPE 0% |
| Signed_int | Selected four-region / one mode: 207; MAPE 0% | Pipelined quad / L0: 697.83671; MAPE 0% | Four computations / L0: 27.69436; MAPE 0% |
| Fixed_point | Selected four-region / one mode: 209; MAPE 0% | Pipelined quad / L0: 706.96359; MAPE 0% | Four computations / L0: 29.927565; MAPE 0% |
| FP8_E4M3 | Selected four-region / one mode: 206; MAPE 0% | Pipelined quad / L0: 386.39876; MAPE 0% | Unavailable |
| Floating_point | Unavailable | Unavailable | Unavailable |

### artix50t, rounded MAPE <= 0.1%

| Format | Min total LUTs | Max Mproducts/s | Min accepted pJ/product |
| --- | --- | --- | --- |
| Unsigned_int | PCTM / L0: 146; MAPE 0.029516229% | Pipelined quad / L0: 716.33238; MAPE 0% | Four computations / L0: 15.051765; MAPE 0% |
| Signed_int | PCTM / L0: 188; MAPE 0.086999136% | Pipelined quad / L0: 697.83671; MAPE 0% | Four computations / L0: 27.69436; MAPE 0% |
| Fixed_point | Selected four-region / one mode: 209; MAPE 0% | Pipelined quad / L0: 706.96359; MAPE 0% | Four computations / L0: 29.927565; MAPE 0% |
| FP8_E4M3 | Selected four-region / one mode: 206; MAPE 0% | Pipelined quad / L0: 386.39876; MAPE 0% | Unavailable |
| Floating_point | Selected four-region / one mode: 864; MAPE 0.0095589324% | Pipelined quad / L0: 243.81324; MAPE 0.025650516% | Unavailable |

### artix50t, rounded MAPE <= 1%

| Format | Min total LUTs | Max Mproducts/s | Min accepted pJ/product |
| --- | --- | --- | --- |
| Unsigned_int | AMPPS / L1: 139; MAPE 0.27296116% | Pipelined quad / L0: 716.33238; MAPE 0% | Four computations / L0: 15.051765; MAPE 0% |
| Signed_int | AMPPS / L1: 177; MAPE 0.6322008% | Pipelined quad / L0: 697.83671; MAPE 0% | AMPPS / L4: 27.243166; MAPE 0.13659% |
| Fixed_point | AMPPS / L1: 178; MAPE 0.33238984% | Pipelined quad / L0: 706.96359; MAPE 0% | AMPPS / L2: 21.457114; MAPE 0.16026727% |
| FP8_E4M3 | Selected four-region / one mode: 206; MAPE 0% | Pipelined quad / L0: 386.39876; MAPE 0% | Unavailable |
| Floating_point | Selected four-region / one mode: 864; MAPE 0.0095589324% | Pipelined quad / L0: 243.81324; MAPE 0.025650516% | Unavailable |

### zcu106, rounded MAPE <= 0%

| Format | Min total LUTs | Max Mproducts/s | Min accepted pJ/product |
| --- | --- | --- | --- |
| Unsigned_int | Selected four-region / one mode: 135; MAPE 0% | Pipelined quad / L0: 2,265.0057; MAPE 0% | Four computations / L0: 9.9723411; MAPE 0% |
| Signed_int | Selected four-region / one mode: 179; MAPE 0% | Pipelined quad / L0: 2,358.4906; MAPE 0% | Pipelined quad / L0: 18.329223; MAPE 0% |
| Fixed_point | Selected four-region / one mode: 182; MAPE 0% | Pipelined quad / L0: 2,312.1387; MAPE 0% | Pipelined quad / L0: 19.957994; MAPE 0% |
| FP8_E4M3 | Selected four-region / one mode: 208; MAPE 0% | Pipelined quad / L0: 1,384.083; MAPE 0% | Unavailable |
| Floating_point | Unavailable | Unavailable | Unavailable |

### zcu106, rounded MAPE <= 0.1%

| Format | Min total LUTs | Max Mproducts/s | Min accepted pJ/product |
| --- | --- | --- | --- |
| Unsigned_int | Selected four-region / one mode: 135; MAPE 0% | Pipelined quad / L0: 2,265.0057; MAPE 0% | Four computations / L0: 9.9723411; MAPE 0% |
| Signed_int | PCTM / L0: 173; MAPE 0.086999136% | Pipelined quad / L0: 2,358.4906; MAPE 0% | Pipelined quad / L0: 18.329223; MAPE 0% |
| Fixed_point | Selected four-region / one mode: 182; MAPE 0% | Pipelined quad / L0: 2,312.1387; MAPE 0% | Pipelined quad / L0: 19.957994; MAPE 0% |
| FP8_E4M3 | Selected four-region / one mode: 208; MAPE 0% | Pipelined quad / L0: 1,384.083; MAPE 0% | Unavailable |
| Floating_point | Selected four-region / one mode: 772; MAPE 0.0095589324% | Pipelined quad / L0: 829.1874; MAPE 0.025650516% | Unavailable |

### zcu106, rounded MAPE <= 1%

| Format | Min total LUTs | Max Mproducts/s | Min accepted pJ/product |
| --- | --- | --- | --- |
| Unsigned_int | Selected four-region / one mode: 135; MAPE 0% | Pipelined quad / L0: 2,265.0057; MAPE 0% | Four computations / L0: 9.9723411; MAPE 0% |
| Signed_int | PCTM / L0: 173; MAPE 0.086999136% | Pipelined quad / L0: 2,358.4906; MAPE 0% | AMPPS / L2: 14.214771; MAPE 0.39768158% |
| Fixed_point | Selected four-region / one mode: 182; MAPE 0% | Pipelined quad / L0: 2,312.1387; MAPE 0% | AMPPS / L2: 14.761739; MAPE 0.16026727% |
| FP8_E4M3 | Selected four-region / one mode: 208; MAPE 0% | Pipelined quad / L0: 1,384.083; MAPE 0% | Unavailable |
| Floating_point | Selected four-region / one mode: 772; MAPE 0.0095589324% | Pipelined quad / L0: 829.1874; MAPE 0.025650516% | Unavailable |

## V.13 Complete proposed implementation diagnostics and evidence paths

Every proposed FPGA row is listed, including failures. A result directory may contain useful timing/resources/images even when power failed. Transient checkpoint/SAIF/workspace paths are not linked as retained evidence.

| Job | Diagnostic | Retained reports | Final physical image | Cleanup |
| --- | --- | --- | --- | --- |
| four-computation-core/w24/level0/fpga/artix35t/without_dsp | ValueError: Post-route waveform contains 0.104% unknown time | [reports](FPGA/reports/artix35t/without_dsp/four-computation-core/w24/level0/20261101T223343578257Z) | [image](FPGA/images/artix35t/without_dsp/four-computation-core/w24/level0/20261101T223343578257Z/placed_and_routed.png) | deleted |
| four-computation-core/w24/level0/fpga/artix50t/without_dsp | ValueError: Post-route waveform contains 0.104% unknown time | [reports](FPGA/reports/artix50t/without_dsp/four-computation-core/w24/level0/20261101T223712674518Z) | [image](FPGA/images/artix50t/without_dsp/four-computation-core/w24/level0/20261101T223712674518Z/placed_and_routed.png) | deleted |
| four-computation-core/w24/level0/fpga/zcu106/without_dsp | ValueError: Post-route waveform contains 0.108% unknown time | [reports](FPGA/reports/zcu106/without_dsp/four-computation-core/w24/level0/20261101T222437020670Z) | [image](FPGA/images/zcu106/without_dsp/four-computation-core/w24/level0/20261101T222437020670Z/placed_and_routed.png) | deleted |
| four-computation-core/w8/level0/fpga/artix35t/without_dsp | Passed | [reports](FPGA/reports/artix35t/without_dsp/four-computation-core/w8/level0/20261101T221608546094Z) | [image](FPGA/images/artix35t/without_dsp/four-computation-core/w8/level0/20261101T221608546094Z/placed_and_routed.png) | deleted |
| four-computation-core/w8/level0/fpga/artix50t/without_dsp | Passed | [reports](FPGA/reports/artix50t/without_dsp/four-computation-core/w8/level0/20261101T221935420456Z) | [image](FPGA/images/artix50t/without_dsp/four-computation-core/w8/level0/20261101T221935420456Z/placed_and_routed.png) | deleted |
| four-computation-core/w8/level0/fpga/zcu106/without_dsp | Passed | [reports](FPGA/reports/zcu106/without_dsp/four-computation-core/w8/level0/20261101T220711684525Z) | [image](FPGA/images/zcu106/without_dsp/four-computation-core/w8/level0/20261101T220711684525Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-core/w24/level0/fpga/artix35t/without_dsp | ValueError: SAIF annotated 2634/2885 nets (91.30%), below the required coverage | [reports](FPGA/reports/artix35t/without_dsp/four-computation-pipeline-core/w24/level0/20261102T104446199345Z) | [image](FPGA/images/artix35t/without_dsp/four-computation-pipeline-core/w24/level0/20261102T104446199345Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-core/w24/level0/fpga/artix50t/without_dsp | ValueError: SAIF annotated 2634/2885 nets (91.30%), below the required coverage | [reports](FPGA/reports/artix50t/without_dsp/four-computation-pipeline-core/w24/level0/20261102T112626848627Z) | [image](FPGA/images/artix50t/without_dsp/four-computation-pipeline-core/w24/level0/20261102T112626848627Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-core/w24/level0/fpga/zcu106/without_dsp | ValueError: SAIF annotated 2560/2811 nets (91.07%), below the required coverage | [reports](FPGA/reports/zcu106/without_dsp/four-computation-pipeline-core/w24/level0/20261102T104435961443Z) | [image](FPGA/images/zcu106/without_dsp/four-computation-pipeline-core/w24/level0/20261102T104435961443Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-core/w8/level0/fpga/artix35t/without_dsp | ValueError: Post-route waveform contains 0.240% unknown time | [reports](FPGA/reports/artix35t/without_dsp/four-computation-pipeline-core/w8/level0/20261102T100826679615Z) | [image](FPGA/images/artix35t/without_dsp/four-computation-pipeline-core/w8/level0/20261102T100826679615Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-core/w8/level0/fpga/artix50t/without_dsp | ValueError: Post-route waveform contains 0.240% unknown time | [reports](FPGA/reports/artix50t/without_dsp/four-computation-pipeline-core/w8/level0/20261102T100826680419Z) | [image](FPGA/images/artix50t/without_dsp/four-computation-pipeline-core/w8/level0/20261102T100826680419Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-core/w8/level0/fpga/zcu106/without_dsp | ValueError: Post-route waveform contains 0.241% unknown time | [reports](FPGA/reports/zcu106/without_dsp/four-computation-pipeline-core/w8/level0/20261102T100826678809Z) | [image](FPGA/images/zcu106/without_dsp/four-computation-pipeline-core/w8/level0/20261102T100826678809Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-high-core/w24/level0/fpga/artix35t/without_dsp | ValueError: Post-route waveform contains 0.356% unknown time | [reports](FPGA/reports/artix35t/without_dsp/four-computation-pipeline-power-high-core/w24/level0/20261106T075626925750Z) | [image](FPGA/images/artix35t/without_dsp/four-computation-pipeline-power-high-core/w24/level0/20261106T075626925750Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-high-core/w24/level0/fpga/artix50t/without_dsp | ValueError: Post-route waveform contains 0.356% unknown time | [reports](FPGA/reports/artix50t/without_dsp/four-computation-pipeline-power-high-core/w24/level0/20261106T075626927389Z) | [image](FPGA/images/artix50t/without_dsp/four-computation-pipeline-power-high-core/w24/level0/20261106T075626927389Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-high-core/w24/level0/fpga/zcu106/without_dsp | ValueError: SAIF annotated 3096/3308 nets (93.59%), below the required coverage | [reports](FPGA/reports/zcu106/without_dsp/four-computation-pipeline-power-high-core/w24/level0/20261106T075626925446Z) | [image](FPGA/images/zcu106/without_dsp/four-computation-pipeline-power-high-core/w24/level0/20261106T075626925446Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-high-core/w8/level0/fpga/artix35t/without_dsp | ValueError: Post-route waveform contains 0.207% unknown time | [reports](FPGA/reports/artix35t/without_dsp/four-computation-pipeline-power-high-core/w8/level0/20261106T110244546020Z) | [image](FPGA/images/artix35t/without_dsp/four-computation-pipeline-power-high-core/w8/level0/20261106T110244546020Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-high-core/w8/level0/fpga/artix50t/without_dsp | ValueError: Post-route waveform contains 0.207% unknown time | [reports](FPGA/reports/artix50t/without_dsp/four-computation-pipeline-power-high-core/w8/level0/20261106T110619155848Z) | [image](FPGA/images/artix50t/without_dsp/four-computation-pipeline-power-high-core/w8/level0/20261106T110619155848Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-high-core/w8/level0/fpga/zcu106/without_dsp | ValueError: Post-route waveform contains 0.205% unknown time | [reports](FPGA/reports/zcu106/without_dsp/four-computation-pipeline-power-high-core/w8/level0/20261106T105906269419Z) | [image](FPGA/images/zcu106/without_dsp/four-computation-pipeline-power-high-core/w8/level0/20261106T105906269419Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-high/FP8_E4M3/FP8_E4M3_L0/fpga/artix35t/without_dsp | ValueError: SAIF annotated 1311/1557 nets (84.20%), below the required coverage | [reports](FPGA/reports/artix35t/without_dsp/four-computation-pipeline-power-high/FP8_E4M3/FP8_E4M3_L0/20261106T075626918693Z) | [image](FPGA/images/artix35t/without_dsp/four-computation-pipeline-power-high/FP8_E4M3/FP8_E4M3_L0/20261106T075626918693Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-high/FP8_E4M3/FP8_E4M3_L0/fpga/artix50t/without_dsp | ValueError: SAIF annotated 1311/1557 nets (84.20%), below the required coverage | [reports](FPGA/reports/artix50t/without_dsp/four-computation-pipeline-power-high/FP8_E4M3/FP8_E4M3_L0/20261106T075626918964Z) | [image](FPGA/images/artix50t/without_dsp/four-computation-pipeline-power-high/FP8_E4M3/FP8_E4M3_L0/20261106T075626918964Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-high/FP8_E4M3/FP8_E4M3_L0/fpga/zcu106/without_dsp | ValueError: SAIF annotated 1294/1540 nets (84.03%), below the required coverage | [reports](FPGA/reports/zcu106/without_dsp/four-computation-pipeline-power-high/FP8_E4M3/FP8_E4M3_L0/20261106T075626918503Z) | [image](FPGA/images/zcu106/without_dsp/four-computation-pipeline-power-high/FP8_E4M3/FP8_E4M3_L0/20261106T075626918503Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-high/Fixed_point/Fixed_point_L0/fpga/artix35t/without_dsp | ValueError: Post-route waveform contains 0.212% unknown time | [reports](FPGA/reports/artix35t/without_dsp/four-computation-pipeline-power-high/Fixed_point/Fixed_point_L0/20261106T075626919508Z) | [image](FPGA/images/artix35t/without_dsp/four-computation-pipeline-power-high/Fixed_point/Fixed_point_L0/20261106T075626919508Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-high/Fixed_point/Fixed_point_L0/fpga/artix50t/without_dsp | ValueError: Post-route waveform contains 0.212% unknown time | [reports](FPGA/reports/artix50t/without_dsp/four-computation-pipeline-power-high/Fixed_point/Fixed_point_L0/20261106T075626919902Z) | [image](FPGA/images/artix50t/without_dsp/four-computation-pipeline-power-high/Fixed_point/Fixed_point_L0/20261106T075626919902Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-high/Fixed_point/Fixed_point_L0/fpga/zcu106/without_dsp | Passed | [reports](FPGA/reports/zcu106/without_dsp/four-computation-pipeline-power-high/Fixed_point/Fixed_point_L0/20261106T075626919483Z) | [image](FPGA/images/zcu106/without_dsp/four-computation-pipeline-power-high/Fixed_point/Fixed_point_L0/20261106T075626919483Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-high/Floating_point/Floating_point_L0/fpga/artix35t/without_dsp | ValueError: Post-route waveform contains 0.662% unknown time | [reports](FPGA/reports/artix35t/without_dsp/four-computation-pipeline-power-high/Floating_point/Floating_point_L0/20261106T075626920573Z) | [image](FPGA/images/artix35t/without_dsp/four-computation-pipeline-power-high/Floating_point/Floating_point_L0/20261106T075626920573Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-high/Floating_point/Floating_point_L0/fpga/artix50t/without_dsp | ValueError: Post-route waveform contains 0.662% unknown time | [reports](FPGA/reports/artix50t/without_dsp/four-computation-pipeline-power-high/Floating_point/Floating_point_L0/20261106T075626921290Z) | [image](FPGA/images/artix50t/without_dsp/four-computation-pipeline-power-high/Floating_point/Floating_point_L0/20261106T075626921290Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-high/Floating_point/Floating_point_L0/fpga/zcu106/without_dsp | ValueError: Post-route waveform contains 0.688% unknown time | [reports](FPGA/reports/zcu106/without_dsp/four-computation-pipeline-power-high/Floating_point/Floating_point_L0/20261106T075626919931Z) | [image](FPGA/images/zcu106/without_dsp/four-computation-pipeline-power-high/Floating_point/Floating_point_L0/20261106T075626919931Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-high/Signed_int/Signed_int_L0/fpga/artix35t/without_dsp | ValueError: Post-route waveform contains 0.218% unknown time | [reports](FPGA/reports/artix35t/without_dsp/four-computation-pipeline-power-high/Signed_int/Signed_int_L0/20261106T075626921594Z) | [image](FPGA/images/artix35t/without_dsp/four-computation-pipeline-power-high/Signed_int/Signed_int_L0/20261106T075626921594Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-high/Signed_int/Signed_int_L0/fpga/artix50t/without_dsp | ValueError: Post-route waveform contains 0.218% unknown time | [reports](FPGA/reports/artix50t/without_dsp/four-computation-pipeline-power-high/Signed_int/Signed_int_L0/20261106T075626922401Z) | [image](FPGA/images/artix50t/without_dsp/four-computation-pipeline-power-high/Signed_int/Signed_int_L0/20261106T075626922401Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-high/Signed_int/Signed_int_L0/fpga/zcu106/without_dsp | Passed | [reports](FPGA/reports/zcu106/without_dsp/four-computation-pipeline-power-high/Signed_int/Signed_int_L0/20261106T075626921267Z) | [image](FPGA/images/zcu106/without_dsp/four-computation-pipeline-power-high/Signed_int/Signed_int_L0/20261106T075626921267Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-high/Unsigned_int/Unsigned_int_L0/fpga/artix35t/without_dsp | Passed | [reports](FPGA/reports/artix35t/without_dsp/four-computation-pipeline-power-high/Unsigned_int/Unsigned_int_L0/20261106T075626923056Z) | [image](FPGA/images/artix35t/without_dsp/four-computation-pipeline-power-high/Unsigned_int/Unsigned_int_L0/20261106T075626923056Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-high/Unsigned_int/Unsigned_int_L0/fpga/artix50t/without_dsp | Passed | [reports](FPGA/reports/artix50t/without_dsp/four-computation-pipeline-power-high/Unsigned_int/Unsigned_int_L0/20261106T075626925681Z) | [image](FPGA/images/artix50t/without_dsp/four-computation-pipeline-power-high/Unsigned_int/Unsigned_int_L0/20261106T075626925681Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-high/Unsigned_int/Unsigned_int_L0/fpga/zcu106/without_dsp | ValueError: Post-route waveform contains 0.145% unknown time | [reports](FPGA/reports/zcu106/without_dsp/four-computation-pipeline-power-high/Unsigned_int/Unsigned_int_L0/20261106T075626922140Z) | [image](FPGA/images/zcu106/without_dsp/four-computation-pipeline-power-high/Unsigned_int/Unsigned_int_L0/20261106T075626922140Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-low-core/w24/level0/fpga/artix35t/without_dsp | ValueError: Post-route waveform contains 0.356% unknown time | [reports](FPGA/reports/artix35t/without_dsp/four-computation-pipeline-power-low-core/w24/level0/20261106T151700714337Z) | [image](FPGA/images/artix35t/without_dsp/four-computation-pipeline-power-low-core/w24/level0/20261106T151700714337Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-low-core/w24/level0/fpga/artix50t/without_dsp | ValueError: Post-route waveform contains 0.356% unknown time | [reports](FPGA/reports/artix50t/without_dsp/four-computation-pipeline-power-low-core/w24/level0/20261106T152014819214Z) | [image](FPGA/images/artix50t/without_dsp/four-computation-pipeline-power-low-core/w24/level0/20261106T152014819214Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-low-core/w24/level0/fpga/zcu106/without_dsp | ValueError: SAIF annotated 3096/3308 nets (93.59%), below the required coverage | [reports](FPGA/reports/zcu106/without_dsp/four-computation-pipeline-power-low-core/w24/level0/20261106T151234850751Z) | [image](FPGA/images/zcu106/without_dsp/four-computation-pipeline-power-low-core/w24/level0/20261106T151234850751Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-low-core/w8/level0/fpga/artix35t/without_dsp | ValueError: Post-route waveform contains 0.207% unknown time | [reports](FPGA/reports/artix35t/without_dsp/four-computation-pipeline-power-low-core/w8/level0/20261106T153411813965Z) | [image](FPGA/images/artix35t/without_dsp/four-computation-pipeline-power-low-core/w8/level0/20261106T153411813965Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-low-core/w8/level0/fpga/artix50t/without_dsp | ValueError: Post-route waveform contains 0.207% unknown time | [reports](FPGA/reports/artix50t/without_dsp/four-computation-pipeline-power-low-core/w8/level0/20261106T154357539656Z) | [image](FPGA/images/artix50t/without_dsp/four-computation-pipeline-power-low-core/w8/level0/20261106T154357539656Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-low-core/w8/level0/fpga/zcu106/without_dsp | ValueError: Post-route waveform contains 0.205% unknown time | [reports](FPGA/reports/zcu106/without_dsp/four-computation-pipeline-power-low-core/w8/level0/20261106T153104786512Z) | [image](FPGA/images/zcu106/without_dsp/four-computation-pipeline-power-low-core/w8/level0/20261106T153104786512Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-low/FP8_E4M3/FP8_E4M3_L0/fpga/artix35t/without_dsp | ValueError: SAIF annotated 1311/1557 nets (84.20%), below the required coverage | [reports](FPGA/reports/artix35t/without_dsp/four-computation-pipeline-power-low/FP8_E4M3/FP8_E4M3_L0/20261106T111230716840Z) | [image](FPGA/images/artix35t/without_dsp/four-computation-pipeline-power-low/FP8_E4M3/FP8_E4M3_L0/20261106T111230716840Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-low/FP8_E4M3/FP8_E4M3_L0/fpga/artix50t/without_dsp | ValueError: SAIF annotated 1311/1557 nets (84.20%), below the required coverage | [reports](FPGA/reports/artix50t/without_dsp/four-computation-pipeline-power-low/FP8_E4M3/FP8_E4M3_L0/20261106T111517571499Z) | [image](FPGA/images/artix50t/without_dsp/four-computation-pipeline-power-low/FP8_E4M3/FP8_E4M3_L0/20261106T111517571499Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-low/FP8_E4M3/FP8_E4M3_L0/fpga/zcu106/without_dsp | ValueError: SAIF annotated 1294/1540 nets (84.03%), below the required coverage | [reports](FPGA/reports/zcu106/without_dsp/four-computation-pipeline-power-low/FP8_E4M3/FP8_E4M3_L0/20261106T110931522922Z) | [image](FPGA/images/zcu106/without_dsp/four-computation-pipeline-power-low/FP8_E4M3/FP8_E4M3_L0/20261106T110931522922Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-low/Fixed_point/Fixed_point_L0/fpga/artix35t/without_dsp | ValueError: Post-route waveform contains 0.212% unknown time | [reports](FPGA/reports/artix35t/without_dsp/four-computation-pipeline-power-low/Fixed_point/Fixed_point_L0/20261106T111939160398Z) | [image](FPGA/images/artix35t/without_dsp/four-computation-pipeline-power-low/Fixed_point/Fixed_point_L0/20261106T111939160398Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-low/Fixed_point/Fixed_point_L0/fpga/artix50t/without_dsp | ValueError: Post-route waveform contains 0.212% unknown time | [reports](FPGA/reports/artix50t/without_dsp/four-computation-pipeline-power-low/Fixed_point/Fixed_point_L0/20261106T112111262142Z) | [image](FPGA/images/artix50t/without_dsp/four-computation-pipeline-power-low/Fixed_point/Fixed_point_L0/20261106T112111262142Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-low/Fixed_point/Fixed_point_L0/fpga/zcu106/without_dsp | Passed | [reports](FPGA/reports/zcu106/without_dsp/four-computation-pipeline-power-low/Fixed_point/Fixed_point_L0/20261106T111754258739Z) | [image](FPGA/images/zcu106/without_dsp/four-computation-pipeline-power-low/Fixed_point/Fixed_point_L0/20261106T111754258739Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-low/Floating_point/Floating_point_L0/fpga/artix35t/without_dsp | ValueError: Post-route waveform contains 0.662% unknown time | [reports](FPGA/reports/artix35t/without_dsp/four-computation-pipeline-power-low/Floating_point/Floating_point_L0/20261106T112403363894Z) | [image](FPGA/images/artix35t/without_dsp/four-computation-pipeline-power-low/Floating_point/Floating_point_L0/20261106T112403363894Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-low/Floating_point/Floating_point_L0/fpga/artix50t/without_dsp | ValueError: Post-route waveform contains 0.662% unknown time | [reports](FPGA/reports/artix50t/without_dsp/four-computation-pipeline-power-low/Floating_point/Floating_point_L0/20261106T112542531570Z) | [image](FPGA/images/artix50t/without_dsp/four-computation-pipeline-power-low/Floating_point/Floating_point_L0/20261106T112542531570Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-low/Floating_point/Floating_point_L0/fpga/zcu106/without_dsp | ValueError: Post-route waveform contains 0.688% unknown time | [reports](FPGA/reports/zcu106/without_dsp/four-computation-pipeline-power-low/Floating_point/Floating_point_L0/20261106T112238928601Z) | [image](FPGA/images/zcu106/without_dsp/four-computation-pipeline-power-low/Floating_point/Floating_point_L0/20261106T112238928601Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-low/Signed_int/Signed_int_L0/fpga/artix35t/without_dsp | ValueError: Post-route waveform contains 0.218% unknown time | [reports](FPGA/reports/artix35t/without_dsp/four-computation-pipeline-power-low/Signed_int/Signed_int_L0/20261106T115328046564Z) | [image](FPGA/images/artix35t/without_dsp/four-computation-pipeline-power-low/Signed_int/Signed_int_L0/20261106T115328046564Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-low/Signed_int/Signed_int_L0/fpga/artix50t/without_dsp | ValueError: Post-route waveform contains 0.218% unknown time | [reports](FPGA/reports/artix50t/without_dsp/four-computation-pipeline-power-low/Signed_int/Signed_int_L0/20261106T120511522993Z) | [image](FPGA/images/artix50t/without_dsp/four-computation-pipeline-power-low/Signed_int/Signed_int_L0/20261106T120511522993Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-low/Signed_int/Signed_int_L0/fpga/zcu106/without_dsp | Passed | [reports](FPGA/reports/zcu106/without_dsp/four-computation-pipeline-power-low/Signed_int/Signed_int_L0/20261106T114831891925Z) | [image](FPGA/images/zcu106/without_dsp/four-computation-pipeline-power-low/Signed_int/Signed_int_L0/20261106T114831891925Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-low/Unsigned_int/Unsigned_int_L0/fpga/artix35t/without_dsp | Passed | [reports](FPGA/reports/artix35t/without_dsp/four-computation-pipeline-power-low/Unsigned_int/Unsigned_int_L0/20261106T150417137058Z) | [image](FPGA/images/artix35t/without_dsp/four-computation-pipeline-power-low/Unsigned_int/Unsigned_int_L0/20261106T150417137058Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-low/Unsigned_int/Unsigned_int_L0/fpga/artix50t/without_dsp | Passed | [reports](FPGA/reports/artix50t/without_dsp/four-computation-pipeline-power-low/Unsigned_int/Unsigned_int_L0/20261106T150819326178Z) | [image](FPGA/images/artix50t/without_dsp/four-computation-pipeline-power-low/Unsigned_int/Unsigned_int_L0/20261106T150819326178Z/placed_and_routed.png) | deleted |
| four-computation-pipeline-power-low/Unsigned_int/Unsigned_int_L0/fpga/zcu106/without_dsp | ValueError: Post-route waveform contains 0.145% unknown time | [reports](FPGA/reports/zcu106/without_dsp/four-computation-pipeline-power-low/Unsigned_int/Unsigned_int_L0/20261106T145808512208Z) | [image](FPGA/images/zcu106/without_dsp/four-computation-pipeline-power-low/Unsigned_int/Unsigned_int_L0/20261106T145808512208Z/placed_and_routed.png) | deleted |
| four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0/fpga/artix35t/without_dsp | ValueError: SAIF annotated 1233/1477 nets (83.48%), below the required coverage | [reports](FPGA/reports/artix35t/without_dsp/four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0/20261102T100826672264Z) | [image](FPGA/images/artix35t/without_dsp/four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0/20261102T100826672264Z/placed_and_routed.png) | deleted |
| four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0/fpga/artix50t/without_dsp | ValueError: SAIF annotated 1233/1477 nets (83.48%), below the required coverage | [reports](FPGA/reports/artix50t/without_dsp/four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0/20261102T100826672179Z) | [image](FPGA/images/artix50t/without_dsp/four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0/20261102T100826672179Z/placed_and_routed.png) | deleted |
| four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0/fpga/zcu106/without_dsp | ValueError: SAIF annotated 1203/1447 nets (83.14%), below the required coverage | [reports](FPGA/reports/zcu106/without_dsp/four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0/20261102T100826671715Z) | [image](FPGA/images/zcu106/without_dsp/four-computation-pipeline/FP8_E4M3/FP8_E4M3_L0/20261102T100826671715Z/placed_and_routed.png) | deleted |
| four-computation-pipeline/Fixed_point/Fixed_point_L0/fpga/artix35t/without_dsp | ValueError: Post-route waveform contains 0.146% unknown time | [reports](FPGA/reports/artix35t/without_dsp/four-computation-pipeline/Fixed_point/Fixed_point_L0/20261102T100826672788Z) | [image](FPGA/images/artix35t/without_dsp/four-computation-pipeline/Fixed_point/Fixed_point_L0/20261102T100826672788Z/placed_and_routed.png) | deleted |
| four-computation-pipeline/Fixed_point/Fixed_point_L0/fpga/artix50t/without_dsp | ValueError: Post-route waveform contains 0.146% unknown time | [reports](FPGA/reports/artix50t/without_dsp/four-computation-pipeline/Fixed_point/Fixed_point_L0/20261102T100826673173Z) | [image](FPGA/images/artix50t/without_dsp/four-computation-pipeline/Fixed_point/Fixed_point_L0/20261102T100826673173Z/placed_and_routed.png) | deleted |
| four-computation-pipeline/Fixed_point/Fixed_point_L0/fpga/zcu106/without_dsp | Passed | [reports](FPGA/reports/zcu106/without_dsp/four-computation-pipeline/Fixed_point/Fixed_point_L0/20261102T100826672224Z) | [image](FPGA/images/zcu106/without_dsp/four-computation-pipeline/Fixed_point/Fixed_point_L0/20261102T100826672224Z/placed_and_routed.png) | deleted |
| four-computation-pipeline/Floating_point/Floating_point_L0/fpga/artix35t/without_dsp | ValueError: Post-route waveform contains 0.751% unknown time | [reports](FPGA/reports/artix35t/without_dsp/four-computation-pipeline/Floating_point/Floating_point_L0/20261102T100826673780Z) | [image](FPGA/images/artix35t/without_dsp/four-computation-pipeline/Floating_point/Floating_point_L0/20261102T100826673780Z/placed_and_routed.png) | deleted |
| four-computation-pipeline/Floating_point/Floating_point_L0/fpga/artix50t/without_dsp | ValueError: Post-route waveform contains 0.751% unknown time | [reports](FPGA/reports/artix50t/without_dsp/four-computation-pipeline/Floating_point/Floating_point_L0/20261102T100826674338Z) | [image](FPGA/images/artix50t/without_dsp/four-computation-pipeline/Floating_point/Floating_point_L0/20261102T100826674338Z/placed_and_routed.png) | deleted |
| four-computation-pipeline/Floating_point/Floating_point_L0/fpga/zcu106/without_dsp | ValueError: Post-route waveform contains 0.774% unknown time | [reports](FPGA/reports/zcu106/without_dsp/four-computation-pipeline/Floating_point/Floating_point_L0/20261102T100826673354Z) | [image](FPGA/images/zcu106/without_dsp/four-computation-pipeline/Floating_point/Floating_point_L0/20261102T100826673354Z/placed_and_routed.png) | deleted |
| four-computation-pipeline/Signed_int/Signed_int_L0/fpga/artix35t/without_dsp | ValueError: Post-route waveform contains 0.150% unknown time | [reports](FPGA/reports/artix35t/without_dsp/four-computation-pipeline/Signed_int/Signed_int_L0/20261102T100826675875Z) | [image](FPGA/images/artix35t/without_dsp/four-computation-pipeline/Signed_int/Signed_int_L0/20261102T100826675875Z/placed_and_routed.png) | deleted |
| four-computation-pipeline/Signed_int/Signed_int_L0/fpga/artix50t/without_dsp | ValueError: Post-route waveform contains 0.150% unknown time | [reports](FPGA/reports/artix50t/without_dsp/four-computation-pipeline/Signed_int/Signed_int_L0/20261102T100826677697Z) | [image](FPGA/images/artix50t/without_dsp/four-computation-pipeline/Signed_int/Signed_int_L0/20261102T100826677697Z/placed_and_routed.png) | deleted |
| four-computation-pipeline/Signed_int/Signed_int_L0/fpga/zcu106/without_dsp | Passed | [reports](FPGA/reports/zcu106/without_dsp/four-computation-pipeline/Signed_int/Signed_int_L0/20261102T100826675136Z) | [image](FPGA/images/zcu106/without_dsp/four-computation-pipeline/Signed_int/Signed_int_L0/20261102T100826675136Z/placed_and_routed.png) | deleted |
| four-computation-pipeline/Unsigned_int/Unsigned_int_L0/fpga/artix35t/without_dsp | Passed | [reports](FPGA/reports/artix35t/without_dsp/four-computation-pipeline/Unsigned_int/Unsigned_int_L0/20261102T100826677651Z) | [image](FPGA/images/artix35t/without_dsp/four-computation-pipeline/Unsigned_int/Unsigned_int_L0/20261102T100826677651Z/placed_and_routed.png) | deleted |
| four-computation-pipeline/Unsigned_int/Unsigned_int_L0/fpga/artix50t/without_dsp | Passed | [reports](FPGA/reports/artix50t/without_dsp/four-computation-pipeline/Unsigned_int/Unsigned_int_L0/20261102T100826678857Z) | [image](FPGA/images/artix50t/without_dsp/four-computation-pipeline/Unsigned_int/Unsigned_int_L0/20261102T100826678857Z/placed_and_routed.png) | deleted |
| four-computation-pipeline/Unsigned_int/Unsigned_int_L0/fpga/zcu106/without_dsp | Passed | [reports](FPGA/reports/zcu106/without_dsp/four-computation-pipeline/Unsigned_int/Unsigned_int_L0/20261102T100826677022Z) | [image](FPGA/images/zcu106/without_dsp/four-computation-pipeline/Unsigned_int/Unsigned_int_L0/20261102T100826677022Z/placed_and_routed.png) | deleted |
| four-computation/FP8_E4M3/FP8_E4M3_L0/fpga/artix35t/without_dsp | ValueError: SAIF annotated 937/1019 nets (91.95%), below the required coverage | [reports](FPGA/reports/artix35t/without_dsp/four-computation/FP8_E4M3/FP8_E4M3_L0/20261101T133852995295Z) | [image](FPGA/images/artix35t/without_dsp/four-computation/FP8_E4M3/FP8_E4M3_L0/20261101T133852995295Z/placed_and_routed.png) | deleted |
| four-computation/FP8_E4M3/FP8_E4M3_L0/fpga/artix50t/without_dsp | ValueError: SAIF annotated 937/1019 nets (91.95%), below the required coverage | [reports](FPGA/reports/artix50t/without_dsp/four-computation/FP8_E4M3/FP8_E4M3_L0/20261101T133940241483Z) | [image](FPGA/images/artix50t/without_dsp/four-computation/FP8_E4M3/FP8_E4M3_L0/20261101T133940241483Z/placed_and_routed.png) | deleted |
| four-computation/FP8_E4M3/FP8_E4M3_L0/fpga/zcu106/without_dsp | ValueError: SAIF annotated 917/999 nets (91.79%), below the required coverage | [reports](FPGA/reports/zcu106/without_dsp/four-computation/FP8_E4M3/FP8_E4M3_L0/20261101T133747916341Z) | [image](FPGA/images/zcu106/without_dsp/four-computation/FP8_E4M3/FP8_E4M3_L0/20261101T133747916341Z/placed_and_routed.png) | deleted |
| four-computation/Fixed_point/Fixed_point_L0/fpga/artix35t/without_dsp | Passed | [reports](FPGA/reports/artix35t/without_dsp/four-computation/Fixed_point/Fixed_point_L0/20261101T135041964249Z) | [image](FPGA/images/artix35t/without_dsp/four-computation/Fixed_point/Fixed_point_L0/20261101T135041964249Z/placed_and_routed.png) | deleted |
| four-computation/Fixed_point/Fixed_point_L0/fpga/artix50t/without_dsp | Passed | [reports](FPGA/reports/artix50t/without_dsp/four-computation/Fixed_point/Fixed_point_L0/20261101T135201680658Z) | [image](FPGA/images/artix50t/without_dsp/four-computation/Fixed_point/Fixed_point_L0/20261101T135201680658Z/placed_and_routed.png) | deleted |
| four-computation/Fixed_point/Fixed_point_L0/fpga/zcu106/without_dsp | ValueError: Post-route waveform contains 0.183% unknown time | [reports](FPGA/reports/zcu106/without_dsp/four-computation/Fixed_point/Fixed_point_L0/20261101T134030327784Z) | [image](FPGA/images/zcu106/without_dsp/four-computation/Fixed_point/Fixed_point_L0/20261101T134030327784Z/placed_and_routed.png) | deleted |
| four-computation/Floating_point/Floating_point_L0/fpga/artix35t/without_dsp | ValueError: Post-route waveform contains 1.376% unknown time | [reports](FPGA/reports/artix35t/without_dsp/four-computation/Floating_point/Floating_point_L0/20261101T135424805937Z) | [image](FPGA/images/artix35t/without_dsp/four-computation/Floating_point/Floating_point_L0/20261101T135424805937Z/placed_and_routed.png) | deleted |
| four-computation/Floating_point/Floating_point_L0/fpga/artix50t/without_dsp | ValueError: Post-route waveform contains 1.376% unknown time | [reports](FPGA/reports/artix50t/without_dsp/four-computation/Floating_point/Floating_point_L0/20261101T135600106470Z) | [image](FPGA/images/artix50t/without_dsp/four-computation/Floating_point/Floating_point_L0/20261101T135600106470Z/placed_and_routed.png) | deleted |
| four-computation/Floating_point/Floating_point_L0/fpga/zcu106/without_dsp | ValueError: Post-route waveform contains 0.856% unknown time | [reports](FPGA/reports/zcu106/without_dsp/four-computation/Floating_point/Floating_point_L0/20261101T135313689643Z) | [image](FPGA/images/zcu106/without_dsp/four-computation/Floating_point/Floating_point_L0/20261101T135313689643Z/placed_and_routed.png) | deleted |
| four-computation/Signed_int/Signed_int_L0/fpga/artix35t/without_dsp | Passed | [reports](FPGA/reports/artix35t/without_dsp/four-computation/Signed_int/Signed_int_L0/20261101T140352611439Z) | [image](FPGA/images/artix35t/without_dsp/four-computation/Signed_int/Signed_int_L0/20261101T140352611439Z/placed_and_routed.png) | deleted |
| four-computation/Signed_int/Signed_int_L0/fpga/artix50t/without_dsp | Passed | [reports](FPGA/reports/artix50t/without_dsp/four-computation/Signed_int/Signed_int_L0/20261101T140719041507Z) | [image](FPGA/images/artix50t/without_dsp/four-computation/Signed_int/Signed_int_L0/20261101T140719041507Z/placed_and_routed.png) | deleted |
| four-computation/Signed_int/Signed_int_L0/fpga/zcu106/without_dsp | ValueError: Post-route waveform contains 0.184% unknown time | [reports](FPGA/reports/zcu106/without_dsp/four-computation/Signed_int/Signed_int_L0/20261101T135714206618Z) | [image](FPGA/images/zcu106/without_dsp/four-computation/Signed_int/Signed_int_L0/20261101T135714206618Z/placed_and_routed.png) | deleted |
| four-computation/Unsigned_int/Unsigned_int_L0/fpga/artix35t/without_dsp | Passed | [reports](FPGA/reports/artix35t/without_dsp/four-computation/Unsigned_int/Unsigned_int_L0/20261101T160317947057Z) | [image](FPGA/images/artix35t/without_dsp/four-computation/Unsigned_int/Unsigned_int_L0/20261101T160317947057Z/placed_and_routed.png) | deleted |
| four-computation/Unsigned_int/Unsigned_int_L0/fpga/artix50t/without_dsp | Passed | [reports](FPGA/reports/artix50t/without_dsp/four-computation/Unsigned_int/Unsigned_int_L0/20261101T162214476380Z) | [image](FPGA/images/artix50t/without_dsp/four-computation/Unsigned_int/Unsigned_int_L0/20261101T162214476380Z/placed_and_routed.png) | deleted |
| four-computation/Unsigned_int/Unsigned_int_L0/fpga/zcu106/without_dsp | Passed | [reports](FPGA/reports/zcu106/without_dsp/four-computation/Unsigned_int/Unsigned_int_L0/20261101T155929114808Z) | [image](FPGA/images/zcu106/without_dsp/four-computation/Unsigned_int/Unsigned_int_L0/20261101T155929114808Z/placed_and_routed.png) | deleted |
| four-regions-core/w24/level0/fpga/artix35t/without_dsp | ValueError: Post-route waveform contains 0.813% unknown time | [reports](FPGA/reports/artix35t/without_dsp/four-regions-core/w24/level0/20261101T215749347723Z) | [image](FPGA/images/artix35t/without_dsp/four-regions-core/w24/level0/20261101T215749347723Z/placed_and_routed.png) | deleted |
| four-regions-core/w24/level0/fpga/artix50t/without_dsp | ValueError: Post-route waveform contains 0.813% unknown time | [reports](FPGA/reports/artix50t/without_dsp/four-regions-core/w24/level0/20261101T220202196011Z) | [image](FPGA/images/artix50t/without_dsp/four-regions-core/w24/level0/20261101T220202196011Z/placed_and_routed.png) | deleted |
| four-regions-core/w24/level0/fpga/zcu106/without_dsp | ValueError: Post-route waveform contains 0.887% unknown time | [reports](FPGA/reports/zcu106/without_dsp/four-regions-core/w24/level0/20261101T215222451089Z) | [image](FPGA/images/zcu106/without_dsp/four-regions-core/w24/level0/20261101T215222451089Z/placed_and_routed.png) | deleted |
| four-regions-core/w8/level0/fpga/artix35t/without_dsp | Passed | [reports](FPGA/reports/artix35t/without_dsp/four-regions-core/w8/level0/20261101T210543925151Z) | [image](FPGA/images/artix35t/without_dsp/four-regions-core/w8/level0/20261101T210543925151Z/placed_and_routed.png) | deleted |
| four-regions-core/w8/level0/fpga/artix50t/without_dsp | Passed | [reports](FPGA/reports/artix50t/without_dsp/four-regions-core/w8/level0/20261101T210931935039Z) | [image](FPGA/images/artix50t/without_dsp/four-regions-core/w8/level0/20261101T210931935039Z/placed_and_routed.png) | deleted |
| four-regions-core/w8/level0/fpga/zcu106/without_dsp | ValueError: Post-route waveform contains 0.400% unknown time | [reports](FPGA/reports/zcu106/without_dsp/four-regions-core/w8/level0/20261101T205730522706Z) | [image](FPGA/images/zcu106/without_dsp/four-regions-core/w8/level0/20261101T205730522706Z/placed_and_routed.png) | deleted |
| four-regions/FP8_E4M3/tb_fp8_e4m3/fpga/artix35t/without_dsp | ValueError: SAIF annotated 246/287 nets (85.71%), below the required coverage | [reports](FPGA/reports/artix35t/without_dsp/four-regions/FP8_E4M3/tb_fp8_e4m3/20261101T125620387466Z) | [image](FPGA/images/artix35t/without_dsp/four-regions/FP8_E4M3/tb_fp8_e4m3/20261101T125620387466Z/placed_and_routed.png) | deleted |
| four-regions/FP8_E4M3/tb_fp8_e4m3/fpga/artix50t/without_dsp | ValueError: SAIF annotated 246/287 nets (85.71%), below the required coverage | [reports](FPGA/reports/artix50t/without_dsp/four-regions/FP8_E4M3/tb_fp8_e4m3/20261101T125800351064Z) | [image](FPGA/images/artix50t/without_dsp/four-regions/FP8_E4M3/tb_fp8_e4m3/20261101T125800351064Z/placed_and_routed.png) | deleted |
| four-regions/FP8_E4M3/tb_fp8_e4m3/fpga/zcu106/without_dsp | ValueError: SAIF annotated 244/279 nets (87.46%), below the required coverage | [reports](FPGA/reports/zcu106/without_dsp/four-regions/FP8_E4M3/tb_fp8_e4m3/20261101T125156581940Z) | [image](FPGA/images/zcu106/without_dsp/four-regions/FP8_E4M3/tb_fp8_e4m3/20261101T125156581940Z/placed_and_routed.png) | deleted |
| four-regions/Fixed_point/tb_fixed_point/fpga/artix35t/without_dsp | Passed | [reports](FPGA/reports/artix35t/without_dsp/four-regions/Fixed_point/tb_fixed_point/20261101T130503698957Z) | [image](FPGA/images/artix35t/without_dsp/four-regions/Fixed_point/tb_fixed_point/20261101T130503698957Z/placed_and_routed.png) | deleted |
| four-regions/Fixed_point/tb_fixed_point/fpga/artix50t/without_dsp | Passed | [reports](FPGA/reports/artix50t/without_dsp/four-regions/Fixed_point/tb_fixed_point/20261101T130620985220Z) | [image](FPGA/images/artix50t/without_dsp/four-regions/Fixed_point/tb_fixed_point/20261101T130620985220Z/placed_and_routed.png) | deleted |
| four-regions/Fixed_point/tb_fixed_point/fpga/zcu106/without_dsp | Passed | [reports](FPGA/reports/zcu106/without_dsp/four-regions/Fixed_point/tb_fixed_point/20261101T130340194113Z) | [image](FPGA/images/zcu106/without_dsp/four-regions/Fixed_point/tb_fixed_point/20261101T130340194113Z/placed_and_routed.png) | deleted |
| four-regions/Floating_point/tb_floating_point/fpga/artix35t/without_dsp | ValueError: Post-route waveform contains 1.529% unknown time | [reports](FPGA/reports/artix35t/without_dsp/four-regions/Floating_point/tb_floating_point/20261101T131327874112Z) | [image](FPGA/images/artix35t/without_dsp/four-regions/Floating_point/tb_floating_point/20261101T131327874112Z/placed_and_routed.png) | deleted |
| four-regions/Floating_point/tb_floating_point/fpga/artix50t/without_dsp | ValueError: Post-route waveform contains 1.529% unknown time | [reports](FPGA/reports/artix50t/without_dsp/four-regions/Floating_point/tb_floating_point/20261101T131455603954Z) | [image](FPGA/images/artix50t/without_dsp/four-regions/Floating_point/tb_floating_point/20261101T131455603954Z/placed_and_routed.png) | deleted |
| four-regions/Floating_point/tb_floating_point/fpga/zcu106/without_dsp | ValueError: Post-route waveform contains 1.639% unknown time | [reports](FPGA/reports/zcu106/without_dsp/four-regions/Floating_point/tb_floating_point/20261101T131205143132Z) | [image](FPGA/images/zcu106/without_dsp/four-regions/Floating_point/tb_floating_point/20261101T131205143132Z/placed_and_routed.png) | deleted |
| four-regions/Signed_int/tb_signed_int/fpga/artix35t/without_dsp | Passed | [reports](FPGA/reports/artix35t/without_dsp/four-regions/Signed_int/tb_signed_int/20261101T131731864490Z) | [image](FPGA/images/artix35t/without_dsp/four-regions/Signed_int/tb_signed_int/20261101T131731864490Z/placed_and_routed.png) | deleted |
| four-regions/Signed_int/tb_signed_int/fpga/artix50t/without_dsp | Passed | [reports](FPGA/reports/artix50t/without_dsp/four-regions/Signed_int/tb_signed_int/20261101T131826797743Z) | [image](FPGA/images/artix50t/without_dsp/four-regions/Signed_int/tb_signed_int/20261101T131826797743Z/placed_and_routed.png) | deleted |
| four-regions/Signed_int/tb_signed_int/fpga/zcu106/without_dsp | Passed | [reports](FPGA/reports/zcu106/without_dsp/four-regions/Signed_int/tb_signed_int/20261101T131626570399Z) | [image](FPGA/images/zcu106/without_dsp/four-regions/Signed_int/tb_signed_int/20261101T131626570399Z/placed_and_routed.png) | deleted |
| four-regions/Unsigned_int/tb_unsigned_int/fpga/artix35t/without_dsp | Passed | [reports](FPGA/reports/artix35t/without_dsp/four-regions/Unsigned_int/tb_unsigned_int/20261101T132028709020Z) | [image](FPGA/images/artix35t/without_dsp/four-regions/Unsigned_int/tb_unsigned_int/20261101T132028709020Z/placed_and_routed.png) | deleted |
| four-regions/Unsigned_int/tb_unsigned_int/fpga/artix50t/without_dsp | Passed | [reports](FPGA/reports/artix50t/without_dsp/four-regions/Unsigned_int/tb_unsigned_int/20261101T133456887276Z) | [image](FPGA/images/artix50t/without_dsp/four-regions/Unsigned_int/tb_unsigned_int/20261101T133456887276Z/placed_and_routed.png) | deleted |
| four-regions/Unsigned_int/tb_unsigned_int/fpga/zcu106/without_dsp | Passed | [reports](FPGA/reports/zcu106/without_dsp/four-regions/Unsigned_int/tb_unsigned_int/20261101T131930822385Z) | [image](FPGA/images/zcu106/without_dsp/four-regions/Unsigned_int/tb_unsigned_int/20261101T131930822385Z/placed_and_routed.png) | deleted |
| proposed-core/w24/level0/fpga/artix35t/without_dsp | Passed | [reports](FPGA/reports/artix35t/without_dsp/proposed-core/w24/level0/20261101T203645765614Z) | [image](FPGA/images/artix35t/without_dsp/proposed-core/w24/level0/20261101T203645765614Z/placed_and_routed.png) | deleted |
| proposed-core/w24/level0/fpga/artix50t/without_dsp | Passed | [reports](FPGA/reports/artix50t/without_dsp/proposed-core/w24/level0/20261101T204353378865Z) | [image](FPGA/images/artix50t/without_dsp/proposed-core/w24/level0/20261101T204353378865Z/placed_and_routed.png) | deleted |
| proposed-core/w24/level0/fpga/zcu106/without_dsp | Passed | [reports](FPGA/reports/zcu106/without_dsp/proposed-core/w24/level0/20261101T203017853413Z) | [image](FPGA/images/zcu106/without_dsp/proposed-core/w24/level0/20261101T203017853413Z/placed_and_routed.png) | deleted |
| proposed-core/w8/level0/fpga/artix35t/without_dsp | Passed | [reports](FPGA/reports/artix35t/without_dsp/proposed-core/w8/level0/20261101T195250375862Z) | [image](FPGA/images/artix35t/without_dsp/proposed-core/w8/level0/20261101T195250375862Z/placed_and_routed.png) | deleted |
| proposed-core/w8/level0/fpga/artix50t/without_dsp | Passed | [reports](FPGA/reports/artix50t/without_dsp/proposed-core/w8/level0/20261101T195716024354Z) | [image](FPGA/images/artix50t/without_dsp/proposed-core/w8/level0/20261101T195716024354Z/placed_and_routed.png) | deleted |
| proposed-core/w8/level0/fpga/zcu106/without_dsp | Passed | [reports](FPGA/reports/zcu106/without_dsp/proposed-core/w8/level0/20261101T194833359027Z) | [image](FPGA/images/zcu106/without_dsp/proposed-core/w8/level0/20261101T194833359027Z/placed_and_routed.png) | deleted |
| proposed/FP8_E4M3/tb_fp8_e4m3_L0/fpga/artix35t/without_dsp | ValueError: SAIF annotated 102/114 nets (89.47%), below the required coverage | [reports](FPGA/reports/artix35t/without_dsp/proposed/FP8_E4M3/tb_fp8_e4m3_L0/20261031T114812988124Z) | [image](FPGA/images/artix35t/without_dsp/proposed/FP8_E4M3/tb_fp8_e4m3_L0/20261031T114812988124Z/placed_and_routed.png) | deleted |
| proposed/FP8_E4M3/tb_fp8_e4m3_L0/fpga/artix50t/without_dsp | ValueError: SAIF annotated 102/114 nets (89.47%), below the required coverage | [reports](FPGA/reports/artix50t/without_dsp/proposed/FP8_E4M3/tb_fp8_e4m3_L0/20261031T114930306706Z) | [image](FPGA/images/artix50t/without_dsp/proposed/FP8_E4M3/tb_fp8_e4m3_L0/20261031T114930306706Z/placed_and_routed.png) | deleted |
| proposed/FP8_E4M3/tb_fp8_e4m3_L0/fpga/zcu106/without_dsp | ValueError: SAIF annotated 100/109 nets (91.74%), below the required coverage | [reports](FPGA/reports/zcu106/without_dsp/proposed/FP8_E4M3/tb_fp8_e4m3_L0/20261031T114656997291Z) | [image](FPGA/images/zcu106/without_dsp/proposed/FP8_E4M3/tb_fp8_e4m3_L0/20261031T114656997291Z/placed_and_routed.png) | deleted |
| proposed/Fixed_point/tb_fixed_point_L0/fpga/artix35t/without_dsp | Passed | [reports](FPGA/reports/artix35t/without_dsp/proposed/Fixed_point/tb_fixed_point_L0/20261031T115145575139Z) | [image](FPGA/images/artix35t/without_dsp/proposed/Fixed_point/tb_fixed_point_L0/20261031T115145575139Z/placed_and_routed.png) | deleted |
| proposed/Fixed_point/tb_fixed_point_L0/fpga/artix50t/without_dsp | Passed | [reports](FPGA/reports/artix50t/without_dsp/proposed/Fixed_point/tb_fixed_point_L0/20261031T115320263061Z) | [image](FPGA/images/artix50t/without_dsp/proposed/Fixed_point/tb_fixed_point_L0/20261031T115320263061Z/placed_and_routed.png) | deleted |
| proposed/Fixed_point/tb_fixed_point_L0/fpga/zcu106/without_dsp | ValueError: Post-route waveform contains 0.678% unknown time | [reports](FPGA/reports/zcu106/without_dsp/proposed/Fixed_point/tb_fixed_point_L0/20261031T114948290793Z) | [image](FPGA/images/zcu106/without_dsp/proposed/Fixed_point/tb_fixed_point_L0/20261031T114948290793Z/placed_and_routed.png) | deleted |
| proposed/Floating_point/tb_floating_point_L0/fpga/artix35t/without_dsp | Passed | [reports](FPGA/reports/artix35t/without_dsp/proposed/Floating_point/tb_floating_point_L0/20261031T120322063901Z) | [image](FPGA/images/artix35t/without_dsp/proposed/Floating_point/tb_floating_point_L0/20261031T120322063901Z/placed_and_routed.png) | deleted |
| proposed/Floating_point/tb_floating_point_L0/fpga/artix50t/without_dsp | Passed | [reports](FPGA/reports/artix50t/without_dsp/proposed/Floating_point/tb_floating_point_L0/20261031T120602418737Z) | [image](FPGA/images/artix50t/without_dsp/proposed/Floating_point/tb_floating_point_L0/20261031T120602418737Z/placed_and_routed.png) | deleted |
| proposed/Floating_point/tb_floating_point_L0/fpga/zcu106/without_dsp | Passed | [reports](FPGA/reports/zcu106/without_dsp/proposed/Floating_point/tb_floating_point_L0/20261031T120316005847Z) | [image](FPGA/images/zcu106/without_dsp/proposed/Floating_point/tb_floating_point_L0/20261031T120316005847Z/placed_and_routed.png) | deleted |
| proposed/Signed_int/tb_signed_int_L0/fpga/artix35t/without_dsp | Passed | [reports](FPGA/reports/artix35t/without_dsp/proposed/Signed_int/tb_signed_int_L0/20261031T120927579458Z) | [image](FPGA/images/artix35t/without_dsp/proposed/Signed_int/tb_signed_int_L0/20261031T120927579458Z/placed_and_routed.png) | deleted |
| proposed/Signed_int/tb_signed_int_L0/fpga/artix50t/without_dsp | Passed | [reports](FPGA/reports/artix50t/without_dsp/proposed/Signed_int/tb_signed_int_L0/20261031T121002072756Z) | [image](FPGA/images/artix50t/without_dsp/proposed/Signed_int/tb_signed_int_L0/20261031T121002072756Z/placed_and_routed.png) | deleted |
| proposed/Signed_int/tb_signed_int_L0/fpga/zcu106/without_dsp | ValueError: Post-route waveform contains 0.328% unknown time | [reports](FPGA/reports/zcu106/without_dsp/proposed/Signed_int/tb_signed_int_L0/20261031T120838688765Z) | [image](FPGA/images/zcu106/without_dsp/proposed/Signed_int/tb_signed_int_L0/20261031T120838688765Z/placed_and_routed.png) | deleted |
| proposed/Unsigned_int/tb_unsigned_int_L0/fpga/artix35t/without_dsp | Passed | [reports](FPGA/reports/artix35t/without_dsp/proposed/Unsigned_int/tb_unsigned_int_L0/20261031T121110770407Z) | [image](FPGA/images/artix35t/without_dsp/proposed/Unsigned_int/tb_unsigned_int_L0/20261031T121110770407Z/placed_and_routed.png) | deleted |
| proposed/Unsigned_int/tb_unsigned_int_L0/fpga/artix50t/without_dsp | Passed | [reports](FPGA/reports/artix50t/without_dsp/proposed/Unsigned_int/tb_unsigned_int_L0/20261031T121111784387Z) | [image](FPGA/images/artix50t/without_dsp/proposed/Unsigned_int/tb_unsigned_int_L0/20261031T121111784387Z/placed_and_routed.png) | deleted |
| proposed/Unsigned_int/tb_unsigned_int_L0/fpga/zcu106/without_dsp | ValueError: Post-route waveform contains 0.382% unknown time | [reports](FPGA/reports/zcu106/without_dsp/proposed/Unsigned_int/tb_unsigned_int_L0/20261031T121037899371Z) | [image](FPGA/images/zcu106/without_dsp/proposed/Unsigned_int/tb_unsigned_int_L0/20261031T121037899371Z/placed_and_routed.png) | deleted |


<a id="part-vi"></a>

# Part VI — Conclusions, limitations, integration and layperson explanation

## VI.1 Honest design selection

Selected-region is the strongest compact accuracy-oriented proposed scalar choice in these experiments. The unpipelined quad has the strongest accepted unsigned parallel energy efficiency among the proposed variants. The original pipeline is the strongest measured proposed throughput architecture at full occupancy. Runtime modes add throttling, but cost LUTs/registers and clock speed; the low mode's accepted energy/product is higher, not lower.

The baseline is an important reference. PCTM remains a strong approximate scalar integer option, AMPPS a strong SOTA fixed-point accuracy option, and OPACT a small/low-energy option when several-percent error is acceptable. scaleTRIM's tested accuracy is comparatively weak. These are observations about the repository implementations, not blanket claims about published algorithms or every possible approximation setting.

There is no single winner without an error tolerance, required throughput, occupancy and energy/area objective. A cheap but numerically deficient FP32 wrapper is not an equal-quality competitor; neither is a four-lane peak rate a fair substitute for measured scalar latency.

## VI.2 What remains unimplemented or unresolved

- No MAC accumulator or dot-product reduction is part of these multiplier measurements.
- No integrated RISC-V custom instruction, vector port, scoreboard, architectural exception/flush or writeback-bandwidth study is measured.
- No physical supply power gating, pair-level dedicated clock-buffer gating or compact-metadata redesign is included.
- Rejected unknown-time/annotation cases need investigation; thresholds were not relaxed and missing power is not filled with an estimate.
- Legacy FP32 wrappers and the baseline L5 normalized W=24 anomaly need separate debugging before stronger algorithmic comparison claims.
- Arbitrary widths beyond the qualified configurations, source changes after measurement and workload-specific region balance need fresh validation.

For a future four-lane MAC, carry a destination accumulator/job tag with every accepted product and account for the accumulator feedback latency. Region lanes and matrix-output indices are not the same thing: products for one output can arrive from different regions. Per-lane partial sums followed by a reduction can avoid simultaneous writes to one accumulator. Keep enough intermediate precision and define rounding; connecting these rounded multiplier outputs to addition does not automatically create a fused MAC.

In RISC-V integration, reserve result storage before accepting requests, buffer completed results and discard cancelled instructions before architectural updates. Four independent lanes still need eight operands per occupied cycle and enough result bandwidth. For short or bursty work, compare high-mode execution followed by idle against continuous low mode over the same completed job. Peak-rate and steady-state dynamic-energy figures alone do not answer that system question.

## VI.3 Layperson explanation: how all versions evolved

Imagine multiplying two numbers by starting near a familiar meeting point. The first design uses one meeting point for the whole map. It makes a quick estimate and then measures how far each number is from the point. Multiplying those small distances tells it how to repair the estimate.

The selected-region design divides the map into four neighborhoods and chooses a closer meeting point. Shorter distances make the correction easier to represent accurately. The neighborhoods share the correction machinery, so this version still accepts one pair and gives one answer.

The four-computation design builds four independent workers. Each worker has a permanent meeting point and its own input pair and output. Four workers can finish more independent work, but they occupy more hardware. If a worker receives numbers far from its own meeting point, its approximation can behave differently from a design that always chooses the closest point.

The pipeline puts stations inside each worker. One station prepares distances, another multiplies them, another combines the correction and estimate, and the last formats the answer. Several jobs can occupy different stations at once. Each job takes several steps, but a busy worker can keep finishing new jobs regularly.

The power-mode design lets either all four workers advance or only the left pair and right pair on alternating clocks. A paused worker remembers its unfinished job. This reduces some activity, but the building's clocks and shared equipment still consume energy. Completing half as much work per second with only a small power reduction can cost more energy per answer, even though the instantaneous wattage is lower.

The experiments therefore ask separate questions: is the answer accurate, how much hardware is used, how many answers arrive each second, and how much energy each answer costs? The present results favor different versions for those different questions.

## VI.4 Commands and reproducible report regeneration

Run from the repository root. These commands are instructions, not actions performed by generating this report:

```bash
# Canonical simulation, all registered designs:
python3 Multiplier/run_testbenches.py --jobs 18

# Power-mode design only:
python3 Multiplier/run_testbenches.py --filter four-computation-pipeline-power- --jobs 18
python3 Multiplier/validate_four_core_formats.py --design four-computation-pipeline-power-high --jobs 18
python3 Multiplier/validate_four_core_formats.py --design four-computation-pipeline-power-low --jobs 18
python3 Multiplier/run_fpga_synthesis.py --filter four-computation-pipeline-power- --jobs 18 --threads 1

# Rebuild only this complete Markdown report from existing files:
python3 Multiplier/Documentation/build_comprehensive_proposed_report.py
```

An absolute script path works from another directory. Do not prepend `Multiplier/` to a path while already deep inside a testbench folder unless that relative path actually exists. Compile-only checks syntax/elaboration but does not produce fresh error or power measurements. `--clean-only` is destructive to generated FPGA reports/images and summary rows and is not a prerequisite for report regeneration.


# Appendix A — Complete current proposed RTL source

These are the current source files copied verbatim into the report. They expose every helper, parameter, port and assignment without requiring another document. Recorded historical implementations retain their own fingerprints and may predate interface cleanups. Source comments are preserved as comments, including legacy claims corrected in the explanatory sections.

## `RTL_proposed_Approx_t/approx_t.v`

<details>
<summary>Expand complete source: approx_t.v</summary>

```verilog
// Approx-T proposed_base bit-exact six-bit TEP correction.
module approx_t #(parameter WIDTH=8) (
    input [WIDTH-2:0] x, y,
    
    output [2*WIDTH-1:0] f
);
    localparam integer SHIFT = WIDTH - 7;
    localparam integer OUT_SHIFT = WIDTH - 13;
    localparam integer RW = WIDTH + 1;

    wire [5:0] qx, qy;
    wire negative_x = ~x[WIDTH-2];
    wire negative_y = ~y[WIDTH-2];
    generate
        if (SHIFT > 0) begin : rounded_distance
            // Round |x - midpoint| without a WIDTH-bit absolute value.
            // For negative distances the tie rounds away from zero:
            // q = ~upper + (low <= half); positive: q = upper + guard.
            wire sticky_x, sticky_y;
            if (SHIFT > 1) begin : sticky
                assign sticky_x = |x[SHIFT-2:0];
                assign sticky_y = |y[SHIFT-2:0];
            end else begin : no_sticky
                assign sticky_x = 1'b0;
                assign sticky_y = 1'b0;
            end
            wire round_x = negative_x ? (~x[SHIFT-1] | ~sticky_x) : x[SHIFT-1];
            wire round_y = negative_y ? (~y[SHIFT-1] | ~sticky_y) : y[SHIFT-1];
            assign qx = {1'b0, (x[WIDTH-3:SHIFT] ^ {5{negative_x}})} + round_x;
            assign qy = {1'b0, (y[WIDTH-3:SHIFT] ^ {5{negative_y}})} + round_y;
        end else begin : legacy_small_width
            // Preserve the original shift/truncation semantics for WIDTH=6,7.
            wire signed [WIDTH-1:0] dx = $signed({1'b0,x}) - $signed({2'b01,{(WIDTH-2){1'b0}}});
            wire signed [WIDTH-1:0] dy = $signed({1'b0,y}) - $signed({2'b01,{(WIDTH-2){1'b0}}});
            wire [WIDTH-2:0] ax = dx[WIDTH-1] ? -dx[WIDTH-2:0] : dx[WIDTH-2:0];
            wire [WIDTH-2:0] ay = dy[WIDTH-1] ? -dy[WIDTH-2:0] : dy[WIDTH-2:0];
            assign qx = ax >> SHIFT;
            assign qy = ay >> SHIFT;
        end
    endgenerate

    // Rounded magnitudes are in [0,32]. When bit 5 is set, bits 4:0
    // are zero. A 5x5 product plus disjoint endpoint terms is exact;
    // OR combines these terms without another carry-propagating adder.
    (* use_dsp = "no" *) wire [9:0] small_product = qx[4:0] * qy[4:0];
    wire [11:0] product = {2'b00,small_product}
        | ({1'b0, (qy & {6{qx[5]}}), 5'b0})
        | ({2'b00, (qx[4:0] & {5{qy[5]}}), 5'b0});
    wire [RW-1:0] product_extended = product;
    wire [RW-1:0] magnitude;
    generate
        if (OUT_SHIFT >= 0) begin : scale_left
            assign magnitude = product_extended << OUT_SHIFT;
        end else begin : scale_right
            // Shift before narrowing: low WIDTH must retain all product bits.
            assign magnitude = product >> (-OUT_SHIFT);
        end
    endgenerate

    // S = x+y. Original base = S + floor(S/2) + 3*2^(WIDTH-3).
    wire [WIDTH-1:0] sum_xy = {1'b0,x} + {1'b0,y};
    localparam [RW-1:0] BASE_OFFSET = 3 << (WIDTH-3);
    wire [RW-1:0] base = {1'b0,sum_xy} + (sum_xy >> 1) + BASE_OFFSET;
    wire subtract_bias = negative_x ^ negative_y;
    wire [RW-1:0] signed_magnitude = magnitude ^ {RW{subtract_bias}};

    // Compress the three final operands before the only carry-propagating
    // addition. This is a bit-exact 3:2 carry-save adder:
    // base + signed_magnitude + subtract_bias = csa_sum + (csa_carry << 1).
    // Unlike the chained '+' expression, both CSA outputs are generated in
    // parallel, removing one serial carry chain from the correction path.
    wire [RW-1:0] subtract_bias_word = {{(RW-1){1'b0}}, subtract_bias};
    wire [RW-1:0] csa_sum = base ^ signed_magnitude ^ subtract_bias_word;
    wire [RW-1:0] csa_carry = (base & signed_magnitude)
                            | (base & subtract_bias_word)
                            | (signed_magnitude & subtract_bias_word);
    wire [RW-1:0] result = csa_sum + {csa_carry[RW-2:0], 1'b0};
    // The corrected value is nonnegative and fits WIDTH+1 bits.
    assign f = {{(WIDTH-1){1'b0}},result};
endmodule
```

</details>

## `RTL_proposed_Approx_t/fixed_point_mul.v`

<details>
<summary>Expand complete source: fixed_point_mul.v</summary>

```verilog
//Author: Y
//Date: 2024/5/29
//Description: fixed integer multiplication
//Note:        1. This module performs FIXED INTEGER MULTIPLICATION.

module fixed_point_mul
#(parameter WIDTH = 8,          //Default WIDTH = 8
  parameter DEC_POINT_POS = 4) 
(
    input signed [WIDTH-1:0]A,
    input signed [WIDTH-1:0]B,
    
    
    
    output signed [2*WIDTH-1:0]R
 );
    
    wire  sign_R;
    assign sign_R = A[WIDTH-1] ^ B[WIDTH-1];
    
    wire [WIDTH-1:0]mag_A, mag_B;
    
    assign mag_A = A[WIDTH-1]? ~A[WIDTH-1:0]+1 : A[WIDTH-1:0];
    assign mag_B = B[WIDTH-1]? ~B[WIDTH-1:0]+1 : B[WIDTH-1:0];
    
    wire [WIDTH*2-1:0] mag_R;
    unsigned_int_mul m_unsigned_int_mul(.A(mag_A),.B(mag_B),.R(mag_R));
    //assign mag_R = {1'b0,mag_A} * {1'b0,mag_B};  //for test
        
    wire signed [2*WIDTH-1:0] R0;
    assign R0 = sign_R ? (~(mag_R) + 1'b1) : {mag_R};
    assign R = R0 >>> DEC_POINT_POS;
    
endmodule
```

</details>

## `RTL_proposed_Approx_t/floating_point_mul.v`

<details>
<summary>Expand complete source: floating_point_mul.v</summary>

```verilog
//Author: Y
//Date: 2024/5/29
//Description: floating point multiplication
//Note:        This module performs FLOATING POINT MULTIPLICATION.

module floating_point_mul(
    input [31:0] A,
    input [31:0] B,
    
    
    
    output [31:0] R
);
    
    wire [1 : 0] shift;
    wire [47 : 0] mantissa_out_temp0;
    wire [22 : 0] mantissa_out_temp;
    wire [7 : 0] exp_out_temp;
    wire sign_a, sign_b, sign_r;
    assign sign_a = A[31];
    assign sign_b = B[31];
    assign sign_r = sign_a ^ sign_b;

    wire [9:0] exp_overflow;
    wire [7:0] exp_a, exp_b;
    assign exp_a = A[30:23];
    assign exp_b = B[30:23];
    assign exp_overflow = {2'b0,exp_a} + {2'b0,exp_b} + {8'b11100000, shift[1], shift[0] && ~shift[1]};

    wire [22:0] mantissa_a;
    wire [22:0] mantissa_b;
    assign mantissa_a = A[22:0];
    assign mantissa_b = B[22:0];
    
    approx_t #(
        .WIDTH(24)
    ) m_approx_t (
        .x(mantissa_a),
        .y(mantissa_b),
        
        .f(mantissa_out_temp0)
    );
    
    assign shift = mantissa_out_temp0[24:23];
    assign mantissa_out_temp = shift[1]? mantissa_out_temp0[23:1] : mantissa_out_temp0[22:0];
    
    wire overflow;
    assign overflow = (~exp_overflow[9] && exp_overflow[8]) || (~exp_overflow[9] && ~exp_overflow[8] && (& exp_overflow[7:0]));
    wire underflow;
    assign underflow = exp_overflow[9] && exp_overflow[8];

    wire [22:0] mantissa_r;
    wire [7:0] exp_r;
    assign mantissa_r = overflow ?  23'h7fffff:(underflow ? 23'd0 : mantissa_out_temp) ;
    assign exp_r = overflow ? 8'hfe : (underflow? 8'h01 : exp_overflow[7:0]);

    assign R = {sign_r,exp_r, mantissa_r};
endmodule
```

</details>

## `RTL_proposed_Approx_t/fp8_e4m3_mul.v`

<details>
<summary>Expand complete source: fp8_e4m3_mul.v</summary>

```verilog
//Author: Nipun (extended from Y's FP32 design)
//Date: 2025/07/10
//Description: FP8 E4M3 floating point multiplication using approx_t
//Note:        This module performs FP8 E4M3 FLOATING POINT MULTIPLICATION.
//             Format: 1 sign + 4 exponent + 3 mantissa, bias=7
//             Uses approx_t with WIDTH=8 (3-bit mantissa zero-padded to 7 bits)
//             to enable all 6 approximation levels.

module fp8_e4m3_mul(
    input [7:0] A,
    input [7:0] B,
    
    
    
    output [7:0] R
);
    
    // ---- Sign ----
    wire sign_a, sign_b, sign_r;
    assign sign_a = A[7];
    assign sign_b = B[7];
    assign sign_r = sign_a ^ sign_b;

    // ---- Exponent (4-bit, bias=7) ----
    wire [3:0] exp_a, exp_b;
    assign exp_a = A[6:3];
    assign exp_b = B[6:3];

    // ---- Mantissa (3-bit) ----
    wire [2:0] mantissa_a, mantissa_b;
    assign mantissa_a = A[2:0];
    assign mantissa_b = B[2:0];

    // ---- Special value detection ----
    // E4M3: Zero when exp=0 and mantissa=0
    wire a_is_zero = (exp_a == 4'd0) && (mantissa_a == 3'd0);
    wire b_is_zero = (exp_b == 4'd0) && (mantissa_b == 3'd0);
    // E4M3: NaN when exp=1111 and mantissa=111
    wire a_is_nan  = (exp_a == 4'hF) && (mantissa_a == 3'b111);
    wire b_is_nan  = (exp_b == 4'hF) && (mantissa_b == 3'b111);
    wire either_nan  = a_is_nan | b_is_nan;
    wire either_zero = a_is_zero | b_is_zero;

    // ---- Pad 3-bit mantissa to 7-bit for WIDTH=8 approx_t ----
    // This preserves the [1,2) structure: {1, mantissa, 0000} inside approx_t
    wire [6:0] mantissa_a_padded;
    wire [6:0] mantissa_b_padded;
    assign mantissa_a_padded = {mantissa_a, 4'b0000};
    assign mantissa_b_padded = {mantissa_b, 4'b0000};

    // ---- Approximate mantissa multiplication ----
    wire [15:0] mantissa_out_raw;  // 2*WIDTH=16 bits output

    approx_t #(
        .WIDTH(8)
    ) m_approx_t (
        .x(mantissa_a_padded),
        .y(mantissa_b_padded),
        
        .f(mantissa_out_raw)
    );

    // ---- Normalization ----
    // For WIDTH=8: bits [8:7] indicate the integer part of the product
    // shift[1]=1 means product >= 2.0, need right-shift and exponent +1
    wire [1:0] shift;
    assign shift = mantissa_out_raw[8:7];

    // Extract 7-bit mantissa, then take top 3 for FP8 E4M3
    wire [6:0] mantissa_full;
    assign mantissa_full = shift[1] ? mantissa_out_raw[7:1] : mantissa_out_raw[6:0];

    // Take top 3 bits as the FP8 mantissa result
    wire [2:0] mantissa_r_raw;
    assign mantissa_r_raw = mantissa_full[6:4];

    // ---- Exponent computation ----
    // exp_r = exp_a + exp_b - bias + normalization
    // Using wider arithmetic to detect overflow/underflow
    // Same structure as FP32 wrapper: exp_a + exp_b + bias_correction
    // For bias=7: correction = -8 + shift (where -8 = ~7 in offset form)
    // shift[1]=1: product>=2, exponent +1; shift[0]&&~shift[1]: product in [1,2)
    wire [5:0] exp_sum;
    assign exp_sum = {2'b0, exp_a} + {2'b0, exp_b} 
                   + {4'b1111, shift[1], shift[0] && ~shift[1]};
    // 4'b1111 in 6-bit context: {4'b1111, x, y} = 6'b1111xy
    // 6'b111100 = 60 = -4 mod 64... 
    // Actually let me compute: for bias=7, we need exp_a+exp_b-7+norm
    // -7 in 6-bit two's complement = 64-7 = 57 = 6'b111001
    // With shift: -7 + shift[1] for normalization
    // Let me use a cleaner formulation:

    wire [5:0] exp_adjusted;
    assign exp_adjusted = {2'b0, exp_a} + {2'b0, exp_b} - 6'd7 + {5'b0, shift[1]};

    // ---- Overflow / Underflow detection ----
    // E4M3: valid exponent range is 1-14 (0=subnormal/zero, 15=NaN)
    wire overflow;
    assign overflow = (~exp_adjusted[5] && (exp_adjusted[4:0] >= 5'd15));
    wire underflow;
    assign underflow = exp_adjusted[5];  // negative exponent sum

    // ---- Final result assembly ----
    wire [2:0] mantissa_r;
    wire [3:0] exp_r;
    
    // Overflow: saturate to max E4M3 value (exp=1110, mantissa=111 = 448)
    assign mantissa_r = overflow ? 3'b111 : (underflow ? 3'b000 : mantissa_r_raw);
    assign exp_r      = overflow ? 4'b1110 : (underflow ? 4'b0000 : exp_adjusted[3:0]);

    // Handle special cases: NaN, zero, normal
    assign R = either_nan  ? 8'b0_1111_111 :    // NaN
               either_zero ? {sign_r, 7'b0} :   // Zero
               {sign_r, exp_r, mantissa_r};      // Normal result

endmodule
```

</details>

## `RTL_proposed_Approx_t/leading_one_detector.v`

<details>
<summary>Expand complete source: leading_one_detector.v</summary>

```verilog
//Author: Y
//Date: 2024/5/29
//Description: Return the highest one's position in a string of binary bits

module leading_one_detector
#(parameter WIDTH=8) //Default WIDTH = 8
(
    input [WIDTH-1:0]num,
    output [$clog2(WIDTH)-1:0] position
);
    integer i;
    reg [$clog2(WIDTH)-1:0] reg_position;
    reg find;
    always @(*) begin
        reg_position = 0;
        find = 0;
        for (i = 1; i <= WIDTH; i = i + 1) begin
            if (num[WIDTH-i]&~find) begin
                reg_position = WIDTH-i;        
                find = 1'b1;
            end
        end
    end
 
    assign position = reg_position;
endmodule
```

</details>

## `RTL_proposed_Approx_t/signed_int_mul.v`

<details>
<summary>Expand complete source: signed_int_mul.v</summary>

```verilog
//Author: Y
//Date: 2024/5/29
//Description: signed integer multiplication
//Note:        1. This module performs SIGNED INTEGER MULTIPLICATION.

module signed_int_mul
#(parameter WIDTH=8) //Default WIDTH = 8
(
    input signed [WIDTH-1:0]A,
    input signed [WIDTH-1:0]B,
    
    
    
    output signed [2*WIDTH-1:0]R
 );
    wire  sign_R;
    assign sign_R = A[WIDTH-1] ^ B[WIDTH-1];
    
    wire [WIDTH-1:0]mag_A, mag_B;
    
    assign mag_A = A[WIDTH-1]? (~A[WIDTH-1:0]+1'b1) : A[WIDTH-2:0];
    assign mag_B = B[WIDTH-1]? (~B[WIDTH-1:0]+1'b1) : B[WIDTH-2:0];
    
    wire [WIDTH*2-1:0] mag_R;
    unsigned_int_mul m_unsigned_int_mul(.A(mag_A),.B(mag_B),.R(mag_R));
    //assign mag_R = {1'b0,mag_A} * {1'b0,mag_B};  //for test
    
    assign R = (sign_R) ? (~mag_R + 1'b1) : mag_R;
    
endmodule
```

</details>

## `RTL_proposed_Approx_t/unsigned_int_mul.v`

<details>
<summary>Expand complete source: unsigned_int_mul.v</summary>

```verilog
//Author: Y
//Date: 2024/5/29
//Description: unsigned integer multiplication
//Note:        1. This module performs UNSIGNED INTEGER MULTIPLICATION.
//             2. Signed integer or fixed point multiplication 
//                are constructed based on this module.

module unsigned_int_mul
#(parameter WIDTH=8) //Default WIDTH = 8
(
    input [WIDTH-1:0]A,
    input [WIDTH-1:0]B,
    
    
    
    output [2*WIDTH-1:0]R
 );
    //LEADING ONE DETECTOR
    wire [$clog2(WIDTH)-1:0] a_ho_pos,b_ho_pos; // a/b highest one position
    wire [$clog2(WIDTH):0]   ab_ho_pos;
    leading_one_detector #(WIDTH) lod_a(.num(A),.position(a_ho_pos));
    leading_one_detector #(WIDTH) lod_b(.num(B),.position(b_ho_pos));
    assign ab_ho_pos = a_ho_pos + b_ho_pos;
    
    //SHIFTER
    wire [WIDTH-2:0] w_A,w_B;
    assign w_A = A << ~a_ho_pos;    // Shift left to let leading one disappear at the most significant bit (MSB)
    assign w_B = B << ~b_ho_pos;    // Shift left to let leading one disappear at the most significant bit (MSB)
    
    //APPROX-T
    wire [WIDTH*2-1:0] f;
    approx_t #(WIDTH) m_approx_t(.x(w_A),.y(w_B),.f(f));
    
    //Final Shifter
    assign R = ((|A)&(|B))?
                           (ab_ho_pos[$clog2(WIDTH)] ? ({f,1'b0}<<ab_ho_pos[$clog2(WIDTH)-1:0]) 
                                                     : (     f >>~ab_ho_pos[$clog2(WIDTH)-1:0]))
                          :16'b0;
endmodule
```

</details>

## `RTL_proposed_Approx_t_Parallel_four_regions/approx_t.v`

<details>
<summary>Expand complete source: approx_t.v</summary>

```verilog
// Region-adaptive Taylor correction, qualified at WIDTH=8 and WIDTH=24.
// WIDTH=24 refines distances about lower centers; WIDTH=8 already computes the
// exact truncated normalized product and keeps the established datapath.
// Other widths keep the previous implementation until separately qualified.
module approx_t #(parameter WIDTH=8) (
 input [WIDTH-2:0] x,y, 
 output [2*WIDTH-1:0] f
);
 generate if (WIDTH != 24) begin : precision_preserved
  approx_t_previous_precision #(WIDTH) core(x,y,f);
 end else begin : adaptive_large
  approx_t_region_adaptive #(WIDTH) core(x,y,f);
 end endgenerate
endmodule

// Local correction profile (fine step S/256, coarse step S/128):
// region 00: fine/fine; 01: fine/coarse; 10: coarse/fine; 11: coarse/coarse.
// f0 stays cy*X+cx*Y-cx*cy in every region. No region has a fitted offset.
module approx_t_region_adaptive #(parameter WIDTH=24) (
 input [WIDTH-2:0] x,y, output [2*WIDTH-1:0] f
);
 localparam integer SHIFT=WIDTH-9;
 localparam integer GUARD=(WIDTH<15)?17-WIDTH:2;
 localparam integer IW=WIDTH+1+GUARD;
 localparam integer CS=WIDTH-17+GUARD;
 wire rx=x[WIDTH-2], ry=y[WIDTH-2];
 wire [WIDTH-3:0] u=x[WIDTH-3:0],v=y[WIDTH-3:0];
 wire nx=~u[WIDTH-3],ny=~v[WIDTH-3];
 wire [6:0] fx,fy;
 wire [5:0] cx,cy;
 generate if(SHIFT==0) begin : fine_integer
  assign fx=nx?({1'b0,~u[5:0]}+7'd1):{1'b0,u[5:0]};
  assign fy=ny?({1'b0,~v[5:0]}+7'd1):{1'b0,v[5:0]};
 end else begin : fine_rounded
  wire sx,sy;
  if(SHIFT>1) begin : sticky
   assign sx=|u[SHIFT-2:0]; assign sy=|v[SHIFT-2:0];
  end else begin
   assign sx=0; assign sy=0;
  end
  wire ax=nx?(~u[SHIFT-1]|~sx):u[SHIFT-1];
  wire ay=ny?(~v[SHIFT-1]|~sy):v[SHIFT-1];
  assign fx={1'b0,(u[WIDTH-4:SHIFT]^{6{nx}})}+ax;
  assign fy={1'b0,(v[WIDTH-4:SHIFT]^{6{ny}})}+ay;
 end endgenerate
 wire coarse_sx,coarse_sy;
 generate if(SHIFT>0) begin
 assign coarse_sx=|u[SHIFT-1:0]; assign coarse_sy=|v[SHIFT-1:0];
 end else begin
 assign coarse_sx=0; assign coarse_sy=0;
 end endgenerate
 // Coarse rounding uses a step twice the fine step.
 wire bx=nx?(~u[SHIFT]|~coarse_sx):u[SHIFT];
 wire by=ny?(~v[SHIFT]|~coarse_sy):v[SHIFT];
 assign cx={1'b0,(u[WIDTH-4:SHIFT+1]^{5{nx}})}+bx;
 assign cy={1'b0,(v[WIDTH-4:SHIFT+1]^{5{ny}})}+by;
 // Express both quantizers in fine-step units. Coarse results are doubled,
 // so one product and one rescaling serve all four region functions.
 wire [6:0] qx=rx?{cx,1'b0}:fx;
 wire [6:0] qy=ry?{cy,1'b0}:fy;
 // A 6x6 low-part product plus endpoint shifts replaces the previous 5x5.
 // Total mapped cost is kept below the previous core by the fused CSA base.
 (* use_dsp="no" *) wire [11:0] small_product=qx[5:0]*qy[5:0];
 wire [13:0] product={2'b0,small_product}
  | {1'b0,(qy&{7{qx[6]}}),6'b0}
  | {2'b0,(qx[5:0]&{6{qy[6]}}),6'b0};
 wire [IW-1:0] pe=product;
 wire [IW-1:0] magnitude=pe<<CS;
 wire sub=nx^ny;
 wire [IW-1:0] correction=magnitude^{IW{sub}};
 wire [IW-1:0] ue=u,ve=v;
 wire [IW-1:0] uv=ue+ve;
 // Selected Taylor base = 5*(u+v)/4 + ry*u/2 + rx*v/2 + k*S/16,
 // k=15,23,23,35. All terms and compensation enter one carry-save tree.
 wire [IW-1:0] t0=uv<<GUARD;
 wire [IW-1:0] t1=uv<<(GUARD-2);
 wire [IW-1:0] t2=ry?(ue<<(GUARD-1)):0;
 wire [IW-1:0] t3=rx?(ve<<(GUARD-1)):0;
 wire [5:0] k=rx?(ry?6'd35:6'd23):(ry?6'd23:6'd15);
 wire [IW-1:0] ke=k;
 wire [IW-1:0] offset=(ke<<(WIDTH-5+GUARD)) | sub;
 // The offset is aligned above bit zero; OR inserts the subtraction carry.
 // Six operands: combine the selected Taylor terms and compensation with
 // a shared carry-save tree, followed by exactly one carry-propagating adder.
 wire [IW-1:0] a0=t0^t1^t2;
 wire [IW-1:0] a1=((t0&t1)|(t0&t2)|(t1&t2))<<1;
 wire [IW-1:0] b0=t3^offset^correction;
 wire [IW-1:0] b1=((t3&offset)|(t3&correction)|(offset&correction))<<1;
 wire [IW-1:0] c0=a0^a1^b0;
 wire [IW-1:0] c1=((a0&a1)|(a0&b0)|(a1&b0))<<1;
 wire [IW-1:0] d0=c0^c1^b1;
 wire [IW-1:0] d1=((c0&c1)|(c0&b1)|(c1&b1))<<1;
 wire [IW-1:0] result=d0+d1;
 assign f={{(WIDTH-1){1'b0}},result[IW-1:GUARD]};
endmodule

// Four TEPs: (1.25,1.25), (1.25,1.75), (1.75,1.25), (1.75,1.75).
// x,y are fractional integers with scale S=2^(WIDTH-1).
// Four Taylor bases run in parallel. Local distances, correction product and
// final addition are identical across lanes and are computed only once.
module approx_t_previous_precision #(parameter WIDTH=8) (
    input [WIDTH-2:0] x, y,
    
    output [2*WIDTH-1:0] f
);
    localparam integer SHIFT = WIDTH - 8; // step S/128; local q in [0,32]
    localparam integer GUARD = (WIDTH < 13) ? (15-WIDTH) : 2;
    localparam integer IW = WIDTH + 1 + GUARD;
    localparam integer BW = WIDTH + 3; // Taylor bases in quarter-output units
    localparam integer CORR_SHIFT = WIDTH - 15 + GUARD;
    initial begin
        if (WIDTH < 8) $fatal(1,"Four-region Approx-T requires WIDTH >= 8");
    end

    wire [WIDTH-3:0] u = x[WIDTH-3:0];
    wire [WIDTH-3:0] v = y[WIDTH-3:0];
    wire negative_x = ~u[WIDTH-3];
    wire negative_y = ~v[WIDTH-3];
    wire [5:0] qx, qy;
    generate
        if (SHIFT == 0) begin : integer_distance
            // WIDTH=8: distances are exact integers; no rounding is needed.
            assign qx = negative_x ? ({1'b0,~u[4:0]} + 6'd1) : {1'b0,u[4:0]};
            assign qy = negative_y ? ({1'b0,~v[4:0]} + 6'd1) : {1'b0,v[4:0]};
        end else begin : rounded_distance
            wire sticky_x, sticky_y;
            if (SHIFT > 1) begin : sticky
                assign sticky_x = |u[SHIFT-2:0];
                assign sticky_y = |v[SHIFT-2:0];
            end else begin : no_sticky
                assign sticky_x = 1'b0;
                assign sticky_y = 1'b0;
            end
            wire round_x = negative_x ? (~u[SHIFT-1] | ~sticky_x) : u[SHIFT-1];
            wire round_y = negative_y ? (~v[SHIFT-1] | ~sticky_y) : v[SHIFT-1];
            assign qx = {1'b0,(u[WIDTH-4:SHIFT] ^ {5{negative_x}})} + round_x;
            assign qy = {1'b0,(v[WIDTH-4:SHIFT] ^ {5{negative_y}})} + round_y;
        end
    endgenerate

    // Same 5x5 multiplier and disjoint endpoint terms as the single-TEP core.
    // q=32 has zero lower bits, so endpoint products are shifts, not 6x6 multiplies.
    (* use_dsp = "no" *) wire [9:0] small_product = qx[4:0] * qy[4:0];
    wire [11:0] product = {2'b00,small_product}
        | {1'b0,(qy & {6{qx[5]}}),5'b0}
        | {2'b00,(qx[4:0] & {5{qy[5]}}),5'b0};
    wire [IW-1:0] product_extended = product;
    wire [IW-1:0] magnitude = product_extended << CORR_SHIFT;

    // For local u,v in [0,S/2), the four bases share:
    // base00 = 5*(u+v)/4 + 15*S/16
    // base01 = base00 + u/2 + S/2
    // base10 = base00 + v/2 + S/2
    // base11 = base00 + (u+v)/2 + 5*S/4.
    // Retain exact quarter bits; do not truncate each term separately.
    wire [BW-1:0] u_ext = u;
    wire [BW-1:0] v_ext = v;
    wire [BW-1:0] sum_uv = u_ext + v_ext;
    localparam [BW-1:0] OFFSET00 = 15 << (WIDTH-3);
    localparam [BW-1:0] OFFSET_HALF = 1 << WIDTH;
    localparam [BW-1:0] OFFSET_BOTH = 5 << (WIDTH-1);
    wire [BW-1:0] base4 [0:3];
    assign base4[0] = (sum_uv << 2) + sum_uv + OFFSET00;
    assign base4[1] = base4[0] + (u_ext << 1) + OFFSET_HALF;
    assign base4[2] = base4[0] + (v_ext << 1) + OFFSET_HALF;
    assign base4[3] = base4[0] + (sum_uv << 1) + OFFSET_BOTH;
    wire [BW-1:0] selected_base4 = base4[{x[WIDTH-2],y[WIDTH-2]}];
    wire [IW-1:0] base_extended = selected_base4;
    wire [IW-1:0] base = base_extended << (GUARD-2);

    // Preserve fractional base and signed correction through one shared CSA
    // and carry-propagating adder. Floor only once at the final output.
    wire subtract_bias = negative_x ^ negative_y;
    wire [IW-1:0] signed_magnitude = magnitude ^ {IW{subtract_bias}};
    wire [IW-1:0] subtract_word = {{(IW-1){1'b0}},subtract_bias};
    wire [IW-1:0] csa_sum = base ^ signed_magnitude ^ subtract_word;
    wire [IW-1:0] csa_carry = (base & signed_magnitude)
                           | (base & subtract_word)
                           | (signed_magnitude & subtract_word);
    wire [IW-1:0] result = csa_sum + {csa_carry[IW-2:0],1'b0};
    assign f = {{(WIDTH-1){1'b0}},result[IW-1:GUARD]};
endmodule
```

</details>

## `RTL_proposed_Approx_t_Parallel_four_regions/approx_t_guarded.v`

<details>
<summary>Expand complete source: approx_t_guarded.v</summary>

```verilog

// Guard-preserving interface for format wrappers. The public approx_t core
// in approx_t.v retains its established ports, parameter and default precision.
// This companion returns floor(2^(WIDTH-1+OUTPUT_FRAC) * normalized_product).
// The extra fraction bits are consumed by final format conversion, not dropped early.
// Region-adaptive Taylor correction, qualified at WIDTH=8 and WIDTH=24.
// WIDTH=24 refines distances about lower centers; WIDTH=8 already computes the
// exact truncated normalized product and keeps the established datapath.
// Other widths keep the previous implementation until separately qualified.
module approx_t_guarded #(parameter WIDTH=8, parameter OUTPUT_FRAC=0) (
 input [WIDTH-2:0] x,y, 
 output [2*WIDTH-1:0] f
);
 initial begin
  if(OUTPUT_FRAC<0 || OUTPUT_FRAC>WIDTH-1)
   $fatal(1,"OUTPUT_FRAC must be in [0,WIDTH-1]");
 end
 generate if (WIDTH != 24) begin : precision_preserved
  approx_t_previous_precision_guarded #(WIDTH,OUTPUT_FRAC) core(x,y,f);
 end else begin : adaptive_large
  approx_t_region_adaptive_guarded #(WIDTH,OUTPUT_FRAC) core(x,y,f);
 end endgenerate
endmodule

// Local correction profile (fine step S/256, coarse step S/128):
// region 00: fine/fine; 01: fine/coarse; 10: coarse/fine; 11: coarse/coarse.
// f0 stays cy*X+cx*Y-cx*cy in every region. No region has a fitted offset.
module approx_t_region_adaptive_guarded #(parameter WIDTH=24, parameter OUTPUT_FRAC=0) (
 input [WIDTH-2:0] x,y, output [2*WIDTH-1:0] f
);
 localparam integer SHIFT=WIDTH-9;
 localparam integer MIN_GUARD=(WIDTH<15)?17-WIDTH:2;
 localparam integer GUARD=(OUTPUT_FRAC>MIN_GUARD)?OUTPUT_FRAC:MIN_GUARD;
 localparam integer IW=WIDTH+1+GUARD;
 localparam integer CS=WIDTH-17+GUARD;
 wire rx=x[WIDTH-2], ry=y[WIDTH-2];
 wire [WIDTH-3:0] u=x[WIDTH-3:0],v=y[WIDTH-3:0];
 wire nx=~u[WIDTH-3],ny=~v[WIDTH-3];
 wire [6:0] fx,fy;
 wire [5:0] cx,cy;
 generate if(SHIFT==0) begin : fine_integer
  assign fx=nx?({1'b0,~u[5:0]}+7'd1):{1'b0,u[5:0]};
  assign fy=ny?({1'b0,~v[5:0]}+7'd1):{1'b0,v[5:0]};
 end else begin : fine_rounded
  wire sx,sy;
  if(SHIFT>1) begin : sticky
   assign sx=|u[SHIFT-2:0]; assign sy=|v[SHIFT-2:0];
  end else begin
   assign sx=0; assign sy=0;
  end
  wire ax=nx?(~u[SHIFT-1]|~sx):u[SHIFT-1];
  wire ay=ny?(~v[SHIFT-1]|~sy):v[SHIFT-1];
  assign fx={1'b0,(u[WIDTH-4:SHIFT]^{6{nx}})}+ax;
  assign fy={1'b0,(v[WIDTH-4:SHIFT]^{6{ny}})}+ay;
 end endgenerate
 wire coarse_sx,coarse_sy;
 generate if(SHIFT>0) begin
 assign coarse_sx=|u[SHIFT-1:0]; assign coarse_sy=|v[SHIFT-1:0];
 end else begin
 assign coarse_sx=0; assign coarse_sy=0;
 end endgenerate
 // Coarse rounding uses a step twice the fine step.
 wire bx=nx?(~u[SHIFT]|~coarse_sx):u[SHIFT];
 wire by=ny?(~v[SHIFT]|~coarse_sy):v[SHIFT];
 assign cx={1'b0,(u[WIDTH-4:SHIFT+1]^{5{nx}})}+bx;
 assign cy={1'b0,(v[WIDTH-4:SHIFT+1]^{5{ny}})}+by;
 // Express both quantizers in fine-step units. Coarse results are doubled,
 // so one product and one rescaling serve all four region functions.
 wire [6:0] qx=rx?{cx,1'b0}:fx;
 wire [6:0] qy=ry?{cy,1'b0}:fy;
 // A 6x6 low-part product plus endpoint shifts replaces the previous 5x5.
 // Total mapped cost is kept below the previous core by the fused CSA base.
 (* use_dsp="no" *) wire [11:0] small_product=qx[5:0]*qy[5:0];
 wire [13:0] product={2'b0,small_product}
  | {1'b0,(qy&{7{qx[6]}}),6'b0}
  | {2'b0,(qx[5:0]&{6{qy[6]}}),6'b0};
 wire [IW-1:0] pe=product;
 wire [IW-1:0] magnitude=pe<<CS;
 wire sub=nx^ny;
 wire [IW-1:0] correction=magnitude^{IW{sub}};
 wire [IW-1:0] ue=u,ve=v;
 wire [IW-1:0] uv=ue+ve;
 // Selected Taylor base = 5*(u+v)/4 + ry*u/2 + rx*v/2 + k*S/16,
 // k=15,23,23,35. All terms and compensation enter one carry-save tree.
 wire [IW-1:0] t0=uv<<GUARD;
 wire [IW-1:0] t1=uv<<(GUARD-2);
 wire [IW-1:0] t2=ry?(ue<<(GUARD-1)):0;
 wire [IW-1:0] t3=rx?(ve<<(GUARD-1)):0;
 wire [5:0] k=rx?(ry?6'd35:6'd23):(ry?6'd23:6'd15);
 wire [IW-1:0] ke=k;
 wire [IW-1:0] offset=(ke<<(WIDTH-5+GUARD)) | sub;
 // The offset is aligned above bit zero; OR inserts the subtraction carry.
 // Six operands: combine the selected Taylor terms and compensation with
 // a shared carry-save tree, followed by exactly one carry-propagating adder.
 wire [IW-1:0] a0=t0^t1^t2;
 wire [IW-1:0] a1=((t0&t1)|(t0&t2)|(t1&t2))<<1;
 wire [IW-1:0] b0=t3^offset^correction;
 wire [IW-1:0] b1=((t3&offset)|(t3&correction)|(offset&correction))<<1;
 wire [IW-1:0] c0=a0^a1^b0;
 wire [IW-1:0] c1=((a0&a1)|(a0&b0)|(a1&b0))<<1;
 wire [IW-1:0] d0=c0^c1^b1;
 wire [IW-1:0] d1=((c0&c1)|(c0&b1)|(c1&b1))<<1;
 wire [IW-1:0] result=d0+d1;
 assign f=result >> (GUARD-OUTPUT_FRAC);
endmodule

// Four TEPs: (1.25,1.25), (1.25,1.75), (1.75,1.25), (1.75,1.75).
// x,y are fractional integers with scale S=2^(WIDTH-1).
// Four Taylor bases run in parallel. Local distances, correction product and
// final addition are identical across lanes and are computed only once.
module approx_t_previous_precision_guarded #(parameter WIDTH=8, parameter OUTPUT_FRAC=0) (
    input [WIDTH-2:0] x, y,
    
    output [2*WIDTH-1:0] f
);
    localparam integer SHIFT = WIDTH - 8; // step S/128; local q in [0,32]
    localparam integer MIN_GUARD = (WIDTH < 13) ? (15-WIDTH) : 2;
    localparam integer GUARD = OUTPUT_FRAC > MIN_GUARD ? OUTPUT_FRAC : MIN_GUARD;
    localparam integer IW = WIDTH + 1 + GUARD;
    localparam integer BW = WIDTH + 3; // Taylor bases in quarter-output units
    localparam integer CORR_SHIFT = WIDTH - 15 + GUARD;
    initial begin
        if (WIDTH < 8) $fatal(1,"Four-region Approx-T requires WIDTH >= 8");
    end

    wire [WIDTH-3:0] u = x[WIDTH-3:0];
    wire [WIDTH-3:0] v = y[WIDTH-3:0];
    wire negative_x = ~u[WIDTH-3];
    wire negative_y = ~v[WIDTH-3];
    wire [5:0] qx, qy;
    generate
        if (SHIFT == 0) begin : integer_distance
            // WIDTH=8: distances are exact integers; no rounding is needed.
            assign qx = negative_x ? ({1'b0,~u[4:0]} + 6'd1) : {1'b0,u[4:0]};
            assign qy = negative_y ? ({1'b0,~v[4:0]} + 6'd1) : {1'b0,v[4:0]};
        end else begin : rounded_distance
            wire sticky_x, sticky_y;
            if (SHIFT > 1) begin : sticky
                assign sticky_x = |u[SHIFT-2:0];
                assign sticky_y = |v[SHIFT-2:0];
            end else begin : no_sticky
                assign sticky_x = 1'b0;
                assign sticky_y = 1'b0;
            end
            wire round_x = negative_x ? (~u[SHIFT-1] | ~sticky_x) : u[SHIFT-1];
            wire round_y = negative_y ? (~v[SHIFT-1] | ~sticky_y) : v[SHIFT-1];
            assign qx = {1'b0,(u[WIDTH-4:SHIFT] ^ {5{negative_x}})} + round_x;
            assign qy = {1'b0,(v[WIDTH-4:SHIFT] ^ {5{negative_y}})} + round_y;
        end
    endgenerate

    // Same 5x5 multiplier and disjoint endpoint terms as the single-TEP core.
    // q=32 has zero lower bits, so endpoint products are shifts, not 6x6 multiplies.
    (* use_dsp = "no" *) wire [9:0] small_product = qx[4:0] * qy[4:0];
    wire [11:0] product = {2'b00,small_product}
        | {1'b0,(qy & {6{qx[5]}}),5'b0}
        | {2'b00,(qx[4:0] & {5{qy[5]}}),5'b0};
    wire [IW-1:0] product_extended = product;
    wire [IW-1:0] magnitude = product_extended << CORR_SHIFT;

    // For local u,v in [0,S/2), the four bases share:
    // base00 = 5*(u+v)/4 + 15*S/16
    // base01 = base00 + u/2 + S/2
    // base10 = base00 + v/2 + S/2
    // base11 = base00 + (u+v)/2 + 5*S/4.
    // Retain exact quarter bits; do not truncate each term separately.
    wire [BW-1:0] u_ext = u;
    wire [BW-1:0] v_ext = v;
    wire [BW-1:0] sum_uv = u_ext + v_ext;
    localparam [BW-1:0] OFFSET00 = 15 << (WIDTH-3);
    localparam [BW-1:0] OFFSET_HALF = 1 << WIDTH;
    localparam [BW-1:0] OFFSET_BOTH = 5 << (WIDTH-1);
    wire [BW-1:0] base4 [0:3];
    assign base4[0] = (sum_uv << 2) + sum_uv + OFFSET00;
    assign base4[1] = base4[0] + (u_ext << 1) + OFFSET_HALF;
    assign base4[2] = base4[0] + (v_ext << 1) + OFFSET_HALF;
    assign base4[3] = base4[0] + (sum_uv << 1) + OFFSET_BOTH;
    wire [BW-1:0] selected_base4 = base4[{x[WIDTH-2],y[WIDTH-2]}];
    wire [IW-1:0] base_extended = selected_base4;
    wire [IW-1:0] base = base_extended << (GUARD-2);

    // Preserve fractional base and signed correction through one shared CSA
    // and carry-propagating adder. Floor only once at the final output.
    wire subtract_bias = negative_x ^ negative_y;
    wire [IW-1:0] signed_magnitude = magnitude ^ {IW{subtract_bias}};
    wire [IW-1:0] subtract_word = {{(IW-1){1'b0}},subtract_bias};
    wire [IW-1:0] csa_sum = base ^ signed_magnitude ^ subtract_word;
    wire [IW-1:0] csa_carry = (base & signed_magnitude)
                           | (base & subtract_word)
                           | (signed_magnitude & subtract_word);
    wire [IW-1:0] result = csa_sum + {csa_carry[IW-2:0],1'b0};
    assign f = result >> (GUARD-OUTPUT_FRAC);
endmodule

// Exact small-format specialization of the same four-region Taylor identity.
// Map raw A to X=1+A/2^WIDTH. TEPs 1.25/1.75 correspond to raw centers
// C/3C, C=2^(WIDTH-2). Compensation needs only a (WIDTH-2)^2 product.
// Full integer precision is retained; no leading-one/shifter path is needed.
module approx_t_integer_product #(parameter WIDTH=8)(
 input [WIDTH-1:0] A,B, output [2*WIDTH-1:0] R
);
 localparam IW=2*WIDTH+1;
 wire [WIDTH-2:0] u=A[WIDTH-2:0],v=B[WIDTH-2:0];
 wire nx=~u[WIDTH-2],ny=~v[WIDTH-2];
 wire [WIDTH-2:0] qx=nx?({1'b0,~u[WIDTH-3:0]}+1'b1):{1'b0,u[WIDTH-3:0]};
 wire [WIDTH-2:0] qy=ny?({1'b0,~v[WIDTH-3:0]}+1'b1):{1'b0,v[WIDTH-3:0]};
 (* use_dsp="no" *) wire [2*WIDTH-5:0] low=qx[WIDTH-3:0]*qy[WIDTH-3:0];
 wire [IW-1:0] xe=qx,ye=qy,le=low;
 wire [IW-1:0] magnitude=le | ((qx[WIDTH-2]?ye:0)<<(WIDTH-2))
  | ((qy[WIDTH-2]? (xe & ((1<<(WIDTH-2))-1)):0)<<(WIDTH-2));
 wire [IW-1:0] ue=u,ve=v;
 wire [IW-1:0] t0=(ue+ve)<<(WIDTH-2);
 wire [IW-1:0] t1=B[WIDTH-1]?(ue<<(WIDTH-1)):0;
 wire [IW-1:0] t2=A[WIDTH-1]?(ve<<(WIDTH-1)):0;
 localparam [IW-1:0] CENTER_SQUARED=1<<(2*WIDTH-4);
 wire subtract=nx^ny;
 wire [IW-1:0] offset=((A[WIDTH-1]&&B[WIDTH-1])?3*CENTER_SQUARED:-CENTER_SQUARED) | subtract;
 wire [IW-1:0] correction=magnitude^{IW{subtract}};
 wire [IW-1:0] s0=t0^t1^t2;
 wire [IW-1:0] c0=((t0&t1)|(t0&t2)|(t1&t2))<<1;
 wire [IW-1:0] s1=s0^c0^offset;
 wire [IW-1:0] c1=((s0&c0)|(s0&offset)|(c0&offset))<<1;
 wire [IW-1:0] s2=s1^c1^correction;
 wire [IW-1:0] c2=((s1&c1)|(s1&correction)|(c1&correction))<<1;
 wire [IW-1:0] result=s2+c2;
 assign R=result[2*WIDTH-1:0];
endmodule
```

</details>

## `RTL_proposed_Approx_t_Parallel_four_regions/fixed_point_mul.v`

<details>
<summary>Expand complete source: fixed_point_mul.v</summary>

```verilog
// Signed Q(WIDTH-DEC_POINT_POS).DEC_POINT_POS -> 2*WIDTH bits,
// retaining DEC_POINT_POS fractional bits. One final round-to-nearest-even.
module fixed_point_mul #(parameter WIDTH=8, parameter DEC_POINT_POS=4)(
 input signed [WIDTH-1:0] A,B,
 
 output signed [2*WIDTH-1:0] R
);
 wire [WIDTH-1:0] ma=A[WIDTH-1] ? (~A+1'b1) : A;
 wire [WIDTH-1:0] mb=B[WIDTH-1] ? (~B+1'b1) : B;
 wire [2*WIDTH-1:0] magnitude;
 unsigned_int_mul #(.WIDTH(WIDTH)) core(ma,mb,magnitude);
 wire [2*WIDTH-1:0] rounded;
 generate if(DEC_POINT_POS==0) begin
  assign rounded=magnitude;
 end else begin
  wire sticky;
  if(DEC_POINT_POS>1) assign sticky=|magnitude[DEC_POINT_POS-2:0];
  else assign sticky=0;
  wire inc=magnitude[DEC_POINT_POS-1] && (sticky || magnitude[DEC_POINT_POS]);
  assign rounded=(magnitude >> DEC_POINT_POS)+inc;
 end endgenerate
 assign R=(A[WIDTH-1]^B[WIDTH-1]) ? (~rounded+1'b1) : rounded;
endmodule
```

</details>

## `RTL_proposed_Approx_t_Parallel_four_regions/floating_point_mul.v`

<details>
<summary>Expand complete source: floating_point_mul.v</summary>

```verilog
module floating_point_mul(
 input [31:0] A,B, output [31:0] R
);
 four_region_float_mul #(.EB(8),.FB(23),.CW(24),.CF(2),.BIAS(127),.FINITE_ONLY(0))
 core(A,B,R);
endmodule
```

</details>

## `RTL_proposed_Approx_t_Parallel_four_regions/four_region_float_mul.v`

<details>
<summary>Expand complete source: four_region_float_mul.v</summary>

```verilog
// Shared format-correct packaging around the four-region mantissa core.
// FP32: IEEE encodings, RNE, gradual underflow. Normal finite arithmetic is
// approximate because approx_t remains the mantissa multiplier.
// FP8: E4M3FN, RNE, finite saturation to 448, canonical NaN 0x7f.
module four_region_float_mul #(
 parameter EB=8, FB=23, CW=24, CF=2, BIAS=127, FINITE_ONLY=0
)(
 input [EB+FB:0] A,B,
 
 output reg [EB+FB:0] R
);
 localparam EW=EB+2;
 localparam PW=CW+CF+1;
 localparam DROP=CW-1+CF-FB;
 localparam PAD=CW-1-FB;
 localparam SHIFTW=$clog2(PW+1);
 localparam signed [EW-1:0] MIN_E=1-BIAS;
 localparam signed [EW-1:0] MAX_E=(FINITE_ONLY ? ((1<<EB)-1) : ((1<<EB)-2))-BIAS;
 localparam [EB-1:0] EXP_MAX={EB{1'b1}};
 localparam [EB+FB:0] CANON_NAN=FINITE_ONLY ? {1'b0,{EB{1'b1}},{FB{1'b1}}}
                                                        : {1'b0,{EB{1'b1}},1'b1,{(FB-1){1'b0}}};
 wire sign_r=A[EB+FB]^B[EB+FB];
 wire [EB-1:0] ea=A[EB+FB-1:FB],eb=B[EB+FB-1:FB];
 wire [FB-1:0] fa=A[FB-1:0],fb=B[FB-1:0];
 wire nan_a=(ea==EXP_MAX) && (FINITE_ONLY ? (&fa) : (|fa));
 wire nan_b=(eb==EXP_MAX) && (FINITE_ONLY ? (&fb) : (|fb));
 wire inf_a=!FINITE_ONLY && ea==EXP_MAX && !(|fa);
 wire inf_b=!FINITE_ONLY && eb==EXP_MAX && !(|fb);
 wire zero_a=!(|ea)&&!(|fa),zero_b=!(|eb)&&!(|fb);
 wire [CW-1:0] sa={(|ea),fa,{PAD{1'b0}}};
 wire [CW-1:0] sb={(|eb),fb,{PAD{1'b0}}};
 wire [$clog2(CW)-1:0] za,zb;
 wire [CW-1:0] na,nb;
 four_region_normalize #(CW) an(sa,na,za),bn(sb,nb,zb);
 wire signed [EW-1:0] exp_a=$signed({1'b0,ea})-BIAS+((|ea)?0:1)-$signed({1'b0,za});
 wire signed [EW-1:0] exp_b=$signed({1'b0,eb})-BIAS+((|eb)?0:1)-$signed({1'b0,zb});
 wire [2*CW-1:0] core_product;
 generate if(CF==0) begin : native_precision
  approx_t #(.WIDTH(CW)) core(.x(na[CW-2:0]),.y(nb[CW-2:0]),.f(core_product));
 end else begin : guarded_precision
  approx_t_guarded #(.WIDTH(CW),.OUTPUT_FRAC(CF)) core(
   .x(na[CW-2:0]),.y(nb[CW-2:0]),.f(core_product));
 end endgenerate
 wire [PW-1:0] product=core_product[PW-1:0];
 function [PW-1:0] jam;
  input [PW-1:0] value;
  input [SHIFTW-1:0] amount;
  integer j;
  reg lost;
  reg [PW-1:0] shifted;
  begin
   lost=0;
   for(j=0;j<PW;j=j+1) if(j<amount) lost=lost|value[j];
   shifted=amount>=PW ? 0 : value>>amount;
   jam=shifted;
   jam[0]=shifted[0]|lost;
  end
 endfunction
 reg signed [EW-1:0] exponent;
 reg [PW-1:0] p;
 reg [FB+1:0] rounded;
 reg increment;
 reg [FB-1:0] fraction;
 reg [EB-1:0] encoded_exp;
 reg [SHIFTW-1:0] subshift;
 reg signed [EW-1:0] deficit;
 always @* begin
  exponent=exp_a+exp_b;
  p=product;
  if(product[PW-1]) begin p=jam(product,1);exponent=exponent+1;end
  subshift=0;
  deficit=MIN_E-exponent;
  if(exponent < MIN_E) begin
   subshift=(deficit>=PW) ? PW : deficit[SHIFTW-1:0];
   p=jam(p,subshift);
   exponent=1-BIAS;
  end
  increment=p[DROP-1] && ((|p[DROP-2:0]) || p[DROP]);
  rounded=(p>>DROP)+increment;
  if(rounded[FB+1]) begin rounded=rounded>>1;exponent=exponent+1;end
  fraction=rounded[FB-1:0];
  encoded_exp=rounded[FB] ? exponent+BIAS : 0;
  R={sign_r,encoded_exp,fraction};
  if(FINITE_ONLY) begin
   if((rounded[FB] && exponent>MAX_E) || (encoded_exp==EXP_MAX && (&fraction)))
    R={sign_r,{EB{1'b1}},{(FB-1){1'b1}},1'b0};
  end else if(rounded[FB] && exponent>MAX_E) begin
   R={sign_r,{EB{1'b1}},{FB{1'b0}}};
  end
  if(zero_a || zero_b) R={sign_r,{(EB+FB){1'b0}}};
  if(inf_a || inf_b) R={sign_r,{EB{1'b1}},{FB{1'b0}}};
  if(nan_a || nan_b || (inf_a&&zero_b) || (inf_b&&zero_a)) R=CANON_NAN;
 end
endmodule
```

</details>

## `RTL_proposed_Approx_t_Parallel_four_regions/four_region_normalize.v`

<details>
<summary>Expand complete source: four_region_normalize.v</summary>

```verilog
// Balanced leading-zero detection and normalization in one shared mux tree.
module four_region_normalize #(parameter WIDTH=24)(
 input [WIDTH-1:0] value,
 output [WIDTH-1:0] normalized,
 output [$clog2(WIDTH)-1:0] shift
);
 localparam STAGES=$clog2(WIDTH);
 localparam PAD_WIDTH=1<<STAGES;
 wire [PAD_WIDTH-1:0] data[0:STAGES];
 assign data[0]={value,{(PAD_WIDTH-WIDTH){1'b0}}};
 genvar i;
 generate for(i=0;i<STAGES;i=i+1) begin : stage
  localparam STEP=1<<(STAGES-1-i);
  wire empty=!(|data[i][PAD_WIDTH-1:PAD_WIDTH-STEP]);
  assign data[i+1]=empty?data[i]<<STEP:data[i];
  assign shift[STAGES-1-i]=empty;
 end endgenerate
 assign normalized=data[STAGES][PAD_WIDTH-1:PAD_WIDTH-WIDTH];
endmodule
```

</details>

## `RTL_proposed_Approx_t_Parallel_four_regions/fp8_e4m3_mul.v`

<details>
<summary>Expand complete source: fp8_e4m3_mul.v</summary>

```verilog
module fp8_e4m3_mul(
 input [7:0] A,B, output [7:0] R
);
 four_region_float_mul #(.EB(4),.FB(3),.CW(8),.CF(0),.BIAS(7),.FINITE_ONLY(1))
 core(A,B,R);
endmodule
```

</details>

## `RTL_proposed_Approx_t_Parallel_four_regions/leading_one_detector.v`

<details>
<summary>Expand complete source: leading_one_detector.v</summary>

```verilog
//Author: Y
//Date: 2024/5/29
//Description: Return the highest one's position in a string of binary bits

module leading_one_detector
#(parameter WIDTH=8) //Default WIDTH = 8
(
    input [WIDTH-1:0]num,
    output [$clog2(WIDTH)-1:0] position
);
    integer i;
    reg [$clog2(WIDTH)-1:0] reg_position;
    reg find;
    always @(*) begin
        reg_position = 0;
        find = 0;
        for (i = 1; i <= WIDTH; i = i + 1) begin
            if (num[WIDTH-i]&~find) begin
                reg_position = WIDTH-i;        
                find = 1'b1;
            end
        end
    end
 
    assign position = reg_position;
endmodule
```

</details>

## `RTL_proposed_Approx_t_Parallel_four_regions/signed_int_mul.v`

<details>
<summary>Expand complete source: signed_int_mul.v</summary>

```verilog
module signed_int_mul #(parameter WIDTH=8)(
 input signed [WIDTH-1:0] A,B,
 
 output signed [2*WIDTH-1:0] R
);
 wire [WIDTH-1:0] ma=A[WIDTH-1] ? (~A+1'b1) : A;
 wire [WIDTH-1:0] mb=B[WIDTH-1] ? (~B+1'b1) : B;
 wire [2*WIDTH-1:0] magnitude;
 unsigned_int_mul #(.WIDTH(WIDTH)) core(ma,mb,magnitude);
 assign R=(A[WIDTH-1]^B[WIDTH-1]) ? (~magnitude+1'b1) : magnitude;
endmodule
```

</details>

## `RTL_proposed_Approx_t_Parallel_four_regions/unsigned_int_mul.v`

<details>
<summary>Expand complete source: unsigned_int_mul.v</summary>

```verilog
// WIDTH=8 uses the full-precision four-region identity without normalize/shift-back.
// Larger widths retain fractional core bits through denormalization.
module unsigned_int_mul #(parameter WIDTH=8)(
 input [WIDTH-1:0] A,B,
 
 output [2*WIDTH-1:0] R
);
 generate if(WIDTH==8) begin : exact_small
  approx_t_integer_product #(WIDTH) core(A,B,R);
 end else begin : normalized_large
 localparam POS_BITS=$clog2(WIDTH);
 wire [POS_BITS-1:0] pa,pb;
 leading_one_detector #(WIDTH) la(A,pa),lb(B,pb);
 wire [WIDTH-1:0] na=A << ((WIDTH-1)-pa);
 wire [WIDTH-1:0] nb=B << ((WIDTH-1)-pb);
 wire [2*WIDTH-1:0] product;
 // WIDTH=8 has exact local distances and supports all seven guard bits.
 approx_t_guarded #(.WIDTH(WIDTH),.OUTPUT_FRAC(WIDTH-1)) core(
  .x(na[WIDTH-2:0]),.y(nb[WIDTH-2:0]),.f(product));
 wire [POS_BITS:0] exponent_sum={1'b0,pa}+{1'b0,pb};
 assign R=(|A)&&(|B) ? product >> (2*(WIDTH-1)-exponent_sum) : 0;
 end endgenerate
endmodule
```

</details>

## `RTL_proposed_Approx_t_Parallel_four_computation/approx_t.v`

<details>
<summary>Expand complete source: approx_t.v</summary>

```verilog
// Four independent fixed-TEP lanes. All outputs are live; no result selector.
// x/y encode the fraction of a normalized operand 1+x/2^(WIDTH-1).
module approx_t_lane #(parameter WIDTH=8, REGION=0)(
 input [WIDTH-2:0] x,y, 
 output [2*WIDTH-1:0] f
);
 approx_t_guarded #(.WIDTH(WIDTH),.REGION(REGION),.OUTPUT_FRAC(0)) core(x,y,f);
endmodule

// Independent combinational lanes: no clock, arbiter, or output mux.
module approx_t #(parameter WIDTH=8)(
 input [WIDTH-2:0] x0,y0,
 
 output [2*WIDTH-1:0] f0,
 input [WIDTH-2:0] x1,y1,
 
 output [2*WIDTH-1:0] f1,
 input [WIDTH-2:0] x2,y2,
 
 output [2*WIDTH-1:0] f2,
 input [WIDTH-2:0] x3,y3,
 
 output [2*WIDTH-1:0] f3
);
 approx_t_lane #(.REGION(0),.WIDTH(WIDTH)) lane0(.x(x0),.y(y0),.f(f0));
 approx_t_lane #(.REGION(1),.WIDTH(WIDTH)) lane1(.x(x1),.y(y1),.f(f1));
 approx_t_lane #(.REGION(2),.WIDTH(WIDTH)) lane2(.x(x2),.y(y2),.f(f2));
 approx_t_lane #(.REGION(3),.WIDTH(WIDTH)) lane3(.x(x3),.y(y3),.f(f3));
endmodule
```

</details>

## `RTL_proposed_Approx_t_Parallel_four_computation/approx_t_guarded.v`

<details>
<summary>Expand complete source: approx_t_guarded.v</summary>

```verilog
// Fixed-center Taylor identity with independently quantized signed distances.
// Width 8 uses exact distances. Width 24 keeps the established fine/coarse
// steps for each center. Wide distances make out-of-region inputs well-defined.
module approx_t_guarded #(parameter WIDTH=8, OUTPUT_FRAC=0, REGION=0)(
 input [WIDTH-2:0] x,y, 
 output [2*WIDTH-1:0] f
);
 localparam N=2*WIDTH+4;
 localparam AX=(REGION/2)?7:5, AY=(REGION%2)?7:5;
 localparam SX=(WIDTH==24)?(WIDTH-9+REGION/2):(WIDTH-8);
 localparam SY=(WIDTH==24)?(WIDTH-9+REGION%2):(WIDTH-8);
 localparam QX=WIDTH-SX, QY=WIDTH-SY;
 localparam signed [N-1:0] SCALE=({{(N-1){1'b0}},1'b1}<<(WIDTH-1));
 localparam signed [N-1:0] CX=(AX-4)*(SCALE>>2), CY=(AY-4)*(SCALE>>2);
 localparam signed [N-1:0] OFFSET=(4*AX+4*AY-AX*AY)*((SCALE*SCALE)>>4);
 wire signed [N-1:0] xe=$signed({1'b0,x}), ye=$signed({1'b0,y});
 wire signed [N-1:0] dx=xe-CX, dy=ye-CY;
 wire [N-1:0] mx=dx<0 ? -dx : dx, my=dy<0 ? -dy : dy;
 wire [QX-1:0] qx=(mx+((SX>0)?(SCALE>>(WIDTH-SX)):0))>>SX;
 wire [QY-1:0] qy=(my+((SY>0)?(SCALE>>(WIDTH-SY)):0))>>SY;
 (* use_dsp="no" *) wire [QX+QY-1:0] small_product=qx*qy;
 wire signed [N-1:0] pe=$signed({1'b0,small_product});
 wire signed [N-1:0] magnitude=pe<<(SX+SY);
 wire signed [N-1:0] wx=(AY==5)?((xe<<2)+xe):((xe<<3)-xe);
 wire signed [N-1:0] wy=(AX==5)?((ye<<2)+ye):((ye<<3)-ye);
 wire signed [N-1:0] base=((wx+wy)<<(WIDTH-3))+OFFSET;
 wire signed [N-1:0] result=base+((dx[N-1]^dy[N-1]) ? -magnitude : magnitude);
 assign f=result >>> (WIDTH-1-OUTPUT_FRAC);
 initial begin
  if(WIDTH<8 || OUTPUT_FRAC<0 || OUTPUT_FRAC>WIDTH-1 || REGION<0 || REGION>3)
   $fatal(1,"Invalid fixed-region kernel parameters");
 end
endmodule

// Exact raw integer Taylor identity. Centers are 1/4 or 3/4 of the raw range.
module approx_t_integer_product #(parameter WIDTH=8, REGION=0)(
 input [WIDTH-1:0] A,B, output [2*WIDTH-1:0] R
);
 localparam N=2*WIDTH+3;
 localparam signed [N-1:0] CX=(REGION/2 ? 3 : 1)<<(WIDTH-2);
 localparam signed [N-1:0] CY=(REGION%2 ? 3 : 1)<<(WIDTH-2);
 wire signed [WIDTH+1:0] dx=$signed({1'b0,A})-CX,dy=$signed({1'b0,B})-CY;
 (* use_dsp="no" *) wire signed [N-1:0] correction=dx*dy;
 wire signed [N-1:0] ae=$signed({1'b0,A}),be=$signed({1'b0,B});
 wire signed [N-1:0] wx=(REGION%2)?((ae<<1)+ae):ae;
 wire signed [N-1:0] wy=(REGION/2)?((be<<1)+be):be;
 wire signed [N-1:0] result=((wx+wy)<<(WIDTH-2))-CX*CY+correction;
 assign R=result[2*WIDTH-1:0];
endmodule
```

</details>

## `RTL_proposed_Approx_t_Parallel_four_computation/fixed_point_mul.v`

<details>
<summary>Expand complete source: fixed_point_mul.v</summary>

```verilog
// Signed Q(WIDTH-DEC_POINT_POS).DEC_POINT_POS -> 2*WIDTH bits,
// retaining DEC_POINT_POS fractional bits. One final round-to-nearest-even.
module fixed_point_mul_lane #(parameter REGION=0, parameter WIDTH=8, parameter DEC_POINT_POS=4)(
 input signed [WIDTH-1:0] A,B,
 
 output signed [2*WIDTH-1:0] R
);
 wire [WIDTH-1:0] ma=A[WIDTH-1] ? (~A+1'b1) : A;
 wire [WIDTH-1:0] mb=B[WIDTH-1] ? (~B+1'b1) : B;
 wire [2*WIDTH-1:0] magnitude;
 unsigned_int_mul_lane #(.WIDTH(WIDTH),.REGION(REGION)) core(ma,mb,magnitude);
 wire [2*WIDTH-1:0] rounded;
 generate if(DEC_POINT_POS==0) begin
  assign rounded=magnitude;
 end else begin
  wire sticky;
  if(DEC_POINT_POS>1) assign sticky=|magnitude[DEC_POINT_POS-2:0];
  else assign sticky=0;
  wire inc=magnitude[DEC_POINT_POS-1] && (sticky || magnitude[DEC_POINT_POS]);
  assign rounded=(magnitude >> DEC_POINT_POS)+inc;
 end endgenerate
 assign R=(A[WIDTH-1]^B[WIDTH-1]) ? (~rounded+1'b1) : rounded;
endmodule

// Independent combinational lanes: no clock, arbiter, or output mux.
module fixed_point_mul #(parameter WIDTH=8, parameter DEC_POINT_POS=4)(
 input signed [WIDTH-1:0] A0,B0,
 
 output signed [2*WIDTH-1:0] R0,
 input signed [WIDTH-1:0] A1,B1,
 
 output signed [2*WIDTH-1:0] R1,
 input signed [WIDTH-1:0] A2,B2,
 
 output signed [2*WIDTH-1:0] R2,
 input signed [WIDTH-1:0] A3,B3,
 
 output signed [2*WIDTH-1:0] R3
);
 fixed_point_mul_lane #(.REGION(0),.WIDTH(WIDTH),.DEC_POINT_POS(DEC_POINT_POS)) lane0(.A(A0),.B(B0),.R(R0));
 fixed_point_mul_lane #(.REGION(1),.WIDTH(WIDTH),.DEC_POINT_POS(DEC_POINT_POS)) lane1(.A(A1),.B(B1),.R(R1));
 fixed_point_mul_lane #(.REGION(2),.WIDTH(WIDTH),.DEC_POINT_POS(DEC_POINT_POS)) lane2(.A(A2),.B(B2),.R(R2));
 fixed_point_mul_lane #(.REGION(3),.WIDTH(WIDTH),.DEC_POINT_POS(DEC_POINT_POS)) lane3(.A(A3),.B(B3),.R(R3));
endmodule
```

</details>

## `RTL_proposed_Approx_t_Parallel_four_computation/floating_point_mul.v`

<details>
<summary>Expand complete source: floating_point_mul.v</summary>

```verilog
module floating_point_mul_lane #(parameter REGION=0)(
 input [31:0] A,B, output [31:0] R
);
 four_region_float_mul #(.REGION(REGION),.EB(8),.FB(23),.CW(24),.CF(2),.BIAS(127),.FINITE_ONLY(0))
 core(A,B,R);
endmodule

// Independent combinational lanes: no clock, arbiter, or output mux.
module floating_point_mul (
 input [31:0] A0,B0,
 
 output [31:0] R0,
 input [31:0] A1,B1,
 
 output [31:0] R1,
 input [31:0] A2,B2,
 
 output [31:0] R2,
 input [31:0] A3,B3,
 
 output [31:0] R3
);
 floating_point_mul_lane #(.REGION(0)) lane0(.A(A0),.B(B0),.R(R0));
 floating_point_mul_lane #(.REGION(1)) lane1(.A(A1),.B(B1),.R(R1));
 floating_point_mul_lane #(.REGION(2)) lane2(.A(A2),.B(B2),.R(R2));
 floating_point_mul_lane #(.REGION(3)) lane3(.A(A3),.B(B3),.R(R3));
endmodule
```

</details>

## `RTL_proposed_Approx_t_Parallel_four_computation/four_region_float_mul.v`

<details>
<summary>Expand complete source: four_region_float_mul.v</summary>

```verilog
// Shared format-correct packaging around the four-region mantissa core.
// FP32: IEEE encodings, RNE, gradual underflow. Normal finite arithmetic is
// approximate because approx_t_lane remains the mantissa multiplier.
// FP8: E4M3FN, RNE, finite saturation to 448, canonical NaN 0x7f.
module four_region_float_mul #(
 parameter REGION=0, EB=8, FB=23, CW=24, CF=2, BIAS=127, FINITE_ONLY=0
)(
 input [EB+FB:0] A,B,
 
 output reg [EB+FB:0] R
);
 localparam EW=EB+2;
 localparam PW=CW+CF+1;
 localparam DROP=CW-1+CF-FB;
 localparam PAD=CW-1-FB;
 localparam SHIFTW=$clog2(PW+1);
 localparam signed [EW-1:0] MIN_E=1-BIAS;
 localparam signed [EW-1:0] MAX_E=(FINITE_ONLY ? ((1<<EB)-1) : ((1<<EB)-2))-BIAS;
 localparam [EB-1:0] EXP_MAX={EB{1'b1}};
 localparam [EB+FB:0] CANON_NAN=FINITE_ONLY ? {1'b0,{EB{1'b1}},{FB{1'b1}}}
                                                        : {1'b0,{EB{1'b1}},1'b1,{(FB-1){1'b0}}};
 wire sign_r=A[EB+FB]^B[EB+FB];
 wire [EB-1:0] ea=A[EB+FB-1:FB],eb=B[EB+FB-1:FB];
 wire [FB-1:0] fa=A[FB-1:0],fb=B[FB-1:0];
 wire nan_a=(ea==EXP_MAX) && (FINITE_ONLY ? (&fa) : (|fa));
 wire nan_b=(eb==EXP_MAX) && (FINITE_ONLY ? (&fb) : (|fb));
 wire inf_a=!FINITE_ONLY && ea==EXP_MAX && !(|fa);
 wire inf_b=!FINITE_ONLY && eb==EXP_MAX && !(|fb);
 wire zero_a=!(|ea)&&!(|fa),zero_b=!(|eb)&&!(|fb);
 wire [CW-1:0] sa={(|ea),fa,{PAD{1'b0}}};
 wire [CW-1:0] sb={(|eb),fb,{PAD{1'b0}}};
 wire [$clog2(CW)-1:0] za,zb;
 wire [CW-1:0] na,nb;
 four_region_normalize #(CW) an(sa,na,za),bn(sb,nb,zb);
 wire signed [EW-1:0] exp_a=$signed({1'b0,ea})-BIAS+((|ea)?0:1)-$signed({1'b0,za});
 wire signed [EW-1:0] exp_b=$signed({1'b0,eb})-BIAS+((|eb)?0:1)-$signed({1'b0,zb});
 wire [2*CW-1:0] core_product;
 generate if(CF==0) begin : native_precision
  approx_t_lane #(.WIDTH(CW),.REGION(REGION)) core(.x(na[CW-2:0]),.y(nb[CW-2:0]),.f(core_product));
 end else begin : guarded_precision
  approx_t_guarded #(.REGION(REGION),.WIDTH(CW),.OUTPUT_FRAC(CF)) core(
   .x(na[CW-2:0]),.y(nb[CW-2:0]),.f(core_product));
 end endgenerate
 wire [PW-1:0] product=core_product[PW-1:0];
 function [PW-1:0] jam;
  input [PW-1:0] value;
  input [SHIFTW-1:0] amount;
  integer j;
  reg lost;
  reg [PW-1:0] shifted;
  begin
   lost=0;
   for(j=0;j<PW;j=j+1) if(j<amount) lost=lost|value[j];
   shifted=amount>=PW ? 0 : value>>amount;
   jam=shifted;
   jam[0]=shifted[0]|lost;
  end
 endfunction
 reg signed [EW-1:0] exponent;
 reg [PW-1:0] p;
 reg [FB+1:0] rounded;
 reg increment;
 reg [FB-1:0] fraction;
 reg [EB-1:0] encoded_exp;
 reg [SHIFTW-1:0] subshift;
 reg signed [EW-1:0] deficit;
 always @* begin
  exponent=exp_a+exp_b;
  p=product;
  if(product[PW-1]) begin p=jam(product,1);exponent=exponent+1;end
  subshift=0;
  deficit=MIN_E-exponent;
  if(exponent < MIN_E) begin
   subshift=(deficit>=PW) ? PW : deficit[SHIFTW-1:0];
   p=jam(p,subshift);
   exponent=1-BIAS;
  end
  increment=p[DROP-1] && ((|p[DROP-2:0]) || p[DROP]);
  rounded=(p>>DROP)+increment;
  if(rounded[FB+1]) begin rounded=rounded>>1;exponent=exponent+1;end
  fraction=rounded[FB-1:0];
  encoded_exp=rounded[FB] ? exponent+BIAS : 0;
  R={sign_r,encoded_exp,fraction};
  if(FINITE_ONLY) begin
   if((rounded[FB] && exponent>MAX_E) || (encoded_exp==EXP_MAX && (&fraction)))
    R={sign_r,{EB{1'b1}},{(FB-1){1'b1}},1'b0};
  end else if(rounded[FB] && exponent>MAX_E) begin
   R={sign_r,{EB{1'b1}},{FB{1'b0}}};
  end
  if(zero_a || zero_b) R={sign_r,{(EB+FB){1'b0}}};
  if(inf_a || inf_b) R={sign_r,{EB{1'b1}},{FB{1'b0}}};
  if(nan_a || nan_b || (inf_a&&zero_b) || (inf_b&&zero_a)) R=CANON_NAN;
 end
endmodule
```

</details>

## `RTL_proposed_Approx_t_Parallel_four_computation/four_region_normalize.v`

<details>
<summary>Expand complete source: four_region_normalize.v</summary>

```verilog
// Balanced leading-zero detection and normalization in one shared mux tree.
module four_region_normalize #(parameter WIDTH=24)(
 input [WIDTH-1:0] value,
 output [WIDTH-1:0] normalized,
 output [$clog2(WIDTH)-1:0] shift
);
 localparam STAGES=$clog2(WIDTH);
 localparam PAD_WIDTH=1<<STAGES;
 wire [PAD_WIDTH-1:0] data[0:STAGES];
 assign data[0]={value,{(PAD_WIDTH-WIDTH){1'b0}}};
 genvar i;
 generate for(i=0;i<STAGES;i=i+1) begin : stage
  localparam STEP=1<<(STAGES-1-i);
  wire empty=!(|data[i][PAD_WIDTH-1:PAD_WIDTH-STEP]);
  assign data[i+1]=empty?data[i]<<STEP:data[i];
  assign shift[STAGES-1-i]=empty;
 end endgenerate
 assign normalized=data[STAGES][PAD_WIDTH-1:PAD_WIDTH-WIDTH];
endmodule
```

</details>

## `RTL_proposed_Approx_t_Parallel_four_computation/fp8_e4m3_mul.v`

<details>
<summary>Expand complete source: fp8_e4m3_mul.v</summary>

```verilog
module fp8_e4m3_mul_lane #(parameter REGION=0)(
 input [7:0] A,B, output [7:0] R
);
 four_region_float_mul #(.REGION(REGION),.EB(4),.FB(3),.CW(8),.CF(0),.BIAS(7),.FINITE_ONLY(1))
 core(A,B,R);
endmodule

// Independent combinational lanes: no clock, arbiter, or output mux.
module fp8_e4m3_mul (
 input [7:0] A0,B0,
 
 output [7:0] R0,
 input [7:0] A1,B1,
 
 output [7:0] R1,
 input [7:0] A2,B2,
 
 output [7:0] R2,
 input [7:0] A3,B3,
 
 output [7:0] R3
);
 fp8_e4m3_mul_lane #(.REGION(0)) lane0(.A(A0),.B(B0),.R(R0));
 fp8_e4m3_mul_lane #(.REGION(1)) lane1(.A(A1),.B(B1),.R(R1));
 fp8_e4m3_mul_lane #(.REGION(2)) lane2(.A(A2),.B(B2),.R(R2));
 fp8_e4m3_mul_lane #(.REGION(3)) lane3(.A(A3),.B(B3),.R(R3));
endmodule
```

</details>

## `RTL_proposed_Approx_t_Parallel_four_computation/leading_one_detector.v`

<details>
<summary>Expand complete source: leading_one_detector.v</summary>

```verilog
//Author: Y
//Date: 2024/5/29
//Description: Return the highest one's position in a string of binary bits

module leading_one_detector
#(parameter WIDTH=8) //Default WIDTH = 8
(
    input [WIDTH-1:0]num,
    output [$clog2(WIDTH)-1:0] position
);
    integer i;
    reg [$clog2(WIDTH)-1:0] reg_position;
    reg find;
    always @(*) begin
        reg_position = 0;
        find = 0;
        for (i = 1; i <= WIDTH; i = i + 1) begin
            if (num[WIDTH-i]&~find) begin
                reg_position = WIDTH-i;        
                find = 1'b1;
            end
        end
    end
 
    assign position = reg_position;
endmodule
```

</details>

## `RTL_proposed_Approx_t_Parallel_four_computation/signed_int_mul.v`

<details>
<summary>Expand complete source: signed_int_mul.v</summary>

```verilog
module signed_int_mul_lane #(parameter REGION=0, parameter WIDTH=8)(
 input signed [WIDTH-1:0] A,B,
 
 output signed [2*WIDTH-1:0] R
);
 wire [WIDTH-1:0] ma=A[WIDTH-1] ? (~A+1'b1) : A;
 wire [WIDTH-1:0] mb=B[WIDTH-1] ? (~B+1'b1) : B;
 wire [2*WIDTH-1:0] magnitude;
 unsigned_int_mul_lane #(.WIDTH(WIDTH),.REGION(REGION)) core(ma,mb,magnitude);
 assign R=(A[WIDTH-1]^B[WIDTH-1]) ? (~magnitude+1'b1) : magnitude;
endmodule

// Independent combinational lanes: no clock, arbiter, or output mux.
module signed_int_mul #(parameter WIDTH=8)(
 input signed [WIDTH-1:0] A0,B0,
 
 output signed [2*WIDTH-1:0] R0,
 input signed [WIDTH-1:0] A1,B1,
 
 output signed [2*WIDTH-1:0] R1,
 input signed [WIDTH-1:0] A2,B2,
 
 output signed [2*WIDTH-1:0] R2,
 input signed [WIDTH-1:0] A3,B3,
 
 output signed [2*WIDTH-1:0] R3
);
 signed_int_mul_lane #(.REGION(0),.WIDTH(WIDTH)) lane0(.A(A0),.B(B0),.R(R0));
 signed_int_mul_lane #(.REGION(1),.WIDTH(WIDTH)) lane1(.A(A1),.B(B1),.R(R1));
 signed_int_mul_lane #(.REGION(2),.WIDTH(WIDTH)) lane2(.A(A2),.B(B2),.R(R2));
 signed_int_mul_lane #(.REGION(3),.WIDTH(WIDTH)) lane3(.A(A3),.B(B3),.R(R3));
endmodule
```

</details>

## `RTL_proposed_Approx_t_Parallel_four_computation/unsigned_int_mul.v`

<details>
<summary>Expand complete source: unsigned_int_mul.v</summary>

```verilog
// WIDTH=8 uses the full-precision four-region identity without normalize/shift-back.
// Larger widths retain fractional core bits through denormalization.
module unsigned_int_mul_lane #(parameter REGION=0, parameter WIDTH=8)(
 input [WIDTH-1:0] A,B,
 
 output [2*WIDTH-1:0] R
);
 generate if(WIDTH==8) begin : exact_small
  approx_t_integer_product #(.WIDTH(WIDTH),.REGION(REGION)) core(A,B,R);
 end else begin : normalized_large
 localparam POS_BITS=$clog2(WIDTH);
 wire [POS_BITS-1:0] pa,pb;
 leading_one_detector #(WIDTH) la(A,pa),lb(B,pb);
 wire [WIDTH-1:0] na=A << ((WIDTH-1)-pa);
 wire [WIDTH-1:0] nb=B << ((WIDTH-1)-pb);
 wire [2*WIDTH-1:0] product;
 // WIDTH=8 has exact local distances and supports all seven guard bits.
 approx_t_guarded #(.REGION(REGION),.WIDTH(WIDTH),.OUTPUT_FRAC(WIDTH-1)) core(
  .x(na[WIDTH-2:0]),.y(nb[WIDTH-2:0]),.f(product));
 wire [POS_BITS:0] exponent_sum={1'b0,pa}+{1'b0,pb};
 assign R=(|A)&&(|B) ? product >> (2*(WIDTH-1)-exponent_sum) : 0;
 end endgenerate
endmodule

// Independent combinational lanes: no clock, arbiter, or output mux.
module unsigned_int_mul #(parameter WIDTH=8)(
 input [WIDTH-1:0] A0,B0,
 
 output [2*WIDTH-1:0] R0,
 input [WIDTH-1:0] A1,B1,
 
 output [2*WIDTH-1:0] R1,
 input [WIDTH-1:0] A2,B2,
 
 output [2*WIDTH-1:0] R2,
 input [WIDTH-1:0] A3,B3,
 
 output [2*WIDTH-1:0] R3
);
 unsigned_int_mul_lane #(.REGION(0),.WIDTH(WIDTH)) lane0(.A(A0),.B(B0),.R(R0));
 unsigned_int_mul_lane #(.REGION(1),.WIDTH(WIDTH)) lane1(.A(A1),.B(B1),.R(R1));
 unsigned_int_mul_lane #(.REGION(2),.WIDTH(WIDTH)) lane2(.A(A2),.B(B2),.R(R2));
 unsigned_int_mul_lane #(.REGION(3),.WIDTH(WIDTH)) lane3(.A(A3),.B(B3),.R(R3));
endmodule
```

</details>

## `RTL_proposed_Approx_t_prallel_four_computation_pipeline/approx_t.v`

<details>
<summary>Expand complete source: approx_t.v</summary>

```verilog
// Independent four-stage pipelines; synchronous active-high reset.
module approx_t #(parameter WIDTH=8)(
 input clk,rst,
 input in_valid0,
 input [WIDTH-2:0] x0,y0,
 output out_valid0,
 output [2*WIDTH-1:0] f0,
 input in_valid1,
 input [WIDTH-2:0] x1,y1,
 output out_valid1,
 output [2*WIDTH-1:0] f1,
 input in_valid2,
 input [WIDTH-2:0] x2,y2,
 output out_valid2,
 output [2*WIDTH-1:0] f2,
 input in_valid3,
 input [WIDTH-2:0] x3,y3,
 output out_valid3,
 output [2*WIDTH-1:0] f3
);
 pipeline_lane #(.FORMAT(5),.WIDTH(WIDTH),.REGION(0)) lane0(
  .clk(clk),.rst(rst),.in_valid(in_valid0),.A(x0),.B(y0),.out_valid(out_valid0),.R(f0));
 pipeline_lane #(.FORMAT(5),.WIDTH(WIDTH),.REGION(1)) lane1(
  .clk(clk),.rst(rst),.in_valid(in_valid1),.A(x1),.B(y1),.out_valid(out_valid1),.R(f1));
 pipeline_lane #(.FORMAT(5),.WIDTH(WIDTH),.REGION(2)) lane2(
  .clk(clk),.rst(rst),.in_valid(in_valid2),.A(x2),.B(y2),.out_valid(out_valid2),.R(f2));
 pipeline_lane #(.FORMAT(5),.WIDTH(WIDTH),.REGION(3)) lane3(
  .clk(clk),.rst(rst),.in_valid(in_valid3),.A(x3),.B(y3),.out_valid(out_valid3),.R(f3));
endmodule
```

</details>

## `RTL_proposed_Approx_t_prallel_four_computation_pipeline/fixed_point_mul.v`

<details>
<summary>Expand complete source: fixed_point_mul.v</summary>

```verilog
// Independent four-stage pipelines; synchronous active-high reset.
module fixed_point_mul #(parameter WIDTH=8, DEC_POINT_POS=4)(
 input clk,rst,
 input in_valid0,
 input [WIDTH-1:0] A0,B0,
 output out_valid0,
 output [2*WIDTH-1:0] R0,
 input in_valid1,
 input [WIDTH-1:0] A1,B1,
 output out_valid1,
 output [2*WIDTH-1:0] R1,
 input in_valid2,
 input [WIDTH-1:0] A2,B2,
 output out_valid2,
 output [2*WIDTH-1:0] R2,
 input in_valid3,
 input [WIDTH-1:0] A3,B3,
 output out_valid3,
 output [2*WIDTH-1:0] R3
);
 pipeline_lane #(.FORMAT(2),.WIDTH(WIDTH),.REGION(0),.DEC_POINT_POS(DEC_POINT_POS)) lane0(
  .clk(clk),.rst(rst),.in_valid(in_valid0),.A(A0),.B(B0),.out_valid(out_valid0),.R(R0));
 pipeline_lane #(.FORMAT(2),.WIDTH(WIDTH),.REGION(1),.DEC_POINT_POS(DEC_POINT_POS)) lane1(
  .clk(clk),.rst(rst),.in_valid(in_valid1),.A(A1),.B(B1),.out_valid(out_valid1),.R(R1));
 pipeline_lane #(.FORMAT(2),.WIDTH(WIDTH),.REGION(2),.DEC_POINT_POS(DEC_POINT_POS)) lane2(
  .clk(clk),.rst(rst),.in_valid(in_valid2),.A(A2),.B(B2),.out_valid(out_valid2),.R(R2));
 pipeline_lane #(.FORMAT(2),.WIDTH(WIDTH),.REGION(3),.DEC_POINT_POS(DEC_POINT_POS)) lane3(
  .clk(clk),.rst(rst),.in_valid(in_valid3),.A(A3),.B(B3),.out_valid(out_valid3),.R(R3));
endmodule
```

</details>

## `RTL_proposed_Approx_t_prallel_four_computation_pipeline/floating_point_mul.v`

<details>
<summary>Expand complete source: floating_point_mul.v</summary>

```verilog
// Independent four-stage pipelines; synchronous active-high reset.
module floating_point_mul #(parameter WIDTH=32)(
 input clk,rst,
 input in_valid0,
 input [WIDTH-1:0] A0,B0,
 output out_valid0,
 output [WIDTH-1:0] R0,
 input in_valid1,
 input [WIDTH-1:0] A1,B1,
 output out_valid1,
 output [WIDTH-1:0] R1,
 input in_valid2,
 input [WIDTH-1:0] A2,B2,
 output out_valid2,
 output [WIDTH-1:0] R2,
 input in_valid3,
 input [WIDTH-1:0] A3,B3,
 output out_valid3,
 output [WIDTH-1:0] R3
);
 pipeline_lane #(.FORMAT(4),.WIDTH(WIDTH),.REGION(0)) lane0(
  .clk(clk),.rst(rst),.in_valid(in_valid0),.A(A0),.B(B0),.out_valid(out_valid0),.R(R0));
 pipeline_lane #(.FORMAT(4),.WIDTH(WIDTH),.REGION(1)) lane1(
  .clk(clk),.rst(rst),.in_valid(in_valid1),.A(A1),.B(B1),.out_valid(out_valid1),.R(R1));
 pipeline_lane #(.FORMAT(4),.WIDTH(WIDTH),.REGION(2)) lane2(
  .clk(clk),.rst(rst),.in_valid(in_valid2),.A(A2),.B(B2),.out_valid(out_valid2),.R(R2));
 pipeline_lane #(.FORMAT(4),.WIDTH(WIDTH),.REGION(3)) lane3(
  .clk(clk),.rst(rst),.in_valid(in_valid3),.A(A3),.B(B3),.out_valid(out_valid3),.R(R3));
endmodule
```

</details>

## `RTL_proposed_Approx_t_prallel_four_computation_pipeline/four_region_normalize.v`

<details>
<summary>Expand complete source: four_region_normalize.v</summary>

```verilog
// Balanced leading-zero detection and normalization in one shared mux tree.
module four_region_normalize #(parameter WIDTH=24)(
 input [WIDTH-1:0] value,
 output [WIDTH-1:0] normalized,
 output [$clog2(WIDTH)-1:0] shift
);
 localparam STAGES=$clog2(WIDTH);
 localparam PAD_WIDTH=1<<STAGES;
 wire [PAD_WIDTH-1:0] data[0:STAGES];
 assign data[0]={value,{(PAD_WIDTH-WIDTH){1'b0}}};
 genvar i;
 generate for(i=0;i<STAGES;i=i+1) begin : stage
  localparam STEP=1<<(STAGES-1-i);
  wire empty=!(|data[i][PAD_WIDTH-1:PAD_WIDTH-STEP]);
  assign data[i+1]=empty?data[i]<<STEP:data[i];
  assign shift[STAGES-1-i]=empty;
 end endgenerate
 assign normalized=data[STAGES][PAD_WIDTH-1:PAD_WIDTH-WIDTH];
endmodule
```

</details>

## `RTL_proposed_Approx_t_prallel_four_computation_pipeline/fp8_e4m3_mul.v`

<details>
<summary>Expand complete source: fp8_e4m3_mul.v</summary>

```verilog
// Independent four-stage pipelines; synchronous active-high reset.
module fp8_e4m3_mul #(parameter WIDTH=8)(
 input clk,rst,
 input in_valid0,
 input [WIDTH-1:0] A0,B0,
 output out_valid0,
 output [WIDTH-1:0] R0,
 input in_valid1,
 input [WIDTH-1:0] A1,B1,
 output out_valid1,
 output [WIDTH-1:0] R1,
 input in_valid2,
 input [WIDTH-1:0] A2,B2,
 output out_valid2,
 output [WIDTH-1:0] R2,
 input in_valid3,
 input [WIDTH-1:0] A3,B3,
 output out_valid3,
 output [WIDTH-1:0] R3
);
 pipeline_lane #(.FORMAT(3),.WIDTH(WIDTH),.REGION(0)) lane0(
  .clk(clk),.rst(rst),.in_valid(in_valid0),.A(A0),.B(B0),.out_valid(out_valid0),.R(R0));
 pipeline_lane #(.FORMAT(3),.WIDTH(WIDTH),.REGION(1)) lane1(
  .clk(clk),.rst(rst),.in_valid(in_valid1),.A(A1),.B(B1),.out_valid(out_valid1),.R(R1));
 pipeline_lane #(.FORMAT(3),.WIDTH(WIDTH),.REGION(2)) lane2(
  .clk(clk),.rst(rst),.in_valid(in_valid2),.A(A2),.B(B2),.out_valid(out_valid2),.R(R2));
 pipeline_lane #(.FORMAT(3),.WIDTH(WIDTH),.REGION(3)) lane3(
  .clk(clk),.rst(rst),.in_valid(in_valid3),.A(A3),.B(B3),.out_valid(out_valid3),.R(R3));
endmodule
```

</details>

## `RTL_proposed_Approx_t_prallel_four_computation_pipeline/pipeline_float_codec.v`

<details>
<summary>Expand complete source: pipeline_float_codec.v</summary>

```verilog
// Shared format-correct packaging around the four-region mantissa core.
// FP32: IEEE encodings, RNE, gradual underflow. Normal finite arithmetic is
// approximate because approx_t_lane remains the mantissa multiplier.
// FP8: E4M3FN, RNE, finite saturation to 448, canonical NaN 0x7f.
module pipeline_float_codec #(
 parameter REGION=0, EB=8, FB=23, CW=24, CF=2, BIAS=127, FINITE_ONLY=0
)(
 input [EB+FB:0] A,B,
 
 input [2*CW-1:0] core_product,
 output [CW-2:0] norm_x,norm_y,
 output reg [EB+FB:0] R
);
 localparam EW=EB+2;
 localparam PW=CW+CF+1;
 localparam DROP=CW-1+CF-FB;
 localparam PAD=CW-1-FB;
 localparam SHIFTW=$clog2(PW+1);
 localparam signed [EW-1:0] MIN_E=1-BIAS;
 localparam signed [EW-1:0] MAX_E=(FINITE_ONLY ? ((1<<EB)-1) : ((1<<EB)-2))-BIAS;
 localparam [EB-1:0] EXP_MAX={EB{1'b1}};
 localparam [EB+FB:0] CANON_NAN=FINITE_ONLY ? {1'b0,{EB{1'b1}},{FB{1'b1}}}
                                                        : {1'b0,{EB{1'b1}},1'b1,{(FB-1){1'b0}}};
 wire sign_r=A[EB+FB]^B[EB+FB];
 wire [EB-1:0] ea=A[EB+FB-1:FB],eb=B[EB+FB-1:FB];
 wire [FB-1:0] fa=A[FB-1:0],fb=B[FB-1:0];
 wire nan_a=(ea==EXP_MAX) && (FINITE_ONLY ? (&fa) : (|fa));
 wire nan_b=(eb==EXP_MAX) && (FINITE_ONLY ? (&fb) : (|fb));
 wire inf_a=!FINITE_ONLY && ea==EXP_MAX && !(|fa);
 wire inf_b=!FINITE_ONLY && eb==EXP_MAX && !(|fb);
 wire zero_a=!(|ea)&&!(|fa),zero_b=!(|eb)&&!(|fb);
 wire [CW-1:0] sa={(|ea),fa,{PAD{1'b0}}};
 wire [CW-1:0] sb={(|eb),fb,{PAD{1'b0}}};
 wire [$clog2(CW)-1:0] za,zb;
 wire [CW-1:0] na,nb;
 four_region_normalize #(CW) an(sa,na,za),bn(sb,nb,zb);
 wire signed [EW-1:0] exp_a=$signed({1'b0,ea})-BIAS+((|ea)?0:1)-$signed({1'b0,za});
 wire signed [EW-1:0] exp_b=$signed({1'b0,eb})-BIAS+((|eb)?0:1)-$signed({1'b0,zb});
 assign norm_x=na[CW-2:0],norm_y=nb[CW-2:0];
 wire [PW-1:0] product=core_product[PW-1:0];
 function [PW-1:0] jam;
  input [PW-1:0] value;
  input [SHIFTW-1:0] amount;
  integer j;
  reg lost;
  reg [PW-1:0] shifted;
  begin
   lost=0;
   for(j=0;j<PW;j=j+1) if(j<amount) lost=lost|value[j];
   shifted=amount>=PW ? 0 : value>>amount;
   jam=shifted;
   jam[0]=shifted[0]|lost;
  end
 endfunction
 reg signed [EW-1:0] exponent;
 reg [PW-1:0] p;
 reg [FB+1:0] rounded;
 reg increment;
 reg [FB-1:0] fraction;
 reg [EB-1:0] encoded_exp;
 reg [SHIFTW-1:0] subshift;
 reg signed [EW-1:0] deficit;
 always @* begin
  exponent=exp_a+exp_b;
  p=product;
  if(product[PW-1]) begin p=jam(product,1);exponent=exponent+1;end
  subshift=0;
  deficit=MIN_E-exponent;
  if(exponent < MIN_E) begin
   subshift=(deficit>=PW) ? PW : deficit[SHIFTW-1:0];
   p=jam(p,subshift);
   exponent=1-BIAS;
  end
  increment=p[DROP-1] && ((|p[DROP-2:0]) || p[DROP]);
  rounded=(p>>DROP)+increment;
  if(rounded[FB+1]) begin rounded=rounded>>1;exponent=exponent+1;end
  fraction=rounded[FB-1:0];
  encoded_exp=rounded[FB] ? exponent+BIAS : 0;
  R={sign_r,encoded_exp,fraction};
  if(FINITE_ONLY) begin
   if((rounded[FB] && exponent>MAX_E) || (encoded_exp==EXP_MAX && (&fraction)))
    R={sign_r,{EB{1'b1}},{(FB-1){1'b1}},1'b0};
  end else if(rounded[FB] && exponent>MAX_E) begin
   R={sign_r,{EB{1'b1}},{FB{1'b0}}};
  end
  if(zero_a || zero_b) R={sign_r,{(EB+FB){1'b0}}};
  if(inf_a || inf_b) R={sign_r,{EB{1'b1}},{FB{1'b0}}};
  if(nan_a || nan_b || (inf_a&&zero_b) || (inf_b&&zero_a)) R=CANON_NAN;
 end
endmodule
```

</details>

## `RTL_proposed_Approx_t_prallel_four_computation_pipeline/pipeline_kernel.v`

<details>
<summary>Expand complete source: pipeline_kernel.v</summary>

```verilog
// Three arithmetic register stages. A fourth register in the public lane
// packs the format. Every lane advances independently; rst is synchronous high.
module pipeline_kernel #(parameter WIDTH=8, REGION=0, OUTPUT_FRAC=0, RAW=0)(
 input clk,rst,in_valid,
 input [WIDTH-1:0] x,y,
 output reg out_valid,
 output reg [2*WIDTH-1:0] product
);
 localparam N=2*WIDTH+4;
 localparam AX=(REGION/2)?7:5, AY=(REGION%2)?7:5;
 localparam SX=RAW?0:((WIDTH==24)?WIDTH-9+REGION/2:WIDTH-8);
 localparam SY=RAW?0:((WIDTH==24)?WIDTH-9+REGION%2:WIDTH-8);
 localparam QX=RAW?WIDTH:WIDTH-SX, QY=RAW?WIDTH:WIDTH-SY;
 localparam signed [N-1:0] SCALE=({{(N-1){1'b0}},1'b1}<<(WIDTH-1));
 localparam signed [N-1:0] CX=RAW?((REGION/2?3:1)<<(WIDTH-2)):(AX-4)*(SCALE>>2);
 localparam signed [N-1:0] CY=RAW?((REGION%2?3:1)<<(WIDTH-2)):(AY-4)*(SCALE>>2);
 localparam signed [N-1:0] OFFSET=(4*AX+4*AY-AX*AY)*((SCALE*SCALE)>>4);
 wire signed [N-1:0] xe=$signed({1'b0,x}),ye=$signed({1'b0,y});
 wire signed [N-1:0] dx=xe-CX,dy=ye-CY;
 wire [N-1:0] mx=dx<0?-dx:dx,my=dy<0?-dy:dy;
 wire [QX-1:0] qx=(mx+((SX>0)?(SCALE>>(WIDTH-SX)):0))>>SX;
 wire [QY-1:0] qy=(my+((SY>0)?(SCALE>>(WIDTH-SY)):0))>>SY;
 wire signed [N-1:0] wx=RAW?((REGION%2)?((xe<<1)+xe):xe):((AY==5)?((xe<<2)+xe):((xe<<3)-xe));
 wire signed [N-1:0] wy=RAW?((REGION/2)?((ye<<1)+ye):ye):((AX==5)?((ye<<2)+ye):((ye<<3)-ye));
 wire signed [N-1:0] base=RAW?(((wx+wy)<<(WIDTH-2))-CX*CY):(((wx+wy)<<(WIDTH-3))+OFFSET);
 // S1: quantized distances and corresponding full-precision base.
 reg [QX-1:0] qx1;
 reg [QY-1:0] qy1;
 reg signed [N-1:0] base1,base2;
 reg sub1,sub2,v1,v2;
 // S2: genuine internal multiplication boundary, not output delay registers.
 (* use_dsp="no" *) wire [QX+QY-1:0] multiply=qx1*qy1;
 reg [QX+QY-1:0] p2;
 wire [N-1:0] pe={{(N-QX-QY){1'b0}},p2};
 wire [N-1:0] magnitude=pe<<(SX+SY);
 wire [N-1:0] correction=magnitude^{N{sub2}};
 wire [N-1:0] carry_in={{(N-1){1'b0}},sub2};
 wire [N-1:0] csa_sum=base2^correction^carry_in;
 wire [N-1:0] csa_carry=((base2&correction)|(base2&carry_in)|(correction&carry_in))<<1;
 wire signed [N-1:0] result=csa_sum+csa_carry;
 // S3: sign restoration, CSA plus final addition, and scale conversion.
 always @(posedge clk) begin
  if(rst) begin
   v1<=0;v2<=0;out_valid<=0;product<=0;
   qx1<=0;qy1<=0;base1<=0;base2<=0;sub1<=0;sub2<=0;p2<=0;
  end else begin
   v1<=in_valid;v2<=v1;out_valid<=v2;
   qx1<=qx;qy1<=qy;base1<=base;sub1<=dx[N-1]^dy[N-1];
   p2<=multiply;base2<=base1;sub2<=sub1;
   product<=RAW?result:(result >>> (WIDTH-1-OUTPUT_FRAC));
  end
 end
 initial if(WIDTH<8 || REGION<0 || REGION>3 || OUTPUT_FRAC<0 || OUTPUT_FRAC>WIDTH-1)
  $fatal(1,"Invalid pipeline kernel parameters");
endmodule
```

</details>

## `RTL_proposed_Approx_t_prallel_four_computation_pipeline/pipeline_lane.v`

<details>
<summary>Expand complete source: pipeline_lane.v</summary>

```verilog
// FORMAT: 0 unsigned, 1 signed, 2 fixed, 3 E4M3FN, 4 binary32, 5 normalized.
// Four registered stages; no backpressure. Consume every out_valid result.
module pipeline_lane #(parameter FORMAT=0, WIDTH=8, REGION=0, DEC_POINT_POS=4,
 parameter IB=(FORMAT==5?WIDTH-1:WIDTH), OB=((FORMAT==3||FORMAT==4)?WIDTH:2*WIDTH))(
 input clk,rst,in_valid, input [IB-1:0] A,B,
 output reg out_valid, output reg [OB-1:0] R
);
 localparam FLOAT=(FORMAT==3||FORMAT==4);
 localparam CW=(FORMAT==4)?24:WIDTH;
 localparam CF=(FORMAT==4)?2:0;
 reg [IB-1:0] ad[0:2],bd[0:2];
 integer j;
 always @(posedge clk) begin
  if(rst) for(j=0;j<3;j=j+1) begin ad[j]<=0;bd[j]<=0;end
  else begin
   ad[0]<=A;bd[0]<=B;
   for(j=1;j<3;j=j+1) begin ad[j]<=ad[j-1];bd[j]<=bd[j-1];end
  end
 end
 wire [2*CW-1:0] p3;
 wire v3;
 wire [OB-1:0] packed_result;
 generate if(FLOAT) begin : floating
  localparam EB=(FORMAT==4)?8:4, FB=(FORMAT==4)?23:3;
  localparam BIAS=(FORMAT==4)?127:7;
  wire [CW-2:0] nx,ny;
  pipeline_float_codec #(.REGION(REGION),.EB(EB),.FB(FB),.CW(CW),.CF(CF),.BIAS(BIAS),.FINITE_ONLY(FORMAT==3))
   prepare(.A(A),.B(B),.core_product({(2*CW){1'b0}}),.norm_x(nx),.norm_y(ny),.R());
  pipeline_kernel #(.WIDTH(CW),.REGION(REGION),.OUTPUT_FRAC(CF)) arithmetic(
   .clk(clk),.rst(rst),.in_valid(in_valid),.x({1'b0,nx}),.y({1'b0,ny}),.out_valid(v3),.product(p3));
  pipeline_float_codec #(.REGION(REGION),.EB(EB),.FB(FB),.CW(CW),.CF(CF),.BIAS(BIAS),.FINITE_ONLY(FORMAT==3))
   finish(.A(ad[2]),.B(bd[2]),.core_product(p3),.norm_x(),.norm_y(),.R(packed_result));
 end else if(FORMAT==5) begin : normalized
  pipeline_kernel #(.WIDTH(WIDTH),.REGION(REGION)) arithmetic(
   .clk(clk),.rst(rst),.in_valid(in_valid),.x({1'b0,A}),.y({1'b0,B}),.out_valid(v3),.product(p3));
  assign packed_result=p3;
 end else begin : integer_format
  wire [WIDTH-1:0] ma=(FORMAT!=0 && A[WIDTH-1])?(~A+1'b1):A;
  wire [WIDTH-1:0] mb=(FORMAT!=0 && B[WIDTH-1])?(~B+1'b1):B;
  pipeline_kernel #(.WIDTH(WIDTH),.REGION(REGION),.RAW(1)) arithmetic(
   .clk(clk),.rst(rst),.in_valid(in_valid),.x(ma),.y(mb),.out_valid(v3),.product(p3));
  wire [2*WIDTH-1:0] rounded;
  if(FORMAT==2 && DEC_POINT_POS>0) begin : fixed_round
   wire sticky;
   if(DEC_POINT_POS>1) assign sticky=|p3[DEC_POINT_POS-2:0];
   else assign sticky=0;
   wire inc=p3[DEC_POINT_POS-1] && (sticky || p3[DEC_POINT_POS]);
   assign rounded=(p3>>DEC_POINT_POS)+inc;
  end else assign rounded=p3;
  assign packed_result=(FORMAT!=0 && (ad[2][IB-1]^bd[2][IB-1]))?(~rounded+1'b1):rounded;
 end endgenerate
 always @(posedge clk) begin
  if(rst) begin out_valid<=0;R<=0;end
  else begin out_valid<=v3;R<=packed_result;end
 end
 initial begin
  if(FORMAT<0 || FORMAT>5 || (FORMAT==3 && WIDTH!=8) || (FORMAT==4 && WIDTH!=32))
   $fatal(1,"Invalid pipeline format/width");
  if(FORMAT==2 && (DEC_POINT_POS<0 || DEC_POINT_POS>=2*WIDTH))
   $fatal(1,"Invalid fixed-point fractional width");
 end
endmodule
```

</details>

## `RTL_proposed_Approx_t_prallel_four_computation_pipeline/signed_int_mul.v`

<details>
<summary>Expand complete source: signed_int_mul.v</summary>

```verilog
// Independent four-stage pipelines; synchronous active-high reset.
module signed_int_mul #(parameter WIDTH=8)(
 input clk,rst,
 input in_valid0,
 input [WIDTH-1:0] A0,B0,
 output out_valid0,
 output [2*WIDTH-1:0] R0,
 input in_valid1,
 input [WIDTH-1:0] A1,B1,
 output out_valid1,
 output [2*WIDTH-1:0] R1,
 input in_valid2,
 input [WIDTH-1:0] A2,B2,
 output out_valid2,
 output [2*WIDTH-1:0] R2,
 input in_valid3,
 input [WIDTH-1:0] A3,B3,
 output out_valid3,
 output [2*WIDTH-1:0] R3
);
 pipeline_lane #(.FORMAT(1),.WIDTH(WIDTH),.REGION(0)) lane0(
  .clk(clk),.rst(rst),.in_valid(in_valid0),.A(A0),.B(B0),.out_valid(out_valid0),.R(R0));
 pipeline_lane #(.FORMAT(1),.WIDTH(WIDTH),.REGION(1)) lane1(
  .clk(clk),.rst(rst),.in_valid(in_valid1),.A(A1),.B(B1),.out_valid(out_valid1),.R(R1));
 pipeline_lane #(.FORMAT(1),.WIDTH(WIDTH),.REGION(2)) lane2(
  .clk(clk),.rst(rst),.in_valid(in_valid2),.A(A2),.B(B2),.out_valid(out_valid2),.R(R2));
 pipeline_lane #(.FORMAT(1),.WIDTH(WIDTH),.REGION(3)) lane3(
  .clk(clk),.rst(rst),.in_valid(in_valid3),.A(A3),.B(B3),.out_valid(out_valid3),.R(R3));
endmodule
```

</details>

## `RTL_proposed_Approx_t_prallel_four_computation_pipeline/unsigned_int_mul.v`

<details>
<summary>Expand complete source: unsigned_int_mul.v</summary>

```verilog
// Independent four-stage pipelines; synchronous active-high reset.
module unsigned_int_mul #(parameter WIDTH=8)(
 input clk,rst,
 input in_valid0,
 input [WIDTH-1:0] A0,B0,
 output out_valid0,
 output [2*WIDTH-1:0] R0,
 input in_valid1,
 input [WIDTH-1:0] A1,B1,
 output out_valid1,
 output [2*WIDTH-1:0] R1,
 input in_valid2,
 input [WIDTH-1:0] A2,B2,
 output out_valid2,
 output [2*WIDTH-1:0] R2,
 input in_valid3,
 input [WIDTH-1:0] A3,B3,
 output out_valid3,
 output [2*WIDTH-1:0] R3
);
 pipeline_lane #(.FORMAT(0),.WIDTH(WIDTH),.REGION(0)) lane0(
  .clk(clk),.rst(rst),.in_valid(in_valid0),.A(A0),.B(B0),.out_valid(out_valid0),.R(R0));
 pipeline_lane #(.FORMAT(0),.WIDTH(WIDTH),.REGION(1)) lane1(
  .clk(clk),.rst(rst),.in_valid(in_valid1),.A(A1),.B(B1),.out_valid(out_valid1),.R(R1));
 pipeline_lane #(.FORMAT(0),.WIDTH(WIDTH),.REGION(2)) lane2(
  .clk(clk),.rst(rst),.in_valid(in_valid2),.A(A2),.B(B2),.out_valid(out_valid2),.R(R2));
 pipeline_lane #(.FORMAT(0),.WIDTH(WIDTH),.REGION(3)) lane3(
  .clk(clk),.rst(rst),.in_valid(in_valid3),.A(A3),.B(B3),.out_valid(out_valid3),.R(R3));
endmodule
```

</details>

## `RTL_proposed_Approx_t_parallel_four_computation_pipeline_power_modes/approx_t.v`

<details>
<summary>Expand complete source: approx_t.v</summary>

```verilog
// Four independent pipelines. low_power_mode=0: all advance.
// low_power_mode=1: left pair (0,1) and right pair (2,3) alternate.
// Input transfer occurs at a rising edge only when in_valid && in_ready.
module approx_t #(parameter WIDTH=8)(
 input clk,rst,low_power_mode,
 input in_valid0,
 input [WIDTH-2:0] x0,y0,
 output out_valid0,
 output in_ready0,
 output [2*WIDTH-1:0] f0,
 input in_valid1,
 input [WIDTH-2:0] x1,y1,
 output out_valid1,
 output in_ready1,
 output [2*WIDTH-1:0] f1,
 input in_valid2,
 input [WIDTH-2:0] x2,y2,
 output out_valid2,
 output in_ready2,
 output [2*WIDTH-1:0] f2,
 input in_valid3,
 input [WIDTH-2:0] x3,y3,
 output out_valid3,
 output in_ready3,
 output [2*WIDTH-1:0] f3
);
 power_mode_control schedule(.clk(clk),.rst(rst),.low_power_mode(low_power_mode),
  .ready({in_ready3,in_ready2,in_ready1,in_ready0}));
 pipeline_lane #(.FORMAT(5),.WIDTH(WIDTH),.REGION(0)) lane0(
  .clk(clk),.rst(rst),.ce(in_ready0),.in_valid(in_valid0),.A(x0),.B(y0),.out_valid(out_valid0),.R(f0));
 pipeline_lane #(.FORMAT(5),.WIDTH(WIDTH),.REGION(1)) lane1(
  .clk(clk),.rst(rst),.ce(in_ready1),.in_valid(in_valid1),.A(x1),.B(y1),.out_valid(out_valid1),.R(f1));
 pipeline_lane #(.FORMAT(5),.WIDTH(WIDTH),.REGION(2)) lane2(
  .clk(clk),.rst(rst),.ce(in_ready2),.in_valid(in_valid2),.A(x2),.B(y2),.out_valid(out_valid2),.R(f2));
 pipeline_lane #(.FORMAT(5),.WIDTH(WIDTH),.REGION(3)) lane3(
  .clk(clk),.rst(rst),.ce(in_ready3),.in_valid(in_valid3),.A(x3),.B(y3),.out_valid(out_valid3),.R(f3));
endmodule
```

</details>

## `RTL_proposed_Approx_t_parallel_four_computation_pipeline_power_modes/fixed_point_mul.v`

<details>
<summary>Expand complete source: fixed_point_mul.v</summary>

```verilog
// Four independent pipelines. low_power_mode=0: all advance.
// low_power_mode=1: left pair (0,1) and right pair (2,3) alternate.
// Input transfer occurs at a rising edge only when in_valid && in_ready.
module fixed_point_mul #(parameter WIDTH=8, DEC_POINT_POS=4)(
 input clk,rst,low_power_mode,
 input in_valid0,
 input [WIDTH-1:0] A0,B0,
 output out_valid0,
 output in_ready0,
 output [2*WIDTH-1:0] R0,
 input in_valid1,
 input [WIDTH-1:0] A1,B1,
 output out_valid1,
 output in_ready1,
 output [2*WIDTH-1:0] R1,
 input in_valid2,
 input [WIDTH-1:0] A2,B2,
 output out_valid2,
 output in_ready2,
 output [2*WIDTH-1:0] R2,
 input in_valid3,
 input [WIDTH-1:0] A3,B3,
 output out_valid3,
 output in_ready3,
 output [2*WIDTH-1:0] R3
);
 power_mode_control schedule(.clk(clk),.rst(rst),.low_power_mode(low_power_mode),
  .ready({in_ready3,in_ready2,in_ready1,in_ready0}));
 pipeline_lane #(.FORMAT(2),.WIDTH(WIDTH),.REGION(0),.DEC_POINT_POS(DEC_POINT_POS)) lane0(
  .clk(clk),.rst(rst),.ce(in_ready0),.in_valid(in_valid0),.A(A0),.B(B0),.out_valid(out_valid0),.R(R0));
 pipeline_lane #(.FORMAT(2),.WIDTH(WIDTH),.REGION(1),.DEC_POINT_POS(DEC_POINT_POS)) lane1(
  .clk(clk),.rst(rst),.ce(in_ready1),.in_valid(in_valid1),.A(A1),.B(B1),.out_valid(out_valid1),.R(R1));
 pipeline_lane #(.FORMAT(2),.WIDTH(WIDTH),.REGION(2),.DEC_POINT_POS(DEC_POINT_POS)) lane2(
  .clk(clk),.rst(rst),.ce(in_ready2),.in_valid(in_valid2),.A(A2),.B(B2),.out_valid(out_valid2),.R(R2));
 pipeline_lane #(.FORMAT(2),.WIDTH(WIDTH),.REGION(3),.DEC_POINT_POS(DEC_POINT_POS)) lane3(
  .clk(clk),.rst(rst),.ce(in_ready3),.in_valid(in_valid3),.A(A3),.B(B3),.out_valid(out_valid3),.R(R3));
endmodule
```

</details>

## `RTL_proposed_Approx_t_parallel_four_computation_pipeline_power_modes/floating_point_mul.v`

<details>
<summary>Expand complete source: floating_point_mul.v</summary>

```verilog
// Four independent pipelines. low_power_mode=0: all advance.
// low_power_mode=1: left pair (0,1) and right pair (2,3) alternate.
// Input transfer occurs at a rising edge only when in_valid && in_ready.
module floating_point_mul #(parameter WIDTH=32)(
 input clk,rst,low_power_mode,
 input in_valid0,
 input [WIDTH-1:0] A0,B0,
 output out_valid0,
 output in_ready0,
 output [WIDTH-1:0] R0,
 input in_valid1,
 input [WIDTH-1:0] A1,B1,
 output out_valid1,
 output in_ready1,
 output [WIDTH-1:0] R1,
 input in_valid2,
 input [WIDTH-1:0] A2,B2,
 output out_valid2,
 output in_ready2,
 output [WIDTH-1:0] R2,
 input in_valid3,
 input [WIDTH-1:0] A3,B3,
 output out_valid3,
 output in_ready3,
 output [WIDTH-1:0] R3
);
 power_mode_control schedule(.clk(clk),.rst(rst),.low_power_mode(low_power_mode),
  .ready({in_ready3,in_ready2,in_ready1,in_ready0}));
 pipeline_lane #(.FORMAT(4),.WIDTH(WIDTH),.REGION(0)) lane0(
  .clk(clk),.rst(rst),.ce(in_ready0),.in_valid(in_valid0),.A(A0),.B(B0),.out_valid(out_valid0),.R(R0));
 pipeline_lane #(.FORMAT(4),.WIDTH(WIDTH),.REGION(1)) lane1(
  .clk(clk),.rst(rst),.ce(in_ready1),.in_valid(in_valid1),.A(A1),.B(B1),.out_valid(out_valid1),.R(R1));
 pipeline_lane #(.FORMAT(4),.WIDTH(WIDTH),.REGION(2)) lane2(
  .clk(clk),.rst(rst),.ce(in_ready2),.in_valid(in_valid2),.A(A2),.B(B2),.out_valid(out_valid2),.R(R2));
 pipeline_lane #(.FORMAT(4),.WIDTH(WIDTH),.REGION(3)) lane3(
  .clk(clk),.rst(rst),.ce(in_ready3),.in_valid(in_valid3),.A(A3),.B(B3),.out_valid(out_valid3),.R(R3));
endmodule
```

</details>

## `RTL_proposed_Approx_t_parallel_four_computation_pipeline_power_modes/four_region_normalize.v`

<details>
<summary>Expand complete source: four_region_normalize.v</summary>

```verilog
// Balanced leading-zero detection and normalization in one shared mux tree.
module four_region_normalize #(parameter WIDTH=24)(
 input [WIDTH-1:0] value,
 output [WIDTH-1:0] normalized,
 output [$clog2(WIDTH)-1:0] shift
);
 localparam STAGES=$clog2(WIDTH);
 localparam PAD_WIDTH=1<<STAGES;
 wire [PAD_WIDTH-1:0] data[0:STAGES];
 assign data[0]={value,{(PAD_WIDTH-WIDTH){1'b0}}};
 genvar i;
 generate for(i=0;i<STAGES;i=i+1) begin : stage
  localparam STEP=1<<(STAGES-1-i);
  wire empty=!(|data[i][PAD_WIDTH-1:PAD_WIDTH-STEP]);
  assign data[i+1]=empty?data[i]<<STEP:data[i];
  assign shift[STAGES-1-i]=empty;
 end endgenerate
 assign normalized=data[STAGES][PAD_WIDTH-1:PAD_WIDTH-WIDTH];
endmodule
```

</details>

## `RTL_proposed_Approx_t_parallel_four_computation_pipeline_power_modes/fp8_e4m3_mul.v`

<details>
<summary>Expand complete source: fp8_e4m3_mul.v</summary>

```verilog
// Four independent pipelines. low_power_mode=0: all advance.
// low_power_mode=1: left pair (0,1) and right pair (2,3) alternate.
// Input transfer occurs at a rising edge only when in_valid && in_ready.
module fp8_e4m3_mul #(parameter WIDTH=8)(
 input clk,rst,low_power_mode,
 input in_valid0,
 input [WIDTH-1:0] A0,B0,
 output out_valid0,
 output in_ready0,
 output [WIDTH-1:0] R0,
 input in_valid1,
 input [WIDTH-1:0] A1,B1,
 output out_valid1,
 output in_ready1,
 output [WIDTH-1:0] R1,
 input in_valid2,
 input [WIDTH-1:0] A2,B2,
 output out_valid2,
 output in_ready2,
 output [WIDTH-1:0] R2,
 input in_valid3,
 input [WIDTH-1:0] A3,B3,
 output out_valid3,
 output in_ready3,
 output [WIDTH-1:0] R3
);
 power_mode_control schedule(.clk(clk),.rst(rst),.low_power_mode(low_power_mode),
  .ready({in_ready3,in_ready2,in_ready1,in_ready0}));
 pipeline_lane #(.FORMAT(3),.WIDTH(WIDTH),.REGION(0)) lane0(
  .clk(clk),.rst(rst),.ce(in_ready0),.in_valid(in_valid0),.A(A0),.B(B0),.out_valid(out_valid0),.R(R0));
 pipeline_lane #(.FORMAT(3),.WIDTH(WIDTH),.REGION(1)) lane1(
  .clk(clk),.rst(rst),.ce(in_ready1),.in_valid(in_valid1),.A(A1),.B(B1),.out_valid(out_valid1),.R(R1));
 pipeline_lane #(.FORMAT(3),.WIDTH(WIDTH),.REGION(2)) lane2(
  .clk(clk),.rst(rst),.ce(in_ready2),.in_valid(in_valid2),.A(A2),.B(B2),.out_valid(out_valid2),.R(R2));
 pipeline_lane #(.FORMAT(3),.WIDTH(WIDTH),.REGION(3)) lane3(
  .clk(clk),.rst(rst),.ce(in_ready3),.in_valid(in_valid3),.A(A3),.B(B3),.out_valid(out_valid3),.R(R3));
endmodule
```

</details>

## `RTL_proposed_Approx_t_parallel_four_computation_pipeline_power_modes/pipeline_float_codec.v`

<details>
<summary>Expand complete source: pipeline_float_codec.v</summary>

```verilog
// Shared format-correct packaging around the four-region mantissa core.
// FP32: IEEE encodings, RNE, gradual underflow. Normal finite arithmetic is
// approximate because approx_t_lane remains the mantissa multiplier.
// FP8: E4M3FN, RNE, finite saturation to 448, canonical NaN 0x7f.
module pipeline_float_codec #(
 parameter REGION=0, EB=8, FB=23, CW=24, CF=2, BIAS=127, FINITE_ONLY=0
)(
 input [EB+FB:0] A,B,
 
 input [2*CW-1:0] core_product,
 output [CW-2:0] norm_x,norm_y,
 output reg [EB+FB:0] R
);
 localparam EW=EB+2;
 localparam PW=CW+CF+1;
 localparam DROP=CW-1+CF-FB;
 localparam PAD=CW-1-FB;
 localparam SHIFTW=$clog2(PW+1);
 localparam signed [EW-1:0] MIN_E=1-BIAS;
 localparam signed [EW-1:0] MAX_E=(FINITE_ONLY ? ((1<<EB)-1) : ((1<<EB)-2))-BIAS;
 localparam [EB-1:0] EXP_MAX={EB{1'b1}};
 localparam [EB+FB:0] CANON_NAN=FINITE_ONLY ? {1'b0,{EB{1'b1}},{FB{1'b1}}}
                                                        : {1'b0,{EB{1'b1}},1'b1,{(FB-1){1'b0}}};
 wire sign_r=A[EB+FB]^B[EB+FB];
 wire [EB-1:0] ea=A[EB+FB-1:FB],eb=B[EB+FB-1:FB];
 wire [FB-1:0] fa=A[FB-1:0],fb=B[FB-1:0];
 wire nan_a=(ea==EXP_MAX) && (FINITE_ONLY ? (&fa) : (|fa));
 wire nan_b=(eb==EXP_MAX) && (FINITE_ONLY ? (&fb) : (|fb));
 wire inf_a=!FINITE_ONLY && ea==EXP_MAX && !(|fa);
 wire inf_b=!FINITE_ONLY && eb==EXP_MAX && !(|fb);
 wire zero_a=!(|ea)&&!(|fa),zero_b=!(|eb)&&!(|fb);
 wire [CW-1:0] sa={(|ea),fa,{PAD{1'b0}}};
 wire [CW-1:0] sb={(|eb),fb,{PAD{1'b0}}};
 wire [$clog2(CW)-1:0] za,zb;
 wire [CW-1:0] na,nb;
 four_region_normalize #(CW) an(sa,na,za),bn(sb,nb,zb);
 wire signed [EW-1:0] exp_a=$signed({1'b0,ea})-BIAS+((|ea)?0:1)-$signed({1'b0,za});
 wire signed [EW-1:0] exp_b=$signed({1'b0,eb})-BIAS+((|eb)?0:1)-$signed({1'b0,zb});
 assign norm_x=na[CW-2:0],norm_y=nb[CW-2:0];
 wire [PW-1:0] product=core_product[PW-1:0];
 function [PW-1:0] jam;
  input [PW-1:0] value;
  input [SHIFTW-1:0] amount;
  integer j;
  reg lost;
  reg [PW-1:0] shifted;
  begin
   lost=0;
   for(j=0;j<PW;j=j+1) if(j<amount) lost=lost|value[j];
   shifted=amount>=PW ? 0 : value>>amount;
   jam=shifted;
   jam[0]=shifted[0]|lost;
  end
 endfunction
 reg signed [EW-1:0] exponent;
 reg [PW-1:0] p;
 reg [FB+1:0] rounded;
 reg increment;
 reg [FB-1:0] fraction;
 reg [EB-1:0] encoded_exp;
 reg [SHIFTW-1:0] subshift;
 reg signed [EW-1:0] deficit;
 always @* begin
  exponent=exp_a+exp_b;
  p=product;
  if(product[PW-1]) begin p=jam(product,1);exponent=exponent+1;end
  subshift=0;
  deficit=MIN_E-exponent;
  if(exponent < MIN_E) begin
   subshift=(deficit>=PW) ? PW : deficit[SHIFTW-1:0];
   p=jam(p,subshift);
   exponent=1-BIAS;
  end
  increment=p[DROP-1] && ((|p[DROP-2:0]) || p[DROP]);
  rounded=(p>>DROP)+increment;
  if(rounded[FB+1]) begin rounded=rounded>>1;exponent=exponent+1;end
  fraction=rounded[FB-1:0];
  encoded_exp=rounded[FB] ? exponent+BIAS : 0;
  R={sign_r,encoded_exp,fraction};
  if(FINITE_ONLY) begin
   if((rounded[FB] && exponent>MAX_E) || (encoded_exp==EXP_MAX && (&fraction)))
    R={sign_r,{EB{1'b1}},{(FB-1){1'b1}},1'b0};
  end else if(rounded[FB] && exponent>MAX_E) begin
   R={sign_r,{EB{1'b1}},{FB{1'b0}}};
  end
  if(zero_a || zero_b) R={sign_r,{(EB+FB){1'b0}}};
  if(inf_a || inf_b) R={sign_r,{EB{1'b1}},{FB{1'b0}}};
  if(nan_a || nan_b || (inf_a&&zero_b) || (inf_b&&zero_a)) R=CANON_NAN;
 end
endmodule
```

</details>

## `RTL_proposed_Approx_t_parallel_four_computation_pipeline_power_modes/pipeline_kernel.v`

<details>
<summary>Expand complete source: pipeline_kernel.v</summary>

```verilog
// Three arithmetic register stages. A fourth register in the public lane
// packs the format. Every lane advances independently; rst is synchronous high.
module pipeline_kernel #(parameter WIDTH=8, REGION=0, OUTPUT_FRAC=0, RAW=0)(
 input clk,rst,ce,in_valid,
 input [WIDTH-1:0] x,y,
 output reg out_valid,
 output reg [2*WIDTH-1:0] product
);
 localparam N=2*WIDTH+4;
 localparam AX=(REGION/2)?7:5, AY=(REGION%2)?7:5;
 localparam SX=RAW?0:((WIDTH==24)?WIDTH-9+REGION/2:WIDTH-8);
 localparam SY=RAW?0:((WIDTH==24)?WIDTH-9+REGION%2:WIDTH-8);
 localparam QX=RAW?WIDTH:WIDTH-SX, QY=RAW?WIDTH:WIDTH-SY;
 localparam signed [N-1:0] SCALE=({{(N-1){1'b0}},1'b1}<<(WIDTH-1));
 localparam signed [N-1:0] CX=RAW?((REGION/2?3:1)<<(WIDTH-2)):(AX-4)*(SCALE>>2);
 localparam signed [N-1:0] CY=RAW?((REGION%2?3:1)<<(WIDTH-2)):(AY-4)*(SCALE>>2);
 localparam signed [N-1:0] OFFSET=(4*AX+4*AY-AX*AY)*((SCALE*SCALE)>>4);
 wire signed [N-1:0] xe=$signed({1'b0,x}),ye=$signed({1'b0,y});
 wire signed [N-1:0] dx=xe-CX,dy=ye-CY;
 wire [N-1:0] mx=dx<0?-dx:dx,my=dy<0?-dy:dy;
 wire [QX-1:0] qx=(mx+((SX>0)?(SCALE>>(WIDTH-SX)):0))>>SX;
 wire [QY-1:0] qy=(my+((SY>0)?(SCALE>>(WIDTH-SY)):0))>>SY;
 wire signed [N-1:0] wx=RAW?((REGION%2)?((xe<<1)+xe):xe):((AY==5)?((xe<<2)+xe):((xe<<3)-xe));
 wire signed [N-1:0] wy=RAW?((REGION/2)?((ye<<1)+ye):ye):((AX==5)?((ye<<2)+ye):((ye<<3)-ye));
 wire signed [N-1:0] base=RAW?(((wx+wy)<<(WIDTH-2))-CX*CY):(((wx+wy)<<(WIDTH-3))+OFFSET);
 // S1: quantized distances and corresponding full-precision base.
 reg [QX-1:0] qx1;
 reg [QY-1:0] qy1;
 reg signed [N-1:0] base1,base2;
 reg sub1,sub2,v1,v2;
 // S2: genuine internal multiplication boundary, not output delay registers.
 (* use_dsp="no" *) wire [QX+QY-1:0] multiply=qx1*qy1;
 reg [QX+QY-1:0] p2;
 wire [N-1:0] pe={{(N-QX-QY){1'b0}},p2};
 wire [N-1:0] magnitude=pe<<(SX+SY);
 wire [N-1:0] correction=magnitude^{N{sub2}};
 wire [N-1:0] carry_in={{(N-1){1'b0}},sub2};
 wire [N-1:0] csa_sum=base2^correction^carry_in;
 wire [N-1:0] csa_carry=((base2&correction)|(base2&carry_in)|(correction&carry_in))<<1;
 wire signed [N-1:0] result=csa_sum+csa_carry;
 // S3: sign restoration, CSA plus final addition, and scale conversion.
 always @(posedge clk) begin
  if(rst) begin
   v1<=0;v2<=0;out_valid<=0;product<=0;
   qx1<=0;qy1<=0;base1<=0;base2<=0;sub1<=0;sub2<=0;p2<=0;
  end else if(ce) begin
   v1<=in_valid;v2<=v1;out_valid<=v2;
   qx1<=qx;qy1<=qy;base1<=base;sub1<=dx[N-1]^dy[N-1];
   p2<=multiply;base2<=base1;sub2<=sub1;
   product<=RAW?result:(result >>> (WIDTH-1-OUTPUT_FRAC));
  end
 end
 initial if(WIDTH<8 || REGION<0 || REGION>3 || OUTPUT_FRAC<0 || OUTPUT_FRAC>WIDTH-1)
  $fatal(1,"Invalid pipeline kernel parameters");
endmodule
```

</details>

## `RTL_proposed_Approx_t_parallel_four_computation_pipeline_power_modes/pipeline_lane.v`

<details>
<summary>Expand complete source: pipeline_lane.v</summary>

```verilog
// FORMAT: 0 unsigned, 1 signed, 2 fixed, 3 E4M3FN, 4 binary32, 5 normalized.
// Advance on ce only. out_valid is a one-global-cycle pulse per completion.
// Inactive arithmetic and metadata hold state; source must respect in_ready.
module pipeline_lane #(parameter FORMAT=0, WIDTH=8, REGION=0, DEC_POINT_POS=4,
 parameter IB=(FORMAT==5?WIDTH-1:WIDTH), OB=((FORMAT==3||FORMAT==4)?WIDTH:2*WIDTH))(
 input clk,rst,ce,in_valid, input [IB-1:0] A,B,
 output reg out_valid, output reg [OB-1:0] R
);
 localparam FLOAT=(FORMAT==3||FORMAT==4);
 localparam CW=(FORMAT==4)?24:WIDTH;
 localparam CF=(FORMAT==4)?2:0;
 reg [IB-1:0] ad[0:2],bd[0:2];
 wire [IB-1:0] aa=(ce && in_valid)?A:ad[0];
 wire [IB-1:0] bb=(ce && in_valid)?B:bd[0];
 integer j;
 always @(posedge clk) begin
  if(rst) for(j=0;j<3;j=j+1) begin ad[j]<=0;bd[j]<=0;end
  else if(ce) begin
   ad[0]<=aa;bd[0]<=bb;
   for(j=1;j<3;j=j+1) begin ad[j]<=ad[j-1];bd[j]<=bd[j-1];end
  end
 end
 wire [2*CW-1:0] p3;
 wire v3;
 wire [OB-1:0] packed_result;
 generate if(FLOAT) begin : floating
  localparam EB=(FORMAT==4)?8:4, FB=(FORMAT==4)?23:3;
  localparam BIAS=(FORMAT==4)?127:7;
  wire [CW-2:0] nx,ny;
  pipeline_float_codec #(.REGION(REGION),.EB(EB),.FB(FB),.CW(CW),.CF(CF),.BIAS(BIAS),.FINITE_ONLY(FORMAT==3))
   prepare(.A(aa),.B(bb),.core_product({(2*CW){1'b0}}),.norm_x(nx),.norm_y(ny),.R());
  pipeline_kernel #(.WIDTH(CW),.REGION(REGION),.OUTPUT_FRAC(CF)) arithmetic(
   .clk(clk),.rst(rst),.ce(ce),.in_valid(in_valid),.x({1'b0,nx}),.y({1'b0,ny}),.out_valid(v3),.product(p3));
  pipeline_float_codec #(.REGION(REGION),.EB(EB),.FB(FB),.CW(CW),.CF(CF),.BIAS(BIAS),.FINITE_ONLY(FORMAT==3))
   finish(.A(ad[2]),.B(bd[2]),.core_product(p3),.norm_x(),.norm_y(),.R(packed_result));
 end else if(FORMAT==5) begin : normalized
  pipeline_kernel #(.WIDTH(WIDTH),.REGION(REGION)) arithmetic(
   .clk(clk),.rst(rst),.ce(ce),.in_valid(in_valid),.x({1'b0,aa}),.y({1'b0,bb}),.out_valid(v3),.product(p3));
  assign packed_result=p3;
 end else begin : integer_format
  wire [WIDTH-1:0] ma=(FORMAT!=0 && aa[WIDTH-1])?(~aa+1'b1):aa;
  wire [WIDTH-1:0] mb=(FORMAT!=0 && bb[WIDTH-1])?(~bb+1'b1):bb;
  pipeline_kernel #(.WIDTH(WIDTH),.REGION(REGION),.RAW(1)) arithmetic(
   .clk(clk),.rst(rst),.ce(ce),.in_valid(in_valid),.x(ma),.y(mb),.out_valid(v3),.product(p3));
  wire [2*WIDTH-1:0] rounded;
  if(FORMAT==2 && DEC_POINT_POS>0) begin : fixed_round
   wire sticky;
   if(DEC_POINT_POS>1) assign sticky=|p3[DEC_POINT_POS-2:0];
   else assign sticky=0;
   wire inc=p3[DEC_POINT_POS-1] && (sticky || p3[DEC_POINT_POS]);
   assign rounded=(p3>>DEC_POINT_POS)+inc;
  end else assign rounded=p3;
  assign packed_result=(FORMAT!=0 && (ad[2][IB-1]^bd[2][IB-1]))?(~rounded+1'b1):rounded;
 end endgenerate
 always @(posedge clk) begin
  if(rst) begin out_valid<=0;R<=0;end
  else begin
   out_valid<=0;
   if(ce) begin out_valid<=v3;R<=packed_result;end
  end
 end
 initial begin
  if(FORMAT<0 || FORMAT>5 || (FORMAT==3 && WIDTH!=8) || (FORMAT==4 && WIDTH!=32))
   $fatal(1,"Invalid pipeline format/width");
  if(FORMAT==2 && (DEC_POINT_POS<0 || DEC_POINT_POS>=2*WIDTH))
   $fatal(1,"Invalid fixed-point fractional width");
 end
endmodule
```

</details>

## `RTL_proposed_Approx_t_parallel_four_computation_pipeline_power_modes/power_mode_control.v`

<details>
<summary>Expand complete source: power_mode_control.v</summary>

```verilog
// One shared phase bit, no generated/gated fabric clocks. FPGA FF clock enables
// preserve in-flight state. This is dynamic switching control, not rail gating.
module power_mode_control(input clk,rst,low_power_mode,output [3:0] ready);
 reg phase=1'b0; // FPGA INIT also defines a deterministic OOC power-replay phase.
 always @(posedge clk) begin
  if(rst) phase<=0;
  else if(low_power_mode) phase<=~phase;
  else phase<=0;
 end
 assign ready=rst?4'b0000:(!low_power_mode?4'b1111:(phase?4'b1100:4'b0011));
endmodule
```

</details>

## `RTL_proposed_Approx_t_parallel_four_computation_pipeline_power_modes/signed_int_mul.v`

<details>
<summary>Expand complete source: signed_int_mul.v</summary>

```verilog
// Four independent pipelines. low_power_mode=0: all advance.
// low_power_mode=1: left pair (0,1) and right pair (2,3) alternate.
// Input transfer occurs at a rising edge only when in_valid && in_ready.
module signed_int_mul #(parameter WIDTH=8)(
 input clk,rst,low_power_mode,
 input in_valid0,
 input [WIDTH-1:0] A0,B0,
 output out_valid0,
 output in_ready0,
 output [2*WIDTH-1:0] R0,
 input in_valid1,
 input [WIDTH-1:0] A1,B1,
 output out_valid1,
 output in_ready1,
 output [2*WIDTH-1:0] R1,
 input in_valid2,
 input [WIDTH-1:0] A2,B2,
 output out_valid2,
 output in_ready2,
 output [2*WIDTH-1:0] R2,
 input in_valid3,
 input [WIDTH-1:0] A3,B3,
 output out_valid3,
 output in_ready3,
 output [2*WIDTH-1:0] R3
);
 power_mode_control schedule(.clk(clk),.rst(rst),.low_power_mode(low_power_mode),
  .ready({in_ready3,in_ready2,in_ready1,in_ready0}));
 pipeline_lane #(.FORMAT(1),.WIDTH(WIDTH),.REGION(0)) lane0(
  .clk(clk),.rst(rst),.ce(in_ready0),.in_valid(in_valid0),.A(A0),.B(B0),.out_valid(out_valid0),.R(R0));
 pipeline_lane #(.FORMAT(1),.WIDTH(WIDTH),.REGION(1)) lane1(
  .clk(clk),.rst(rst),.ce(in_ready1),.in_valid(in_valid1),.A(A1),.B(B1),.out_valid(out_valid1),.R(R1));
 pipeline_lane #(.FORMAT(1),.WIDTH(WIDTH),.REGION(2)) lane2(
  .clk(clk),.rst(rst),.ce(in_ready2),.in_valid(in_valid2),.A(A2),.B(B2),.out_valid(out_valid2),.R(R2));
 pipeline_lane #(.FORMAT(1),.WIDTH(WIDTH),.REGION(3)) lane3(
  .clk(clk),.rst(rst),.ce(in_ready3),.in_valid(in_valid3),.A(A3),.B(B3),.out_valid(out_valid3),.R(R3));
endmodule
```

</details>

## `RTL_proposed_Approx_t_parallel_four_computation_pipeline_power_modes/unsigned_int_mul.v`

<details>
<summary>Expand complete source: unsigned_int_mul.v</summary>

```verilog
// Four independent pipelines. low_power_mode=0: all advance.
// low_power_mode=1: left pair (0,1) and right pair (2,3) alternate.
// Input transfer occurs at a rising edge only when in_valid && in_ready.
module unsigned_int_mul #(parameter WIDTH=8)(
 input clk,rst,low_power_mode,
 input in_valid0,
 input [WIDTH-1:0] A0,B0,
 output out_valid0,
 output in_ready0,
 output [2*WIDTH-1:0] R0,
 input in_valid1,
 input [WIDTH-1:0] A1,B1,
 output out_valid1,
 output in_ready1,
 output [2*WIDTH-1:0] R1,
 input in_valid2,
 input [WIDTH-1:0] A2,B2,
 output out_valid2,
 output in_ready2,
 output [2*WIDTH-1:0] R2,
 input in_valid3,
 input [WIDTH-1:0] A3,B3,
 output out_valid3,
 output in_ready3,
 output [2*WIDTH-1:0] R3
);
 power_mode_control schedule(.clk(clk),.rst(rst),.low_power_mode(low_power_mode),
  .ready({in_ready3,in_ready2,in_ready1,in_ready0}));
 pipeline_lane #(.FORMAT(0),.WIDTH(WIDTH),.REGION(0)) lane0(
  .clk(clk),.rst(rst),.ce(in_ready0),.in_valid(in_valid0),.A(A0),.B(B0),.out_valid(out_valid0),.R(R0));
 pipeline_lane #(.FORMAT(0),.WIDTH(WIDTH),.REGION(1)) lane1(
  .clk(clk),.rst(rst),.ce(in_ready1),.in_valid(in_valid1),.A(A1),.B(B1),.out_valid(out_valid1),.R(R1));
 pipeline_lane #(.FORMAT(0),.WIDTH(WIDTH),.REGION(2)) lane2(
  .clk(clk),.rst(rst),.ce(in_ready2),.in_valid(in_valid2),.A(A2),.B(B2),.out_valid(out_valid2),.R(R2));
 pipeline_lane #(.FORMAT(0),.WIDTH(WIDTH),.REGION(3)) lane3(
  .clk(clk),.rst(rst),.ce(in_ready3),.in_valid(in_valid3),.A(A3),.B(B3),.out_valid(out_valid3),.R(R3));
endmodule
```

</details>


# Appendix B — Result fields and complete evidence



The [complete evidence CSV](Documentation/data/proposed_complete_report_evidence.csv) preserves every original numerical/FPGA column at full precision. It contains distinct historical/current numerical jobs and the current FPGA matrix, with an added report_evidence field identifying origin. The [audit manifest](Documentation/data/proposed_complete_report_audit.json) records input/source/XDC/Tcl hashes and evidence counts. The live comparison is unchanged.



| Column family | Meaning and comparison rules |
| --- | --- |
| `job`, `design`, `format` | Unique configuration identity, family and wrapper/core category. Level and width may be encoded in the job name; use that full identity. |
| `record_type` | `fpga` for implemented hardware rows; empty for simulation rows in this snapshot. |
| `status`, `fpga_status` | Main status uses simulation `passed` or FPGA-prefixed status; FPGA-specific status is `passed`/`failed`. Completion is distinct from mathematical exactness. |
| `csv_file`, `vcd_file` | Original simulation numerical trace and switching trace. Usually absolute workspace paths; regenerate if moved or deleted. |
| `recorded_samples`, `samples`, `relative_samples` | Total recorded results, usable finite rows and nonzero relative-error denominators; these counts can differ. |
| `mape_pct`, `mae`, `max_abs_error`, `mismatch_pct` | Error against the benchmark’s mathematical/core reference. Floating-point nonfinite exclusions and zero-reference cases are separate. |
| `rounded_*` | Comparison against exact multiplication rounded to the wrapper’s output format. MAPE, mismatch and denominator counts are separate statistics. |
| `normal_fp32_pairs`, `normal_fp32_mape_pct` | Subset whose exact rounded FP32 result is normal; not simply “normal inputs.” |
| `nonfinite_*`, `invalid_rows`, `zero_reference_errors` | Exclusion/exception counters. Never infer these counts from MAPE alone. |
| `coverage_status`, `fp32_target_pairs`, `fp32_seed`, `stimulus_sha256` | Dataset coverage and reproducibility metadata. Sampled FP32 is not exhaustive. |
| `parallel_lanes`, `pairs_per_lane`, `parallel_input_steps`, `lane_report` | Quad occupancy/accounting. Four lane results per step; per-lane summaries prevent an aggregate from hiding one weak lane. |
| `model_mismatches` | Disagreement with independent approximate arithmetic, distinct from disagreement with exact multiplication. |
| `dut_bits`, `dut_bit_toggles`, `unknown_bit_changes`, `switching_factor` | RTL VCD signal statistics under tracked scope and stimulus; hierarchy/bit-count normalization matters. |
| `switching_scope`, `switching_denominator`, `dut_toggles_per_product` | Explicit scope, normalization and work accounting. Do not equate a normalized factor to watts. |
| `simulation_wall_seconds`, `simulation_vectors_per_second`, `concurrent_workers` | Host/runtime behavior, affected by concurrent jobs; not hardware delay/throughput. |
| `hardware_fmax_mhz`, `fpga_period_ns` | Maximum passing tested routed clock and its period. Missing on timing failures; search budget/resolution limits apply. |
| `hardware_delay_ns`, `fpga_worst_path_delay_ns`, `fpga_core_*` | Implemented delay/core slack and estimated core limit. Not interchangeable with full constrained clock period. Read `fpga_timing_scope`. |
| `fpga_wns_ns`, `fpga_whs_ns`, `fpga_wpws_ns` | Worst setup, hold and pulse-width slack. Passing timing requires all applicable checks plus route/constraint validation. |
| `fpga_luts`, `fpga_flip_flops`, `fpga_dsps`, `fpga_brams`, `fpga_carry_cells` | Resources of the registered implemented benchmark, not just the arithmetic submodule. Current accepted mappings are DSP-free. |
| `fpga_board`, `fpga_part`, `fpga_dsp_mode`, `fpga_vivado_version` | Exact target/implementation context. Part family alone does not specify package or speed grade. |
| `fpga_search_status`, `fpga_search_resolution_ns` | Bracketed versus trial-budget-limited search and frequency-search resolution. |
| `fpga_products_per_cycle`, `fpga_peak_products_per_second` | Ideal peak work rate, assuming occupied lanes. No scheduling/backpressure overhead is modeled. |
| `fpga_dynamic_power_w`, `fpga_static_power_w`, `fpga_total_power_w` | Vivado activity-driven estimates. Whole-device static power and high-precision dynamic rail sums have different reporting precision. |
| `fpga_power_frequency_mhz`, `fpga_ambient_c`, `fpga_power_confidence`, `fpga_power_precision` | Operating point, ambient condition and tool reporting context. Compare common frequency if that is the intended question. |
| `fpga_dynamic_energy_pj_per_product` | Dynamic watts × period ns × 1000 / products per occupied cycle. Full quad occupancy is assumed. |
| `fpga_saif_*`, `fpga_activity_*`, `fpga_source_vcd` | Activity source, replay vectors, hierarchy annotation coverage and unknown-time validation. Deleted SAIF paths are provenance, not promised retained files. |
| `fpga_rtl_sha256`, `fpga_constraints_sha256`, `fpga_stimulus_sha256` | Historical generated RTL/wrapper, XDC and replay-stimulus fingerprints from the actual run. |
| `fpga_image`, `fpga_report_dir`, `fpga_power_report` | Persistent physical image/report evidence where present. A reported directory can survive a failed downstream stage. |
| `fpga_project_dir`, `fpga_work_dir`, `fpga_checkpoint`, `fpga_saif_file` | Transient workspace locations. Current cleanup deliberately removes their contents after reporting. |
| `fpga_cleanup_status`, `fpga_build_artifacts_retained` | Recorded disposition of generated projects/waveforms/checkpoints. |
| `fpga_error` | Stage diagnostic. Missing power due to validation is not zero power and does not automatically invalidate existing arithmetic simulation. |


