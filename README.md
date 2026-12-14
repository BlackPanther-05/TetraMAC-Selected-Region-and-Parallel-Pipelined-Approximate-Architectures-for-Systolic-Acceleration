# TetraMAC: Approximate Arithmetic and CVA6 Accelerator Systems

Source RTL, testbenches and reproducible flow scripts for
approximate multipliers, MACs, systolic arrays, accelerator cores, and
CVA6-coupled accelerator simulation systems. The OpenROAD tool installation is **not**
included. Generated FPGA/Genus implementation outputs are excluded; FPGA scripts, board
definitions and constraints are included.

## Download

```bash
git clone https://github.com/BlackPanther-05/TetraMAC-Selected-Region-and-Parallel-Pipelined-Approximate-Architectures-for-Systolic-Acceleration.git
cd TetraMAC-Selected-Region-and-Parallel-Pipelined-Approximate-Architectures-for-Systolic-Acceleration
```

VCD waveform files are excluded. Generate waveforms locally using the supplied
testbenches and verification scripts when required.

## Layout

| Directory | Contents |
| --- | --- |
| `Applications/` | Application experiments, tests, model scripts and results; see [setup notes](Applications/README.md) |
| `Multiplier/` | Baseline, SOTA and proposed RTL, testbenches, analysis/verification scripts and design documentation |
| `Accelerator/MAC/` | Four implemented MAC architectures, local/external accumulation, tests |
| `Accelerator/Systollic_Array/` | Three arithmetic architectures, three sizes each, five formats and tests |
| `Accelerator/Accelerator IP + RISCV/` | Accelerator core, CVA6 integration, RV64 firmware and tests |
| `OpenROAD/` | Legacy ASAP7 flows; CPU/SoC entries use the earlier PicoRV32 wrapper |

The original project spelling `Systollic_Array` and `prallel` in some RTL
directory names is retained because existing scripts reference those paths.

## Legacy ASAP7 RTL-to-GDS

The existing CPU/SoC OpenROAD configurations use the historical PicoRV32
wrapper. They do not implement or measure the current CVA6 coupling.

Separately install OpenROAD-flow-scripts (ORFS) with its populated ASAP7
platform, OpenROAD, Yosys, KLayout, GNU Make, Python and ORFS dependencies.
Do not copy the tool installation into this repository.

From the repository root, replace the tool path below with your installation:

```bash
source /path/to/OpenROAD-flow-scripts/env.sh

python3 OpenROAD/run_multipliers.py \
  --orfs /path/to/OpenROAD-flow-scripts --jobs 1 --threads 18

python3 OpenROAD/run_macs.py \
  --orfs /path/to/OpenROAD-flow-scripts --jobs 1 --threads 18

python3 OpenROAD/run_systems.py \
  --orfs /path/to/OpenROAD-flow-scripts --jobs 1 --threads 18
```

These cover 50 multiplier, 40 MAC, and 136 system configurations (45 arrays,
45 accelerator cores, 45 combined systems, and one standalone RV32I core).
Defaults use ASAP7 RVT/NLDM, typical corner, and a 1 ns timing target. Run
`--list` to inspect names and `--select '<pattern>'` to select a subset.

Each runner retains its own GDS, logs, extracted reports and `comparison.csv`
under `OpenROAD/outputs/<group>/`. See **[OpenROAD/README.md](OpenROAD/README.md)**
for constraints, corner selection, resource controls, resume behavior,
waveform scopes and output interpretation.

Packaged multiplier/MAC VCDs are discovered automatically. System activity
requires an explicit `--activity-map` pointing to the included or regenerated
matching waveforms; use `--require-activity` to reject missing activity.
Otherwise system power is labeled vectorless. RTL activity is not complete
post-route cell annotation, and a GDS file alone does not establish timing
closure or physical signoff.

## Verification

Icarus Verilog is required by the functional simulation runners; system
firmware tests additionally require a RISC-V bare-metal toolchain. Consult
each component's README for full commands and dependencies. From the root:

```bash
python3 -m unittest discover -s OpenROAD/tests -v
```

Full place-and-route must be run on the target machine; packaging these
inputs does not establish that all physical configurations have passed.
The vendored legacy PicoRV32 code retains its upstream license and provenance.
It is not the current accelerator coupling; use the [CVA6 integration](Accelerator/Accelerator%20IP%20%2B%20RISCV/README.md).

## Application weights and NSGA-II

See [Applications/README.md](Applications/README.md) for dependencies, datasets,
model weights, and complete NSGA-II commands. LeNet, BERT and GPT-2 adapter
weights are included. Download and verify the large HuBERT release checkpoint:

```bash
python3 Applications/download_weights.py
python3 Applications/run_multiplier_applications.py --prepare --jobs 4
python3 Applications/run_multiplier_applications.py --models lenet --numeric-modes int8 --device cuda:0 --fast --out-dir Applications/results/nsga_smoke
```

The current runner calls NSGA-II from `Applications/multiplier_benchmark.py`
when the all-layer candidate does not meet its configured early-stop threshold.

## FPGA synthesis scripts

Install Vivado and expose `vivado`, `xvlog`, `xelab` and `xsim` on `PATH` using
your installation's environment setup. Install NumPy and Matplotlib for the
Python analysis scripts. Inspect each configuration matrix without launching tools:

```bash
python3 Multiplier/run_fpga_synthesis.py --list
python3 Accelerator/MAC/run_fpga_synthesis.py --list
python3 Accelerator/Systollic_Array/run_fpga_synthesis.py --list
```

Generate functional activity locally, then run a single Vivado worker:

```bash
python3 Multiplier/run_testbenches.py --jobs 1
python3 Multiplier/run_fpga_synthesis.py --boards zcu106 --jobs 1 --threads 1
python3 Accelerator/MAC/run_mac_testbenches.py --jobs 1
python3 Accelerator/MAC/run_fpga_synthesis.py --boards zcu106 --jobs 1 --threads 1
python3 Accelerator/Systollic_Array/run_systolic_testbenches.py --jobs 1
python3 Accelerator/Systollic_Array/run_fpga_synthesis.py --boards zcu106 --jobs 1 --threads 1
```

These are out-of-context timing and activity-driven power characterization
flows, not board-programming bitstreams. VCDs are generated locally and are not
included in Git. See the detailed [multiplier](Multiplier/FPGA/README.md),
[MAC](Accelerator/MAC/FPGA/README.md), and
[systolic](Accelerator/Systollic_Array/FPGA/README.md) instructions for design,
format, part, concurrency, constraints and activity options.

## CVA6 processor coupling

The processor coupled to the accelerator is **CVA6**. The current Verilator
platform connects CVA6 AXI to the accelerator MMIO controller and uses RV64IMAC
firmware. Follow the [system guide](Accelerator/Accelerator%20IP%20%2B%20RISCV/README.md)
and [CVA6 guide](Accelerator/Accelerator%20IP%20%2B%20RISCV/CVA6/README.md):

```bash
python3 'Accelerator/Accelerator IP + RISCV/CVA6/setup.py'
python3 'Accelerator/Accelerator IP + RISCV/CVA6/run.py' --design proposed --size 2 --modes int8 --jobs 1 --compile-jobs 8 --results-dir 'Accelerator/Accelerator IP + RISCV/CVA6/Results/partial_check'
```

PicoRV32 files and their older measurements remain historical references.
CVA6 kernel cycle measurements and whole-model projection estimates have
separate scopes; neither is a physical timing/power measurement.
