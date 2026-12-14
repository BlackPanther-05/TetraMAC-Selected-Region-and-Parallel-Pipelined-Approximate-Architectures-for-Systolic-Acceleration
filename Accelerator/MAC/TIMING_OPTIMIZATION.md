# MAC accumulation-path update

The shared MAC accumulator and binary32 adder were updated without changing ports, numerical accumulation order, or cycle latency. All four existing MAC families use these shared files, including selected four-region and independent four-lane pipelined MACs.

## Changes

- `RTL/mac_fp32_add.v`: compress the aligned large operand, conditionally inverted small operand, and subtraction carry-in using a 3:2 carry-save expression before one final addition. This removes the explicit chained three-operand addition in the mantissa path. Exponent alignment, normalization, gradual underflow, RNE rounding, and special-value handling remain unchanged.
- `RTL/mac_accumulator.v`: remove clear-to-zero selection before the feedback adder. A clear token instead selects its product at the output. Floating-point clear still behaves exactly like +0 plus the product: NaNs become canonical and either signed zero becomes +0. Clear also resets the sticky-overflow history. No additional state or interleaved partial accumulators were added.
- `run_mac_testbenches.py`: print a final cycle-performance table and add its fields to `Results_Analysis/mac_comparison.csv`. Existing VCD generation remains enabled unless `--no-vcd` is requested.

These are structural timing optimizations, not evidence of a particular physical improvement. Synthesis may already optimize a chained addition; the output bypass also has a cost. Re-run synthesis/place-and-route to determine the actual delay, area, and power tradeoff. The FP32 feedback still includes alignment and normalization. A multi-stage feedback adder would require a new scheduling/accumulation contract; silently interleaving partial sums would change floating-point results.

## Performance interpretation

The existing RTL already accepts one MAC per lane per cycle. Peak is one update/cycle for scalar MACs and four for quad MACs. This revision does not claim a higher cycle-level peak.

The testbench samples outputs 1 ps after each rising edge to avoid races with register updates. The testbench clock is 1 ns (1 GHz). Reported simulated GMAC/s equals measured MACs/cycle at 1 GHz and includes stimulus bubbles and final drain. This is not measured Fmax or proof of timing closure. A MAC counts as one multiply-accumulate operation, not two separate operations.

Measurements cover the final reset-free test epoch, from the first accepted input through the final result. Minimum observed completion interval checks back-to-back results. Latency including capture is one stage for combinational multipliers plus registered accumulation, and five for the four-stage multiplier plus registered accumulation. Corresponding input-edge-to-output-edge offsets are zero and four cycles. Host simulation runtime remains in the separate `seconds` field.

## Commands from the repository root

Run the two requested families, all five formats and both accumulation modes, generating fresh VCDs:

```bash
python3 Accelerator/MAC/run_mac_testbenches.py --design four-regions --jobs 5
python3 Accelerator/MAC/run_mac_testbenches.py --design four-computation-pipeline --jobs 5
```

Or test all four families together:

```bash
python3 Accelerator/MAC/run_mac_testbenches.py --design all --jobs 5
```

Each 8-bit format enumerates all operand pairs per lane; FP32 defaults to 65,536 corner/sample pairs per lane. Five jobs means five independent simulation configurations in parallel. Each Icarus simulation is a separate process.

Focused arithmetic/control checks:

```bash
python3 Accelerator/MAC/test_fp32_add.py --samples 200000
python3 Accelerator/MAC/test_accumulator_controls.py
```

For actual physical frequency, resources, and power, after regenerating VCDs:

```bash
python3 Accelerator/MAC/run_fpga_synthesis.py --design four-regions --boards zcu106 --jobs 1 --threads 5
python3 Accelerator/MAC/run_fpga_synthesis.py --design four-computation-pipeline --boards zcu106 --jobs 1 --threads 5
```

Here one implementation runs at a time with five tool threads. Functional simulation rows and historical FPGA rows can coexist in the CSV; old physical rows do not validate the new RTL. FPGA runs have not been performed as part of this edit. Standalone packaged Genus RTL is not automatically refreshed by changing these source files.

## Remaining architectural limits

No changes were made to the multiplier center assignment, output backpressure, memory bandwidth, or systolic scheduling. Fixed-center quad lanes retain their existing numerical behavior; the smaller local-region error bound applies only to matching-region inputs. The MAC optimization does not solve region-load imbalance or establish fourfold area savings. Pipeline registers and accumulator hardware still consume power; those costs require implementation measurements.

## ASAP7 target

The OpenROAD runner already defaults to a 1 ns physical clock (1000 ps in ASAP7 library units). Explicit invocation:

```bash
python3 OpenROAD/run_macs.py --clock-period-ns 1 --jobs 1 --threads 5
```

This flow uses packaged `genus_cadence/MAC/rtl` sources; ensure those packages are refreshed before comparing updated MAC source results. Changing the simulation clock does not change the combinational RTL or demonstrate timing closure. Previously generated VCDs must be regenerated at 1 ns.
