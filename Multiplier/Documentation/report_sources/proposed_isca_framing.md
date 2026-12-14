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
