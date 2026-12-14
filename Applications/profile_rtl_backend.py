#!/usr/bin/env python3
"""Profile synthetic approximate matrix multiplication, not application accuracy."""
import argparse
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import torch
from Applications.rtl_layer_backend import ProductBackend, DESIGNS, FORMATS


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--design", choices=DESIGNS, default="base")
    p.add_argument("--mode", choices=FORMATS, default="fp32")
    p.add_argument("--m", type=int, default=128)
    p.add_argument("--k", type=int, default=768)
    p.add_argument("--n", type=int, default=768)
    p.add_argument("--chunk", type=int, default=32)
    p.add_argument("--row-group", type=int, default=4)
    p.add_argument("--tile-group", type=int, default=4)
    p.add_argument("--steps", type=int, default=3)
    p.add_argument("--device", default="cuda:0")
    p.add_argument("--out", type=Path, default=Path("Applications/gpu_profile"))
    args = p.parse_args()
    if not args.device.startswith("cuda") or not torch.cuda.is_available():
        p.error("A working CUDA device is required")
    if min(args.m, args.k, args.n, args.chunk, args.row_group, args.tile_group, args.steps) < 1:
        p.error("Dimensions, tile groups and steps must be positive")
    torch.cuda.set_device(torch.device(args.device).index or 0)
    torch.manual_seed(42)
    a = torch.randn(args.m, args.k, device=args.device)
    b = torch.randn(args.k, args.n, device=args.device)
    args.out.mkdir(parents=True, exist_ok=True)
    with torch.inference_mode():
        started = time.perf_counter()
        be = ProductBackend(args.design, args.mode, args.device, chunk=args.chunk,
                            compile_products=True, tile_group=args.tile_group, row_group=args.row_group)
        be.matmul(a, b)
        torch.cuda.synchronize()
        warmup_seconds = time.perf_counter() - started
        torch.cuda.reset_peak_memory_stats()
        timings = []
        for _ in range(args.steps):
            torch.cuda.synchronize()
            started = time.perf_counter()
            be.matmul(a, b)
            torch.cuda.synchronize()
            timings.append(time.perf_counter() - started)
        with torch.profiler.profile(activities=[torch.profiler.ProfilerActivity.CPU,
                                               torch.profiler.ProfilerActivity.CUDA],
                                    record_shapes=True) as prof:
            be.matmul(a, b)
            torch.cuda.synchronize()
        prof.export_chrome_trace(str(args.out / "trace.json"))
        table = prof.key_averages().table(sort_by="self_cuda_time_total", row_limit=25)
        (args.out / "operators.txt").write_text(table)
        report = {"gpu": torch.cuda.get_device_name(), "torch": torch.__version__,
                  "design": args.design, "mode": args.mode, "shape": [args.m, args.k, args.n],
                  "row_group": args.row_group, "tile_group": args.tile_group, "chunk": args.chunk,
                  "compilation_and_warmup_seconds": warmup_seconds,
                  "steady_state_seconds": timings,
                  "compiled_reducer_active": be._compiled_reduce_products is not None,
                  "peak_allocated_bytes": torch.cuda.max_memory_allocated(),
                  "note": "Synthetic backend benchmark; trace shows GPU kernels and host launch gaps, not full-application utilization."}
        (args.out / "summary.json").write_text(json.dumps(report, indent=2) + "\n")
        print(json.dumps(report, indent=2))
        print(table)


if __name__ == "__main__":
    main()
