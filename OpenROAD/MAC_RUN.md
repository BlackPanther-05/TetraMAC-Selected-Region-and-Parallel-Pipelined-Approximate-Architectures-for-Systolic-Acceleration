# Updated MAC RTL and 1 GHz activity

The canonical OpenROAD inputs are the 40 paired configurations under
`genus_cadence/MAC/rtl`, `constraints`, and `vcd`. `manifest.json` records
source hashes, validation, activity hashes and the 1 ns stimulus period.
The OpenROAD runner generates its own ASAP7 SDC from --clock-period-ns;
it does not read the packaged Genus SDC.

After cloning or pulling, retrieve the waveforms with Git LFS:

```bash
git lfs install
git pull --ff-only
git lfs pull
source /path/to/OpenROAD-flow-scripts/env.sh
python3 OpenROAD/run_macs.py --orfs /path/to/OpenROAD-flow-scripts --clock-period-ns 1 --jobs 1 --threads 5 --require-activity
```

One physical design runs at a time using five threads. All 40 configurations
are selected by default. `--require-activity` rejects missing activity.
`--list` lists configuration names; `--select 'pattern'` filters them.
Results are stored in `OpenROAD/outputs/mac/comparison.csv` and isolated
run directories. A 1 ns target is not proof of setup/hold closure; inspect
post-route timing and activity annotation before reporting throughput or power.
RTL VCDs use propagated/estimated activity for unannotated internal cells.
No complete physical run was launched to prepare this update.

To regenerate after source edits:

```bash
python3 Accelerator/MAC/run_mac_testbenches.py --jobs 5
python3 genus_cadence/MAC/build_mac_bundles.py
```

The testbench reports cycle performance at 1 GHz, not measured Fmax. The
shared accumulator preserves rounding and accumulation order, uses a clear
bypass, and compresses the FP32 subtraction carry before its final adder.
