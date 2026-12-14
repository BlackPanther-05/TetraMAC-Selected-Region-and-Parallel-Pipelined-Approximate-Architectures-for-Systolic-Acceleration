"""RTL-backed products for CUDA inference. Accumulation remains FP32.

8-bit products use exhaustive truth tables generated from the repository RTL.
FP32 uses integer tensor operations matching the full RTL wrapper, validated
against Verilator during preparation. No analytic noise model is used.
"""
from pathlib import Path
import hashlib
import json
import math
import subprocess
import sys
import warnings
from functools import lru_cache
import numpy as np
import torch
from torch import nn
import torch.nn.functional as F

try:
    from numba import cuda, int64, uint32
except Exception:  # pragma: no cover - optional runtime dependency
    cuda = None
    int64 = uint32 = None

ROOT = Path(__file__).resolve().parents[1]
DESIGNS = ("base", "ampps", "pctm", "opact", "scaletrim", "proposed_2")
FORMATS = {"uint8": "Unsigned_int", "int8": "Signed_int", "fixed8": "Fixed_point",
           "fp32": "Floating_point", "fp8": "FP8_E4M3"}
CACHE = ROOT / "Applications" / "rtl_layer_cache"


def fp32_bits(a, b, design):
    """Integer encodings in/out; broadcasting supported, including on CUDA."""
    a, b = torch.broadcast_tensors(a.to(torch.int64), b.to(torch.int64))
    x, y = a & 0x7fffff, b & 0x7fffff
    if design in ("base", "proposed_2"):
        s = x + y
        p = s + (s >> 1) + (3 << 21)
        if design == "proposed_2":
            qx = ((x - (1 << 22)).abs() + (1 << 16)) >> 17
            qy = ((y - (1 << 22)).abs() + (1 << 16)) >> 17
            mag = (qx * qy) << 11
            p = p + torch.where(((x >> 22) ^ (y >> 22)).bool(), -mag, mag)
        else:
            # Signed extensions and bitwise complements follow approx_t.v,
            # including its intentionally truncated level-five correction.
            def terms(v, high, shift):
                frac = v & ((1 << (high + 1)) - 1)
                t0 = (frac >> shift) - (3 << (high - 1 - shift))
                t1 = (frac >> shift) - (1 << (high - 1 - shift))
                return t0, t1
            t = (y >> 2) - (1 << 20)
            p += torch.where((x & (1 << 22)).bool(), t, ~t)
            t0, t1 = terms(x, 22, 2)
            t = torch.where((x & (1 << 22)).bool(), t0, t1)
            p += torch.where((y & (1 << 22)).bool(), t, ~t)
            t0, t1 = terms(y, 22, 3)
            t = torch.where((y & (1 << 22)).bool(), t0, t1)
            p += torch.where((x & (1 << 21)).bool(), t, -t)
            t0, t1 = terms(x, 21, 3)
            t = torch.where((x & (1 << 21)).bool(), t0, t1)
            p += torch.where((y & (1 << 21)).bool(), t, -t)
            v = (y >> 20) & 3
            t = torch.where((y & (1 << 21)).bool(), v - 3, v - 1)
            p += torch.where((x & (1 << 20)).bool(), t, -t)
        p &= (1 << 48) - 1
        shift = (p >> 23) & 3
        mant = torch.where((shift & 2).bool(), p >> 1, p) & 0x7fffff
    else:
        x, y = x | (1 << 23), y | (1 << 23)
        if design == "ampps":
            # Normalized 24-bit inputs have leading shifts of zero.
            p = (x * y) & ~((1 << 22) - 1)
            p |= 48
            for col in range(6, 22):
                count = torch.zeros_like(x)
                spec = torch.zeros_like(x)
                for row in range(col + 1):
                    count += ((x >> (col - row)) & 1) & ((y >> row) & 1)
                for row in range(col + 1):
                    spec |= ((x >> (col + 1 - row)) & 1) & ((y >> row) & 1) & ((x >> (col - row)) & 1) & ((y >> (row + 1)) & 1)
                p |= (spec | (count & 1)) << col
        elif design in ("pctm", "opact"):
            boundary = 15 if design == "pctm" else 14  # L5 mask = 63
            p = torch.zeros_like(x)
            carry = torch.zeros_like(x)
            for col in range(48):
                count, ored = torch.zeros_like(x), torch.zeros_like(x)
                for row in range(max(0, col - 23), min(23, col) + 1):
                    bit = ((x >> (col - row)) & 1) & ((y >> row) & 1)
                    count += bit
                    ored |= bit
                if col < boundary:
                    p |= (ored ^ carry) << col
                    carry = (ored & carry) if design == "opact" else torch.zeros_like(x)
                else:
                    count += carry
                    p |= (count & 1) << col
                    carry = count >> 1
                    if design == "opact":
                        carry &= 1  # RTL carry_in is one bit, not a full carry.
        elif design == "scaletrim":
            s = ((x >> 21) & 3) + ((y >> 21) & 3)
            p = (((s + (s >> 3) + 12) << 44) + (1 << 46)) & ((1 << 48) - 1)
        else:
            raise ValueError(design)
        shift = (p >> 46) & 3
        mant = torch.where((shift & 2).bool(), p >> 24,
                           torch.where((shift & 1).bool(), p >> 23, p >> 22)) & 0x7fffff
    exp = (((a >> 23) & 255) + ((b >> 23) & 255) + 896
           + (shift & 2) + ((shift == 1).to(torch.int64))) & 1023
    over = ((exp & 512) == 0) & (((exp & 256) != 0) | ((exp & 255) == 255))
    under = (exp & 768) == 768
    mant = torch.where(over, 0x7fffff, torch.where(under, 0, mant))
    exp = torch.where(over, 254, torch.where(under, 1, exp & 255))
    return ((a ^ b) & 0x80000000) | (exp << 23) | mant


def prepare(cache=CACHE):
    """Compile current RTL, build 24 LUTs and verify six FP32 tensor ports."""
    sys.path.insert(0, str(ROOT / "scripts"))
    from run_error_analysis import build_simulator, decode, FORMATS as RTL_FORMATS
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    codes = np.arange(256, dtype=np.uint32)
    pairs = np.column_stack((np.repeat(codes, 256), np.tile(codes, 256)))
    input8 = cache / "pairs8.bin"
    pairs.astype("<u4").tofile(input8)
    rng = np.random.default_rng(731)
    pairs32 = rng.integers(0, 2**32, (4096, 2), dtype=np.uint32)
    special = np.array([0, 0x80000000, 1, 0x7fffff, 0x800000, 0x3f800000,
                        0x3fc00000, 0x40000000, 0x7f7fffff, 0x7f800000, 0x7fc00000], dtype=np.uint32)
    pairs32 = np.concatenate((pairs32, np.array(np.meshgrid(special, special)).reshape(2, -1).T))
    input32 = cache / "pairs32.bin"
    pairs32.astype("<u4").tofile(input32)
    manifest = {"designs": {}, "fp32_vectors": len(pairs32), "mask_policy": "L5=63; proposed_2 L0=1"}
    for design in DESIGNS:
        print(f"Preparing RTL backend: {design}", flush=True)
        _, binary, provenance = build_simulator(design, cache)
        mask = 1 if design == "proposed_2" else 63
        for mode, fmt in FORMATS.items():
            result = cache / f"{design}_{mode}.bin"
            subprocess.run([str(binary), str(RTL_FORMATS.index(fmt)), str(mask),
                            str(input32 if mode == "fp32" else input8), str(result)], check=True)
            bits = np.fromfile(result, dtype="<u8")
            if mode == "fp32":
                actual = fp32_bits(torch.from_numpy(pairs32[:, 0].astype(np.int64)),
                                   torch.from_numpy(pairs32[:, 1].astype(np.int64)), design).numpy()
                mismatches = np.flatnonzero(actual != bits)
                if len(mismatches):
                    i = mismatches[0]
                    raise AssertionError(f"{design}: {len(mismatches)} FP32 mismatches; vector {pairs32[i]}, tensor={actual[i]:x}, RTL={bits[i]:x}")
            else:
                if len(bits) != 65536:
                    raise ValueError(f"Incomplete RTL table: {result}")
                np.save(cache / f"{design}_{mode}.npy", decode(bits, fmt, output=True).astype(np.float32))
        manifest["designs"][design] = {"sources": provenance, "level": 0 if design == "proposed_2" else 5}
    manifest["artifacts"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in cache.glob("*.npy")}
    (cache / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


def _sum_bits(bits):
    return bits.to(torch.int32).contiguous().view(torch.float32).sum(-2)


# Distinct entry code objects prevent six FP32 designs competing for one
# Dynamo specialization cache. All 24 LUT configurations share one graph,
# passing the table as a tensor rather than guarding on a captured backend.
def _reduce_base(a, b): return _sum_bits(fp32_bits(a, b, "base"))
def _reduce_proposed(a, b): return _sum_bits(fp32_bits(a, b, "proposed_2"))
def _reduce_ampps(a, b): return _sum_bits(fp32_bits(a, b, "ampps"))
def _reduce_pctm(a, b): return _sum_bits(fp32_bits(a, b, "pctm"))
def _reduce_opact(a, b): return _sum_bits(fp32_bits(a, b, "opact"))
def _reduce_scaletrim(a, b): return _sum_bits(fp32_bits(a, b, "scaletrim"))
def _reduce_lut(a, b, table): return table[a * 256 + b].sum(-2)


@lru_cache(maxsize=7)
def _compiled_kernel(kind):
    fn = {"base": _reduce_base, "proposed_2": _reduce_proposed,
          "ampps": _reduce_ampps, "pctm": _reduce_pctm,
          "opact": _reduce_opact, "scaletrim": _reduce_scaletrim,
          "lut": _reduce_lut}[kind]
    return torch.compile(fn, fullgraph=True, dynamic=True, mode="reduce-overhead")


if cuda is not None:
    @cuda.jit(device=True)
    def _fp32_bits_scalar(a, b, design_id):
        x = a & 0x7fffff
        y = b & 0x7fffff
        one = int64(1)
        if design_id == 0 or design_id == 1:
            s = x + y
            p = s + (s >> 1) + (int64(3) << 21)
            if design_id == 1:
                qx = ((abs(x - (one << 22)) + (one << 16)) >> 17)
                qy = ((abs(y - (one << 22)) + (one << 16)) >> 17)
                mag = (qx * qy) << 11
                if ((x >> 22) ^ (y >> 22)) & 1:
                    p -= mag
                else:
                    p += mag
            else:
                t = (y >> 2) - (one << 20)
                if (x & (one << 22)) != 0:
                    p += t
                else:
                    p += ~t
                frac = x & ((one << 23) - 1)
                t0 = (frac >> 2) - (int64(3) << 19)
                t1 = (frac >> 2) - (one << 19)
                t = t0 if (x & (one << 22)) != 0 else t1
                if (y & (one << 22)) != 0:
                    p += t
                else:
                    p += ~t
                frac = y & ((one << 23) - 1)
                t0 = (frac >> 3) - (int64(3) << 18)
                t1 = (frac >> 3) - (one << 18)
                t = t0 if (y & (one << 22)) != 0 else t1
                if (x & (one << 21)) != 0:
                    p += t
                else:
                    p -= t
                frac = x & ((one << 22) - 1)
                t0 = (frac >> 3) - (int64(3) << 17)
                t1 = (frac >> 3) - (one << 17)
                t = t0 if (x & (one << 21)) != 0 else t1
                if (y & (one << 21)) != 0:
                    p += t
                else:
                    p -= t
                v = (y >> 20) & 3
                t = v - 3 if (y & (one << 21)) != 0 else v - 1
                if (x & (one << 20)) != 0:
                    p += t
                else:
                    p -= t
            p &= (one << 48) - 1
            shift = (p >> 23) & 3
            if (shift & 2) != 0:
                mant = (p >> 1) & 0x7fffff
            else:
                mant = p & 0x7fffff
        else:
            x |= one << 23
            y |= one << 23
            if design_id == 2:
                p = (x * y) & ~((one << 22) - 1)
                p |= 48
                for col in range(6, 22):
                    count = int64(0)
                    spec = int64(0)
                    for row in range(24):
                        if row <= col:
                            count += ((x >> (col - row)) & 1) & ((y >> row) & 1)
                    for row in range(24):
                        if row <= col:
                            spec |= ((x >> (col + 1 - row)) & 1) & ((y >> row) & 1) & ((x >> (col - row)) & 1) & ((y >> (row + 1)) & 1)
                    p |= (spec | (count & 1)) << col
            elif design_id == 3 or design_id == 4:
                boundary = 15 if design_id == 3 else 14
                p = int64(0)
                carry = int64(0)
                for col in range(48):
                    count = int64(0)
                    ored = int64(0)
                    lo = 0 if col < 23 else col - 23
                    hi = col if col < 23 else 23
                    for row in range(24):
                        if lo <= row <= hi:
                            bit = ((x >> (col - row)) & 1) & ((y >> row) & 1)
                            count += bit
                            ored |= bit
                    if col < boundary:
                        p |= (ored ^ carry) << col
                        carry = (ored & carry) if design_id == 4 else int64(0)
                    else:
                        count += carry
                        p |= (count & 1) << col
                        carry = count >> 1
                        if design_id == 4:
                            carry &= 1
            else:
                s = ((x >> 21) & 3) + ((y >> 21) & 3)
                p = (((s + (s >> 3) + 12) << 44) + (one << 46)) & ((one << 48) - 1)
            shift = (p >> 46) & 3
            if (shift & 2) != 0:
                mant = (p >> 24) & 0x7fffff
            elif (shift & 1) != 0:
                mant = (p >> 23) & 0x7fffff
            else:
                mant = (p >> 22) & 0x7fffff
        exp = (((a >> 23) & 255) + ((b >> 23) & 255) + 896 + (shift & 2) + (1 if shift == 1 else 0)) & 1023
        over = ((exp & 512) == 0) and (((exp & 256) != 0) or ((exp & 255) == 255))
        under = (exp & 768) == 768
        if over:
            mant = 0x7fffff
            exp = 254
        elif under:
            mant = 0
            exp = 1
        else:
            exp &= 255
        return ((a ^ b) & 0x80000000) | (exp << 23) | mant


    @cuda.jit
    def _numba_fp32_reduce_kernel(av, bv, out, batch, groups, rows, k, chunk, design_id):
        tid = cuda.grid(1)
        total = batch * groups * rows * chunk
        if tid >= total:
            return
        c = tid % chunk
        tmp = tid // chunk
        r = tmp % rows
        tmp //= rows
        g = tmp % groups
        bidx = tmp // groups
        acc = 0.0
        av_base = ((bidx * rows + r) * k)
        bv_base = (((bidx * groups + g) * k) * chunk) + c
        for kk in range(k):
            bits = uint32(_fp32_bits_scalar(int64(av[av_base + kk]), int64(bv[bv_base + kk * chunk]), design_id) & 0xffffffff)
            acc += bits.view(np.float32)
        out[tid] = acc


_NUMBA_DESIGN_IDS = {"base": 0, "proposed_2": 1, "ampps": 2, "pctm": 3, "opact": 4, "scaletrim": 5}


class ProductBackend:
    def __init__(self, design, mode, device, cache=CACHE, chunk=32, compile_products=False,
                 tile_group=4, row_group=4, product_backend=None, verify_backend=False):
        self.design, self.mode, self.device, self.chunk = design, mode, device, chunk
        self.product_backend = product_backend or ("torch-compile" if compile_products else "torch-eager")
        if tile_group < 1 or row_group < 1:
            raise ValueError("tile_group and row_group must be positive")
        if self.product_backend not in ("numba", "torch-compile", "torch-eager"):
            raise ValueError(f"Unknown product backend: {self.product_backend}")
        if self.product_backend == "numba" and mode != "fp32":
            raise ValueError("The Numba product backend currently supports fp32 mode; use torch-compile for LUT modes")
        if self.product_backend == "numba" and cuda is None:
            raise RuntimeError("Numba is not importable; install numba or select --product-backend torch-compile")
        self.tile_group = tile_group
        self.row_group = row_group
        meta = json.loads((Path(cache) / "manifest.json").read_text())
        for src in meta["designs"][design]["sources"]:
            if hashlib.sha256((ROOT / src["path"]).read_bytes()).hexdigest() != src["sha256"]:
                raise RuntimeError("RTL changed; rerun --prepare before inference")
        self.table = None
        if mode != "fp32":
            path = Path(cache) / f"{design}_{mode}.npy"
            if hashlib.sha256(path.read_bytes()).hexdigest() != meta["artifacts"][path.name]:
                raise RuntimeError(f"Corrupt table: {path}")
            self.table = torch.from_numpy(np.load(path)).to(device)
        def reduce_products(av, bv):
            if mode == "fp32":
                products = fp32_bits(av, bv, design).to(torch.int32).contiguous().view(torch.float32)
            else:
                products = self.table[av * 256 + bv]
            return products.sum(-2)
        # Fuse the many integer tensor operations and product reduction into
        # CUDA kernels. The eager implementation remains available for debug.
        self._eager_reduce_products = reduce_products
        self._compiled_reduce_products = None
        self._numba_reduce_products = None
        if self.product_backend == "numba":
            self._numba_reduce_products = self._numba_reduce_fp32
        elif self.product_backend == "torch-compile":
            kernel = _compiled_kernel(design if mode == "fp32" else "lut")
            self._compiled_reduce_products = kernel if mode == "fp32" else lambda a, b: kernel(a, b, self.table)
        if verify_backend and str(device).startswith("cuda") and mode == "fp32":
            pairs = np.fromfile(Path(cache) / "pairs32.bin", dtype="<u4").reshape(-1, 2)
            expected = np.fromfile(Path(cache) / f"{design}_fp32.bin", dtype="<u8").astype(np.int64)
            actual = fp32_bits(torch.tensor(pairs[:, 0].astype(np.int64), device=device),
                               torch.tensor(pairs[:, 1].astype(np.int64), device=device), design)
            if not torch.equal(actual, torch.tensor(expected, device=device)):
                raise RuntimeError(f"CUDA/RTL mismatch for {design}")
        if verify_backend and self.product_backend in ("numba", "torch-compile"):
            # Validate the fused reduction as well as the scalar arithmetic.
            sample_a = torch.tensor([[.25, -.75, 1.5], [1., 0., -.125]], device=device)
            sample_b = torch.tensor([[1., -.5], [.5, .75], [-1., .125]], device=device)
            qa, _, _ = self.encode(sample_a)
            qb, _, _ = self.encode(sample_b)
            av = qa.unsqueeze(-3).unsqueeze(-1)
            bv = qb.reshape(qb.shape[-2], 1, qb.shape[-1]).movedim(-2, -3).unsqueeze(-3)
            torch.testing.assert_close(self.reduce_products(av, bv), reduce_products(av, bv),
                                       equal_nan=True, rtol=1e-6, atol=1e-7)

    def reduce_products(self, av, bv):
        # Contiguous tiles remove guards on parent-matrix strides. Dynamic
        # shapes cover short edge tiles and variable sequence/batch lengths.
        if self._numba_reduce_products is not None:
            return self._numba_reduce_products(av.contiguous(), bv.contiguous())
        if self._compiled_reduce_products is not None:
            from torch._dynamo.exc import FailOnRecompileLimitHit
            try:
                return self._compiled_reduce_products(av.contiguous(), bv.contiguous())
            except FailOnRecompileLimitHit:
                # Dynamic graphs can still exhaust their finite cache under
                # sufficiently varied shapes or execution contexts.
                # Disable compilation once for this backend and retry the
                # identical arithmetic on the existing device. Do not restart
                # the search or suppress unrelated CUDA/compiler errors.
                self._compiled_reduce_products = None
                warnings.warn(
                    f"{self.design}/{self.mode}: Dynamo recompilation limit reached; "
                    "continuing with eager product reduction on the same device. "
                    "Results are preserved, but execution may be slower.",
                    RuntimeWarning, stacklevel=2)
        return self._eager_reduce_products(av, bv)

    def _numba_reduce_fp32(self, av, bv):
        if av.device.type != "cuda" or bv.device.type != "cuda":
            raise RuntimeError("Numba product backend requires CUDA tensors")
        if av.ndim < 4 or bv.ndim < 4:
            raise RuntimeError("Unexpected product tile rank for Numba backend")
        batch_shape = torch.broadcast_shapes(av.shape[:-4], bv.shape[:-4])
        if tuple(av.shape[:-4]) != tuple(batch_shape):
            av = av.expand(*batch_shape, *av.shape[-4:]).contiguous()
        if tuple(bv.shape[:-4]) != tuple(batch_shape):
            bv = bv.expand(*batch_shape, *bv.shape[-4:]).contiguous()
        if av.shape[-4] != 1 or av.shape[-1] != 1 or bv.shape[-3] != 1:
            raise RuntimeError(f"Unexpected Numba product tile shapes: {tuple(av.shape)} and {tuple(bv.shape)}")
        batch = math.prod(batch_shape) if batch_shape else 1
        groups, rows, k, chunk = bv.shape[-4], av.shape[-3], av.shape[-2], bv.shape[-1]
        if bv.shape[-2] != k:
            raise RuntimeError(f"Mismatched reduction dimensions: {tuple(av.shape)} and {tuple(bv.shape)}")
        out = torch.empty((*batch_shape, groups, rows, chunk), device=av.device, dtype=torch.float32)
        threads = 256
        blocks = (out.numel() + threads - 1) // threads
        _numba_fp32_reduce_kernel[blocks, threads](av.reshape(-1), bv.reshape(-1), out.reshape(-1),
                                                   batch, groups, rows, k, chunk,
                                                   _NUMBA_DESIGN_IDS[self.design])
        return out

    def encode(self, x):
        # Per-tensor quantization is applied once before tiling the dot product.
        x = x.float()
        if self.mode == "fp32":
            return x.contiguous().view(torch.int32).to(torch.int64) & 0xffffffff, 1.0, None
        if self.mode == "fp8":
            return x.clamp(-448, 448).to(torch.float8_e4m3fn).view(torch.uint8).long(), 1.0, None
        if self.mode == "fixed8":
            return torch.round(x * 16).clamp(-128, 127).long() & 255, 1.0, None
        if self.mode == "int8":
            scale = x.abs().amax().clamp_min(1e-12) / 127
            q = torch.round(x / scale).clamp(-128, 127).long()
            return q & 255, scale, None
        # Offset-binary unsigned quantization preserves negative activations.
        scale = (x.amax() - x.amin()).clamp_min(1e-12) / 255
        offset = x.amin()
        q = torch.round((x - offset) / scale).clamp(0, 255).long()
        return q, scale, offset

    def matmul(self, a, b):
        """[..., M,K] @ [..., K,N], memory bounded in all three dimensions."""
        a, b = a.float(), b.float()
        aq, sa, oa = self.encode(a)
        bq, sb, ob = self.encode(b)
        batch = torch.broadcast_shapes(a.shape[:-2], b.shape[:-2])
        aq = aq.expand(*batch, *a.shape[-2:])
        bq = bq.expand(*batch, *b.shape[-2:])
        m, k, n = a.shape[-2], a.shape[-1], b.shape[-1]
        out = torch.zeros((*batch, m, n), device=a.device, dtype=torch.float32)
        for i in range(0, m, self.chunk * self.row_group):
            rows = min(self.chunk * self.row_group, m-i)
            for j in range(0, n, self.chunk * self.tile_group):
                columns = min(self.chunk * self.tile_group, n-j)
                groups = (columns + self.chunk - 1) // self.chunk
                acc = torch.zeros((*batch, rows, columns), device=a.device)
                for t in range(0, k, self.chunk):
                    av = aq[..., i:i+rows, t:t+self.chunk].unsqueeze(-3).unsqueeze(-1)
                    bv = bq[..., t:t+self.chunk, j:j+columns]
                    # Only pad output columns, never the reduction dimension:
                    # an approximate RTL product involving zero need not be 0.
                    if columns != groups * self.chunk:
                        bv = F.pad(bv, (0, groups * self.chunk - columns))
                    bv = bv.reshape(*batch, bv.shape[-2], groups, self.chunk).movedim(-2, -3).unsqueeze(-3)
                    reduced = self.reduce_products(av, bv).movedim(-3, -2)
                    acc += reduced.flatten(-2)[..., :columns]
                out[..., i:i+rows, j:j+columns] = acc * sa * sb
        if self.mode == "uint8":
            # Offset terms are exact FP32 adapter arithmetic, not RTL products.
            out += sa * ob * aq.float().sum(-1, keepdim=True)
            out += sb * oa * bq.float().sum(-2, keepdim=True)
            out += k * oa * ob
        return out


class ApproxLayer(nn.Module):
    def __init__(self, original, backend):
        super().__init__()
        self.original, self.backend = original, backend

    def forward(self, x):
        mod, be = self.original, self.backend
        if isinstance(mod, (nn.Conv1d, nn.Conv2d)):
            one = isinstance(mod, nn.Conv1d)
            x2 = x.unsqueeze(-2) if one else x
            kernel = (1, mod.kernel_size[0]) if one else mod.kernel_size
            stride = (1, mod.stride[0]) if one else mod.stride
            padding = (0, mod.padding[0]) if one else mod.padding
            dilation = (1, mod.dilation[0]) if one else mod.dilation
            if mod.padding_mode != "zeros" or isinstance(padding, str):
                raise ValueError("Unsupported convolution padding policy")
            patches = F.unfold(x2, kernel, dilation=dilation, padding=padding, stride=stride)
            patches = patches.transpose(1, 2)
            groups = mod.groups
            ins, outs = patches.shape[-1] // groups, mod.out_channels // groups
            pieces = [be.matmul(patches[..., g*ins:(g+1)*ins],
                               mod.weight[g*outs:(g+1)*outs].reshape(outs, -1).t()) for g in range(groups)]
            y = torch.cat(pieces, -1).transpose(1, 2)
            h, w = x2.shape[-2:]
            oh = (h + 2*padding[0] - dilation[0]*(kernel[0]-1) - 1)//stride[0]+1
            ow = (w + 2*padding[1] - dilation[1]*(kernel[1]-1) - 1)//stride[1]+1
            y = y.reshape(x.shape[0], mod.out_channels, oh, ow)
            if mod.bias is not None:
                y = y + mod.bias[None, :, None, None]
            return y.squeeze(-2) if one else y
        weight = mod.weight if mod.__class__.__name__ == "Conv1D" else mod.weight.t()
        y = be.matmul(x.reshape(-1, x.shape[-1]), weight)
        if mod.bias is not None:
            y = y + mod.bias
        return y.reshape(*x.shape[:-1], weight.shape[-1])
