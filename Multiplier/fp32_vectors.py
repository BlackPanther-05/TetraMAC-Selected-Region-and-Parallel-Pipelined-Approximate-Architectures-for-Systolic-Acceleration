"""Reproducible FP32 operand-pair coverage shared by every DUT."""
import hashlib
import json
from pathlib import Path
import random


def corner_values():
    # Both signs: zeros, subnormal edges, exponent boundaries, mantissa edges,
    # values around powers of two, overflow-prone extremes, infinities, NaNs.
    values = set()
    for exponent in (0, 1, 2, 63, 126, 127, 128, 129, 190, 253, 254, 255):
        for fraction in (0, 1, 0x3fffff, 0x400000, 0x7ffffe, 0x7fffff):
            for sign in (0, 1):
                values.add((sign << 31) | (exponent << 23) | fraction)
    return sorted(values)


def generate_pairs(count=65536, seed=2026):
    corners = corner_values()
    required = len(corners)**2
    if count < required:
        raise ValueError(f'At least {required} cases required to include all {len(corners)}x{len(corners)} corner pairs')
    pairs = [(a,b) for a in corners for b in corners]
    seen = set(pairs)
    rng = random.Random(seed)
    # Alternate uniformly distributed bit patterns, finite normal exponent
    # coverage, and balanced exponents (avoid every pair overflowing/underflowing).
    while len(pairs) < count:
        mode = len(pairs) % 3
        if mode == 0:
            a, b = rng.getrandbits(32), rng.getrandbits(32)
        else:
            ea = rng.randrange(1,255)
            eb = rng.randrange(1,255) if mode == 1 else max(1,min(254,254-ea+rng.randrange(-8,9)))
            a = (rng.getrandbits(1)<<31) | (ea<<23) | rng.getrandbits(23)
            b = (rng.getrandbits(1)<<31) | (eb<<23) | rng.getrandbits(23)
        if (a,b) not in seen:
            seen.add((a,b))
            pairs.append((a,b))
    return pairs


def write_vectors(folder, count=65536, seed=2026):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder/f'fp32_{count}_seed{seed}.hex'
    pairs = generate_pairs(count, seed)
    content = ''.join(f'{a:08x}{b:08x}\n' for a,b in pairs)
    if not path.exists() or path.read_text() != content:
        path.write_text(content)
    metadata = dict(cases=count, unique_pairs=len(set(pairs)), seed=seed,
                    corner_values=len(corner_values()), corner_pairs=len(corner_values())**2,
                    remaining_pairs=count-len(corner_values())**2,
                    coverage='deterministic corner cross-product plus stratified random samples',
                    sha256=hashlib.sha256(content.encode()).hexdigest())
    path.with_suffix('.json').write_text(json.dumps(metadata, indent=2))
    return path
