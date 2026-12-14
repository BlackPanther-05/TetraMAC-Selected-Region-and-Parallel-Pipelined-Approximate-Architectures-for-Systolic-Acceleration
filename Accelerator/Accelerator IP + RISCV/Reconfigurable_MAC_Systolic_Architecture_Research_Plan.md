# Detailed Research Plan: Surrounding Architecture for an Existing Four-Lane MAC and Reconfigurable Systolic Fabric

**Document type:** Surrounding-architecture definition, existing-IP integration specification, research plan, and literature-inspired design guide  
**Version:** 0.2 — fixed-MAC surrounding-architecture plan  
**Date:** 2 November 2026  
**Target:** An ISCA-calibre computer-architecture research submission  
**Fixed arithmetic IP:** Existing, completed four-lane MAC macro; each lane computes `a_i * b_i + c_i`  

> **Important research note.** This document is a detailed architecture plan, not a claim that the proposed design is already novel or that ISCA acceptance is assured. The objective is to define a technically coherent design with a defensible novelty hypothesis, a reproducible implementation path, strong baselines, and experiments capable of proving or rejecting the hypothesis. The literature ideas below are design inputs, not permission to reproduce another paper's architecture and rename it.

---

## READ THIS FIRST — scope lock and ownership boundary

**The four-lane MAC is already designed and implemented. This document specifies the surrounding architecture to build around that existing MAC. The MAC itself is not an open design task.** This document is intentionally about the systolic PE wrapper, array topology, data movement, memory hierarchy, partitioning, scheduling, reconfiguration, power management, software interface, and evaluation.

The completed MAC is treated as a fixed arithmetic IP block (a macro from the perspective of the surrounding architecture). The architecture team must inspect the actual MAC RTL, testbench, synthesis reports, and timing reports to understand its interface and implementation constraints. That inspection is required to integrate the macro correctly; it is **not** an invitation to redesign its multiplier, partial-product network, adder, reduction tree, or internal arithmetic.

### Non-negotiable rules

1. **Do not redesign the MAC.** Do not replace its multiplier, adder, reduction structure, signed arithmetic, arithmetic decomposition, or internal pipeline as part of this architecture plan.
2. **Do not assume internal features that have not been observed.** In particular, do not assume per-lane clock enables, per-lane valid/ready, internal accumulator registers, independent lane stalls, or lane-level power domains. Discover whether each exists in the completed RTL.
3. **Do not add an adder after the MAC merely because a systolic array usually has an accumulator.** The existing MAC already computes `a_i*b_i+c_i`. Decide whether `c_i` is used as an external addend, a feedback partial sum, or a value supplied by an internal state mechanism. Add only the registers/muxes needed to feed the existing `c_i` port correctly.
4. **Do not describe lane deactivation as internal MAC reconfiguration unless the existing MAC has that capability.** If not, use external operand isolation, valid masking, scheduling, and whole-macro clock gating only where technically valid. A wrapper cannot stop a combinational multiplier's internal switching by asserting a fictitious clock enable.
5. **Do not equate four independent lanes with a fused wide multiplier.** The four lanes perform four independent `a_i*b_i+c_i` operations. Cross-lane reduction is optional surrounding logic for mappings that genuinely split one output across lanes/PEs; it is not the default lane meaning.
6. **Preserve the completed MAC as a verified black box.** Integration changes should be made in a separate adapter/wrapper. The original MAC source should remain unmodified, version-controlled, and independently regression-tested.
7. **Select surrounding architecture based on the real macro contract.** Latency, initiation interval, signedness, widths, reset, valid/ready, and accumulator semantics must be measured or read from the implementation—not guessed from the high-level equation.

### Required input artefacts for the next architecture-design pass

The project repository should provide the completed MAC RTL and its testbench, module hierarchy, synthesis/statistics report, timing report, and any power/activity report. The four-lane equation is known, but this Markdown file does not contain the MAC source. Therefore the recommendations below define a rigorous integration method and the best default surrounding design; the exact wrapper protocol must be finalised after reading the existing implementation.

### Required output from MAC inspection

Before committing the PE/array RTL, produce a one-page **MAC Integration Contract** with actual values for:

- top module name and exact ports;
- operand/result widths and signedness;
- meaning and width of each `c_i` input;
- combinational or sequential behavior;
- latency and initiation interval;
- input acceptance and output-valid protocol, if any;
- reset/clear behavior, if any;
- whether all lanes advance in lockstep or independently;
- existing lane-enable/clock-enable/operand-isolation controls, if any;
- whether internal state exists and who owns it;
- timing-critical input-to-output paths;
- area and power boundary of the macro;
- legal conditions for holding inputs stable or stopping its clock.

Every architecture choice marked **conditional** in this plan must be resolved against this contract. If an assumption cannot be verified, use the conservative implementation: treat the MAC as a fixed four-lane combinational/sequential block with one shared acceptance/clock protocol, and do not claim lane-level power gating.

---

## 0. Executive design decision

The surrounding architecture should be developed as a **lane-aware, shape-adaptive, multi-task systolic fabric around an existing four-lane MAC macro**. The arithmetic primitive is complete. The research problem is how to schedule and feed its four independent operations, preserve their results, distribute data efficiently, compose multiple MAC instances into useful systolic structures, and reconfigure those structures at low cost.

The fixed arithmetic behavior is:

\[
  r_i[t] = a_i[t] \times b_i[t] + c_i[t], \qquad i \in \{0,1,2,3\}
\]

The surrounding architecture will not change this equation or its internal implementation. It will decide where `a_i`, `b_i`, and `c_i` come from; which lane outputs are architecturally useful for a task; where the updated values are stored; how each MAC instance communicates with neighbours; and how several instances are assigned to one or multiple workloads.

### Recommended mainline surrounding architecture

1. **MAC integration adapter (thin wrapper):** translates the fabric's tile/lane protocol into the actual MAC interface. It contains no replacement arithmetic. It provides external input holding/isolation and output-valid/tag handling only to the extent the existing MAC protocol requires.
2. **QPE (quad-lane processing element):** one existing MAC instance plus operand/weight registers, forwarding registers, lane/task tags, and—only if required by the MAC's `c_i` semantics—external lane-local external accumulator/context/context registers.
3. **Clustered two-dimensional fabric:** QPEs are organised into small physical clusters. Neighbour links are the fast regular path; configurable switches at cluster boundaries stitch clusters into larger logical arrays or isolate them for separate tasks.
4. **Lane-aware distribution and collection:** deliver four independent operand streams to the MAC lanes, preserve lane identity on output, and route results to the correct accumulator/output context. A reduction network is optional and is bypassed for independent outputs.
5. **Banked scratchpad hierarchy:** activation, weight, partial-sum/context, and output storage with bank-aware layouts, partition ownership, and ping-pong tile buffers.
6. **Hierarchical scheduler:** allocate clusters/row groups spatially to tasks first; support tile-boundary time-slicing and dynamic cluster reclamation. Per-lane task sharing inside one MAC is a later option, not the baseline.
7. **Transactional reconfiguration controller:** stage new settings, validate them, drain the affected region, preserve state, isolate boundaries, commit configuration atomically, then resume.
8. **Power/performance manager:** exploit only real controls around or already exposed by the MAC. Operand isolation and clock control are separate; use cluster-level controls where lane-level control is unavailable.
9. **Software mapping/runtime:** a host/RISC-V command queue, tensor descriptors, legal-mode mapper, and performance counters.

### What should be novel

The strongest architecture hypothesis is not that the surrounding architecture has many switches. It is that **the four independent operations exposed by each existing MAC can be treated as first-class scheduling resources and jointly mapped with the surrounding systolic topology and memory layout**. A compact cluster fabric should let one workload use many MAC instances and all useful lanes, while several smaller workloads can occupy isolated partitions without a global crossbar. The mapper should account for lane occupancy, array shape, bank conflicts, output collection, and reconfiguration cost together.

### Priorities

| Priority | Surrounding-architecture work | Why |
|---|---|---|
| **P0 — essential** | MAC integration contract; thin wrapper; QPE; nearest-neighbour dataflow; cluster hierarchy; STITCH/CUT boundaries; banked scratchpad; safe tile-boundary reconfiguration; counters | Establishes a correct and physically plausible architecture around the completed IP. |
| **P1 — likely research differentiators** | Joint lane scheduling + array partition selection; two legal dataflow mappings; bank-aware data layout; compact lane-aware output collector; spatial multi-task execution; tile-boundary cluster reclamation; mapper/cost model | Connects the MAC's actual four-way independence to a distinctive architecture. |
| **P2 — conditional extensions** | Cluster-local reduction/reorder network; row-band composition; sparse/early-exit paths; per-cluster DVFS or physical power gating; per-lane multi-task sharing; auxiliary vector/post-processing unit | Add only when workloads and measurements prove that the benefit exceeds area, timing, memory, and control cost. |

---

## 1. Fixed MAC semantics and integration terminology

### 1.1 What is fixed

The existing MAC has four independent arithmetic lanes:

| Existing MAC lane | Fixed operation | the surrounding architecture's responsibility |
|---|---|---|
| Lane 0 | `r0 = a0*b0 + c0` | Supply operands/addend; preserve and route `r0` with the correct task/output identity |
| Lane 1 | `r1 = a1*b1 + c1` | Same, independently for lane 1 |
| Lane 2 | `r2 = a2*b2 + c2` | Same, independently for lane 2 |
| Lane 3 | `r3 = a3*b3 + c3` | Same, independently for lane 3 |

The four products/results are independent. The surrounding architecture must preserve this separation unless a task descriptor explicitly requests a later reduction of values that contribute to the same output coordinate. No change to the MAC arithmetic is proposed.

### 1.2 What is not yet safe to assume

The equation alone does not tell us whether the existing MAC is combinational, pipelined, internally stateful, or externally handshaked. It also does not establish whether `c_i` is fed by an internal accumulator or supplied as an input on every operation. These details determine the QPE design.

Use the following vocabulary precisely:

- **MAC4 macro:** the already-completed four-lane arithmetic block. Treat its RTL as fixed.
- **MAC adapter:** a wrapper outside the macro that aligns operands, valid bits, tags, and timing with the surrounding fabric.
- **Lane:** one complete independent `a_i*b_i+c_i` operation inside the MAC4 macro.
- **QPE:** one MAC4 macro plus the surrounding operand registers, state/context, forwarding, and control.
- **Cluster:** a physical group of QPEs with local control, buffers, and boundary switches.
- **Partition:** a runtime-assigned connected group of clusters executing one task or tile stream.
- **Lane mask:** an architecture-side indication of which lane results are useful/issued for a task. It is not an internal MAC enable unless the existing macro exposes one.
- **Accumulator context:** state maintained inside the MAC only if the completed macro already has it; otherwise state maintained by the QPE/cluster outside the macro and supplied through `c_i`.
- **Reconfiguration epoch:** one committed set of lane usage, array shape, routes, memory ownership, and power controls.

### 1.3 Three possible meanings of `c_i` — resolve from the existing RTL

| Existing implementation found in RTL | What the surrounding architecture should do | Important caution |
|---|---|---|
| `c_i` is a direct addend input and the MAC has no accumulator/context state | Store the running partial sum outside the MAC and feed that value to `c_i` on the next accepted operation | The external feedback schedule must respect MAC latency and initiation interval. |
| The MAC already contains a lane-local external accumulator/context/state update | Use the existing state/clear/enable protocol; do not add a duplicate accumulator | Determine how context is saved when a PE/cluster changes task. |
| `c_i` is an externally supplied partial sum but a pipeline is present | Use lane-local context registers or a context store around the MAC, with valid/tag alignment | A result cannot be fed back until it is available; recurrence latency may limit one-context-per-lane throughput. |

Because the known operation includes `+ c_i`, the surrounding architecture should **not** add a second arithmetic adder for ordinary accumulation. The natural default, when `c_i` is a direct input, is to hold the current partial sum in a register and feed it into the existing `c_i` port. If the MAC already performs accumulation internally, that external register is unnecessary.

### 1.4 Arithmetic width and correctness contract

Read the exact signedness and widths from the MAC implementation. The surrounding buffers and interconnect must preserve the full result width; they must not silently truncate values to a tensor storage width. The mapper must know whether input values are signed/unsigned, how `c_i` is represented, and whether the result wraps, saturates, or is guaranteed not to overflow.

For reference, a signed full-precision product of `W_a` and `W_b` bits normally requires `W_a + W_b` bits. Summing `K` such products requires additional guard width, typically on the order of `ceil(log2(K))`, subject to exact range analysis. This is a sizing guide for external context storage, not a proposal to change the MAC's internal arithmetic.

### 1.5 Lane usage is not arithmetic fusion

The surrounding architecture's first three operating modes are lane scheduling modes:

- 4 useful lanes: deliver four independent operations to the MAC.
- 2 useful lanes: deliver useful work to two selected lanes and hold/isolate or mark the other two inactive at the adapter boundary, to the extent the fixed macro allows.
- 1 useful lane: deliver one operation and prevent the other lane inputs/results from needlessly toggling or being consumed, where achievable externally.

This is **not** a four-to-one or two-to-one wider multiplier. Structural merging of the MAC's internal regions is outside scope because the MAC is complete. If the actual macro does not provide independent lane enables, the surrounding architecture may reduce externally induced switching by holding inactive lane inputs stable, but it must not claim that the disabled lane's internal clock or leakage has been shut off.

### 1.6 Mapping the four lanes to useful work

The default mapping should map the four lanes to four independent output contexts (for example, four output channels, four output elements, or four independent streams). A dot product's K dimension is normally accumulated over time by repeatedly supplying the updated partial sum through `c_i`, assuming the MAC's latency supports that schedule.

An alternative mapping splits one output's K terms across multiple lanes/PEs and then reduces their partial sums. This can improve parallelism for some shapes but requires explicit output-coordinate tags and a separate reduction operation in the surrounding fabric. Do not route four independent outputs into an adder merely because the hardware has four lanes.

### 1.7 Non-negotiable correctness invariants

1. Lane `i`'s result and context must never be confused with lane `j`'s context.
2. A lane's partial sum must never be combined with another task's or another output coordinate's partial sum.
3. A disabled/unused lane's result must not be accepted as a valid output.
4. Input operands and tags must remain aligned across the actual MAC latency.
5. A configuration change must not reinterpret in-flight MAC results using a new task/partition mapping.
6. Every output must carry or be associated with task ID, partition ID, lane ID, output coordinate, and reconfiguration epoch.
7. The completed MAC RTL remains unchanged; integration assertions and adapters live outside it.

---

## 2. Architectural objectives and non-negotiable invariants

### 2.1 Primary objectives

The surrounding architecture should seek to optimise the following simultaneously:

- High utilisation across rectangular, small, and irregular GEMM shapes.
- Efficient execution of small and lightweight models that cannot fill a large fixed array.
- Lower input-driven switching and better resource matching for workloads that need only one or two of the four lane operations; actual macro power savings must be measured.
- Fast execution for workloads with enough independent parallelism to use all lanes and the full array.
- Concurrent execution of multiple independent inference tasks.
- Low-cost reconfiguration between shapes and task allocations.
- Data reuse and bank utilisation that remain efficient after partitioning.
- A scalable physical design that avoids an unrestricted all-to-all crossbar.
- A simple programming model and predictable correctness rules.

### 2.2 Invariants

These should be enforced by RTL assertions and design reviews:

1. A lane result may update only its own tagged output/context entry unless a descriptor explicitly authorises a reduction operation.
2. No task may read or write another task's private scratchpad region.
3. A partition boundary must block both data propagation and control-state contamination.
4. Reconfiguration must never change a datapath's interpretation while an old-epoch transaction is in flight.
5. A lane that is not assigned work must not have its result consumed. Any associated external context must either retain its valid value or be marked invalid according to the descriptor; do not assume the MAC contains an accumulator.
6. A clock-gated region must not be relied upon to perform a required handshake while its clock is stopped.
7. Every output carries sufficient identity to recover its task, partition, lane, tensor coordinate, and accumulation state.
8. An output reduction may combine only terms belonging to the same task and same output coordinate.
9. The compiler must account for array dimensions, lane count, memory-bank conflicts, and reconfiguration cost—not only operation count.
10. Reported power savings must be measured or defensibly estimated for the complete relevant domain, not inferred from the number of disabled MACs.

---

## 3. Proposed top-level proposed architecture

### 3.1 Functional block diagram

```mermaid
flowchart TB
    HOST[Host processor / RISC-V control core]
    RUNTIME[Runtime and command queue]
    SCHED[Task scheduler and partition allocator]
    CFG[Configuration manager\nshadow registers + commit sequencer]
    PM[Power / performance manager]
    MON[Performance and activity counters]
    DMA[DMA and address-generation engines]
    SPAD[Banked scratchpad\nactivation / weight / psum / output]
    DIST[Hierarchical operand distribution]
    FAB[Reconfigurable systolic fabric]
    COLLECT[Lane-aware output collect / reorder\noptional spatial reduction]
    OUT[Output buffer / completion queue]

    HOST --> RUNTIME
    RUNTIME --> SCHED
    SCHED --> CFG
    SCHED --> DMA
    CFG --> FAB
    CFG --> DIST
    CFG --> COLLECT
    PM --> CFG
    PM --> FAB
    MON --> PM
    FAB --> COLLECT
    DIST --> FAB
    DMA <--> SPAD
    SPAD <--> DIST
    COLLECT --> OUT
    OUT --> RUNTIME
    FAB --> MON
    SPAD --> MON
```

### 3.2 Physical hierarchy

```mermaid
flowchart TB
    subgraph FABRIC[Reconfigurable Compute Fabric]
      subgraph CL0[Cluster 0]
        P00[QPE] --- P01[QPE]
        P00 --- P10[QPE]
        P01 --- P11[QPE]
        P10 --- P11
        LC0[Local cluster controller / buffers]
      end
      subgraph CL1[Cluster 1]
        P02[QPE] --- P03[QPE]
        P02 --- P12[QPE]
        P03 --- P13[QPE]
        P12 --- P13
        LC1[Local cluster controller / buffers]
      end
      subgraph CL2[Cluster 2]
        P20[QPE] --- P21[QPE]
        P20 --- P30[QPE]
        P21 --- P31[QPE]
        P30 --- P31
        LC2[Local cluster controller / buffers]
      end
      subgraph CL3[Cluster 3]
        P22[QPE] --- P23[QPE]
        P22 --- P32[QPE]
        P23 --- P33[QPE]
        P32 --- P33
        LC3[Local cluster controller / buffers]
      end
      CL0 <-->|Configurable boundary link| CL1
      CL0 <-->|Configurable boundary link| CL2
      CL1 <-->|Configurable boundary link| CL3
      CL2 <-->|Configurable boundary link| CL3
    end
```

The diagram is illustrative. The actual cluster dimensions must be selected through synthesis and workload mapping, not assumed to be 2×2. A 4×4 QPE cluster is a reasonable first exploration point; smaller 2×2 clusters offer more partition flexibility but increase boundary and control overhead. The design should compare at least two cluster granularities.

### 3.3 The recommended design principle

**Keep the high-frequency datapath local and regular; put flexibility at hierarchical boundaries.**

- Within each QPE: short lane-local wires and local registers.
- Between neighbouring QPEs: conventional systolic forwarding links.
- Between clusters: configurable boundary muxes/switches and partition isolation.
- At cluster outputs: a compact lane-aware collector/reorder network.
- At the system level: a configuration manager and scheduler that program these local structures.

Do not build a global crossbar between every MAC lane and every scratchpad bank unless measured workload requirements prove that a smaller network is insufficient. An unrestricted crossbar can consume the area, timing, and dynamic power that the new multiplier was intended to save.

---

## 4. Existing MAC4 macro: mandatory analysis and integration strategy (do not redesign)

This section is about understanding and safely using the completed MAC. **It is not a MAC implementation task.** The MAC is a fixed IP boundary. Any lane gating, buffering, context management, tagging, or power control discussed here is implemented outside it unless the feature already exists in the macro and can be used through its documented ports.

### 4.1 Inspect the actual implementation before selecting the QPE

Read the MAC RTL, not just its top-level equation. Trace the four lanes through the hierarchy and answer:

| Inspection item | Exact question | Why the surrounding architecture needs it |
|---|---|---|
| Port contract | What are the exact ports, widths, active polarities, and clock/reset signals? | Defines wrapper wiring and register sizing. |
| Operand semantics | Are `a_i`, `b_i`, and `c_i` signed or unsigned? What does `c_i` represent? | Determines tensor conversion and accumulation mapping. |
| Output semantics | Is `r_i` full precision, truncated, rounded, or saturated? | Determines accumulator/context storage and correctness. |
| Timing | Is the macro combinational or sequential? What is latency and initiation interval? | Determines QPE pipeline and feedback scheduling. |
| Acceptance protocol | Is there `valid/ready`, `enable`, `start/done`, or a fixed-cycle protocol? | Avoids inventing a handshake the macro cannot support. |
| Lane independence | Can the four lanes accept different operands and produce independently valid outputs? | Determines whether lane-level issue is practical. |
| Existing controls | Are there lane enables, common enables, operand holds, reset/clear controls, or clock-gating hooks already present? | Use only controls that actually exist. |
| State ownership | Are accumulators or pipeline registers inside the macro? | Avoids duplicating state or losing context. |
| Sharing | Do lanes share any internal input decode, clock, or arithmetic resources? | Affects the real benefit of external lane isolation. |
| Timing paths | Which input-to-output paths and control paths are critical? | Wrapper muxes must not break frequency. |
| Physical boundary | What is the macro area and clock/power boundary in synthesis? | Enables honest PPA attribution. |
| Switching | Which signals toggle when an unused lane's inputs are held constant? | Establishes whether wrapper isolation saves dynamic power. |

Deliverable: `MAC4_INTEGRATION_CONTRACT.md` in the RTL repository, containing the actual port table, timing, control semantics, and a timing diagram for one operation. The surrounding architecture implementation must reference this contract rather than duplicating assumptions in multiple modules.

### 4.2 The adapter is a shell, not a second MAC

Create one thin `mac4_adapter` module per QPE. Its functions are limited to:

- mapping the fabric's operand buses to the exact MAC ports;
- holding input operands stable when a lane is unused, where safe and supported;
- aligning lane/task/output-coordinate tags with the MAC's actual latency;
- translating a fabric-side issue protocol into the macro's real protocol;
- exposing macro outputs to the QPE result/context path;
- optionally masking invalid results so they cannot update state or enter the collector;
- providing whole-macro clock enable only if the macro is sequential, has a legal enable/clock boundary, and the implementation flow supports it.

The adapter must **not** contain replacement multipliers, a second product adder, an alternative partial-product tree, or an unrequested arithmetic datapath. Do not add a mux on every MAC input without checking whether it affects the macro's critical path; place holding registers before the macro where possible.

Conceptual boundary (signals are illustrative; use the real ports from RTL):

```systemverilog
module mac4_adapter (...);
  // architecture-side request and operand holding
  //   lane_issue[3:0], a[...], b[...], c[...], task_tag, output_tag

  // Existing MAC instance — source and internals remain unchanged
  existing_mac4 u_mac4 (
    // exact port mapping extracted from MAC4_INTEGRATION_CONTRACT.md
  );

  // architecture-side output validity/tag alignment and result routing
endmodule
```

If the macro is not independently handshaked per lane, the adapter must not pretend that it is. It can maintain a lane mask for which results are architecturally consumed, but it may need to issue the entire macro in lockstep or insert harmless/stable values for unused lanes, depending on the observed protocol.

### 4.3 Options for using fewer than four lanes

The objective is to avoid unnecessary activity and avoid allocating memory/array bandwidth to work that is not present. The amount of power actually saved depends on the completed macro's controls and combinational/sequential structure.

| Option | How it works outside/at the existing interface | Advantages | Disadvantages / limits | Recommendation |
|---|---|---|---|---|
| A. Existing per-lane enable, if already present | Drive the documented lane enable for lanes with work; preserve required state semantics | Best potential granularity; no MAC redesign | Must be verified from RTL and reports; an enable may gate only registers, not combinational logic | Use if it genuinely exists. |
| B. Wrapper input holding / operand isolation | When a lane has no work, hold `a_i`, `b_i`, and `c_i` stable at the macro boundary; mask its result-valid | Works with a fixed macro; can reduce combinational switching without changing arithmetic IP | Requires input registers or stable upstream source; may not reduce switching inside shared logic; extra wrapper registers | **Best general fallback when no per-lane enable exists.** |
| C. Output discard only | Let all lanes compute but mark unused results invalid and do not write them | Very low control complexity; correctness is manageable | Usually does not save much internal dynamic power because arithmetic still toggles | Correctness fallback, not a power solution. |
| D. Shared whole-MAC clock gating | Stop the entire MAC clock when the whole QPE has no work | Can reduce sequential clock power; simple if supported | Cannot selectively stop lanes; invalid for a purely combinational macro; must use legal ICG/clock-enable implementation | Use only for whole-MAC idle and sequential macro. |
| E. Pair-level issue scheduling | Arrange work so active operations occupy a supported pair, if the macro has useful pair structure or shared protocol | May simplify external lane streams | Could waste a lane and is only justified by actual physical grouping | Consider only if macro floorplan/interface reveals a pair advantage. |

**Important:** do not claim “two lanes active” means the other two internal multiplier blocks are powered off unless the existing RTL/physical implementation proves that. With a fixed combinational macro, holding inputs stable may reduce dynamic switching, but it does not remove leakage and may not silence shared internal paths.

### 4.4 How to provide the MAC's `c_i` input for systolic accumulation

Since the existing MAC already performs the multiplication and addition, the surrounding PE should normally store the running sum and feed it to `c_i`, rather than attach another adder after the result. Choose the option that matches the actual MAC contract:

**Option A — QPE-local feedback register per lane (preferred when `c_i` is external and recurrence latency permits).**

- Each lane has an external partial-sum/context register associated with the output coordinate currently assigned to it.
- For an accepted K term, the current context value is driven to `c_i`.
- The existing MAC returns `a_i*b_i+c_i`.
- The returned value is written back to that lane's context register after the macro's specified latency.
- The context is cleared/loaded only at a defined output-tile start or context transition.

Advantages: minimal data movement, no duplicate adder, natural output-stationary mapping, low local bandwidth. Disadvantages: consumes local state and may limit throughput if a lane cannot update the same recurrence every cycle due to MAC latency.

**Option B — multi-context accumulator bank beside the QPE.**

- Each lane selects one of several context entries.
- The scheduler interleaves independent output coordinates through the lane.
- Tags identify which context receives a returned MAC result.
- A bypass/forwarding path handles a result that is needed by a subsequent operation before it reaches the context RAM.

Advantages: hides a pipelined MAC's recurrence latency and supports more independent outputs. Disadvantages: adds context RAM/registers, tag matching, bypass logic, and potential read/write-port pressure.

**Option C — cluster scratchpad partial-sum store.**

- Partial sums are read from/written to a banked PSUM store outside the PE.
- The selected context value feeds `c_i`; the result is written back with its output-coordinate tag.

Advantages: supports many contexts and task switching; PE area stays smaller. Disadvantages: extra SRAM bandwidth and latency, possible bank conflicts, more energy per MAC. Use when the active context count exceeds economical local registers.

**Option D — spatial K-split plus explicit reduction.**

- Several PEs/lanes calculate partial sums for the same output coordinate.
- The output collector/reduction network combines those partial sums after the required K partitions complete.

Advantages: exposes parallelism for long K and can reduce serial dependence. Disadvantages: requires reduction hardware, output tags, synchronisation, and additional memory/network traffic. Keep as a selectable mapping, not the default.

Do not use a generic post-MAC adder for Option A/B/C: the `+ c_i` operation is already inside the completed MAC. Adders are required only for combining independently computed partial sums in Option D or for other explicitly requested operations.

### 4.5 MAC latency, initiation interval, and feedback hazards

This is one of the most important integration decisions. If the MAC is combinational, the QPE can typically register its result at the PE boundary, subject to timing. If it is pipelined with latency `L` and initiation interval `II`, the wrapper must delay tags/valid bits by `L` and issue no faster than the true `II`.

For accumulation recurrence, a single context cannot necessarily feed every cycle. Example: if a result for context X returns after `L` cycles, the next K term for X cannot use the updated partial sum until that result is available. Options are:

1. **Stall the same context:** simplest, but may reduce throughput to one update per recurrence latency.
2. **Interleave independent contexts:** issue terms for contexts X/Y/Z/... so that a context is revisited only when its previous result is ready. This is usually the best way to keep a pipelined MAC busy without changing it.
3. **Use an external accumulator bypass:** forward a just-produced result directly to a later `c_i` selection when timing allows. This adds muxing and must be included in the critical path.
4. **Use spatial K-split:** separate partial sums across PEs and reduce them at the end. This changes the dataflow and adds collector work.

The mapper must model recurrence latency separately from MAC initiation interval. A MAC with `II=1` can accept a new independent operation every cycle, but that does not mean one single accumulation context can be updated every cycle if its feedback result has multi-cycle latency.

### 4.6 Should the QPE allow independent lane stalls?

| Adapter model | Description | Advantages | Cost | Mainline choice |
|---|---|---|---|---|
| Lockstep | One request launches all four lane slots; unused slots are held/masked | Simplest alignment with a shared macro protocol | Can waste input slots if the macro lacks lane-level valid | Use if existing MAC is lockstep. |
| Per-lane issue, common macro timing | Lane requests can differ, but all outputs follow one common pipeline schedule | Exploits lane independence without requiring separate clocks | Requires per-lane valid/tag state and careful packing | Preferred if macro ports support independent operands and outputs. |
| Fully independent lane ready/valid | Each lane stalls and retires independently | Maximum flexibility | Highest buffering/control cost; only possible if the macro supports it or wrapper can safely decouple it | Do not assume; evaluate only if interface supports it. |

### 4.7 What can be shared in the surrounding shell

Potentially share: command decode, tile descriptors, configuration distribution, clock-control policy, task metadata, scratchpad banks, and output collection. Preserve independently: lane identity, output-valid state, accumulator contexts, task/coordinate tags, and any lane-specific backpressure that the macro exposes.

A shared register/buffer is acceptable only if its port count and schedule can feed all active lanes at the target initiation interval. Do not claim four-lane throughput from a single-read-port operand memory.

### 4.8 Integration verification before array-scale work

Build a black-box MAC adapter testbench that:

- instantiates the completed MAC without modifying it;
- compares each lane independently against a software/reference equation;
- applies all relevant lane-use masks at the adapter boundary;
- checks that unused outputs cannot corrupt accumulators or output queues;
- verifies latency/II and valid/tag alignment;
- stresses back-to-back operations and recurrence hazards;
- checks reset/clear behavior using only existing MAC controls;
- measures toggle/activity changes for active versus held input lanes;
- verifies the original MAC regression still passes unchanged.

The adapter is accepted only when it preserves the MAC's bit-exact behavior and does not violate its input timing or control protocol.

---

## 5. QPE design: turning the existing MAC4 into a systolic processing element

The QPE is the first architecture-owned compute block. It wraps one completed MAC4 macro and adds only the state and communication required by the chosen mapping. The QPE must not become a second arithmetic engine.

### 5.1 QPE contents

1. One `mac4_adapter` and one instance of the unchanged MAC4 macro.
2. Four-lane operand injection registers or skid buffers, sized to the real macro acceptance rate.
3. Activation and weight holding/forwarding registers for the selected dataflow.
4. Lane/task/output-coordinate tag pipeline aligned to the MAC latency.
5. External accumulator context registers only if the MAC's `c_i` port is externally driven and the MAC has no internal accumulation state.
6. Context selection/bypass logic if multiple output contexts are interleaved to hide recurrence latency.
7. Neighbour forwarding registers and cluster-boundary input muxes.
8. Output-valid and lane-aware result routing.
9. QPE/cluster mode state, operand isolation, and local counters.
10. Optional sparse-valid metadata only if sparse workloads are part of the evaluated architecture.

Do not place a duplicate multiplier or an extra sum adder in the QPE's ordinary accumulation path. The MAC's existing `+c_i` is the arithmetic accumulation step. The QPE stores/selects the value that is presented to `c_i`.

### 5.2 Where should the four lanes map?

The mapper should evaluate the following lane interpretations. The best one depends on target matrix/tensor shapes and the MAC's independent input/output interface.

| Mapping | Lane 0–3 represent | Benefit | Risk / requirement | Recommendation |
|---|---|---|---|---|
| Four output contexts | Four output elements/channels, each accumulating its own K sequence | Natural match to four independent MAC results; no cross-lane reduction | Needs four independent `a/b/c` streams and context tags | **Default mapping to evaluate first.** |
| Four independent streams/tasks | Four unrelated input streams within one QPE | Fine-grained sharing for small independent inferences | Needs independent operand delivery, state, output route, and task protection | Advanced mode; likely too much P0 control. |
| Four batch elements | Same model/weights applied to four inputs | Reuses common weights and control | Requires broadcast/multicast of weights and independent activations/contexts | Good where batch/streaming workload supports it. |
| K-split partial sums | Four lanes calculate partial sums of one output | Parallelises long reductions | Requires explicit inter-lane/PE reduction and may waste independent-lane semantics | Optional mode, benchmark only when K is long. |
| Mixed mapping | Some lanes are output contexts, others serve another group | Potentially reduces tail waste | Irregular buffer/collector requirements and complex scheduling | P2; only if mapper shows clear benefit. |

### 5.3 Dataflow modes to evaluate

Choose dataflow at cluster or partition granularity before considering per-PE arbitrary switching. The actual direction of operand forwarding must be matched to the MAC's `a_i` and `b_i` ports and the physical placement of the adapter registers.

| Dataflow | Stationary value | Streamed value | `c_i` / partial-sum handling | Best use |
|---|---|---|---|---|
| Weight-stationary (WS) | Weights | Activations | Context supplied per lane through `c_i` or existing MAC state | Reuse weights across many activation positions/batches |
| Output-stationary (OS) | Output/partial sum | Activations and weights | Keep lane context local; feed it into `c_i` for each K term | Minimise partial-sum movement; strong default for GEMM |
| Input-stationary (IS) | Activations | Weights | Context local or exported at tile boundary | Reuse activations across multiple filters/output channels |
| Hybrid by cluster/column group | Varies by cluster | Varies by cluster | Local context plus explicit output route | Diverse operator shapes; additional config complexity |

**Recommendation:** implement an OS-style baseline first if local context can feed `c_i` efficiently. Add WS as a second mode if weight reuse is important for the target models. If the existing MAC's operand ports/latency make a different mode clearly superior, follow the measured interface constraints. A FEATHER-like mixed mapping is a useful later capability, but do not make every PE independently programmable in the first iteration.

### 5.4 Forwarding paths

A regular baseline is a two-dimensional nearest-neighbour network:

- Activation stream: typically horizontal or vertical, selected by the chosen mapping.
- Weight stream: uses the orthogonal direction where that improves reuse.
- Partial sum/context: stays local for OS unless K-split or an output export is selected.
- Completed outputs: leave through the cluster collector with task/lane/coordinate tags.

Prefer a fixed low-latency neighbour path inside the cluster and configurable muxes only at injection points and cluster boundaries. Every extra forwarding choice should correspond to a documented workload mapping.

### 5.5 QPE control state

Suggested QPE/cluster-side fields:

- `dataflow_mode` (OS/WS/optional IS);
- `lane_issue_mask` (the surrounding architecture scheduling metadata, not a claim of internal MAC enable);
- per-lane input-valid and result-valid tracking consistent with the real macro protocol;
- `left_source`, `top_source` (local / neighbour / injection / zero/held);
- horizontal/vertical forwarding enables;
- `context_select` or accumulator-bank pointer if external accumulation is used;
- `context_clear/load/commit` controls outside the MAC;
- `partition_id`, `task_id`, output-coordinate tags, and epoch;
- output route and optional reduction-group ID.

Use cluster-level configuration broadcast for common settings. Keep only small local state in each QPE to avoid a large per-PE control register file.

---

## 6. Reconfigurable array and cluster hierarchy

### 6.1 Why clusters are the right unit

The full array should be organised as a grid of clusters, each containing a modest regular systolic subarray. This is a compromise between:

- A monolithic mesh, which is efficient for one large GEMM but poor for concurrent small tasks.
- Many independent tiny arrays, which are easy to partition but can lose data reuse and need a larger switching network to combine.
- A fully connected all-to-all fabric, which is flexible but costly in wires, muxes, and energy.

### 6.2 Cluster size choices

| Cluster size | Advantages | Disadvantages | When to choose |
|---|---|---|---|
| 2×2 QPE | Fine partition granularity; short local wires; many small tasks can coexist | More boundary switches and controllers per QPE; smaller local reuse window | Very small edge workloads or high task concurrency |
| 4×4 QPE | Good balance of local reuse, manageable boundary, and partition flexibility | Not ideal for very large matrix tiles; cluster size may not match all shapes | **Recommended first implementation candidate** |
| 4×8 / 8×4 QPE | Better aspect-ratio match for some GEMM shapes | More complex boundary logic; asymmetric cluster | Compare if target models have strong aspect-ratio bias |
| Large 8×8+ QPE | Better long-range local data reuse, fewer cluster boundaries | Coarser task partitioning and less adaptability to small tasks | Throughput-oriented, fewer concurrent tasks |

Do not finalise cluster size from intuition alone. Sweep 2×2, 4×4, and at least one elongated cluster using a mapping simulator and synthesis estimates.

### 6.3 Cluster stitching options

**Option A — fixed independent clusters.** Each cluster is a standalone systolic array.  
Pros: simplest timing, easiest multi-task isolation, no global reconfiguration path.  
Cons: one large task cannot borrow idle compute from a neighbouring cluster; fragmentation can waste capacity.

**Option B — configurable nearest-neighbour stitching (recommended).** Boundary switches can either isolate clusters or connect their horizontal/vertical streams to create larger logical arrays.  
Pros: regular locality, low switch complexity, supports one large task or several smaller partitions, maps well to floorplanning.  
Cons: only supports connected geometric groupings; some arbitrary shapes cannot be composed.

**Option C — hierarchical crossbar / Benes / full NoC.**  
Pros: arbitrary or near-arbitrary connectivity; flexible routing and spatial reduction.  
Cons: wire and switch area, control, buffering, congestion, timing closure, and dynamic energy can dominate. Use only if measured workloads require it.

**Recommendation:** Option B for the main the surrounding architecture design. Add a small cluster-output routing/reduction fabric rather than a fabric-wide crossbar.

### 6.4 Boundary switch modes

Each boundary should support a restricted set of operations:

1. **STITCH:** neighbour clusters are part of the same logical array; stream/forward paths continue across the boundary.
2. **CUT:** boundary is isolated; no data or partial sum crosses to another task.
3. **BYPASS:** selected path bypasses a local cluster/row when a shorter path is useful and correctness is maintained.
4. **INJECT/EJECT:** boundary accepts a new operand stream or exports a completed output.

A small, regular 2:1 or 2×2 switch at a boundary is preferable to a general router. Boundary control should be set once per reconfiguration epoch, not re-decoded on every cycle.

### 6.5 Array shapes and legal partition patterns

Support a set of legal rectangular partitions that the compiler can reason about:

- Whole fabric: one partition.
- Two horizontal halves.
- Two vertical halves.
- Four quadrants.
- A contiguous group of two or four clusters in a row/column.
- One large partition plus one or more smaller edge partitions if boundary topology supports it.

Avoid unrestricted arbitrary PE-level partitions in the first implementation. They complicate boundary isolation and create a difficult search space. The compiler should enumerate only legal shapes and select among them.

### 6.6 Partition ownership

Every active partition must own:

- Unique task/context ID.
- Its active row/column/cluster bitmap.
- architecture-side lane-use policy.
- Input/weight/output buffer allocation.
- Dataflow mode.
- Dimension/stride/tiling descriptor.
- Completion and exception status.
- Performance counters.

A partition may share read-only weights only when the memory/interconnect supports multicast safely and both tasks truly use identical data. Otherwise, treat memory ownership as private to avoid accidental aliasing.

---

## 6A. Joint lane scheduling and systolic-array composition

This is the central the surrounding architecture design space: the completed MAC provides four independent arithmetic slots, while the surrounding fabric determines how many of those slots are fed with useful work and how many MAC instances are joined into a logical array.

### 6A.1 Two coupled allocation dimensions

At runtime, the surrounding architecture makes two distinct decisions:

1. **Intra-QPE lane-use decision:** for each MAC instance, which of its four independent operations are assigned useful work in this tile/epoch?
2. **Inter-QPE spatial decision:** which QPEs/clusters are connected and assigned to each task?

The combined resource state can be represented as:

```text
Task / tile descriptor
  ├── lane_use_mask per QPE or cluster (4 bits per MAC, where supported)
  ├── active cluster bitmap
  ├── legal array geometry (rows × columns)
  ├── dataflow mode
  ├── operand / output bank mapping
  ├── c_i context policy (internal state / local context / context SRAM)
  └── output collection / optional reduction route
```

Do not assume a single lane mask can be broadcast to the entire array. Different clusters may have different tail utilisation or task owners. The initial design should support a lane-use mask per cluster, with per-QPE override only if the target workloads justify the config storage and routing.

### 6A.2 Candidate allocation granularities

| Granularity | Control state | Benefit | Cost | the surrounding architecture decision |
|---|---|---|---|---|
| One global mask | One 4-bit mask for all MAC instances | Minimal config | Cannot adapt different clusters/tasks | Baseline for initial debug only |
| Per-partition mask | One mask per task/partition, broadcast to its QPEs | Good compromise; aligns with cluster scheduling | Tail rows/columns may still be underfilled | **P0/P1 mainline** |
| Per-cluster mask | One mask for each physical cluster | Supports heterogeneous concurrent tasks and edge tiles | More registers and mapper states | **Recommended once multiple clusters work** |
| Per-QPE mask | One mask per MAC instance | Highest mapping freedom | Config bandwidth, tag/valid complexity, irregular dataflow | P2 unless needed by measurements |
| Per-lane task ownership | Each independent lane can belong to a different task | Very fine-grained packing | Four operand streams, contexts, tags, arbitration and isolation per QPE | Research extension, not first implementation |

### 6A.3 Legal modes to support first

1. **One large task:** all clusters stitched; each MAC uses all lanes that have work; one partition owns the full fabric.
2. **Two spatial tasks:** two disjoint cluster groups; independent task descriptors, memories and lane-use masks.
3. **Four small tasks:** four independent cluster groups if the physical cluster count allows it; otherwise emulate with scheduling.
4. **One large + one small:** asymmetric partition sizes; the large task receives most clusters, the small task gets a compact partition.
5. **One task with lane underfill:** all clusters belong to one task, but a tail tile uses only the lanes with valid outputs; unused lane inputs are isolated/held where possible.
6. **Reclaimed partition:** when a task ends or reaches a safe boundary, adjacent idle clusters are stitched into a waiting task.

### 6A.4 Joint mapper objective

The mapper should not maximise lane utilisation in isolation. It should select a legal configuration `c` based on:

\[
  c = (L, G, D, B, C, O)
\]

where `L` is lane-use assignment, `G` is cluster geometry, `D` is dataflow, `B` is scratchpad bank/layout assignment, `C` is context/accumulator policy, and `O` is output collection/reduction mode.

For a deadline-constrained task, a useful objective is to minimise estimated energy subject to latency and resource constraints:

\[
  \min_c E(c) \quad \text{subject to} \quad T(c) \leq T_{deadline},\; BW(c) \leq BW_{available},\; A(c) \leq A_{available}
\]

For unconstrained comparison, report throughput, energy per operation, and EDP as separate objective views rather than collapsing all results into one arbitrary score. Include the cost to enter/leave configuration `c`:

\[
  E_{total}(c) = E_{execute}(c) + E_{reconfigure}(c), \qquad
  T_{total}(c) = T_{reconfigure}(c) + T_{execute}(c)
\]

### 6A.5 Scheduling algorithm to implement first

A simple deterministic policy is preferable to an opaque online optimiser for the first paper:

1. Enumerate legal cluster geometries and dataflow options offline for each operator/tile shape.
2. For each candidate, estimate useful MAC lane slots, QPE utilisation, scratchpad-bank conflicts, output collector demand, and context recurrence stalls.
3. Reject candidates that violate task memory/cluster ownership or have infeasible throughput.
4. Retain a small Pareto set of energy, latency, and area-compatible mappings.
5. At runtime, select among these using available clusters, task priority/deadline slack, and queue occupancy.
6. Reconfigure only at tile/layer-safe boundaries; include measured switch/drain overhead in the selection.
7. Feed counters back to update cost-model calibration, not to change mappings unpredictably each cycle.

This design is easier to explain and validate than a general learned controller. A learned policy may be evaluated later against the deterministic mapper, but it should not be the main novelty until the hardware mechanism is established.

### 6A.6 Essential ablations

Compare: fixed four-lane scheduling; architecture-side lane-use scheduling only; cluster composition only; joint lane + cluster mapping; joint mapping without bank-awareness; joint mapping with output collector disabled; static partitioning versus safe-boundary reclamation. This is the direct evidence for the central architecture claim.

---

## 7. Operand distribution, collection, and reduction fabric

This is one of the most consequential design decisions. The custom multiplier may be exceptionally efficient, but a costly distribution/reduction network can erase that benefit.

### 7.1 Distribution network choices

| Topology | What it does | Advantages | Disadvantages | Fit for the surrounding architecture |
|---|---|---|---|---|
| Nearest-neighbour forwarding | Values move from PE to PE | Low area, wires are local, classic systolic reuse | Rigid, slow to load distant PEs, difficult arbitrary mappings | Baseline inside clusters |
| Row/column broadcast buses | Deliver a value to multiple PEs in a row/column | Simple broadcast and good reuse | Large fanout/capacitance; bus congestion | Use locally inside small clusters |
| Hierarchical tree | Distribute to cluster/PE groups | Efficient structured multicast | Tree configuration and buffering; root bandwidth bottleneck | Good for cluster input injection |
| Crossbar | Any source to any destination | Very flexible, low logical hop count | O(N²) crosspoints/wires, area/power/timing costs | Avoid globally |
| Benes network | Multi-stage rearrangeably non-blocking permutation network | Flexible source-destination routing with less than full crossbar growth | Multiple stages, route setup, buffering/control complexity | Consider only for selected cluster-level routes |
| FEATHER-style point-to-point with layout-aware reorder | Pre-arrange data in buffers and simplify compute-side distribution | Avoids expensive arbitrary distribution in the compute fabric | Requires careful buffer layout and dataflow-layout co-search | Strong design inspiration |

**Recommended:** nearest-neighbour systolic links inside clusters + a hierarchical cluster injection/broadcast network + scratchpad bank mapping that is aware of the selected dataflow. The architecture should avoid moving values through a global arbitrary network when they can be laid out in the right bank and delivered through regular local wires.

### 7.2 Output collection is not the same as output reduction

The surrounding architecture must support two distinct output cases:

1. **Independent output collection:** lane 0–3 each produce a separate result. Route each result to its own output queue/bank with tags. Do not add them together.
2. **Explicit spatial reduction:** several PEs/lanes contribute partial sums to the same output coordinate. Route and add only those terms, based on the mapping descriptor.

For the primary four-independent-lane contract, independent output collection is the default. Spatial reduction is a separately configured capability.

### 7.3 Output network options

**A. Simple bank-select mux (lowest complexity).** Each QPE/cluster selects one of a small number of output banks. Good for independent lane outputs and regular mappings. Limited if many outputs need arbitrary reordering.

**B. Hierarchical collector (recommended first).** Each cluster has local lane-to-bank steering; cluster outputs use a narrow 2×2 or 4×4 stage network. The network supports pass, swap, and optional add. This covers regular reorder and small reductions without a full global fabric.

**C. Multi-stage butterfly / BIRRD-like network.** Can reorder outputs while reducing them, potentially creating next-layer-friendly layouts. This is appropriate if dataflow changes would otherwise cause bank conflicts or off-chip layout conversions.

**D. Full all-to-all reduction fabric (MAERI/SIGMA-style).** Maximum generality for arbitrary reduction trees and irregular shapes, but high hardware and control cost. It is not justified solely by having four independent lanes.

### 7.4 Proposed the surrounding architecture Output Reorder-and-Collect (ORC) network

A proposed, deliberately constrained network:

- **Stage 0 — lane steering:** each existing MAC4 lane selects `local_acc`, `cluster_export`, or `optional_reduce_input`.
- **Stage 1 — local 4-way permutation:** a 4×4 lane-to-bank permutation or a small 2×2 switch network with pass/swap routes.
- **Stage 2 — cluster collection:** outputs are tagged and forwarded to the owning scratchpad bank or output queue.
- **Optional adder node:** only on explicitly declared reduction edges; it must not be in the path for four independent outputs.
- **Optional broadcast:** only for cases where one completed result is required by multiple next-stage consumers.

This is **inspired by**, not a copy of, FEATHER BIRRD. The research opportunity is to exploit the existing MAC4's lane identity and the cluster structure to create a smaller, lower-overhead collection network tailored to independent outputs and selected reductions.

### 7.5 Should the surrounding architecture implement MAERI ART or SIGMA FAN?

Not as an automatic default. Both ART and FAN address contention and flexible mapping in reduction trees. Since each existing MAC4 lane already has its own `+ c_i` operation and accumulator, a separate wide reduction tree is unnecessary for ordinary four-output execution.

Implement a configurable reduction structure only if one or more of these are part of the target workloads:

- K-dimension split across several lanes/PEs.
- Multiple PE outputs contribute to one output tensor coordinate.
- Irregular or variable-sized dot products need multiple independent reduction groups.
- Global output layout conversion can be merged with partial-sum reduction.

If needed, compare:

- A conventional binary tree.
- A forwarding tree (ART/FAN-inspired).
- A staged reorder-and-add network (BIRRD-inspired).

A good the surrounding architecture result may be that a **small, cluster-local forwarding reduction network** provides the needed flexibility at much lower area than a global network. That is a testable design hypothesis, not a guaranteed result.

---

## 8. Scratchpad, banking, and data-layout architecture

FEATHER's key lesson for the surrounding architecture is that dataflow flexibility alone is insufficient. A theoretically ideal PE mapping can stall if the activation/weight layout maps simultaneously requested words to the same SRAM bank. The surrounding architecture must co-design array configuration and scratchpad layout.

### 8.1 Required storage structures

| Storage | Purpose | Suggested organisation |
|---|---|---|
| Activation scratchpad (A-SPAD) | Input tensors/activation tiles | Multi-bank; bank mapping matched to active columns/lanes |
| Weight scratchpad (W-SPAD) | Filter/weight tiles | Multi-bank or local cluster weight stores; weight-stationary support |
| Partial-sum/accumulator storage | State when a dot product spans multiple tiles or a PE context is switched | Lane/task tagged; local accumulator preferred for on-going tile |
| Output buffer (O-BUF) | Completed output tiles before DMA/writeback | Banked by output coordinate/partition |
| Descriptor/configuration buffer | Commands and precomputed routing/config words | Small SRAM/FIFO, double-buffered if mapping changes frequently |
| Optional line/patch buffer | Convolution input windows | Only if convolution is a major target and a direct streaming map is used |

### 8.2 Ping-pong buffering

Use ping-pong buffers for streaming input/weight tiles where the bandwidth and area budget permit:

- Buffer PING feeds the active tile.
- Buffer PONG receives the next tile through DMA.
- At a tile boundary, pointers swap.
- DMA for the next tile overlaps current compute.
- Output collection must preserve bank ownership and task tags.

Ping-pong buffering is especially important if the array reconfigures between layer mappings; the next tile's data layout can be prepared while the current tile executes.

### 8.3 Banking strategy options

**Simple modulo banking:** bank = address modulo number of banks. Very easy, but it may cause repeated conflict patterns for strided tensor accesses.

**XOR / swizzled banking:** combine low and higher address bits to distribute stride patterns. More robust for some structured accesses but must be analysed against actual tensor dimensions.

**Layout-specialised banking:** choose physical layout per layer or task, then let the compiler map the tensor so simultaneous lane/cluster reads go to distinct banks. This is the most promising path if FEATHER-like dataflow/layout co-switching is central to the paper.

**Per-task private banks:** easiest for isolation and concurrent tasks, but can waste capacity and make memory capacity fragmented.

**Shared bank pool with ownership tags:** better capacity utilisation, but requires arbitration, quotas, and protection.

**Recommendation:** use a shared physical SRAM pool divided into bank groups, with per-partition ownership/allocation and a mapping compiler that is aware of bank conflicts. Reserve at least one independently addressable bank group per active partition for the P0 multi-task demonstration.

### 8.4 Data-layout co-configuration

The configuration descriptor should identify:

- Tensor dimension order (e.g., channel-major / row-major / tiled layout).
- Tile dimensions.
- Bank mapping/swizzle mode.
- Which data are stationary.
- Which data are streamed and in what order.
- Output layout expected by the next layer.

A layout change should ideally be produced during output collection/reduction instead of a separate full-tensor transpose. However, include an explicit conversion path for cases where in-place layout generation is not possible.

### 8.5 Scratchpad arbitration and bandwidth

For each task, calculate the minimum required read/write bandwidth for its chosen mapping. Do not assume a single bank can provide four independent lane operands plus neighbour injection every cycle.

Measure:

- Reads per cycle per tensor type.
- Writes per cycle to output banks.
- Bank conflicts and replay/stall cycles.
- DMA overlap efficiency.
- Utilisation of each bank group.
- SRAM energy per inference.

The mapper must be able to reject a compute mapping that would create a memory bottleneck even if its theoretical MAC utilisation is high.

---

### 8.6 Derive memory and port requirements from the completed MAC's real service rate

Do not decide scratchpad bank count by choosing a convenient power of two. Start from the number of independent lane operations the fixed MAC can accept and the actual initiation interval.

Let:

- `Nq` = number of QPEs receiving work;
- `q_j` = number of useful lane operations issued to QPE `j` in a cycle, from 0 to 4;
- `II` = initiation interval of the completed MAC (from the integration contract);
- `f` = clock frequency;
- `W_a`, `W_b`, `W_c`, `W_r` = actual operand/addend/result widths.

If all lanes require distinct operands and no reuse is available, the upper-bound raw data rates are:

\[
B_A = \frac{f}{II}\sum_{j=0}^{N_q-1} q_j W_a, \qquad
B_B = \frac{f}{II}\sum_{j=0}^{N_q-1} q_j W_b
\]

If `c_i` is supplied externally from a context store, include its read bandwidth and the result write bandwidth:

\[
B_C = \frac{f}{II}\sum_j q_j W_c, \qquad
B_R = \frac{f}{II}\sum_j q_j W_r
\]

These are bit/s upper bounds before reuse, compression, buffering, or local forwarding. If `c_i` is held in lane-local registers, `B_C` is a local register-file bandwidth rather than a scratchpad bandwidth. If the completed MAC owns the accumulator internally, do not provision an external `c_i` read/write path unless the integration contract shows that one is required.

**Memory/operand delivery options:**

| Option | Organisation | Advantages | Disadvantages | Best use |
|---|---|---|---|---|
| Per-lane operand banks | Dedicated A/B bank or register file slice for each lane | Predictable conflict-free access; simple lane mapping | Area and bank fragmentation; more write ports/replication | Small high-throughput cluster if area permits |
| Shared banked SRAM + local lane registers | Several SRAM banks feed local operand registers; local registers fan out to lanes | Good area/bandwidth compromise; supports ping-pong load | Bank-conflict analysis and steering required | **Recommended mainline.** |
| Broadcast/multicast | One fetched operand is sent to multiple lanes/QPEs that need the same value | Reduces SRAM reads and memory energy | Requires identical operand-use pattern, fanout buffering, and timing control | Weight reuse or batch-like mappings |
| Cluster-local replicated buffers | Replicate small weights/activations near clusters | Reduces long wires and bank contention | Replication storage/write traffic | When placement/routing or read bandwidth dominates |
| Global multiported register file | Many independent reads/writes from all lanes | Flexible and easy to describe | Multiport SRAM/register-file area and energy can become prohibitive | Avoid as default |

The output path must be provisioned for up to four independent results per accepted MAC operation when all lanes are useful. Place a small result FIFO or output staging registers near each QPE/cluster so the MAC is not stalled by a remote output bank or an arbitration cycle. The collector then drains these queues at the rate supported by the banked output buffer.

**Mandatory analysis:** for every candidate dataflow, count unique A/B values fetched, values forwarded spatially, local context reads/writes, result writes, and bank conflicts per tile. The best architecture may deliberately use a lower number of active lanes if the scratchpad cannot feed all four efficiently; a nominally four-lane mode that stalls on every cycle is not a peak-throughput mode.

---

## 9. Multi-task scheduling and context management

### 9.1 The two scheduling dimensions

The surrounding architecture should support both:

- **Spatial multiplexing:** simultaneous tasks occupy different physical clusters/array partitions.
- **Temporal multiplexing:** one partition is reassigned to a different task at a safe boundary.

The initial implementation should prioritise spatial multiplexing and add tile-boundary temporal multiplexing. Cycle-level preemption is not required for the first paper and can impose disproportionate context-state and verification cost.

### 9.2 Scheduling granularity options

| Granularity | What changes owner? | Benefits | Costs / risks | Recommendation |
|---|---|---|---|---|
| Whole array | All QPEs change task | Minimal state/control complexity | No concurrent tasks; poor small-task utilisation | Baseline only |
| Cluster | Whole clusters assigned to tasks | Natural isolation and banking; moderate scheduling complexity | Some fragmentation | **Recommended P0** |
| Row/column band | Contiguous groups of QPE rows/columns | Good for systolic flow and FEATHER-like mappings | Boundary and memory layout need careful design | **Recommended P1** |
| Individual QPE | Each PE can be allocated independently | Fine spatial packing | Complex connectivity, tags, and fragmentation | Future option |
| Individual lane | Each existing MAC4 lane can run a different task | Very fine sharing; exploits independent outputs | Four task operand streams per PE, four contexts, buffer ports, cross-task isolation, control overhead | Stretch goal; only after cluster scheduling works |
| Time-slice at arbitrary cycle | Task changes at any cycle | Low response latency | Must preserve pipelines, forwarding, and accumulation state | Avoid initially |
| Time-slice at tile/layer boundary | Task changes when a tile or layer is drained | Simpler correctness and lower state cost | Task may wait until boundary | **Recommended** |

### 9.3 Per-task context

For each running or ready task, retain:

- Task ID and priority/deadline.
- Tensor base pointers and dimensions.
- Tile indices and current K/M/N progress.
- Lane mask.
- Assigned cluster/row/column mask.
- Dataflow and layout configuration.
- Accumulator/partial-sum state that cannot be recomputed.
- Input/weight buffer pointers.
- Output destination and completion state.
- Performance counters and fault flags.

A task context need not copy every PE register if the scheduler only changes ownership at tile boundaries and the compiler ensures that all partial sums are committed to a scratchpad/checkpoint location before release.

### 9.4 Static versus dynamic resource allocation

**Static allocation:** compiler determines partition sizes before execution. This is deterministic and should be the initial baseline.

**Dynamic allocation:** scheduler observes queues/utilisation/deadlines and redistributes idle clusters at safe boundaries. This is more powerful but requires a cost model and reconfiguration cost accounting.

**Hybrid allocation (recommended):** compiler generates several legal mappings and resource options for each task; the runtime scheduler chooses among them using current queue state and measured/estimated latency/energy.

### 9.5 Fairness and QoS

Support a simple policy first:

1. Admit tasks whose resource/memory requirements fit.
2. Prioritise tasks by deadline slack or fixed priority.
3. Allocate one or more contiguous cluster groups.
4. If a task is underutilising its allocation at the next tile boundary, shrink it or lend idle clusters.
5. Enforce a maximum wait or round-robin service for low-priority tasks.

Do not claim general real-time guarantees unless a worst-case execution-time and memory contention model is established.

### 9.6 Example task allocation modes

| System mode | Physical fabric use | Example |
|---|---|---|
| One large inference | All clusters, all four lanes | Large dense GEMM/convolution layer |
| Two concurrent models | Two disjoint cluster groups | Main perception model + secondary sensor model |
| Four small models | Four small partitions | Four independent low-rate inference streams |
| Mixed priority | Large partition for urgent task, small partition for background task | High-priority inference plus background classification |
| Reclaimed capacity | Scheduler joins idle adjacent clusters at a tile boundary | One task finishes; remaining task gets more compute |

Fine-grained lane sharing may allow two tasks to occupy separate lanes within a single QPE, but do not assume it is automatically efficient. Each task needs independent operand delivery, accumulators, tags, valid state, and protection. Benchmark the extra mux/port cost against the additional utilisation.

---

## 10. Configuration and control plane

### 10.1 Hierarchical controllers

Use three control levels:

- **Global scheduler/controller:** knows tasks, partitions, deadlines, and global power mode.
- **Cluster controller:** manages architecture-side lane-use assignments, local dataflow, boundary switches, bank ownership, and local counters.
- **QPE/MAC-adapter local control:** receives compact issue, input-hold, tag, and datapath-select signals; it should not decode a full software descriptor.

### 10.2 Configuration register groups

Suggested register map (addresses are illustrative, not final):

| Register group | Example fields | Owner |
|---|---|---|
| Global status | busy, idle clusters, error, pending commit | Global |
| Global power | performance state, global frequency request, low-power request | Global |
| Partition table | partition ID, cluster mask, row/column shape, task ID | Global |
| MAC adapter/lane-use control | architecture-side lane-use assignment, per-lane input-hold/valid mask, context selection if external | Cluster/QPE |
| Dataflow | WS/OS/IS, operand route select, output mode | Cluster |
| Boundary links | stitch/cut/bypass/inject/eject | Cluster boundary |
| Scratchpad allocation | base, size, bank mask, ping-pong index | Global/cluster |
| Task descriptor | A/B/C addresses, M/N/K, strides, tile sizes, data format, priority | Runtime |
| Collector | output bank map, permutation, reduction enable/group IDs | Cluster |
| Performance counters | lane busy, PE busy, stalls, bytes, reconfiguration cycles | Global/cluster |

### 10.3 Shadow configuration and atomic commit

Do not update active routing and lane-use assignments one register at a time while the datapath is executing. Use:

- Shadow registers to hold a new configuration.
- Validation logic to reject illegal overlaps or impossible routes.
- A `commit` request.
- A safe-boundary handshake.
- A local commit pulse distributed to affected clusters.
- An epoch/version tag on issued data and collected outputs.

This prevents mixed old/new configurations from corrupting data.

### 10.4 Safe reconfiguration sequence

```mermaid
stateDiagram-v2
    [*] --> RUN
    RUN --> QUIESCE: commit request
    QUIESCE --> DRAIN: stop new tile issue
    DRAIN --> CHECKPOINT: pipeline empty
    CHECKPOINT --> ISOLATE: save partial state / close buffer ownership
    ISOLATE --> APPLY: configure lane-use assignments and boundaries
    APPLY --> VALIDATE: read back / check routes
    VALIDATE --> RUN: commit epoch and launch
    VALIDATE --> ERROR: invalid configuration
    ERROR --> RUN: restore previous shadow/active state
```

Recommended sequence:

1. Software writes the next descriptor to shadow/config memory.
2. Scheduler checks resource availability, legal partition shape, and memory allocation.
3. Affected cluster stops accepting new tile work.
4. Existing pipeline stages drain; in-flight memory transactions complete or are tagged for later retirement.
5. Partial sums and accumulator contexts are committed if needed.
6. Old partition boundary paths are isolated.
7. architecture-side lane-use assignments, dataflow muxes, route tables, bank ownership, and boundary switches are updated.
8. Controller validates no overlapping ownership and no unconnected required path.
9. New epoch is committed atomically.
10. New task/tile is launched.

### 10.5 Reconfiguration latency and amortisation

Measure reconfiguration in cycles and joules. If a configuration change costs `C_reconfig` cycles, it is beneficial only if the execution benefit over the next tile/task exceeds that cost.

The compiler should therefore consider tile size and task duration. Do not dynamically reconfigure every small layer if configuration overhead is greater than the saved compute cycles.

### 10.6 Fault handling

Detect and report:

- Illegal partition overlap.
- Boundary link connecting different task IDs.
- Output reduction that mixes task/output tags.
- Buffer ownership conflict.
- Commit requested while a non-drainable operation remains in flight.
- Invalid lane-use assignment or unsupported dataflow.
- Scratchpad out-of-bounds.

The initial architecture can fail fast and raise an interrupt rather than implementing complex recovery.

---

## 11. Power and performance management

**Scope reminder:** power control is designed around the fixed MAC. The surrounding architecture may use existing MAC controls, but it must not invent internal per-lane clock gates or power switches. The reliable generic control point is the operand/valid interface and the surrounding QPE/cluster registers.

### 11.1 Power mechanisms are not interchangeable

| Mechanism | What it stops/reduces | Typical implementation | What it does not do |
|---|---|---|---|
| Operand isolation | Unnecessary internal data switching | Input mux/hold/valid gating | Does not stop clock-tree power or leakage |
| Clock gating | Clock toggles in an idle block | ICG cell or FPGA clock-enable | Does not eliminate leakage or all combinational switching from ungated sources |
| Power gating | Supply to a block | Header/footer switch cells, isolation, retention as needed | Adds wake-up delay, inrush/current and verification complexity |
| DVFS | Voltage and frequency of a domain | PLL/clock controller + voltage regulator/PMIC | Needs legal operating points and timing closure per point |
| Data reuse / locality | Memory and interconnect movement | Local buffers, stationary data, forwarding | Does not automatically reduce arithmetic switching |

### 11.2 Recommended modes

Define modes as complete operating configurations—not merely a frequency value.

| Mode | architecture-side lane use | Array allocation | Clock | Power policy | Intended use |
|---|---|---|---|---|---|
| `P4_MAX` | Four useful lane operations per MAC where the tile has work | Largest legal partition | High supported point | Keep required QPEs active; gate wholly unused clusters | Peak throughput |
| `P2_BAL` | Two useful lane operations; hold/isolate unused inputs where effective | Medium partition or two independent groups | Medium/global nominal | Operand isolation at adapter; cluster clock control only where supported | Balanced workload |
| `P1_ECO` | One useful lane operation | Small partition | Low supported point | Hold inactive operands; gate idle sequential clusters; optional ASIC power gate | Low-rate inference |
| `MULTI_TASK` | Per-partition lane-use assignment | Multiple disjoint partitions | Shared or domain-specific point | Independently manage each partition within the actual clock/power-domain design | Concurrent models |
| `BURST` | Four useful operations where available | Temporarily large partition | High point for a short deadline window | Restore lower-activity configuration after completion | Deadline-sensitive burst |

All values are examples. The compiler/runtime must choose a legal mask and partition for each task.

### 11.3 Global versus per-cluster DVFS

**Global DVFS:** one voltage/frequency operating point for the fabric. Simpler clocking and physical design, but all partitions share the same frequency.

**Per-cluster frequency domains:** allow different clusters to run at different rates. More flexibility for mixed-priority tasks, but requires separate clock domains, synchronisation FIFOs or valid CDC protocols, local timing closure, and possibly multiple voltage domains.

**Recommendation:** use one global frequency domain for the first paper unless the ASIC implementation specifically supports per-cluster domains and the expected benefit is compelling. Independent lane/cluster clock gating and partitioning can already provide substantial reconfiguration dimensions. Do not describe a simple frequency register as DVFS unless voltage is also changed by a real mechanism.

### 11.4 Physical power gating

If targeting an ASIC, optional power-gated cluster islands need:

- Power switch cells and a power-domain definition (UPF/CPF flow).
- Isolation cells on signals leaving the switched domain.
- Retention or save/restore for required state.
- A power controller with `OFF`, `RAMP`, `ISOLATE`, `RESTORE`, `ON` states.
- Wake-up latency and energy measurement.
- Inrush current and rail integrity analysis.

Power-gate only at coarse cluster or large lane-group granularity initially. Fine-grained power gating of every multiplier lane may be too expensive if switch/isolation area exceeds the saved leakage/dynamic energy.

For an FPGA prototype, use clock enables and operand isolation. Do not claim ASIC power-gating capability from FPGA clock enables.

### 11.5 Power policy

Start with a rule-based controller rather than reinforcement learning or a complicated optimiser.

Inputs:

- Task deadline / target latency.
- Queue depth and task priority.
- Estimated operations and tile dimensions.
- Lane and PE utilisation counters.
- Memory stall fraction.
- Current active partitions.
- Reconfiguration cost.

Actions:

- Select a pre-characterised architecture-side lane-use assignment that the actual MAC protocol supports.
- Select an array partition shape.
- Select WS/OS dataflow and layout.
- Select global frequency state where available.
- Decide whether to wait, time-slice, or expand a task's partition.

The controller should choose the smallest configuration that meets a throughput/deadline constraint with margin, or the highest-throughput configuration allowed by a power budget. Lane selection is scheduling/operand isolation unless the existing MAC exposes true per-lane enables.

An illustrative objective is:

\[
  \min_{c \in \mathcal{C}} E(c) + \lambda L(c)
\]

subject to `L(c) <= deadline`, `memory(c) <= bandwidth`, and `resources(c) <= available`. Alternatively, minimise EDP for unconstrained throughput comparisons. `c` denotes a legal configuration including lane-use assignment, array shape, dataflow, layout, context policy, and frequency. The cost model must include reconfiguration energy and latency.

---

## 12. Software interface and programming model

### 12.1 Host integration

A lightweight RISC-V control core is a good demonstration platform but is not mandatory for an ASIC microarchitecture paper. The main accelerator datapath should not depend on a heavyweight CPU. Expose a memory-mapped register interface and a descriptor queue.

The host/runtime should:

1. Load model weights and input tensors into memory/scratchpad.
2. Submit task descriptors.
3. Read status/counters or receive an interrupt.
4. Handle completion and output ownership.
5. Optionally update task priority/deadline.

### 12.2 Command descriptor

Illustrative descriptor:

```c
struct accelerator_task_desc {
    uint32_t task_id;
    uint32_t flags;

    uint64_t input_base;
    uint64_t weight_base;
    uint64_t output_base;

    uint32_t M, N, K;
    uint32_t stride_a, stride_b, stride_c;
    uint16_t tile_m, tile_n, tile_k;

    uint8_t operand_format;
    uint8_t accumulator_format;
    uint8_t dataflow_mode;       // WS / OS / optional IS
    uint8_t layout_mode;

    uint8_t lane_mask;           // low four bits
    uint8_t partition_hint;
    uint8_t priority;
    uint8_t power_target;

    uint32_t deadline_cycles;
    uint32_t completion_tag;
};
```

Fields are illustrative. Do not include `operand_format` or precision modes in the hardware implementation unless the multiplier supports those formats correctly. The descriptor should be versioned so future fields do not break old binaries.

### 12.3 Compiler/mapper responsibilities

The mapper should take an operator/task graph and:

- Convert supported operations to GEMM or convolution-like tiles.
- Determine M/N/K and tensor strides.
- Enumerate legal architecture-side lane-use assignments and cluster shapes.
- Estimate active MAC operations and PE utilisation.
- Estimate activation/weight/psum SRAM traffic.
- Estimate bank conflicts and injection bandwidth.
- Select WS/OS/IS where available.
- Choose a scratchpad layout and output bank mapping.
- Estimate partition boundaries and collection routes.
- Estimate reconfiguration cost between adjacent layers/tasks.
- Select a mode that optimises the defined objective.
- Emit cluster configuration words and task descriptors.

### 12.4 Offline mapping versus runtime selection

Use an offline mapper for detailed dataflow/shape search and a small runtime scheduler for selecting among legal options. The runtime should not have to solve an enormous combinatorial mapping problem on every task launch.

A practical plan:

- Offline: precompute 2–5 candidate configurations per layer/operator.
- Runtime: select among those based on current queue, available clusters, deadline, and performance counters.
- Feedback: update cost estimates with actual measured execution/counter results.

---

## 13. Proposed operating modes and use-case walkthroughs

### 13.1 Four useful lane operations, one large task

- Assign all clusters to one partition.
- architecture-side lane-use assignment `1111` (all four lane slots have useful work).
- Use a large rectangular array shape.
- Choose WS or OS mapping based on data reuse and the actual MAC input/feedback timing.
- Run all four independent operations in parallel. Each result is associated with its own output context; that context is held inside the existing MAC only if the macro already implements it, otherwise in QPE-side state feeding `c_i`.
- Use cluster boundary switches in STITCH mode.
- Collect outputs with separate lane IDs and output-bank addresses.

Expected benefit: high peak throughput and better reuse for large, well-shaped matrix workloads.

### 13.2 Two useful lanes, one small task

- Select two lane slots, e.g. `0011`, in the surrounding architecture's scheduler/adapter.
- Hold/isolate operands to lanes 2 and 3 and prevent their results from updating any context or output queue.
- If the completed MAC has no per-lane enable, all four internal arithmetic lanes may still exist and may still consume some switching/leakage; the mode reduces useful issue and potentially input-driven switching, not guaranteed internal power.
- Allocate fewer clusters/rows if the task shape does not need the full array.
- Keep memory banks aligned with the reduced active stream count.
- Use the remaining clusters for another task or power down/gate them.

Expected benefit: avoid issuing/consuming work in unused lane slots, reduce input-driven switching where operand holding is effective, and avoid dedicating a full large array to a small layer. Do not claim that the unused multiplier regions are internally disabled unless the fixed MAC provides and verifies that feature.

### 13.3 One useful lane, low-rate task

- Assign one lane slot, e.g. `0001`, in the surrounding architecture's scheduler/adapter.
- Hold/isolate unused lane inputs where safe and discard their invalid results.
- Use a narrow or shallow array partition.
- Gate idle QPE/cluster sequential logic only where legal; do not claim that the internal unused multiplier lanes are powered off unless the fixed MAC explicitly supports it.
- Run at a lower supported frequency if the deadline allows.
- Keep the active task's scratchpad banks local.

Expected benefit: lower input-driven switching where operand holding works and better matching for very small operations. Measure energy per completed inference; do not assume this mode is more energy-efficient if the macro still toggles internally or execution time/leakage rises.

### 13.4 Two concurrent tasks on separate partitions

Example: Task A uses the left half; Task B uses the right half.

- Each half has its own task ID, lane-use assignment, input/weight pointers, external context (if required), and output route.
- The boundary between halves is CUT.
- Each partition uses local operand injection and scratchpad-bank allocation.
- The global scheduler can alter partition size at a tile boundary.
- A task completion releases its partition; an adjacent task can be expanded into the newly idle clusters.

Expected benefit: lower aggregate turnaround time and higher system throughput when independent tasks are queued.

### 13.5 Mixed-size tasks: one large plus one small

Avoid equal partitioning by default. If Task A is compute-heavy and Task B is small, assign more clusters to A and a small cluster group to B. Their architecture-side lane-use assignments can differ, subject to the MAC adapter protocol. This is a good demonstration of the surrounding architecture's two-dimensional resource allocation: **arithmetic concurrency per PE and spatial concurrency across the array**.

### 13.6 Tile-boundary time-slicing

At the end of a tile:

- Drain pipeline and memory responses.
- Commit lane accumulators/partial sums if the next task needs the region.
- Save the current tile cursor and buffer pointers.
- Reassign the cluster.
- Load next task's state and configuration.
- Resume later from the saved cursor.

Measure the state transfer cost. If accumulators are large, local accumulator SRAM may be preferable to moving state through a general register bus.

---

## 14. How to use the reference papers: detailed architecture lessons and architecture-specific adaptation

This section is deliberately detailed so that the architecture team can extract the important ideas without repeatedly rediscovering the same design trade-offs. The papers should still be read for proofs, diagrams, implementation details, and limitations before any related mechanism is claimed as new.

### 14.1 FEATHER — the closest reference for the supplied workload-mapping figure

**Paper:** Jianming Tong, Anirudh Itagi, Prasanth Chatarasi, and Tushar Krishna, “A Reconfigurable Accelerator with Data Reordering Support for Low-Cost On-Chip Dataflow Switching,” ISCA 2024.  
**Links:** [ISCA publication page](https://research.ibm.com/publications/a-reconfigurable-accelerator-with-data-reordering-support-for-low-cost-on-chip-dataflow-switching) · [arXiv full text](https://arxiv.org/abs/2405.13170) · [code](https://github.com/maeri-project/FEATHER)

The supplied image is a FEATHER-style workload-mapping illustration. Its important message is that array utilisation depends on more than whether the PE count matches a tensor dimension. It depends on the combination of:

- Which tensor is stationary.
- Which tensor is streamed.
- Which dimensions are mapped spatially across rows/columns.
- Where local temporal accumulation occurs.
- Whether partial sums are reduced globally.
- Which scratchpad bank receives each output.
- Whether output layout is useful for the next layer.

#### FEATHER's NEST concept

NEST stands for *Neural Engine with Spatial forwarding and Temporal reduction*. It divides work into two phases:

1. **Local temporal reduction:** PEs accumulate partial sums locally over multiple cycles.
2. **Interleaved spatial forwarding/reduction:** PE rows export locally reduced outputs to a shared reduction network at controlled times; meanwhile, other rows continue local computation.

This avoids requiring all rows to drive a shared reduction network in the same cycle. It time-multiplexes a shared network while maintaining compute in the remaining rows. The paper describes a common output bus per column and a pipelining schedule that avoids same-column output conflicts.

**Recommended adaptation:** use lane-local temporal accumulation as the default. If output reduction is required, schedule cluster/row exports into a shared cluster collector so that only a controlled subset drives the collector per cycle. This could reduce the cost of a fully duplicated reduction tree. For independent outputs, bypass the adder/reduction path and route lane results directly to output banks.

#### FEATHER's BIRRD concept

BIRRD is the *Butterfly Interconnect for Reduction and Reordering in Dataflows*. It receives PE results, reorders them, and can reduce values while routing them to output buffer banks. The described topology uses two butterfly networks back-to-back with bit-reversal-style inter-stage connections. For `AW` input/output positions, the design uses a multi-stage structure proportional to `2 log2(AW)` (with a special small-width case). Its elementary 2-input × 2-output switch, called an Egg, can perform pass, swap, add-left, or add-right. A routing algorithm configures these switches for the required groupings and output destinations.

Key insight: **reordering is folded into the reduction path**, so outputs can be written directly into a layout useful for the next layer. FEATHER identifies that bank conflicts can make a theoretically good dataflow slow in practice. It introduces dataflow/layout co-search (LayoutLoop) rather than searching only compute mappings.

**Recommended adaptation:** do not automatically reproduce a full BIRRD. Build a **MAC-lane-aware, cluster-local ORC network** first:

- Preserve lane identity for independent output collection.
- Implement pass/swap as basic routing options.
- Enable add-left/add-right only for explicitly declared reductions.
- Use cluster outputs as the network boundary rather than every individual PE lane across the whole accelerator.
- Co-select output bank mapping with dataflow and array partition.
- Measure the cost of the network against a bank-select-only baseline.

The potentially novel question is whether the fixed four-lane identity makes a compact hierarchical reorder/collect fabric sufficient where prior general-purpose architectures required broader networks.



#### How to use the supplied FEATHER-style workload figure

The supplied figure is useful because it makes four points visible at once: (1) the same compute fabric can see different M/K/N shapes; (2) stationary-versus-streaming choices change how operands enter the array; (3) a logical tensor layout change changes which values are delivered to which banks/PE coordinates; and (4) the best mapping is not necessarily the one with the most global reduction. Some workloads use a global spatial reduction, some use pass-through, and some expose poor utilisation when the chosen spatial/temporal mapping does not match the tensor shape.

For the surrounding architecture, extract the *method*, not the exact wiring diagram:

1. For each target operator, write the matrix-equivalent dimensions and identify the dimension mapped across QPE rows, QPE columns, and the four MAC lanes.
2. Identify which operand is stationary, which is streamed, and where each lane's `c_i` context is held.
3. Show how a tile is laid out across activation/weight banks and which PE/lane receives each value each cycle.
4. Mark whether outputs are independent, locally accumulated, passed through, or explicitly reduced.
5. Calculate useful lane slots and QPE slots separately. A tile can have high PE utilisation but poor lane occupancy, or the reverse.
6. Compare the same tensor under at least two layouts/dataflows and measure bank conflicts and collector demand.

Do not infer every numeric percentage in the figure into the surrounding architecture's architecture. Those numbers depend on FEATHER's array size, dataflow, and workload shapes. Recompute utilisation for the surrounding architecture's physical MAC count, lane contract, buffer bandwidth, and cluster geometry.

#### FEATHER's dataflow and memory lessons

The paper's architecture uses stationary buffers (StaB) and streaming buffers (StrB), ping-pong buffering, and an output buffer. The stationary and streaming roles change with the mapping. The stationary buffer has multiple banks to permit different output write locations; the streaming buffer is simpler because weights do not require the same layout reordering. An instruction buffer stores the switch configuration. An output buffer provides temporal reduction when a workload's reduction exceeds the immediate compute/reduction capacity. FEATHER also has quantisation support and separate post-processing units.

**Recommended adaptation:** use ping-pong A/W buffers and banked O-BUF. Store configuration words ahead of the tile. Consider a multi-bank stationary activation/output store if layout changes are important. Do not instantiate all FEATHER post-processing units unless your workload suite needs them.

**Do not claim as new:** arbitrary reduction/reordering during output reduction, dataflow-layout co-switching in general, or a shared time-multiplexed spatial reduction network. FEATHER already explores these. The surrounding architecture must identify a different advantage arising from existing MAC4 lane semantics, cluster boundaries, and joint lane/array allocation.

### 14.2 MAERI — configurable distribution and reduction networks

**Paper:** Hyoukjun Kwon, Ananda Samajdar, and Tushar Krishna, “MAERI: Enabling Flexible Dataflow Mapping over DNN Accelerators via Reconfigurable Interconnects,” ASPLOS 2018.  
**Links:** [Full paper PDF](https://anands09.github.io/papers/maeri_asplos2018.pdf) · [MAERI project page](https://synergy.ece.gatech.edu/tools/maeri/) · [DOI](https://doi.org/10.1145/3173162.3173176)

MAERI uses modular configurable building blocks. The key compute-side blocks augment multipliers and adders with switches:

- A **Multiplier Switch (MS)** is a multiplier with local forwarding functionality.
- A **Simple Switch (SS)** is a small 1:2 switch in the distribution tree.
- An **Adder Switch (AS)** is part of the reduction/collection network.
- A prefetch buffer stores activations, weights, intermediate partial sums, and output activations.
- An activation lookup table is placed near the reduction network output.
- A programmable controller configures MS, AS, and SS structures for a target dataflow.

Its distribution network is a multicast-friendly binary tree with tapered/chubby links to avoid requiring an impractically wide root. Local forwarding links allow a value to be reused at adjacent multiplier switches. Its **Augmented Reduction Tree (ART)** extends a binary tree with forwarding links between adders at the same level and additional bandwidth where needed. The paper defines ART properties that permit mapping different-sized reductions and multiple disjoint reductions without link conflicts under its stated leaf/group conditions.

**Recommended adaptation:**

1. Adopt the principle that the multiply unit and its local communication should be co-designed. existing MAC4 lane output control should not be bolted on as a global crossbar.
2. Use a hierarchical tree or local broadcast for operand distribution, with cluster-local forwarding for reuse.
3. If explicit spatial reductions become important, compare a small ART-inspired cluster reducer against a conventional tree.
4. Keep a programmable configuration controller, but use shadowed cluster configuration and atomic commit.

**What not to copy:** MAERI's general 1D multiplier-switch + ART fabric is broader than the surrounding architecture's independent four-lane MAC. A global ART may be unnecessary when each lane accumulates locally. The target novelty should be how existing MAC4 lanes are assigned, gated, and mapped onto clusterized systolic topology, not merely adding switches to multipliers and adders.

### 14.3 SIGMA — irregular dot products, Flex-DPE, FAN, and composable units

**Paper:** Eric Qin et al., “SIGMA: A Sparse and Irregular GEMM Accelerator with Flexible Interconnects for DNN Training,” HPCA 2020.  
**Links:** [Full PDF](https://anands09.github.io/papers/sigma_hpca2020.pdf) · [IEEE DOI](https://doi.org/10.1109/HPCA47549.2020.00015)

SIGMA targets irregular GEMM shapes and sparsity that underutilise conventional systolic arrays. Its fundamental block is a **Flexible Dot Product Engine (Flex-DPE)** containing multipliers, adders, local buffers, a control unit, and flexible interconnects. Multiple Flex-DPEs can be composed through a simple mesh NoC into a **Flexible Dot Product Unit (Flex-DPU)**. A GEMM reserves a contiguous group of Flex-DPEs; several Flex-DPUs can run different GEMMs concurrently.

Its distribution network uses a Benes topology to route values flexibly. The paper discusses a 2×2 switching network with non-blocking permutation properties and multicast support. The **Forwarding Adder Network (FAN)** modifies a conventional binary reduction tree with forwarding links between different adder levels. This helps map multiple variable-sized dot products without incorrect collisions when conventional tree paths would merge unrelated partial sums. The paper explicitly contrasts fixed systolic forwarding with flexible routing for irregular matrices and arbitrary sparsity.

**Recommended adaptation:**

- Borrow the idea of a small composable compute block and a simple global network connecting blocks.
- Treat a cluster of QPEs as the unit reserved by one GEMM/task.
- For multiple tasks, allocate contiguous groups of clusters and keep their routes static during a tile.
- If the workload uses nonuniform K-splits, benchmark FAN-like forwarding as an optional spatial reducer.
- If irregular/sparse tensors are a primary target, add valid/zero metadata and a compressed input path; otherwise do not spend P0 area on a sparse routing network.

**What not to copy:** SIGMA's general Flex-DPE and Benes routing design is aimed at arbitrary irregular/sparse dot products. The surrounding architecture has a more structured four-lane arithmetic primitive and wants a 2D systolic fabric with local reuse. A full Benes network may add much more generality than is useful. First measure whether hierarchical cluster routing covers the target shapes.

### 14.4 DESA — hybrid stationary systolic array and fused helper engines

**Paper:** “DESA: Dataflow Efficient Systolic Array for Acceleration of Transformers,” IEEE Transactions on Computers, Vol. 74, Issue 6, June 2025, pp. 2058–2072.  
**Link:** [IEEE DOI](https://doi.org/10.1109/TC.2025.3549621)

DESA focuses on the range of matrix multiplication forms and the additional non-linear/transformer phases that surround them. The paper reports three architectural ideas:

1. Reconfigurable vector processing units (VPUs) and immediate processing units (IPUs) can be fused into the systolic array to support operations such as normalisation, post-processing, and transposition while hiding latency.
2. A hybrid stationary systolic array improves compute and memory efficiency for matrix multiplications with different operational intensity and properties.
3. Tile fusion reduces utilisation loss during data setup and output offloading.

**Recommended adaptation:**

- Consider a small auxiliary vector/post-processing lane at cluster boundaries if the model suite includes activation, bias, normalisation, or transpose stages that otherwise force costly host round trips.
- If post-processing is needed, place it in a separate cluster-side result stage or output pipeline. Do not insert new logic into the completed MAC; measure any added result-path latency.
- Explore hybrid WS/OS dataflow across clusters for heterogeneous operators.
- Adopt tile fusion as a scheduling principle: overlap the next tile's load/setup with the current tile's compute and collect.

**What not to copy:** transformer-specific fused attention dataflow is not a necessary P0 feature if the target is lightweight CNN/MLP/sensor inference. Start with the operations you actually benchmark.

### 14.5 ISARA — island-style PE clusters and technology-specific bit fusion

**Paper:** Fan Yang et al., “ISARA: An Island-Style Systolic Array Reconfigurable Accelerator Based on Memristors for Deep Neural Networks,” IEEE Transactions on VLSI Systems, Vol. 33, Issue 4, April 2025, pp. 963–975.  
**Link:** [IEEE DOI](https://doi.org/10.1109/TVLSI.2024.3521394)

ISARA draws inspiration from FPGA island-style architectures. It uses flexible tiles made of RRAM PE islands, optimises dataflow within the array, and adds a network-on-chip to reduce data-processing latency. Its bit-fusion scheme is motivated by RRAM conductance variation and ADC power, and the work reports a complete RRAM-chip design and hardware validation.

**Recommended adaptation:**

- The **island/cluster organisation** is useful: small local compute groups with local routing and controlled links between groups.
- Local cluster autonomy makes power management, task ownership, and reconfiguration easier to isolate.
- A hierarchical network between islands is preferable to global unrestricted wiring.

**Technology boundary:** ISARA's RRAM/analog bit-fusion and ADC conclusions do not directly transfer to a digital CMOS existing MAC4. Treat it as a cluster/topology reference, not as proof that a digital multiplier should use the same bit-fusion scheme.

### 14.6 RASHT — partial reconfiguration and shape matching

**Paper:** “RASHT: A Partially Reconfigurable Architecture for Efficient Implementation of CNNs,” IEEE Transactions on VLSI Systems, Vol. 30, Issue 7, July 2022, pp. 860–868.  
**Link:** [IEEE DOI](https://doi.org/10.1109/TVLSI.2022.3167449)

RASHT addresses underutilisation caused by using one fixed array/PE shape for CNN layers of different sizes. It proposes resizing processing resources to fit layer shapes through low-cost partial reconfiguration. The paper reports reduced computation time and on-chip memory access for its evaluated CNNs.

**Recommended adaptation:**

- Adopt the central idea: array geometry should match the shape of each layer, rather than using one fixed-size array for all layers.
- Support a set of predefined legal runtime geometries through boundary switches and cluster allocation.
- If prototyping on an FPGA, compare static runtime reconfiguration of the fixed RTL topology against true FPGA partial reconfiguration only if the latter is central to the work.

**Important distinction:** FPGA partial bitstream reconfiguration is not the same as switching muxes/partition controls in an ASIC. Use hardware-native runtime reconfiguration as the main mechanism. Do not claim that a mode change is “partial reconfiguration” in the FPGA sense if it only changes registers.

### 14.7 VerSA — intermediate partial-sum paths and early termination

**Paper:** Juwon Seo and Joonho Kong, “VerSA: Versatile Systolic Array Architecture for Sparse and Dense Matrix Multiplications,” *Electronics*, 13(8), 1500, 2024.  
**Links:** [Full paper](https://www.mdpi.com/2079-9292/13/8/1500) · [DOI](https://doi.org/10.3390/electronics13081500)

VerSA supports both dense and sparse matrix multiplication on one systolic architecture. It groups adjacent rows into subarrays and places **intermediate paths and SRAM output buffers (IPBs)** between subarrays. In sparse mode, partial sums can be collected at an earlier subarray boundary rather than traversing every PE row. In dense mode, the hardware follows conventional systolic execution with a small reported performance overhead. The PE itself remains a conventional 8-bit MAC; the main addition is between subarrays.

**Recommended adaptation:**

- Consider cluster-boundary taps that allow a completed partial result to exit before traversing every row/cluster.
- Use a small intermediate output buffer at selected cluster boundaries if this helps variable-height tiles or sparse early termination.
- Use explicit valid/skip metadata to bypass inactive rows/segments.
- Keep the dense default path short and ensure the bypass mechanism does not add a large penalty when no skip is used.

**Do not implement in P0 unless sparsity or early exit is a core workload.** The IPB SRAM and intermediate routing add area and power. For dense small models, this mechanism may not help.

### 14.8 Power-Intent Systolic Array — multiplier-level power management

**Paper:** Kashif Inayat et al., “Power-Intent Systolic Array Using Modified Parallel Multiplier for Machine Learning Acceleration,” *Sensors*, 23(9), 4297, 2023.  
**Links:** [Full open paper](https://www.mdpi.com/1424-8220/23/9/4297) · [PubMed record](https://pubmed.ncbi.nlm.nih.gov/37177500/) · [DOI](https://doi.org/10.3390/s23094297)

The paper applies fine-grained power gating to multipliers in systolic PE MAC blocks. It also changes multiplier decomposition and replaces sub-multiplier carry-propagate adders with carry-save adders in its design to address delay/area costs associated with the power-intent implementation. Those internal arithmetic changes are outside the surrounding architecture's scope because the MAC is already complete. The authors report their own PPA improvements across tested accumulator widths.

**Recommended adaptation (surrounding architecture only):**

- Use this paper to understand power-domain boundaries, isolation, retention, wake-up sequencing, and the cost of putting compute regions into low-power states.
- Do not import its modified multiplier decomposition or adder implementation into the surrounding architecture; the existing MAC is already complete and remains unchanged.
- If the existing MAC exposes a legal common clock-enable, use it only for whole-MAC idle. If it has a verified per-lane enable, measure its exact effect. Otherwise, the general control point is architecture-side operand holding/isolation and cluster-level clock/power management.
- Consider power-gating an entire QPE/cluster island only if the ASIC floorplan supports it and idle intervals amortise isolation, retention, wake-up latency, and energy.
- Use the paper as a power-intent-flow reference, not as evidence that the fixed MAC's internal lanes can be independently power-gated.

### 14.9 FlexSA — independent and collaborative array modes

**Paper:** Sangkug Lym and Mattan Erez, “FlexSA: Flexible Systolic Array Architecture for Efficient Pruned DNN Model Training,” arXiv:2004.13027, 2020.  
**Link:** [Full paper](https://arxiv.org/abs/2004.13027)

FlexSA uses four systolic-array cores that can operate independently or collaboratively. Its modes include a four-core full-wave mode and other half/vertical/split arrangements, enabled by added data paths and switches. Its mapping/tiling heuristic selects modes to increase PE utilisation while preserving input reuse. The paper reports that a four-core FlexSA improves utilisation for its pruning/training workloads and avoids the overhead of naively splitting arrays.

**Recommended adaptation:**

- This is a direct inspiration for making clusters independent or collaborative.
- Use a small number of legal cluster-composition patterns rather than every possible partition.
- The mapper must jointly choose a mode and GEMM tile; mode selection without tiling is not sufficient.
- Evaluate whether the surrounding architecture's extra dimension—four independent operations exposed by each existing MAC within a QPE—lets it outperform a cluster-only FlexSA-style organisation.

### 14.10 Bit Fusion — composable arithmetic, but a different semantic model

**Paper:** “Bit Fusion: Bit-Level Dynamically Composable Architecture for Accelerating Deep Neural Network,” ISCA 2018.  
**Links:** [IEEE DOI](https://doi.org/10.1109/ISCA.2018.00069) · [project/architecture page](https://www.act-lab.org/artifacts/bitfusion/)

Bit Fusion builds small bit-level BitBricks that dynamically combine to form fused processing engines matching layer-specific precision requirements. Its flexibility is fundamentally **bitwidth composability**. A Fusion Unit can be arranged into different numbers of F-PEs and different input/weight bitwidth ratios.

**Recommended adaptation:**

- Use it as a reference for defining a clear composability contract, legal configurations, and a hardware/software abstraction.
- If the surrounding architecture's multiplier later supports multiple precision formats, investigate whether the four lanes can be allocated differently across precisions.
- For the current design, do not claim bit-level fusion: four independent `a_i*b_i+c_i` lanes are not equivalent to Bit Fusion's bit-slice composition.

### 14.11 Eyeriss v2 — hierarchical mesh and data-type-specific networks

**Paper:** “Eyeriss v2: A Flexible Accelerator for Emerging Deep Neural Networks on Mobile Devices,” IEEE JETCAS, 9(2), 2019, pp. 292–308.  
**Link:** [IEEE DOI](https://doi.org/10.1109/JETCAS.2019.2910232)

Eyeriss v2 introduces a hierarchical mesh that adapts communication to layer shapes and data reuse, and it uses separate networks for different data types such as activations, weights, and partial sums. This is relevant because a single generic interconnect can create unnecessary contention and energy.

**Recommended adaptation:** keep activation, weight, and partial-sum paths logically separate at least at the cluster level. The routes can share physical links only where the timing and arbitration policy are safe. Use the hierarchy to scale from local QPE links to cluster links.

### 14.12 Quartz — short task execution on distributed local SRAM

**Paper:** Courtney Golden, Axel Feldmann, Joel Emer, and Daniel Sanchez, “Quartz: A Reconfigurable, Distributed-Memory Accelerator for Sparse Applications,” MICRO 2025.  
**Links:** [ACM DOI](https://doi.org/10.1145/3725843.3756035) · [MIT publication page](https://dspace.mit.edu/entities/publication/f17088f4-0178-4a37-922f-b34e0d8125a1)

Quartz uses a tiled array of reconfigurable PEs, each with private local SRAM, and a task-level dataflow execution model. Small tasks are generated from higher-level computation representations; PEs can be dynamically configured in response to inter-tile messages. The work focuses on sparse scientific/graph workloads rather than a conventional dense DNN systolic array.

**Recommended adaptation:** study its task decomposition and local-memory ownership model. The useful principle is to make a compute partition execute a short well-defined tile/task against local data, rather than requiring a global centralized schedule for every operation. This fits the surrounding architecture's cluster scheduler and safe-boundary task model.

### 14.13 Multi-DNN multiple-systolic-array composability

**Paper:** Jianjun Chen et al., “An Efficient Multi-DNN Accelerator Based on Multiple Systolic Arrays,” IEEE HPEC 2024.  
**Link:** [Paper PDF](https://ieee-hpec.org/wp-content/uploads/2024/09/57.pdf) · [DOI](https://doi.org/10.1109/hpec62836.2024.10938442)

This work addresses simultaneous DNN tasks using multiple systolic-array cores connected through a flexible NoC. It discusses combining arrays into larger shapes and a core-allocation compiler. It is a useful near-neighbour for multi-task scheduling and array composition, although HPEC is not the same venue tier as ISCA/ASPLOS/MICRO.

**Recommended adaptation:** compare a fixed multi-array baseline against a single clustered fabric whose architecture-side lane-use assignments and cluster boundaries are jointly configured. The MAC4 itself remains fixed; this comparison isolates whether scheduling its independent operations together with cluster composition adds value beyond merely connecting several arrays.

### 14.14 MAESTRO and Timeloop — mapping exploration tools

- **MAESTRO:** a data-centric analytical cost model for data reuse, performance, and hardware costs. [Project/publication page](https://research.nvidia.com/publication/2020-04_maestro-data-centric-approach-understand-reuse-performance-and-hardware-cost)
- **Timeloop:** systematic DNN accelerator evaluation and mapping analysis. [Project repository](https://github.com/NVlabs/timeloop)
- **FEATHER LayoutLoop:** adds data-layout assessment/co-search to mapping exploration. [FEATHER repository](https://github.com/maeri-project/FEATHER)

The surrounding architecture should build a small architecture-specific mapper or extend an existing mapper with the extra configuration dimensions: lane-use assignment, cluster geometry, inter-cluster stitching, dataflow, layout/bank mapping, and transition cost. A mapping search that ignores scratchpad banking is incomplete.

---

## 15. What should the surrounding architecture borrow, improve, or avoid?

| Reference | Reusable lesson | architecture implementation idea | What to avoid |
|---|---|---|---|
| FEATHER | Co-switch dataflow and layout; local temporal reduction then shared spatial reduction; reorder outputs during reduction | MAC-lane-aware ORC; ping-pong banked buffers; layout-aware mapper | Rebuilding a full BIRRD/NEST replica without demonstrating a advantage specific to the fixed four-lane MAC interface |
| MAERI | Configurable operand distribution; local forwarding; configurable reduction | Hierarchical injection and optional small ART-like reducer | Global switch networks if simple cluster boundaries suffice |
| SIGMA | Variable-size dot products; forwarding reduction; composable compute groups; multiple GEMMs | Cluster-level composition; optional FAN-like reducer for K-split | Full Benes/irregular sparse engine if sparsity is not central |
| DESA | Hybrid stationary modes; tile fusion; fused helper operations | Tile prefetch/compute overlap; optional post-processing unit | Transformer-specific complexity for a small CNN/MLP target |
| ISARA | Island-style local clusters | Independent cluster control and local routing | RRAM-specific analog bit-fusion/ADC architecture in digital CMOS |
| RASHT | Reconfigure array shape for each layer | Runtime array geometry via boundary switches | Confusing FPGA partial-bitstream reconfiguration with ordinary ASIC mode switching |
| VerSA | Intermediate paths/buffers enable early result exit | Optional cluster-boundary result taps | IPB SRAM overhead without sparse/early-termination workload benefit |
| PI-SA | Power-domain/isolation methodology and the cost of fine-grained power intent | Apply isolation, sequencing, and optional power domains around the unchanged MAC/QPE/cluster; use an existing MAC enable only if present | Importing its modified multiplier/CSA implementation or claiming per-lane power gating without support in the fixed MAC |
| FlexSA | Independent/collaborative four-core modes; mode-aware tiling | Cluster stitching modes and tile mapper | Arbitrary partitioning that adds too many wires/switches |
| Bit Fusion | Precise hardware composability contract and software ISA | Precision-mode extension only if MAC supports it | Calling lane disablement bit-fusion |
| Eyeriss v2 | Separate/hierarchical communication by tensor type | Activation/weight/psum network separation | One monolithic network carrying all data types |
| Quartz | Task-level dataflow and private local SRAM | Cluster task descriptors and short execution units | Directly transplanting sparse graph task machinery to dense DNN systolic flow |

### 15.1 Recommended synthesis of these ideas

The best fit is not “MAERI + FEATHER + SIGMA + DESA + ISARA + VerSA all at once.” Such an integration would be difficult to implement, expensive, and hard to explain as one coherent architectural advance.

Instead, combine the mechanisms around the fixed MAC and the surrounding architecture:

1. **Existing MAC's four-lane independence** is the fixed compute property. The surrounding architecture analyses the MAC's exact interface and exposes its four operations to the mapper without changing the macro.
2. **FlexSA/ISARA-like clusters** provide the spatial composition unit: independent for concurrent tasks, stitchable for a larger task.
3. **FEATHER/MAERI-inspired local dataflow and output routing** provide shape and layout flexibility. Use compact cluster-local reorder/collect before considering general networks.
4. **SIGMA/MAERI-inspired forwarding reduction** is an optional path for genuine spatial reductions, not the default for independent lane outputs.
5. **RASHT/VerSA-inspired resizing and early output paths** are optional workload-specific modes; preserve a short dense path.
6. **Eyeriss v2/Quartz-inspired hierarchy and task ownership** keep data movement and multi-task management scalable.
7. **PI-SA-inspired power intent** informs isolation and optional power domains around the unchanged MAC/QPE/cluster. It does not establish that the fixed MAC's internal lanes can be independently gated.

The integration itself is not automatically novel. The novelty must be the new mechanism and measured benefit of **jointly mapping the completed MAC's independent lane operations, PE/cluster connectivity, memory layout, and task allocations under a unified low-overhead configuration model**.

---

## 16. Candidate novelty claims and how to test them

These are hypotheses, not novelty claims that should be written into a submission before the closest-work comparison is complete. The fixed MAC is the substrate; the contribution must be in the external architecture and the joint control/mapping mechanism.

### Claim A — Joint lane-use and spatial composition

**Hypothesis:** The four independent operations exposed by the completed MAC change the optimal unit of systolic-array composition. Jointly selecting useful lane operations and cluster geometry improves useful throughput/energy over either fixed four-lane issue or array-only reconfiguration.

**Experiment:** compare (1) fixed array/all available lanes issued, (2) wrapper-side lane-use scheduling/operand holding only, (3) array partitioning only, and (4) joint lane-use + array partitioning. Use equal physical MAC count and include wrapper/switch overhead.

**Required result:** joint selection must outperform both isolated mechanisms on a meaningful workload region; merely reaching the same peak throughput with more configuration modes is not sufficient.

### Claim B — Low-overhead task concurrency

**Hypothesis:** Hierarchical cluster composition supports simultaneous models with less fragmentation than fixed independent arrays and lower switch overhead than a general-purpose global interconnect.

**Experiment:** run 1, 2, and 4 concurrent models with heterogeneous layer shapes. Compare whole-array time-sharing, fixed subarrays, static partitions in the surrounding architecture, and the surrounding architecture dynamic expansion/reclamation.

**Required result:** aggregate throughput, average/95th-percentile latency, deadline satisfaction, energy per inference, fairness, and isolation overhead.

### Claim C — Dataflow/layout-aware output collection

**Hypothesis:** A lane-aware collector that performs selected reorder/collect operations avoids scratchpad bank conflicts and unnecessary output-layout conversions without the area of a general BIRRD-like fabric.

**Experiment:** compare simple bank-select, cluster-local ORC, and a more general reduction/reorder model. Measure bank stalls, output traffic, network area, timing, and EDP.

**Required result:** benefits must persist under real SRAM bank/port constraints, not only in a mapping simulator.

### Claim D — Energy-proportional use of the fixed MAC fabric

**Hypothesis:** Adapter-side operand holding, cluster idling, and legal clock/power controls reduce energy for underfilled workloads without modifying the MAC.

**Experiment:** compare baseline operand streams, wrapper operand isolation, whole-MAC clock gating only when supported, cluster clock gating, and optional physical power gating. Sweep idle duration and duty cycle. Use activity traces to establish whether unused inputs actually reduce macro-internal switching.

**Required result:** energy per inference and dynamic/leakage power, including wake-up and reconfiguration overhead. Do not report per-lane power gating unless it exists in the completed MAC and has been measured.

### Claim E — Fast transactional reconfiguration

**Hypothesis:** Shadow configuration and safe-boundary commits make lane-use, partition, dataflow, and bank-layout switches cheap enough to exploit layer/task variation.

**Experiment:** report latency/energy for lane-use changes, partition merge/split, dataflow changes, and task switches. Evaluate break-even tile duration and compare against static mapping.

**Required result:** end-to-end execution remains better after switch/drain/context-save costs are charged.

---

## 17. Evaluation methodology: what an ISCA-grade paper should measure

### 17.1 Workload set

Use both real models and controlled GEMM shapes. Real models establish relevance; synthetic shapes isolate the mechanisms.

Suggested groups:

- Compact CNNs: MobileNet-family / depthwise-heavy network / small ResNet-like network.
- MLP or fully connected blocks with different M/N/K shapes.
- Small attention or transformer feed-forward blocks only if supported by the implementation.
- Sensor/time-series models (1D CNN or compact MLP) if these are a target deployment domain.
- Synthetic GEMM cases: square, tall-skinny, short-wide, small-K, large-K, irregular dimensions, and dimensions just below/above the cluster size.
- Optional sparse cases only if zero skipping or compressed storage is actually implemented.

Do not cherry-pick only shapes that fit the new array. Include cases where the design loses, and explain the workload region where it is useful.

### 17.2 Baselines

At minimum:

1. Fixed-size systolic array using the existing MAC4 macro, with all available lanes issued whenever useful work exists.
2. Same fixed array and same MAC4 macro with architecture-side lane-use scheduling/operand holding, but no array reconfiguration.
3. Reconfigurable cluster array using the same MAC4 macro, but with an all-available-lanes-issued policy.
4. Full joint lane-use + array reconfiguration.
5. A conventional-MAC fixed-array baseline only as a separate way to quantify the compute substrate; do not use it as the sole architecture baseline.
6. The surrounding architecture with and without ORC/output reorder.
7. The surrounding architecture static multi-task partition versus dynamic scheduler.

For literature-level comparisons, model/reproduce the relevant features of FlexSA, MAERI, SIGMA, or FEATHER where feasible. Do not compare numbers across papers as though process, area, SRAM, workload, precision, and tool conditions were identical. A fair in-house baseline in the same RTL/technology flow is essential.

### 17.3 PPA and implementation reporting

For ASIC:

- Synthesis area and cell breakdown.
- Post-placement or post-route area and timing when available.
- Maximum frequency and critical path per relevant mode.
- Dynamic power using representative switching activity.
- Leakage/static power.
- Clock-tree power where available.
- SRAM area/energy, routing buffers, and switch fabric overhead.
- Separate area/power of existing MAC4, QPE, cluster, scratchpad, controller, and ORC.

For FPGA:

- LUTs, FFs, DSPs, BRAM/URAM, routing utilisation, and achieved frequency.
- Board/device power measurement if available; otherwise report tool-estimated power as an estimate.
- Clock-enable/operand-isolation implementation details.
- Explicitly distinguish FPGA prototype results from ASIC projections.

### 17.4 Energy and performance metrics

Report:

- Operations/cycle and operations/second.
- Useful MAC utilisation, not just active PE count.
- Latency per layer and end-to-end inference.
- Throughput at batch size 1 and under concurrent tasks.
- Energy per MAC and joules per inference.
- Energy-delay product (EDP) or energy under a deadline.
- Memory bytes and SRAM accesses per inference.
- Bank-conflict stalls.
- Interconnect activity/latency.
- Reconfiguration latency and energy.
- Scheduler queue wait and context-switch cost.
- Area-normalised throughput and energy efficiency.

Do not report “power reduced by X%” without the workload, frequency, voltage, process/board, activity generation, and measurement boundary. Separate the compute-only block from complete-system power.

### 17.5 Mandatory ablations

The paper must isolate each claimed contribution:

- Remove architecture-side lane-aware issue/operand isolation (without altering the MAC).
- Remove array stitching.
- Disable dynamic partitioning.
- Fix dataflow to one mapping.
- Fix scratchpad layout.
- Remove output reorder/collector flexibility.
- Disable the scheduler and use static allocation.
- Exclude reconfiguration cost from the model, then include it, to show its actual impact.
- Compare a full generic switch fabric to the recommended hierarchical one.
- Compare per-lane adapter issue against lockstep issue only if the existing MAC protocol permits both models.

### 17.6 Fairness and correctness

All MAC comparisons should use:

- Same input/output precision and accumulation semantics.
- Same workload and output correctness.
- Same process/library/voltage assumptions for ASIC comparisons.
- Same array area or clearly stated area-normalised comparison.
- Same memory capacity/bandwidth assumptions where appropriate.
- Same clock constraints and physical-design effort.

Verify exact numerical correctness first. If arithmetic modes change rounding/overflow, report accuracy and bit-exactness separately.

---

## 18. RTL modules and interfaces to implement around the fixed MAC

The existing MAC source is integrated as a fixed dependency. The RTL tree should keep it in a clearly separated `ip/mac4_existing/` or equivalent directory and should not fork/edit its arithmetic internals as part of the surrounding architecture. The exact module name and port list are taken from the MAC Integration Contract.

Suggested hierarchy:

```text
accelerator_top
├── host_if
│   ├── mmio_regs
│   ├── command_queue
│   └── completion_irq
├── global_ctrl
│   ├── task_scheduler
│   ├── partition_allocator
│   ├── config_shadow_commit
│   ├── power_perf_manager
│   └── perf_counters
├── memory_subsystem
│   ├── dma_engine
│   ├── address_generators
│   ├── activation_spad
│   ├── weight_spad
│   ├── external_psum_context_store   // only if required by c_i/state contract
│   └── output_spad
├── distribution_network
│   ├── cluster_operand_injector
│   └── local_broadcast_forwarding
├── compute_fabric
│   ├── cluster[...]
│   │   ├── cluster_ctrl
│   │   ├── cluster_boundary_switches
│   │   ├── qpe[...]
│   │   │   ├── mac4_adapter
│   │   │   │   └── existing_mac4_ip   // unchanged RTL instance
│   │   │   ├── operand_holding_regs
│   │   │   ├── external_context_regs  // only if needed
│   │   │   ├── tag_valid_pipeline
│   │   │   └── forwarding_regs
│   │   └── cluster_local_buffers
│   └── inter_cluster_stitch_network
├── output_network
│   ├── lane_steering
│   ├── cluster_collector
│   ├── optional_reduction_network
│   └── output_queues
└── verification_debug
    ├── mac_adapter_assertions
    ├── partition_isolation_assertions
    ├── trace_ids
    └── counters
```

### 18.1 Suggested development order

1. `mac4_contract_review`: document actual ports, latency, II, `c_i`, lane protocol, reset and controls; do not edit MAC RTL.
2. `mac4_adapter`: instantiate unchanged MAC, align tags/valids, add only required operand holding and output masking.
3. `adapter_regression`: prove bit-exact equivalence with the original MAC across all four lanes and legal usage patterns.
4. `qpe_single`: add operand/weight forwarding and external context registers only if required by `c_i` semantics.
5. `cluster_fixed`: build a small fixed 2×2 cluster using nearest-neighbour links.
6. `cluster_size_sweep`: compare 2×2, 4×4, and an elongated cluster for area, mapping and communication overhead.
7. `boundary_switch`: implement STITCH/CUT first; add BYPASS/INJECT/EJECT only with use cases.
8. `array_config`: verify legal one-, two-, and four-partition layouts.
9. `scratchpad_banks`: implement activation/weight/output banks and PSUM context storage only as needed.
10. `output_collector`: independent output route first; optional reduction and reorder second.
11. `config_commit_fsm`: safe switching with epoch IDs and draining.
12. `scheduler_static`: fixed spatial multi-task mapping.
13. `scheduler_dynamic`: reclaim/expand clusters at tile boundaries.
14. `power_control`: add wrapper/cluster operand isolation and legal clock gating after functional correctness.
15. `host_runtime`: submit descriptors and collect results.

### 18.2 Test and assertion plan

Useful assertions include:

- Existing MAC ports are driven only according to the documented integration contract.
- The MAC's latency and valid/ready protocol are respected.
- An unused lane's result cannot update an accumulator/context or output queue.
- Context state changes only on a completed, correctly tagged MAC result or explicit context command.
- Accumulator/context feedback is aligned with the correct output coordinate and recurrence hazard rules.
- Output task ID equals input/task context ID.
- No route crosses a CUT boundary.
- No output reduction combines different task IDs or output coordinates.
- A configuration commit occurs only after the affected partition reaches a valid safe boundary.
- No stale-epoch result is accepted after a partition is reassigned.
- Memory accesses remain inside the assigned task range.
- A gated sequential block is never awaited by a handshake requiring its stopped clock.
- Every launched descriptor eventually completes or raises a defined error/timeout.
- The original standalone MAC regression passes unchanged before and after the surrounding architecture integration.

---

## 19. Implementation roadmap with decision gates

### Phase 0 — inspect and freeze the existing MAC integration contract

**Tasks:** locate the completed MAC RTL and testbench; read exact ports; determine widths/signedness, `c_i` semantics, latency, initiation interval, lane protocol, internal state, existing enables and timing paths. Create `MAC4_INTEGRATION_CONTRACT.md`. Preserve the MAC source unchanged.

**Deliverables:** port map, timing diagram, behavioral reference model, standalone regression result, synthesis/timing baseline, and a list of controls that the surrounding fabric may legally use.

**Gate:** the architecture team can explain one request from operand presentation through output retirement and can prove that no assumption about internal accumulation or lane enable remains unresolved.

### Phase 1 — integrate the macro without changing it

**Tasks:** instantiate the MAC in `mac4_adapter`; add only necessary input holding, tag/valid alignment, context selection and result masking. If `c_i` is external, determine the external accumulation recurrence and its latency constraints. Measure whether held inactive-lane inputs reduce switching.

**Deliverables:** adapter RTL, equivalence regression, area/timing overhead of wrapper, active/unused-lane activity traces.

**Gate:** bit-exact MAC behavior is preserved; wrapper does not violate macro timing; lane scheduling semantics match what the actual interface supports.

### Phase 2 — build one QPE and a fixed small cluster

**Tasks:** add local forwarding, local operand/weight registers, any required external partial-sum contexts, and one regular dataflow. Build a 2×2 cluster before adding dynamic boundary switches.

**Gate:** bit-exact matrix-tile result versus reference; no recurrence hazards, tag mismatches, or deadlocks.

### Phase 3 — add hierarchical partitioning

**Tasks:** implement cluster boundary STITCH/CUT; define legal rectangular layouts; add independent task IDs and boundary isolation. Sweep cluster size and cluster aspect ratio.

**Gate:** run one large task and two separate tasks without state/data leakage; report switching/network overhead from the boundary logic.

### Phase 4 — co-design memory and layout

**Tasks:** banked activation/weight/output scratchpad; external PSUM/context store only if needed; ping-pong buffers; address generator; bank conflict counters; layout selection.

**Gate:** the mapper predicts bank conflicts and selected layout reduces measured stalls without excessive padding or conversion traffic.

### Phase 5 — add output collection and selected spatial reduction

**Tasks:** independent lane result routing, output-bank assignment and collector. Compare a simple bank-select network with cluster-local reorder. Add an adder/reduction structure only for an explicitly supported K-split or multi-PE reduction mapping.

**Gate:** the added network improves a real workload/metric enough to justify area, power, and critical-path cost.

### Phase 6 — add task scheduling and runtime

**Tasks:** command descriptors, static cluster allocation, tile-boundary context handling, dynamic cluster reclaim, priority and memory admission control.

**Gate:** multi-task workload set shows aggregate throughput/latency or energy advantage over whole-array time-sharing and fixed partitions.

### Phase 7 — add power-aware configuration

**Tasks:** adapter-level operand holding, cluster operand isolation, supported clock enables/ICG, global frequency states where available, optional physical power gating for ASIC. Build a break-even model including wake-up and reconfiguration overhead.

**Gate:** report complete-system energy and mode-switch overhead. Do not count a disabled result as power gating.

### Phase 8 — ISCA evaluation package

**Deliverables:** unchanged MAC IP and regression, adapter/fabric RTL, mapper/simulator, scripts, workloads, fair baselines, PPA reports, activity traces, ablations, and reproducible plots.

**Gate:** each headline claim is supported by an ablation and fair baseline; architecture novelty is explained by one central mechanism, not a feature list.

---

## 20. Proposed paper story and figure plan

### 20.1 Working paper thesis

A candidate thesis (to be refined only after measurements):

> Fixed systolic arrays underutilise compute resources when model layers and concurrent tasks have different shapes. The surrounding architecture treats the four independent operations exposed by an existing MAC macro as first-class scheduling resources and jointly maps lane-use assignments, cluster geometry, dataflow, and scratchpad layout. A hierarchical cluster fabric supports both large single-task execution and isolated concurrent tasks, while a transactional reconfiguration mechanism charges and minimises the cost of changing mappings.

This is a hypothesis, not a final abstract. If the measured benefit comes mostly from multi-task cluster composition rather than lane-use scheduling, make that the central claim. Do not overstate lane-power savings if the fixed macro has no internal lane gating.

### 20.2 Candidate contributions

Target three or four contributions at most:

1. A MAC-aware QPE/cluster organisation that exposes the four independent operations of the completed macro to the scheduler without changing its arithmetic implementation.
2. A hierarchical systolic fabric that stitches or isolates clusters and jointly matches useful lane occupancy and array shape to workload/task geometry.
3. A lane-aware, layout-aware collection mechanism and mapper that avoid unnecessary data movement and account for bank conflicts and `c_i` context traffic.
4. A task scheduler/runtime that demonstrates spatial multi-tasking and safe-boundary resource reclamation with measured end-to-end gains.

The completed MAC's circuit-level novelty may be acknowledged as the compute substrate, but this document's architecture contribution is the surrounding fabric. Do not claim the existing MAC as a new contribution of the surrounding architecture unless the submission is explicitly a combined circuit-and-architecture paper and the circuit contribution is independently substantiated.

### 20.3 Suggested paper figures

1. **Problem motivation:** fixed array underutilisation for small/irregular shapes, with the fixed four-lane MAC shown as the compute primitive.
2. **Top-level the surrounding architecture diagram:** host/scheduler/memory/clustered QPE fabric/output collector.
3. **MAC integration and QPE:** unchanged macro boundary, actual ports, adapter, operand holding, tags/valid pipeline, and conditional external `c_i` context path.
4. **Cluster boundary switch:** STITCH/CUT and the optional routes selected for the final design.
5. **Reconfiguration examples:** one large array, two partitions, four partitions, mixed per-partition lane-use assignments.
6. **Dataflow/memory-layout example:** one real tensor mapping with bank addresses and stream/stationary data.
7. **Output collection:** independent four-lane output routing versus an explicitly enabled K-split reduction.
8. **Reconfiguration state machine:** validate, drain, save context, isolate, commit, resume.
9. **PPA breakdown:** existing MAC macro, wrapper, QPE state, switches, scratchpad, controller, output network.
10. **Performance/energy:** per model/layer and aggregate multi-task results.
11. **Ablation:** fixed vs lane-use only vs array-only vs joint mapping.
12. **Trade-off surface:** latency vs energy, area vs throughput, or EDP vs task concurrency.

### 20.4 Novelty risks reviewers are likely to raise

- “This is just FlexSA/VerSA with a different MAC macro.”
- “This is a scaled-down FEATHER/MAERI/SIGMA.”
- “A lane-use mask around a fixed macro is obvious and does not justify an architecture paper.”
- “The output network and scheduler add more overhead than the compute fabric saves.”
- “The design reconfigures but does not demonstrate real workload-level gains.”
- “The evaluation uses only toy GEMMs or one hand-picked model.”
- “Power results do not measure activity inside the fixed MAC or do not include SRAM/interconnect/controller power.”
- “No fair same-area/same-process baseline exists.”

The experiments must answer these objections directly.

---

## 21. Recommended surrounding-architecture choices versus alternatives

| Subsystem | Best first choice for the surrounding architecture | Alternatives to keep open | Avoid initially |
|---|---|---|---|
| Existing MAC integration | Unchanged MAC instance behind a thin adapter; documented ports/latency/`c_i` semantics | Per-lane adapter queues if the macro interface supports them; lockstep adapter if it does not | Editing the multiplier/adder or assuming undocumented controls |
| Lane utilisation | architecture-side lane issue mask + input holding/isolation + output-valid masking, subject to real MAC protocol | Existing internal lane enable if it is already present; pair scheduling if the physical macro benefits | Claiming internal per-lane power gating from output masking |
| Accumulation | Use existing internal state if present; otherwise external QPE lane context feeding `c_i` | Multi-context bank; cluster PSUM store; explicit spatial K-split | Adding a second adder after every MAC result |
| QPE | One existing MAC4 macro plus operand/forwarding/tag shell | Different context-bank sizes; lockstep or per-lane adapter | Duplicating MAC arithmetic |
| Array structure | 2D QPE grid in hierarchical clusters; compare 2×2 and 4×4 | Elongated clusters, row-band partitions | Monolithic arbitrary all-to-all PE fabric |
| Inter-cluster connection | Nearest-neighbour STITCH/CUT switches | Small hierarchical NoC or Benes-style route only if needed | Global full crossbar by default |
| Dataflow | OS baseline if `c_i` feedback is efficient; WS as second mode | IS or hybrid per-cluster mode | Per-PE arbitrary dataflow muxing in P0 |
| Operand distribution | Local forwarding + hierarchical cluster injection | Tree/Benes for a proven multicast/permutation requirement | Unrestricted global multicast network |
| Output handling | Independent lane collection + compact cluster reorder | BIRRD/ART/FAN-inspired reduction for real K-split workloads | Always-on global adder tree |
| Memory | Banked scratchpad + ping-pong + bank-aware data layout | Private bank groups per task or shared bank pool with ownership tags | Assuming one bank can feed arbitrary four-lane/cluster parallelism |
| Task scheduling | Cluster spatial allocation + tile-boundary time-slicing | Row-band sharing; later lane-level sharing | Arbitrary cycle-level preemption |
| Power | Input holding/operand isolation and legal clock control outside/at the macro boundary | Existing macro lane enables; cluster power gating; global/per-cluster DVFS where supported | Inventing per-lane clock gates inside a fixed macro or equating clock gating with power gating |
| Software | Descriptor queue + offline mapper + lightweight runtime | Runtime optimiser choosing among precomputed legal maps | Complex general-purpose scheduler before fabric is validated |
| Sparse support | Optional metadata/skip path after dense path works | VerSA-style intermediate exits | Sparse machinery without sparse workload evidence |
| Auxiliary operations | Add only essential bias/activation/normalisation support outside the MAC | DESA-like cluster helper unit if post-MAC work dominates | Full transformer datapath without target workloads |

---

## 22. Final recommended surrounding architecture

This is the mainline implementation I recommend unless inspection of the actual MAC contract or measured results contradict it. The arithmetic macro remains unchanged.

### 22.1 Mainline architecture

- **Arithmetic IP:** the completed four-independent-lane MAC macro, instantiated unchanged. One MAC4 macro per QPE is the initial design point.
- **Adapter:** a thin wrapper matching the actual macro protocol; align tags/valids; hold inactive operands stable where legal; mask results that are not architecturally valid. Use existing lane enables if they are present, but do not assume they are.
- **Accumulation:** if the macro has internal accumulator/context state, use it and design context save/restore around it. If `c_i` is a direct input, use lane-local external context registers feeding `c_i`; increase to a small multi-context bank only if pipeline recurrence latency requires interleaving. Do not add another MAC adder.
- **PE:** QPE with local operand/weight registers, forwarding, lane/task tags, optional external `c_i` context, and output steering.
- **Array:** two-dimensional QPE grid divided into physical clusters; compare 2×2 and 4×4 cluster sizes plus one elongated option.
- **Reconfiguration:** cluster boundary STITCH/CUT first; add BYPASS/INJECT/EJECT only when mapped workloads need them. Use legal contiguous rectangular partitions and shadow-register atomic commits at tile boundaries.
- **Operand distribution:** nearest-neighbour forwarding inside clusters plus hierarchical cluster input injection and bank-aware layout.
- **Output network:** independent lane collection is the default. Compact reorder is optional. Add-capable reduction is activated only for a descriptor that explicitly requests K-split or multi-PE partial-sum reduction.
- **Memory:** banked activation/weight/output scratchpad, partition-aware ownership, ping-pong tile buffers, and PSUM/context storage only to the degree required by the MAC's `c_i`/state semantics.
- **Scheduling:** static cluster mapping first; then dynamic expansion/reclamation and tile-boundary time-slicing. Keep per-lane task sharing as a research branch because it multiplies operand, state, tag, and isolation demands.
- **Power:** external operand isolation and cluster gating based on actual protocol; whole-MAC clock gating only for a sequential macro that supports it. Do not promise independent lane power gating from the surrounding architecture wrapper logic. Physical power gating and DVFS are optional technology-dependent extensions.
- **Software:** command descriptor, MMIO queue, offline mapper, lightweight runtime, completion interrupt, and performance/activity counters.

### 22.2 Why this is the best first design

1. It protects the completed MAC investment: the original arithmetic is reused unchanged and can be separately regression-tested.
2. It minimises risk at the arithmetic boundary: all new complexity is located in adapters, QPEs, clusters, memory and control.
3. It correctly treats `c_i` as part of the existing MAC rather than adding a redundant post-MAC adder.
4. It schedules the four independent operations without claiming unsupported internal lane gating or arithmetic fusion.
5. It keeps local systolic communication regular and places reconfigurability at cluster boundaries, avoiding a global crossbar unless experiments justify one.
6. It puts memory banking, output collection, task state and reconfiguration overhead into the design from the beginning.
7. It creates an ablation ladder: fixed fabric; lane-aware issue; cluster partitioning; joint lane/shape mapping; data-layout-aware collection; multi-task dynamic reclamation.

### 22.3 Conditional decisions that must be resolved from the actual MAC

| MAC fact discovered | Architecture consequence |
|---|---|
| `c_i` is an external addend; MAC has no state | QPE must own the accumulator/context register or context bank. |
| MAC already has lane-local accumulator/context state | Do not duplicate it; add context ownership/save/restore only if required. |
| MAC is combinational | Register operands/results around it; do not claim internal clock gating. |
| MAC is pipelined, II=1 | Tag/valid pipeline is required; interleave contexts if recurrence latency exceeds one cycle. |
| MAC has shared lockstep input acceptance | Mainline scheduler packs four slots into common issue epochs; unused slots are held/masked. |
| MAC supports independent lane valid/ready | Enable per-lane issue/retirement in the adapter without changing the macro. |
| MAC has existing per-lane enable | Use and measure the real semantics; verify whether it gates state, combinational switching, or both. |
| MAC only has one common clock/enable | Use lane-level operand isolation but only whole-MAC clock gating when all lanes are idle. |
| Input muxing is on the critical path | Put operand selection in preceding registers or move it to cluster injection; avoid a new mux directly at the macro pins. |

### 22.4 What makes the architecture an ISCA-level candidate

The design should not claim novelty from the existence of lane masks, a systolic array, a scratchpad, or a scheduler individually. It needs a specific mechanism—for example, a **joint lane-occupancy and cluster-composition policy with bank/layout-aware mapping and low-overhead output collection**—and evidence that the mechanism creates a trade-off unavailable or materially worse in fair fixed-array and prior reconfigurable-array baselines.

The strongest result would demonstrate all of the following:

- the MAC's four independent operations are exposed to the mapper as schedulable resources;
- the mapper jointly chooses lane usage, cluster geometry, dataflow, and bank mapping;
- the fabric can execute one large task or multiple isolated smaller tasks without a costly general global crossbar;
- the memory and output network sustain the claimed concurrency;
- reconfiguration latency/energy is measured and amortised in end-to-end results;
- the benefits remain after counting wrapper, switches, context state, buffers, and controller overhead.

If these conditions are not met, simplify the design and make a narrower, strongly measured claim. More modes do not automatically mean a stronger architecture.

---

## 23. Literature and source list

The following is a prioritised reading list for design implementation. The “takeaway” column indicates which the surrounding architecture subsystem should consult it.

| Priority | Work | Venue / year | the surrounding architecture subsystem | Primary link |
|---|---|---|---|---|
| 1 | FEATHER: A Reconfigurable Accelerator with Data Reordering Support for Low-Cost On-Chip Dataflow Switching | ISCA 2024 | Dataflow/layout co-switch, NEST, BIRRD, banking, tile pipeline | [Paper](https://arxiv.org/abs/2405.13170) · [Project](https://github.com/maeri-project/FEATHER) |
| 2 | MAERI: Enabling Flexible Dataflow Mapping over DNN Accelerators via Reconfigurable Interconnects | ASPLOS 2018 | Distribution tree, multiplier/adder switches, ART, controller | [Paper](https://anands09.github.io/papers/maeri_asplos2018.pdf) · [DOI](https://doi.org/10.1145/3173162.3173176) |
| 3 | SIGMA: A Sparse and Irregular GEMM Accelerator with Flexible Interconnects for DNN Training | HPCA 2020 | Flex-DPE, Flex-DPU, Benes distribution, FAN | [Paper](https://anands09.github.io/papers/sigma_hpca2020.pdf) · [DOI](https://doi.org/10.1109/HPCA47549.2020.00015) |
| 4 | FlexSA: Flexible Systolic Array Architecture for Efficient Pruned DNN Model Training | 2020 | Independent/collaborative four-core modes, tiling | [Paper](https://arxiv.org/abs/2004.13027) |
| 5 | VerSA: Versatile Systolic Array Architecture for Sparse and Dense Matrix Multiplications | Electronics 2024 | Intermediate paths, IPB, early partial-sum exit | [Paper](https://www.mdpi.com/2079-9292/13/8/1500) · [DOI](https://doi.org/10.3390/electronics13081500) |
| 6 | DESA: Dataflow Efficient Systolic Array for Acceleration of Transformers | IEEE TC 2025 | Hybrid stationary mapping, VPU/IPU fusion, tile fusion | [DOI](https://doi.org/10.1109/TC.2025.3549621) |
| 7 | ISARA: An Island-Style Systolic Array Reconfigurable Accelerator Based on Memristors for Deep Neural Networks | IEEE TVLSI 2025 | PE islands, flexible tile, inter-island network | [DOI](https://doi.org/10.1109/TVLSI.2024.3521394) |
| 8 | RASHT: A Partially Reconfigurable Architecture for Efficient Implementation of CNNs | IEEE TVLSI 2022 | Layer-shape matching, resizing and partial reconfiguration | [DOI](https://doi.org/10.1109/TVLSI.2022.3167449) |
| 9 | Power-Intent Systolic Array Using Modified Parallel Multiplier for Machine Learning Acceleration | Sensors 2023 | Multiplier gating, power intent, CSA-based decomposition | [DOI](https://doi.org/10.3390/s23094297) |
| 10 | Bit Fusion: Bit-Level Dynamically Composable Architecture for Accelerating Deep Neural Network | ISCA 2018 | Composability contract, arithmetic configuration, ISA | [DOI](https://doi.org/10.1109/ISCA.2018.00069) |
| 11 | Eyeriss v2: A Flexible Accelerator for Emerging Deep Neural Networks on Mobile Devices | IEEE JETCAS 2019 | Hierarchical mesh, data-type-aware networks, compact models | [DOI](https://doi.org/10.1109/JETCAS.2019.2910232) |
| 12 | Quartz: A Reconfigurable, Distributed-Memory Accelerator for Sparse Applications | MICRO 2025 | Task-level execution, distributed SRAM, reconfigurable tiles | [DOI](https://doi.org/10.1145/3725843.3756035) |
| 13 | An Efficient Multi-DNN Accelerator Based on Multiple Systolic Arrays | IEEE HPEC 2024 | Multi-DNN scheduling and composable systolic blocks | [PDF](https://ieee-hpec.org/wp-content/uploads/2024/09/57.pdf) · [DOI](https://doi.org/10.1109/hpec62836.2024.10938442) |
| 14 | MAESTRO: A Data-Centric Approach to Understand Reuse, Performance, and Hardware Cost of DNN Mappings | IEEE Micro 2020 | Mapping cost model and reuse analysis | [Project/publication](https://research.nvidia.com/publication/2020-04_maestro-data-centric-approach-understand-reuse-performance-and-hardware-cost) |

### 23.1 Reading order

1. Read FEATHER completely, focusing on the dataflow-layout problem, NEST, BIRRD, banking, and evaluation.
2. Read MAERI's distribution tree and ART sections.
3. Read SIGMA's Flex-DPE, Flex-DPU, Benes, and FAN sections.
4. Read FlexSA's four-core modes and mode-aware tiling.
5. Read VerSA and RASHT to decide whether intermediate exits and shape-resizing add value.
6. Read PI-SA for power-intent implementation details.
7. Read DESA and Eyeriss v2 for the memory and non-MAC operation extensions.
8. Read ISARA and Quartz for cluster/island organisation and task-level execution abstractions.
9. Read Bit Fusion to understand what true arithmetic composability means and avoid confusing it with lane gating.

---

## 24. Final guidance to the architecture team

Treat the surrounding architecture as a coherent **lane-aware, shape-adaptive, multi-task systolic fabric**, not a bag of reconfigurable switches.

Treat the completed MAC as fixed IP. First extract its exact integration contract and instantiate it unchanged behind a thin adapter. Then build QPEs that supply operands and any required `c_i` context, organise them into clusters that stitch for large tasks or isolate for concurrent tasks, and make memory layout, output collection, scheduling, and power control aware of those same choices.

The most important research comparison is not “the surrounding architecture versus every paper in this list.” It is a structured experiment that separates:

- Fixed MAC + fixed array versus the same fixed MAC in the surrounding architecture.
- architecture-side lane-use/operand isolation versus all-four-lanes-issued execution, with power claims bounded by measured macro activity.
- Array reconfiguration versus fixed-size array.
- Joint lane + array selection versus either mechanism alone.
- Hierarchical local routing versus general global flexibility.
- Static multi-task partitioning versus dynamic safe-boundary reclamation.
- Theoretical mapping utilisation versus measured memory-aware end-to-end utilisation.

**A convincing ISCA contribution will come from one central, experimentally demonstrated mechanism:** the four independent lanes of the existing MAC are made first-class architectural resources, and their allocation is coordinated with the systolic topology and the memory/dataflow layout at low reconfiguration cost. If that mechanism produces a meaningful area/performance/energy advantage over fair versions of fixed arrays, FlexSA-like cluster composition, and more general interconnect-based architectures, then the design has a strong research story. If the results show that the general routing or scheduler costs too much, simplify them—the best architecture is the one that proves the strongest measured trade-off, not the one with the largest number of modes.


## 25. Handoff checklist: what the architecture implementation team must do next

The next design pass should follow this order. Do not start by drawing a more complicated systolic array.

### A. Analyse the existing MAC source

- [ ] Locate the exact top module and all submodules.
- [ ] Extract the port/width/signedness table.
- [ ] Determine whether `c_i` is direct input, feedback state, or part of an internal accumulator protocol.
- [ ] Determine combinational/sequential behavior, latency, and initiation interval.
- [ ] Determine shared versus independent lane acceptance/retirement.
- [ ] Identify existing lane/common enables and whether they suppress switching or only state updates.
- [ ] Run the standalone MAC regression and record its source commit/hash.
- [ ] Generate synthesis area/timing and, if available, representative activity/power reports.
- [ ] Write `MAC4_INTEGRATION_CONTRACT.md`.

### B. Select the QPE context strategy

- [ ] If the MAC owns accumulation, decide how its state is associated with a task/output coordinate and how it is saved at tile boundaries.
- [ ] If `c_i` is external, prototype a lane-local feedback register.
- [ ] If latency creates recurrence bubbles, compare interleaved contexts against a context SRAM and K-split mapping.
- [ ] Do not add a post-MAC adder for ordinary accumulation.

### C. Select the first spatial fabric

- [ ] Start with regular nearest-neighbour QPE links.
- [ ] Compare 2×2 and 4×4 clusters plus one elongated shape.
- [ ] Add STITCH/CUT boundary control.
- [ ] Define a small legal partition set before arbitrary partitioning.
- [ ] Verify two-task isolation and one-large-task stitching.

### D. Co-design memory and output collection

- [ ] Calculate per-cycle A/B/c-context/output bandwidth from the actual MAC issue rate.
- [ ] Design enough banks/ports or buffering for the chosen lane/cluster concurrency.
- [ ] Make bank mapping part of the mapper.
- [ ] Implement direct independent result collection first.
- [ ] Add reorder/reduction only for a demonstrated workload need.

### E. Demonstrate the architecture claim

- [ ] Compare baseline fixed array, lane-use-only, partition-only, and joint mapping.
- [ ] Include wrapper, context, switch, scratchpad, and scheduler overhead.
- [ ] Include reconfiguration latency and energy.
- [ ] Evaluate one large model and multiple concurrent small models, plus synthetic shape sweeps.
- [ ] Publish wins and losses across the complete system boundary.

**Final direction:** the surrounding architecture is the reconfigurable architecture around the existing MAC. The MAC is the fixed compute primitive; the surrounding architecture's novelty must be demonstrated in how that primitive is scheduled, connected, fed, partitioned, power-managed, and evaluated.


---

**Version note:** v0.2 narrows the scope from co-designing a new MAC plus a systolic fabric to designing the surrounding proposed architecture around a completed, unchanged four-lane MAC. Any statements about internal MAC enables, accumulator state, or pipeline behavior are explicitly conditional on inspection of the actual implementation.
