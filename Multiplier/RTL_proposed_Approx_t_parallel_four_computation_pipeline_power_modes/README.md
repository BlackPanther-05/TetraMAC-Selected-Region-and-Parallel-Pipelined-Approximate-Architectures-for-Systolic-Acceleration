# Four-computation pipeline with runtime power modes

This design retains four independent fixed-center multiplier lanes and adds one shared mode/phase controller, FPGA register clock enables and frontend operand isolation. It does not change the original pipeline folder. No accumulator, MAC, RISC-V dispatcher or physical power-switch cells are included.

## Modes and vertical region pairing

All six top modules (`approx_t`, unsigned/signed/fixed-point, FP8 and FP32 wrappers) expose the same new control ports:

```text
clk, rst                    shared clock; synchronous active-high reset
low_power_mode              0 = high performance, 1 = alternating low power
in_valid0…3                 input operand pair is valid
in_ready0…3                 that lane will accept/advance on the next rising edge
out_valid0…3                one-cycle result-completion pulses
x0/y0…x3/y3, f0…f3          normalized core data ports
A0/B0…A3/B3, R0…R3          full-format wrapper data ports
```

Region coordinates are ordered with X horizontal and Y vertical:

```text
          Left (X < 1.5)       Right (X >= 1.5)
Y >= 1.5  Lane 1: (1.25,1.75) Lane 3: (1.75,1.75)
Y <  1.5  Lane 0: (1.25,1.25) Lane 2: (1.75,1.25)
```

| Mode / edge | Enabled lanes | Ready vector [3:0] | Ideal steady-state products/clock |
| --- | --- | --- | --- |
| High performance | All four | `1111` | 4 |
| Low, first active edge after reset | Left vertical pair: 0 and 1 | `0011` | 2 |
| Low, following edge | Right vertical pair: 2 and 3 | `1100` | 2 |
| Low, subsequent edges | Repeat left/right | Alternating | 2 |

During reset, ready is `0000`, all valid state is cleared and the phase returns to the left pair. While high-performance mode is active the phase is reset to zero. Switching from high to low therefore begins with the left pair. Mode changes must be synchronous and meet setup/hold timing; no clock-domain crossing circuitry is provided.

## Real arithmetic freezing and operand isolation

An enabled lane advances the original four registered stages: distance/base preparation, quantized multiplication, reconstruction, and final format conversion. An inactive lane holds its quantizers, base, product, correction sign, metadata and result registers. Consequently it resumes the same in-flight operations at its next enabled edge. No pipeline contents are discarded or recomputed when changing modes.

The frontend selects the current input only when `in_ready && in_valid`; otherwise it uses the already retained operand. Reusing the existing metadata registers as the held-operand source avoids adding another full input-register bank. This prevents changing inactive input buses from continually exciting the normalization, absolute-distance and base-preparation logic. The mode controller uses one shared phase bit and does not replicate multipliers, add FIFOs or generate fabric clocks.

This is **FPGA clock-enable gating and operand isolation**, not supply-rail power gating. Clock networks still operate and leakage is not removed. True ASIC power gating would require power switches, isolation/retention cells, UPF/CPF and a technology-specific implementation flow. Do not label the inactive regions physically unpowered on FPGA.

Four arithmetic lanes remain necessary to supply four products per clock in high mode. Low mode reduces active switching and throughput, not the number of instantiated multipliers. Clock enables and control have some implementation cost. Actual dynamic-watt savings, area overhead and energy/product must be established by the new FPGA runs; a 50% duty cycle does not guarantee a 50% power reduction.

## Ready, valid, latency and safe mode changes

An input transfers only at a rising edge where that lane's `in_ready` and `in_valid` are both one. Hold an offered operand pair and its valid indication until accepted. A lane can receive its own unrelated data; there is no cross-lane data arbitration or output mux.

Metadata and arithmetic advance on exactly the same lane enable. Four enabled rising edges carry a transaction through the pipeline. With continuously valid input:

```text
High, left or right lane: S1 E0 → S2 E1 → S3 E2 → result E3
Low, left lane:           S1 E0 → S2 E2 → S3 E4 → result E6
Low, right lane:          S1 E1 → S2 E3 → S3 E5 → result E7
```

An output valid is a single global-clock-cycle pulse for the just-completed update, not a valid bit held high for two clocks. This prevents consumers from counting the same result twice while a lane is inactive. The result data itself remains stable when disabled. A consumer must accept or buffer every valid result: there is no output-ready/backpressure input.

`in_ready` indicates eligibility for the upcoming edge; the phase changes after an edge. Therefore the next-ready pair need not equal the pair whose output-valid pulse just appeared. Sample the input handshake at the clock edge rather than comparing output valid with the post-edge ready vector.

Runtime mode changes preserve in-flight state. Completion latency in global cycles changes according to which future edges enable a lane; it remains four enabled stages. Shared reset cancels all pending work and restarts the phase. Per-instruction kill and independent per-lane reset are not implemented.

## Formats, tests and reporting

Both modes use the existing number-format contracts and independent lane arithmetic models. There are fourteen canonical jobs: five full formats and two normalized widths (8/24) per mode. The 8-bit domains are exhaustive per lane; FP32 and WIDTH=24 use the shared deterministic sampled pools. No new precision control or configuration mask is added.

The benches check the exact left/right schedule, ready-qualified transfers, independent bubbles, four-enabled-stage scoreboarding, inactive result stability, complete output counts and drain. Isolated regressions compare directed/random operands against independent models, exercise mid-flight reset and runtime mode changes, and assert that inactive internal arithmetic registers retain state. FPGA wrapper tests compile both modes for all formats/widths and verify their throughput denominators.

All output CSV/VCD files use distinct high/low paths. Error metrics, switching, lane reports and FPGA results continue to use `Results_Analysis/comparison.csv` and existing report/image structures. Filtered simulation updates now preserve unrelated simulation and FPGA rows. Mode rows carry `power_mode` and a mode-specific peak products-per-clock value. RTL switching factors use measured elapsed clock cycles, including bubbles/drain/reset; they include clock/control activity and are not physical watts.

## FPGA implementation and fair energy accounting

The runner registers both modes on all three existing target parts, without DSPs: fourteen jobs times three targets = 42 implementations. Both builds retain the **same runtime-capable hardware interface**. Mode is an external registered input to `fpga_top`; synthesis does not tie it high or low and optimize away the alternative mode. The post-route replay bench drives mode zero for the high run and one for the low run. Native valid inputs are held high for full occupancy within the enabled pair. Replay warm-up/drain is extended for low-mode latency.

Existing XDC timing checks, routed period search, max-SDF VCD-to-SAIF power validation, physical image retention and transient workspace cleanup remain in use. All data/control paths retain conservative single-clock timing constraints; no broad multicycle/false-path exceptions are added for the alternating schedule. If mode builds achieve different clocks, compare their power operating points explicitly rather than attributing every difference to gating alone.

Correct steady-state denominators are:

```text
High: throughput = 4 × f_clk; energy/product = P_dynamic × T_clk / 4
Low:  throughput = 2 × f_clk; energy/product = P_dynamic × T_clk / 2
```

Physical lane count remains four in both modes. A lower dynamic wattage in low mode does not by itself imply lower energy/product: the total rate is halved. The benchmark includes its input/output registers and shared clock activity; it is not an isolated rail measurement. Missing/rejected power is never treated as zero. No new FPGA power result is claimed before execution.

## Commands: run only these new modes

From the repository root:

```bash
# Compile all fourteen new configurations without simulation.
python3 Multiplier/run_testbenches.py --filter four-computation-pipeline-power- --compile-only --jobs 18

# Run both modes; preserve other designs' existing comparison rows.
python3 Multiplier/run_testbenches.py --filter four-computation-pipeline-power- --jobs 18

# Validate the recorded results independently.
python3 Multiplier/validate_four_core_formats.py --design four-computation-pipeline-power-high --jobs 18
python3 Multiplier/validate_four_core_formats.py --design four-computation-pipeline-power-low --jobs 18

# Run FPGA timing/resources/SAIF power for both modes on all three targets.
python3 Multiplier/run_fpga_synthesis.py --filter four-computation-pipeline-power- --jobs 18 --threads 1
```

To restrict execution to just one mode including its two core widths, replace the filter with `four-computation-pipeline-power-high` or `four-computation-pipeline-power-low`. Optional regression tests:

```bash
python3 -m unittest discover -s Multiplier/tests -p test_power_modes.py
```

Optional angle comparison after all corresponding old/new core CSVs exist:

```bash
python3 Multiplier/plot_error_distance.py --include-parallel --include-pipeline --include-power-modes --jobs 18
```
