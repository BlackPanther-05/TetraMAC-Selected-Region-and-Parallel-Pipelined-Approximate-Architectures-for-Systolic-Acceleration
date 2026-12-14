"""Download missing release weights and verify all application checkpoints."""
import argparse
import hashlib
import json
from pathlib import Path
import urllib.request

ROOT = Path(__file__).resolve().parent


def verify(path, item):
    if not path.is_file() or path.stat().st_size != item["size"]:
        return False
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest() == item["sha256"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    failed = []
    for item in json.loads((ROOT / "weights_manifest.json").read_text()):
        path = ROOT / item["path"]
        if verify(path, item):
            print(f"Verified: {item['path']}")
            continue
        if args.verify_only or "url" not in item:
            failed.append(item["path"])
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(path.suffix + ".download")
        print(f"Downloading: {item['path']} ({item['size']:,} bytes)", flush=True)
        try:
            with urllib.request.urlopen(item["url"], timeout=120) as source:
                with temporary.open("wb") as output:
                    while True:
                        block = source.read(8 * 1024 * 1024)
                        if not block:
                            break
                        output.write(block)
            if not verify(temporary, item):
                raise ValueError(f"Checkpoint checksum mismatch: {item['path']}")
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
        print(f"Verified: {item['path']}")
    if failed:
        parser.exit(1, "Missing or invalid weights: " + ", ".join(failed) + "\n")


if __name__ == "__main__":
    main()
