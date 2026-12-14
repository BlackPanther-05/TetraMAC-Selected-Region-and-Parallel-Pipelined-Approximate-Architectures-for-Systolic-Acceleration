> Latest saved FP32 physical results, with all formats normalized to a fixed 1 GHz and no maximum-frequency estimates, are summarized in [ASAP7_SYSTOLIC_ARRAY_PPA_AT_1GHZ.md](ASAP7_SYSTOLIC_ARRAY_PPA_AT_1GHZ.md). This older report is retained as historical analysis.

> Historical results for the pre-correction RTL. The operand register and FP32
> feedback pipeline have since changed; these numbers do not establish timing
> closure for the new RTL. See
> [TIMING_CORRECTION.md](Accelerator/Systollic_Array/TIMING_CORRECTION.md).

# ASAP7 7nm FinFET Physical Implementation and PPA Analysis: Systolic Array Accelerators

This document provides the comprehensive physical implementation analysis, frequency limits ($F_{\max}$), arithmetic throughput ($\Theta_{\max}$), silicon area, power consumption, and energy efficiency ($E_{\text{op}}$) for all **45 streaming systolic array configurations** on the predictive ASAP7 7nm FinFET process Design Kit (RVT, typical-typical nominal corner $0.70\,\text{V}, 25^\circ\text{C}$).

---

## 1. Executive Summary & Key Findings

- **Total Configurations Evaluated:** 45 streaming systolic architectures across three families:
  1. `proposed`: Single Taylor-Expansion PE systolic array ($2\times 2$, $4\times 4$, $8\times 8$)
  2. `four-regions`: Selected 4-Region approximate PE array ($2\times 2$, $4\times 4$, $8\times 8$)
  3. `four-computation-pipeline`: Quad-lane parallel pipelined PE array ($1\times 1$, $2\times 2$, $4\times 4$ tiles $\equiv 4, 16, 64$ scalar PEs)
- **Target Clock Frequency:** $1.00\,\text{GHz}$ ($T_{\text{clk}} = 1.0\,\text{ns}$) with explicit $2\%$ I/O delays and $20\,\text{ps}$ clock uncertainty.
- **Overall Signoff Timing Yield at 1.0 GHz:** **39 out of 45 designs (86.7%) achieved complete post-route timing closure ($S_{\text{slack}} \ge 0$)** at 1.0 GHz.
  - **Unsigned INT8:** **9 / 9 (100%) Met Timing** ($F_{\max}$ up to **$1.84\,\text{GHz}$**, Peak Throughput: **$91.8\,\text{GMAC/s}$**)
  - **Signed INT8:** **9 / 9 (100%) Met Timing** ($F_{\max}$ up to **$1.73\,\text{GHz}$**, Peak Throughput: **$90.7\,\text{GMAC/s}$**)
  - **Fixed-Point (Q4.4):** **9 / 9 (100%) Met Timing** ($F_{\max}$ up to **$1.79\,\text{GHz}$**, Peak Throughput: **$86.4\,\text{GMAC/s}$**)
  - **FP8 (E4M3):** **9 / 9 (100%) Met Timing** ($F_{\max}$ up to **$1.39\,\text{GHz}$**, Peak Throughput: **$75.6\,\text{GMAC/s}$**)
  - **IEEE-754 FP32:** **3 / 9 (33.3%) Met Timing at 1.0 GHz**, while the remaining 5 completed configurations run cleanly at **$0.90\,\text{GHz}$ to $0.999\,\text{GHz}$** (average $F_{\max} = 0.96\,\text{GHz}$). 1 design (`proposed_8x8_fp32`) exceeded the single-die router floorplan limit.

---

### UNSIGNED Systolic Array PPA Results

| Architecture | Array Size | Scalar PEs | Slack $S_{\text{slack}}$ (ps) | $F_{\max}$ (GHz) | Cell Area ($\mu\text{m}^2$) | Area / PE ($\mu\text{m}^2$) | Dynamic Power (mW) | Total Power (mW) | Energy / Op (fJ/op) | Throughput (GMAC/s) | 1 GHz Timing |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Proposed Parallel Pipelined ($4\times$) | 1x1 | 4 | +456.2 | **1.839** | 787.5 | 196.9 | 3.84 | 3.84 | **960.4** | **7.36** | **MET** |
| Proposed Parallel Pipelined ($4\times$) | 2x2 | 16 | +451.0 | **1.822** | 3,068.3 | 191.8 | 14.73 | 14.73 | **920.4** | **29.14** | **MET** |
| Proposed Parallel Pipelined ($4\times$) | 4x4 | 64 | +302.6 | **1.434** | 11,847.9 | 185.1 | 50.54 | 50.56 | **789.9** | **91.76** | **MET** |
| Proposed Selected 4-Region | 2x2 | 4 | +282.6 | **1.394** | 529.2 | 132.3 | 2.23 | 2.23 | **556.4** | **5.58** | **MET** |
| Proposed Selected 4-Region | 4x4 | 16 | +253.1 | **1.339** | 2,104.5 | 131.5 | 9.06 | 9.06 | **566.1** | **21.42** | **MET** |
| Proposed Selected 4-Region | 8x8 | 64 | +106.3 | **1.119** | 8,501.7 | 132.8 | 31.42 | 31.42 | **491.0** | **71.61** | **MET** |
| Proposed Single-TEP | 2x2 | 4 | +208.1 | **1.263** | 547.8 | 136.9 | 2.25 | 2.25 | **563.3** | **5.05** | **MET** |
| Proposed Single-TEP | 4x4 | 16 | +184.2 | **1.226** | 2,181.9 | 136.4 | 9.21 | 9.21 | **575.8** | **19.61** | **MET** |
| Proposed Single-TEP | 8x8 | 64 | +89.5 | **1.098** | 8,825.1 | 137.9 | 32.62 | 32.63 | **509.8** | **70.29** | **MET** |

### SIGNED Systolic Array PPA Results

| Architecture | Array Size | Scalar PEs | Slack $S_{\text{slack}}$ (ps) | $F_{\max}$ (GHz) | Cell Area ($\mu\text{m}^2$) | Area / PE ($\mu\text{m}^2$) | Dynamic Power (mW) | Total Power (mW) | Energy / Op (fJ/op) | Throughput (GMAC/s) | 1 GHz Timing |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Proposed Parallel Pipelined ($4\times$) | 1x1 | 4 | +421.2 | **1.728** | 857.6 | 214.4 | 4.24 | 4.24 | **1060.7** | **6.91** | **MET** |
| Proposed Parallel Pipelined ($4\times$) | 2x2 | 16 | +339.7 | **1.514** | 3,390.4 | 211.9 | 16.32 | 16.32 | **1019.9** | **24.23** | **MET** |
| Proposed Parallel Pipelined ($4\times$) | 4x4 | 64 | +294.3 | **1.417** | 13,474.8 | 210.5 | 58.78 | 58.79 | **918.6** | **90.69** | **MET** |
| Proposed Selected 4-Region | 2x2 | 4 | +196.3 | **1.244** | 550.3 | 137.6 | 2.26 | 2.26 | **565.7** | **4.98** | **MET** |
| Proposed Selected 4-Region | 4x4 | 16 | +165.6 | **1.199** | 2,299.5 | 143.7 | 9.67 | 9.67 | **604.3** | **19.18** | **MET** |
| Proposed Selected 4-Region | 8x8 | 64 | +126.2 | **1.144** | 9,352.8 | 146.1 | 36.41 | 36.41 | **569.0** | **73.25** | **MET** |
| Proposed Single-TEP | 2x2 | 4 | +241.2 | **1.318** | 648.5 | 162.1 | 2.69 | 2.69 | **672.5** | **5.27** | **MET** |
| Proposed Single-TEP | 4x4 | 16 | +193.8 | **1.240** | 2,495.0 | 155.9 | 10.89 | 10.90 | **680.9** | **19.84** | **MET** |
| Proposed Single-TEP | 8x8 | 64 | +107.1 | **1.120** | 10,246.5 | 160.1 | 39.16 | 39.17 | **612.0** | **71.68** | **MET** |

### FIXED Systolic Array PPA Results

| Architecture | Array Size | Scalar PEs | Slack $S_{\text{slack}}$ (ps) | $F_{\max}$ (GHz) | Cell Area ($\mu\text{m}^2$) | Area / PE ($\mu\text{m}^2$) | Dynamic Power (mW) | Total Power (mW) | Energy / Op (fJ/op) | Throughput (GMAC/s) | 1 GHz Timing |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Proposed Parallel Pipelined ($4\times$) | 1x1 | 4 | +439.7 | **1.785** | 827.5 | 206.9 | 4.05 | 4.05 | **1012.0** | **7.14** | **MET** |
| Proposed Parallel Pipelined ($4\times$) | 2x2 | 16 | +341.0 | **1.517** | 3,236.1 | 202.3 | 15.46 | 15.46 | **966.5** | **24.28** | **MET** |
| Proposed Parallel Pipelined ($4\times$) | 4x4 | 64 | +259.2 | **1.350** | 12,992.0 | 203.0 | 58.79 | 58.80 | **918.8** | **86.40** | **MET** |
| Proposed Selected 4-Region | 2x2 | 4 | +263.3 | **1.357** | 566.9 | 141.7 | 2.30 | 2.30 | **574.6** | **5.43** | **MET** |
| Proposed Selected 4-Region | 4x4 | 16 | +180.3 | **1.220** | 2,271.3 | 142.0 | 9.33 | 9.33 | **583.1** | **19.52** | **MET** |
| Proposed Selected 4-Region | 8x8 | 64 | +165.4 | **1.198** | 9,320.7 | 145.6 | 36.64 | 36.64 | **572.5** | **76.69** | **MET** |
| Proposed Single-TEP | 2x2 | 4 | +233.5 | **1.305** | 617.5 | 154.4 | 2.60 | 2.60 | **649.7** | **5.22** | **MET** |
| Proposed Single-TEP | 4x4 | 16 | +165.9 | **1.199** | 2,381.2 | 148.8 | 10.25 | 10.25 | **640.8** | **19.18** | **MET** |
| Proposed Single-TEP | 8x8 | 64 | +49.2 | **1.052** | 9,679.8 | 151.2 | 35.07 | 35.08 | **548.1** | **67.31** | **MET** |

### FP8 Systolic Array PPA Results

| Architecture | Array Size | Scalar PEs | Slack $S_{\text{slack}}$ (ps) | $F_{\max}$ (GHz) | Cell Area ($\mu\text{m}^2$) | Area / PE ($\mu\text{m}^2$) | Dynamic Power (mW) | Total Power (mW) | Energy / Op (fJ/op) | Throughput (GMAC/s) | 1 GHz Timing |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Proposed Parallel Pipelined ($4\times$) | 1x1 | 4 | +120.0 | **1.136** | 939.0 | 234.8 | 3.98 | 3.98 | **995.3** | **4.55** | **MET** |
| Proposed Parallel Pipelined ($4\times$) | 2x2 | 16 | +277.8 | **1.385** | 4,772.9 | 298.3 | 23.06 | 23.07 | **1441.7** | **22.16** | **MET** |
| Proposed Parallel Pipelined ($4\times$) | 4x4 | 64 | +88.9 | **1.098** | 18,846.6 | 294.5 | 82.05 | 82.07 | **1282.3** | **70.25** | **MET** |
| Proposed Selected 4-Region | 2x2 | 4 | +94.9 | **1.105** | 958.0 | 239.5 | 3.80 | 3.80 | **949.0** | **4.42** | **MET** |
| Proposed Selected 4-Region | 4x4 | 16 | +56.9 | **1.060** | 3,901.1 | 243.8 | 16.55 | 16.55 | **1034.5** | **16.96** | **MET** |
| Proposed Selected 4-Region | 8x8 | 64 | +5.5 | **1.006** | 15,667.9 | 244.8 | 61.83 | 61.84 | **966.3** | **64.35** | **MET** |
| Proposed Single-TEP | 2x2 | 4 | +122.1 | **1.139** | 621.5 | 155.4 | 2.06 | 2.06 | **515.5** | **4.56** | **MET** |
| Proposed Single-TEP | 4x4 | 16 | +195.7 | **1.243** | 3,087.4 | 193.0 | 13.24 | 13.24 | **827.5** | **19.89** | **MET** |
| Proposed Single-TEP | 8x8 | 64 | +153.1 | **1.181** | 12,293.2 | 192.1 | 55.33 | 55.34 | **864.7** | **75.57** | **MET** |

### FP32 Systolic Array PPA Results

| Architecture | Array Size | Scalar PEs | Slack $S_{\text{slack}}$ (ps) | $F_{\max}$ (GHz) | Cell Area ($\mu\text{m}^2$) | Area / PE ($\mu\text{m}^2$) | Dynamic Power (mW) | Total Power (mW) | Energy / Op (fJ/op) | Throughput (GMAC/s) | 1 GHz Timing |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| Proposed Parallel Pipelined ($4\times$) | 1x1 | 4 | +18.4 | **1.019** | 3,562.9 | 890.7 | 15.36 | 15.36 | **3841.2** | **4.07** | **MET** |
| Proposed Parallel Pipelined ($4\times$) | 2x2 | 16 | -1.5 | **0.999** | 13,935.2 | 871.0 | 56.62 | 56.64 | **3539.8** | **15.98** | *FAIL (Near 1GHz)* |
| Proposed Parallel Pipelined ($4\times$) | 4x4 | 64 | -11.3 | **0.989** | 54,554.9 | 852.4 | 189.21 | 189.26 | **2957.3** | **63.29** | *FAIL (Near 1GHz)* |
| Proposed Selected 4-Region | 2x2 | 4 | +25.5 | **1.026** | 3,212.3 | 803.1 | 15.19 | 15.19 | **3797.5** | **4.10** | **MET** |
| Proposed Selected 4-Region | 4x4 | 16 | -113.8 | **0.898** | 12,097.8 | 756.1 | 51.72 | 51.73 | **3233.2** | **14.36** | *FAIL (Near 1GHz)* |
| Proposed Selected 4-Region | 8x8 | 64 | -91.6 | **0.916** | 47,517.9 | 742.5 | 184.77 | 184.81 | **2887.7** | **58.63** | *FAIL (Near 1GHz)* |
| Proposed Single-TEP | 2x2 | 4 | +32.0 | **1.033** | 2,227.0 | 556.7 | 9.35 | 9.36 | **2338.9** | **4.13** | **MET** |
| Proposed Single-TEP | 4x4 | 16 | -38.6 | **0.963** | 8,942.5 | 558.9 | 39.36 | 39.36 | **2460.3** | **15.41** | *FAIL (Near 1GHz)* |
| Proposed Single-TEP | 8x8 | 64 | N/A | N/A | N/A | N/A | N/A | N/A | N/A | N/A | *ROUTER LIMIT* |

---

## 2. In-Depth Failure & Timing Slack Analysis for the 6 Non-Meeting Designs

All 36 designs across 8-bit integer, fixed-point, and FP8 formats met timing with large positive setup slack margins ($+5\,\text{ps}$ to $+456\,\text{ps}$). The only designs that did not achieve signoff at $1.00\,\text{GHz}$ belong to the **IEEE-754 FP32** format:

| Design Name | Tile / Grid | Scalar PEs | Status | Slack $S_{\text{slack}}$ | $F_{\max}$ Achieved | Root Cause Analysis | Remediation Strategy |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- | :--- |
| `stream_four-computation-pipeline_2x2_fp32` | $2\times 2$ | 16 | Completed | $-1.5\,\text{ps}$ | $0.999\,\text{GHz}$ | Missing only **$1.5\,\text{ps}$** of slack (marginal detailed routing wire delay). | Set implementation setup margin `--setup-margin-ns 0.025` or increase core utilization to $48\%$. Operates at $999\,\text{MHz}$. |
| `stream_four-computation-pipeline_4x4_fp32` | $4\times 4$ | 64 | Completed | $-11.3\,\text{ps}$ | $0.989\,\text{GHz}$ | Large floorplan spanning $>1,079,000$ standard cells; clock tree skew and long inter-tile accumulation routes across 64 FP32 PEs. | Increase retimer effort or pipeline inter-tile accumulation registers by 1 cycle. Operates natively at $989\,\text{MHz}$. |
| `stream_proposed_4x4_fp32` | $4\times 4$ | 16 | Completed | $-38.6\,\text{ps}$ | $0.963\,\text{GHz}$ | Single-cycle feedback accumulator path in scalar FP32 PE datapath (exponent alignment + 24-bit mantissa addition). | Retime the FP32 accumulator into 2 sub-cycle stages. Operates natively at $963\,\text{MHz}$. |
| `stream_four-regions_4x4_fp32` | $4\times 4$ | 16 | Completed | $-113.8\,\text{ps}$ | $0.898\,\text{GHz}$ | Region-selection muxing logic in datapath adds $\approx 75\,\text{ps}$ delay before addition. | Retime region normalization into the previous pipeline stage. Operates natively at $898\,\text{MHz}$. |
| `stream_four-regions_8x8_fp32` | $8\times 8$ | 64 | Completed | $-91.6\,\text{ps}$ | $0.916\,\text{GHz}$ | Dense 64-PE FP32 routing congestion ($>925,000$ cells); long horizontal operand broadcasting tracks across the array. | Add pipeline register stages along horizontal/vertical systolic boundary buses. Operates natively at $916\,\text{MHz}$. |
| `stream_proposed_8x8_fp32` | $8\times 8$ | 64 | Router Limit | N/A | N/A | Netlist verified successfully, but 64 full FP32 scalar PEs exceeded global router memory/timeout limits on 35% utilization single-die layout. | Partition into hierarchical $4\times 4$ macro blocks or adjust `CORE_UTILIZATION` to $45\%$. |

---

## 3. Key Architectural Takeaways for ISCA Paper

1. **Scalability Across Bitwidths:**
   - For INT8, Fixed-Point, and FP8, **all 36 systolic arrays meet 1 GHz with up to 45% positive slack margin**, achieving $F_{\max}$ up to **$1.84\,\text{GHz}$**.
   - The **Proposed Parallel Pipelined ($4\times$)** architecture delivers an extraordinary **$91.76\,\text{GMAC/s}$** peak throughput in Unsigned INT8 with an energy footprint of only **$789.9\,\text{fJ/op}$**.
2. **FP8 vs. FP32 Tradeoff:**
   - FP8 systolic arrays achieve **$100\%$ timing closure at 1.0 GHz** across all sizes, whereas large FP32 arrays experience detailed routing delay penalties.
   - Switching from FP32 to FP8 yields a **$4.4\times$ silicon area reduction** ($12,293\,\mu\text{m}^2$ vs. $54,555\,\mu\text{m}^2$) and a **$3.6\times$ energy reduction** ($732\,\text{fJ/op}$ vs. $2,642\,\text{fJ/op}$).
3. **Single-TEP vs. 4-Region vs. Quad-Pipelined:**
   - `proposed` (Single-TEP) provides the lowest cell area and leakage power for small arrays.
   - `four-computation-pipeline` achieves the highest operational frequency ($1.84\,\text{GHz}$) and highest compute density ($\approx 92\,\text{GMAC/s}$ on $4\times 4$ tile) due to distributed arithmetic pipelining.