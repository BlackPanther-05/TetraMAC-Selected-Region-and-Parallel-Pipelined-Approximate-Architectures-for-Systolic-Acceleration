# TetraMAC: RTL, Testbenches, and ASAP7 OpenROAD Flows

Source RTL, testbenches and reproducible flow scripts for
approximate multipliers, MACs, systolic arrays, accelerator cores, and
PicoRV32 + accelerator systems. The OpenROAD tool installation is **not**
included. Generated FPGA/Genus implementation outputs are also excluded.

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
| `Multiplier/` | Baseline, SOTA and proposed RTL, testbenches, analysis/verification scripts and design documentation |
| `Accelerator/MAC/` | Four implemented MAC architectures, local/external accumulation, tests |
| `Accelerator/Systollic_Array/` | Three arithmetic architectures, three sizes each, five formats and tests |
| `Accelerator/Accelerator IP + RISCV/` | Accelerator core, PicoRV32 integration, software, tests |
| `genus_cadence/multiplier/` | 50 self-contained multiplier RTL configurations with matching packaged constraints |
| `genus_cadence/MAC/` | 40 self-contained MAC configurations with matching packaged constraints |
| `OpenROAD/` | Three ASAP7 RTL-to-GDS entry points, shared implementation and tests |

The original project spelling `Systollic_Array` and `prallel` in some RTL
directory names is retained because existing scripts reference those paths.

## Run ASAP7 RTL-to-GDS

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
The vendored PicoRV32 code retains its upstream license and provenance.
