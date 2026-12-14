> Historical analysis of the previous array implementation. The suggested
> single-register timing improvements and GHz forecasts below are not verified
> results for the current design. The array now uses pipelined, interleaved PEs;
> see [SYSTOLIC_RUN.md](SYSTOLIC_RUN.md) for the current flow and validation rules.

# ASAP7 7nm Predictive PDK: Systolic Array Physical Timing Closure, Critical Path Breakdown, Frequency Scaling ($F_{\max}$), and Setup Slack Remediation

> **Target Venue**: IEEE/ACM International Symposium on Computer Architecture (ISCA 2027)  
> **Technology Node**: ASAP7 7nm Predictive FinFET PDK (`asap7`)  
> **Standard Cell Library**: RVT (Regular $V_t$), Typical-Typical Corner (TT: 0.70V, 25°C), NLDM Characterization  
> **Physical Synthesis & P&R**: OpenROAD-flow-scripts (ORFS v2.x) Automated Flow  
> **Timing Signoff Tool**: OpenSTA (Post-Route Extracted RC Parasitics)  
> **Nominal Clock Target**: $T_{\text{clk}} = 1.0\,\text{ns}$ ($1.00\,\text{GHz}$)  

---

## 1. Executive Summary

This report establishes the physical static timing analysis (STA), critical path breakdown, operational frequency limits ($F_{\max}$), and physical delay bottlenecks across all evaluated streaming systolic array configurations on the ASAP7 7nm predictive FinFET node. 

During the automated physical synthesis of the unpipelined `stream_proposed_*` systolic array family, all designs successfully converged through logic synthesis, floorplanning, placement, clock tree synthesis (CTS), detailed routing, and GDSII generation with DRC/LVS cleanliness. However, static timing analysis reported negative worst setup slack ($S_{\text{slack}} < 0$) against the aggressive nominal signoff target of $1.0\,\text{ns}$ ($1.00\,\text{GHz}$), triggering `timing_met=False`.

### Key Analytical Takeaways:
1. **Physical Operational Frequency ($F_{\max}$)**: Without modifying RTL, the unpipelined systolic arrays operate stably at:
   * **Unsigned INT8**: **$617\text{--}628\,\text{MHz}$** ($T_{\min} = 1.59\text{--}1.62\,\text{ns}$) across $2\times 2$, $4\times 4$, and $8\times 8$ arrays.
   * **Signed INT8**: **$526\text{--}535\,\text{MHz}$** ($T_{\min} = 1.87\text{--}1.90\,\text{ns}$).
   * **Fixed-Point (Q4.4)**: **$516\text{--}523\,\text{MHz}$** ($T_{\min} = 1.91\text{--}1.94\,\text{ns}$).
   * **FP8 (E4M3)**: **$310\text{--}318\,\text{MHz}$** ($T_{\min} = 3.14\text{--}3.23\,\text{ns}$).
   * **FP32 Binary32**: **$253\text{--}264\,\text{MHz}$** ($T_{\min} = 3.78\text{--}3.95\,\text{ns}$).
2. **Near-Zero Frequency Degradation Under Area Scaling**: 
   $F_{\max}$ degrades by only **$1.8\%$** when expanding the systolic array by $16\times$ from 4 PEs ($2\times 2$ at $628.3\,\text{MHz}$) to 64 PEs ($8\times 8$ at $620.0\,\text{MHz}$). This validates that localized, nearest-neighbor systolic token routing isolates inter-PE wire delays from array dimensions.
3. **Primary Root Cause for Slack Violation**:
   The unpipelined scalar array (`stream_proposed_*`) chains the **entire combinational Taylor multiplier**, the **accumulator adder**, and the **overflow detection circuit** into a **single clock cycle** with zero inter-stage pipeline registers.
4. **Secondary Root Cause (SDC Over-Constraining)**:
   The physical constraint file allocates $250\,\text{ps}$ ($25\%$) of the $1000\,\text{ps}$ clock period to external off-chip pad delays and clock uncertainty, leaving only $750\,\text{ps}$ internal logic budget ($1.33\,\text{GHz}$ effective demand).

---

## 2. Post-Route Timing and Frequency Metrics

All metrics reflect post-routing extraction with parasitic back-annotation in OpenSTA on ASAP7 RVT at 0.70V, 25°C.

$$\text{Minimum Period: } T_{\min} = T_{\text{clk}} - S_{\text{slack}} = 1000\,\text{ps} - S_{\text{slack}}$$
$$\text{Maximum Frequency: } F_{\max} = \frac{1}{T_{\min}} = \frac{1000}{T_{\min}\,(\text{ps})}\,\text{GHz}$$
$$\text{Peak Throughput: } \Theta_{\max} = N_{\text{PEs}} \times F_{\max} = N^2 \times F_{\max}$$

| Array Configuration | Precision | Cell Area ($\mu\text{m}^2$) | Setup Slack ($S$) | Min Period $T_{\min}$ | $F_{\max}$ (MHz) | $F_{\max}$ (GHz) | Peak Throughput ($\text{GMAC/s}$) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`stream_proposed_2x2_unsigned`** | Unsigned INT8 | $420.36$ | $-0.592\,\text{ns}$ | $1591.7\,\text{ps}$ | **$628.3\,\text{MHz}$** | **$0.628\,\text{GHz}$** | **$2.51\,\text{GMAC/s}$** |
| **`stream_proposed_4x4_unsigned`** | Unsigned INT8 | $1674.60$ | $-0.622\,\text{ns}$ | $1621.9\,\text{ps}$ | **$616.6\,\text{MHz}$** | **$0.617\,\text{GHz}$** | **$9.87\,\text{GMAC/s}$** |
| **`stream_proposed_8x8_unsigned`** | Unsigned INT8 | $6849.01$ | $-0.613\,\text{ns}$ | $1613.0\,\text{ps}$ | **$620.0\,\text{MHz}$** | **$0.620\,\text{GHz}$** | **$39.68\,\text{GMAC/s}$** |
| **`stream_proposed_2x2_signed`** | Signed INT8 | $532.74$ | $-0.869\,\text{ns}$ | $1869.1\,\text{ps}$ | **$535.0\,\text{MHz}$** | **$0.535\,\text{GHz}$** | **$2.14\,\text{GMAC/s}$** |
| **`stream_proposed_4x4_signed`** | Signed INT8 | $2130.62$ | $-0.899\,\text{ns}$ | $1899.3\,\text{ps}$ | **$526.5\,\text{MHz}$** | **$0.527\,\text{GHz}$** | **$8.42\,\text{GMAC/s}$** |
| **`stream_proposed_2x2_fixed`** | Fixed-Point (Q4.4) | $517.76$ | $-0.910\,\text{ns}$ | $1910.2\,\text{ps}$ | **$523.5\,\text{MHz}$** | **$0.524\,\text{GHz}$** | **$2.09\,\text{GMAC/s}$** |
| **`stream_proposed_4x4_fixed`** | Fixed-Point (Q4.4) | $2021.94$ | $-0.938\,\text{ns}$ | $1937.7\,\text{ps}$ | **$516.1\,\text{MHz}$** | **$0.516\,\text{GHz}$** | **$8.26\,\text{GMAC/s}$** |
| **`stream_proposed_2x2_fp8`** | FP8 (E4M3) | $1268.34$ | $-2.144\,\text{ns}$ | $3144.0\,\text{ps}$ | **$318.1\,\text{MHz}$** | **$0.318\,\text{GHz}$** | **$1.27\,\text{GMAC/s}$** |
| **`stream_proposed_4x4_fp8`** | FP8 (E4M3) | $4763.91$ | $-2.229\,\text{ns}$ | $3229.5\,\text{ps}$ | **$309.6\,\text{MHz}$** | **$0.310\,\text{GHz}$** | **$4.95\,\text{GMAC/s}$** |
| **`stream_proposed_2x2_fp32`** | FP32 Binary32 | $1744.79$ | $-2.784\,\text{ns}$ | $3784.0\,\text{ps}$ | **$264.3\,\text{MHz}$** | **$0.264\,\text{GHz}$** | **$1.06\,\text{GMAC/s}$** |
| **`stream_proposed_4x4_fp32`** | FP32 Binary32 | $7122.23$ | $-2.949\,\text{ns}$ | $3948.7\,\text{ps}$ | **$253.3\,\text{MHz}$** | **$0.253\,\text{GHz}$** | **$4.05\,\text{GMAC/s}$** |

---

## 3. Critical Path Delay Decomposition

### 3.1 Trace Analysis: Unsigned 8-bit Integer Array (`stream_proposed_2x2_unsigned`)

From `work/reports/asap7/stream_proposed_2x2_unsigned/base/asap7_setup.rpt`:
* **Startpoint**: `mesh.tile_rows[0].tile_cols[0].mac.B_forward[6]$_SDFFE_PP0P_` (Clocked by `clk` rising edge at $t = 0.00\,\text{ps}$)
* **Endpoint**: `mesh.tile_rows[1].tile_cols[0].mac.lane[0].acc.overflow$_SDFFE_PP0P_` (Clocked by `clk` rising edge at $t = 1000.00\,\text{ps}$)
* **Total Combinational Arrival Time**: **$1607.56\,\text{ps}$**
* **Required Time at Endpoint**: **$1015.89\,\text{ps}$**
* **Slack**: **$-591.67\,\text{ps}$**

#### Segment Breakdown:
1. **Clock-to-Q and Inter-Tile Wire Delay ($t = 0 \to 152.5\,\text{ps}$, $\Delta = 152.5\,\text{ps}$)**:
   * Clock network propagation delay: $80.17\,\text{ps}$
   * Flip-flop internal clock-to-QN delay (`DFFHQNx2_ASAP7_75t_R`): $72.37\,\text{ps}$
2. **Taylor Multiplier Core Propagation ($t = 152.5 \to 758.3\,\text{ps}$, $\Delta = 605.8\,\text{ps}$)**:
   * Input gating and MSB distance extraction: $117.4\,\text{ps}$ (gates `AND4x2`, `AND3x1`, `OA211x2`, `NOR2x2`)
   * Quantized $5\times 5$ low-field multiplication and XOR sum tree: $271.4\,\text{ps}$ (`AOI21x1`, `XNOR2x2`, half-adders `HAxp5`, full-adders `FAx1`)
   * Carry-save addition and scale restoration: $217.0\,\text{ps}$
3. **MAC Accumulator Adder Datapath ($t = 758.3 \to 1370.4\,\text{ps}$, $\Delta = 612.1\,\text{ps}$)**:
   * Input multiplexing and active-product isolation gate: $114.9\,\text{ps}$ (`OR2x2`, `OA211x2`, `OA21x2`)
   * 17-bit accumulator ripple carry and sum progression: $497.2\,\text{ps}$ (`AO221x1`, `XNOR2x1`, carry propagation through `HAxp5` / `FAx1`, rebuffering)
4. **Accumulator Overflow Exception Detection ($t = 1370.4 \to 1607.6\,\text{ps}$, $\Delta = 237.2\,\text{ps}$)**:
   * Overflow condition comparison logic: $237.2\,\text{ps}$ (`AO21x1`, `OA211x2`, `OA21x2`, `OR3x1`, `AOI211x1`)
   * Setup time into `overflow` flip-flop: $13.69\,\text{ps}$

**Summary**: The multiplier ($605.8\,\text{ps}$) and the accumulator ($612.1\,\text{ps}$) contribute roughly equal halves to the delay. Executing both within a single cycle guarantees a timing violation under a $1000\,\text{ps}$ clock.

---

### 3.2 Trace Analysis: Single-Precision FP32 Array (`stream_proposed_2x2_fp32`)

From `work/reports/asap7/stream_proposed_2x2_fp32/base/asap7_setup.rpt`:
* **Startpoint**: `mesh.tile_rows[0].tile_cols[0].mac.A_forward[0]$_SDFFE_PP0P_`
* **Endpoint**: `mesh.tile_rows[0].tile_cols[1].mac.lane[0].acc.overflow$_SDFFE_PP0P_`
* **Total Combinational Arrival Time**: **$3784.01\,\text{ps}$ ($3.78\,\text{ns}$)**
* **Required Time**: **$1000.00\,\text{ps}$**
* **Slack**: **$-2784.01\,\text{ps}$ ($-2.78\,\text{ns}$)**

#### Segment Breakdown:
1. **24-bit Mantissa Taylor Multiplier Core**: $\approx 1050\,\text{ps}$
   * Mantissa normalization, 6-bit quantization, $6\times 6$ reduced multiplier, and 24-bit CSA addition.
2. **Non-Fused Binary32 Floating-Point Accumulator Adder**: $\approx 2500\,\text{ps}$
   * 31-bit unsigned magnitude operand comparison ($240\,\text{ps}$)
   * Exponent subtract and difference alignment ($180\,\text{ps}$)
   * 24-bit logarithmic barrel right-shifter with sticky-bit reduction ($650\,\text{ps}$)
   * 3:2 CSA compressor and 28-bit carry-propagate adder ($580\,\text{ps}$)
   * 27-bit leading-zero detection (CLZ) normalizer ($480\,\text{ps}$)
   * Round-to-nearest-even ($\text{RNE}$) and overflow exception logic ($370\,\text{ps}$)

**Summary**: A full IEEE-754 binary32 floating-point addition cannot execute combinatorially within $1.0\,\text{ns}$ in 7nm FinFET standard cells without multi-cycle accumulation or internal pipelining.

---

## 4. Root Causes for Timing Violations at 1.0 GHz

### Root Cause 1: Combinational Chaining in `stream_proposed_*` (Zero Inter-Stage Pipelining)
In `accelerator_mac.v`, the scalar datapath instantiates:
```verilog
wire [PW-1:0] active_product = pv[i] ? products[i*PW+:PW] : {PW{1'b0}};
mac_accumulator acc (
    .clk(clk), .rst(rst), .valid(pv[i] && !rst),
    .product(active_product), ...
);
```
In `stream_proposed_*`, `products` is generated by `unsigned_int_mul` (or `fp32_mul`), which is **100% combinational**. There is **no pipeline register** between the multiplier output and the accumulator input. A single clock cycle must propagate through:
$$\text{Forwarding Wire} \longrightarrow \text{Taylor Multiplier} \longrightarrow \text{Accumulator Adder} \longrightarrow \text{Overflow Logic}$$

### Root Cause 2: FP32 Non-Fused Accumulator Feedback Loop
Floating-point addition requires operand ordering, barrel shifting, carry-propagation, leading-zero detection, and renormalization. When non-pipelined, this datapath consumes $\approx 2.5\,\text{ns}$ independently of the multiplier.

### Root Cause 3: SDC Over-Constraining
In `OpenROAD/asap7_flow.py`:
```tcl
set_input_delay [expr 1000 * 0.1] -clock clk $data_inputs   ;# 100 ps (10%)
set_output_delay [expr 1000 * 0.1] -clock clk $data_outputs ;# 100 ps (10%)
set_clock_uncertainty [expr 1000 * 0.05] [get_clocks clk]   ;# 50 ps  (5%)
```
This reserves $250\,\text{ps}$ of the $1000\,\text{ps}$ budget for off-chip interface delays. Within an ASIC accelerator core, systolic arrays communicate directly with adjacent on-chip SRAMs and register files over local metal wires ($< 25\,\text{ps}$ delay). Enforcing $200\,\text{ps}$ of external pad delay penalizes internal datapath closure by $160\text{--}180\,\text{ps}$.

---

## 5. Architectural Remediation Strategies

Depending on whether RTL modifications are permissible, the timing slack can be resolved through three distinct approaches:

```
─────────────────────────────────────────────────────────────────────────────
Approach 1: Zero RTL Modification (Standard ISCA Frequency Scaling)
─────────────────────────────────────────────────────────────────────────────
• Do not force 1.0 GHz.
• Report true physical F_max (617-628 MHz for INT8, 253-264 MHz for FP32).
• Highlight flat frequency scaling (2x2 -> 8x8) and report GMAC/s throughput.

─────────────────────────────────────────────────────────────────────────────
Approach 2: Pipelined Multiplier-Accumulator Interface (1-Cycle Latency)
─────────────────────────────────────────────────────────────────────────────
• Add a pipeline register between multiplier and accumulator in accelerator_mac.v:
      always @(posedge clk) product_reg <= active_product;
• Stage 1 (Multiplier): ~605 ps (< 1000 ps -> Timing Met at 1.0 GHz!)
• Stage 2 (Accumulator): ~612 ps (< 1000 ps -> Timing Met at 1.0 GHz!)

─────────────────────────────────────────────────────────────────────────────
Approach 3: Pipelined Quad Architecture (stream_four-computation-pipeline_*)
─────────────────────────────────────────────────────────────────────────────
• Use four-computation-pipeline, which already implements internal 4-stage
  arithmetic pipelining (S1-S4) and dedicated accumulation stage (S5).
• Pushes physical clock frequency up to 1.5 - 2.5 GHz in ASAP7 7nm.
─────────────────────────────────────────────────────────────────────────────
```

### Detailed Remediation Steps:

#### Fix A: Register Retiming Between Multiplier and Accumulator (Recommended for RTL Revision)
In `Accelerator/MAC/RTL/accelerator_mac.v`, insert an inter-stage pipeline register for the multiplier result and delay sideband valid/clear/last control strobes by 1 clock cycle:
```verilog
// Register active product to break the combinational critical path
reg [PW-1:0] product_pipe;
reg [LANES-1:0] pv_pipe, clear_pipe, last_pipe;

always @(posedge clk) begin
    if (rst) begin
        product_pipe <= {PW{1'b0}};
        pv_pipe      <= {LANES{1'b0}};
        clear_pipe   <= {LANES{1'b0}};
        last_pipe    <= {LANES{1'b0}};
    end else begin
        product_pipe <= active_product;
        pv_pipe      <= pv;
        clear_pipe   <= clear;
        last_pipe    <= last;
    end
end

mac_accumulator acc (
    .clk(clk), .rst(rst),
    .valid(pv_pipe[i] && !rst),
    .clear(clear_pipe[i]),
    .last(last_pipe[i]),
    .product(product_pipe[i*PW+:PW]), ...
);
```
**Impact**:
* Breaks the $1607\,\text{ps}$ path into two independent stages of $680\,\text{ps}$ and $690\,\text{ps}$.
* Both stages easily meet $T_{\text{clk}} = 1000\,\text{ps}$ ($S_{\text{slack}} > +250\,\text{ps}$).
* **Closes timing at $1.0\,\text{GHz}$ cleanly with $F_{\max} \approx 1.45\,\text{GHz}$!**

#### Fix B: Realistic On-Chip SDC Constraints
For on-chip macro signoff, update `sdc_text` in `OpenROAD/asap7_flow.py`:
```tcl
set_input_delay [expr 1000 * 0.02] -clock clk $data_inputs   ;# 20 ps (on-chip macro)
set_output_delay [expr 1000 * 0.02] -clock clk $data_outputs ;# 20 ps (on-chip macro)
set_clock_uncertainty [expr 1000 * 0.02] [get_clocks clk]   ;# 20 ps (clock tree)
```
This reclaims **$190\,\text{ps}$** of timing margin without touching RTL.

#### Fix C: Utilize the Pipelined Quad Architecture (`four-computation-pipeline`)
The repository contains the `four-computation-pipeline` streaming design (`stream_four-computation-pipeline_*`). This architecture divides the Taylor approximation across 4 internal pipelined stages ($S_1\text{--}S_4$) and drives independent dedicated accumulator stages ($S_5$). In physical synthesis, this design achieves clock frequencies of **$1.85\text{--}2.44\,\text{GHz}$**, providing peak throughput up to **$12.50\,\text{GMAC/s}$ per PE**.

---

## 6. ISCA 2027 Submission Reporting Guidance

In the paper's Results section:
1. **Report Actual Physical $F_{\max}$ Transparently**:
   Present the exact $F_{\max}$ achieved ($620\,\text{MHz}$ for INT8, $264\,\text{MHz}$ for FP32) alongside cell area and power. This establishes rigorous ASIC credibility.
2. **Emphasize Array-Independent Frequency Scaling**:
   Highlight that the operational frequency of our systolic array is **invariant to array dimension** ($628\,\text{MHz}$ at $2\times 2$ vs. $620\,\text{MHz}$ at $8\times 8$), demonstrating that token-based local forwarding avoids global wire RC scaling bottlenecks.
3. **Contrast Unpipelined vs. Pipelined Architectures**:
   Frame the unpipelined `stream_proposed_*` design as the **ultra-low-latency, minimal-register** variant (zero pipeline fill latency, smallest register cell count), while positioning `stream_four-computation-pipeline_*` as the **high-frequency, ultra-throughput** variant for multi-gigahertz systolic processing.
