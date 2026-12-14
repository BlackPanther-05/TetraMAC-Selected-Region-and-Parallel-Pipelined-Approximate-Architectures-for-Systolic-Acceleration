"""Fetch the pinned CVA6 dependency or check an existing simulation setup."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
CORE = HERE.parent / "vendor" / "cva6"
COMMIT = "742dc82a0c706e0a3bfb98b709fd3ee06d50d12a"
URL = "https://github.com/openhwfoundation/cva6.git"
SUBMODULES = ("core/cvfpu", "core/cache_subsystem/hpdcache")


def git(*args, cwd=CORE):
    return subprocess.check_output(["git", "-C", str(cwd), *args], text=True).strip()


def check_fixtures():
    manifest = json.loads((HERE / "Fixtures/manifest.json").read_text())
    fixtures = manifest["fixtures"]
    if len(fixtures) != 48:
        raise RuntimeError("Expected 36 accelerator and 12 CPU fixture headers")
    for item in fixtures:
        p = HERE / item["path"]
        if hashlib.sha256(p.read_bytes()).hexdigest() != item["sha256"]:
            raise RuntimeError("Fixture checksum mismatch: " + item["path"])
    labels = {"unsigned": "uint8", "signed": "int8", "fixed": "fixed8", "fp8": "fp8"}
    for p in (HERE / "Fixtures/accelerated").glob("*/vectors.h"):
        size, label = p.parent.name.rsplit("_", 2)[-2:]
        n = int(size.split("x")[0]) * (2 if p.parent.name.startswith("four-computation-pipeline_") else 1)
        cpu = HERE / "Fixtures/cpu" / f"{n}x{n}_{labels[label]}" / "cpu_vectors.h"
        def rows(path):
            return [[int(x.strip().rstrip("u"), 16) for x in row.split(",")]
                    for row in re.findall(r"\{([^{}]+)\}", path.read_text())]
        hardware, software = rows(p), rows(cpu)
        if len(hardware) != 8 or len(software) != 24:
            raise RuntimeError("Expected eight matrix cases: " + p.parent.name)
        for i, row in enumerate(hardware):
            if row[:n*n] != software[i] or row[n*n:2*n*n] != software[8+i]:
                raise RuntimeError("CPU/accelerator input mismatch: " + p.parent.name)
    return len(fixtures)


def check(toolchain_prefix="riscv64-unknown-elf-"):
    required = ["git", "verilator", "make", "g++", toolchain_prefix + "gcc",
                toolchain_prefix + "objcopy", toolchain_prefix + "objdump"]
    missing = [tool for tool in required if not shutil.which(tool)]
    if missing:
        raise RuntimeError("Missing tools on PATH: " + ", ".join(missing))
    if not (CORE / "core/Flist.cva6").is_file():
        raise RuntimeError("CVA6 dependency missing; run CVA6/setup.py first")
    if git("rev-parse", "HEAD") != COMMIT:
        raise RuntimeError("CVA6 checkout does not match the pinned commit")
    status = git("submodule", "status", "--recursive", *SUBMODULES)
    if any(line.startswith(("-", "+", "U")) for line in status.splitlines()):
        raise RuntimeError("Required submodules missing or at the wrong revision; run setup.py")
    count = check_fixtures()
    print(f"CVA6 setup verified: pinned core, required submodules, tools, {count} fixture headers")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Read-only check; no downloads")
    parser.add_argument("--toolchain-prefix", default="riscv64-unknown-elf-")
    args = parser.parse_args()
    if not args.check:
        CORE.parent.mkdir(parents=True, exist_ok=True)
        if not CORE.exists():
            subprocess.run(["git", "clone", "--no-checkout", "--filter=blob:none", URL, str(CORE)], check=True)
            subprocess.run(["git", "-C", str(CORE), "checkout", "--detach", COMMIT], check=True)
        elif git("rev-parse", "HEAD") != COMMIT:
            parser.error("Existing CVA6 checkout differs from the pinned commit; use a separate clean checkout")
        subprocess.run(["git", "-C", str(CORE), "submodule", "update", "--init", *SUBMODULES], check=True)
        subprocess.run(["git", "-C", str(CORE / "core/cvfpu"), "submodule", "update", "--init", "--recursive"], check=True)
    check(args.toolchain_prefix)


if __name__ == "__main__":
    main()
