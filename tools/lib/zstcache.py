"""Open a `<name>.sqlite.zst` as a plain file: decompress once into `$RUNTIME_ROOT/cache/telemetry-zst/`.

The cache entry is keyed by the .zst's path, size and mtime, so a replaced archive gets a fresh entry and an
unchanged one is reused. The decompressed copy is only ever opened read-only (`mode=ro&immutable=1`).
"""
import hashlib
import os
import subprocess
from pathlib import Path


def is_zst(path) -> bool:
    return str(path).endswith(".sqlite.zst")


def cache_path(zst: Path, runtime_root: Path) -> Path:
    st = zst.stat()
    key = hashlib.sha1(f"{zst.resolve()}\0{st.st_size}\0{st.st_mtime_ns}".encode()).hexdigest()[:16]
    return runtime_root / "cache" / "telemetry-zst" / key / zst.name[: -len(".zst")]


def materialize(zst: Path, runtime_root: Path) -> Path:
    """The decompressed copy of `zst` (made on first use). Raises OSError/RuntimeError with a readable reason."""
    out = cache_path(zst, runtime_root)
    if out.is_file():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + f".tmp{os.getpid()}")
    r = subprocess.run(["zstd", "-d", "-q", "-f", "-o", str(tmp), str(zst)], capture_output=True, text=True)
    if r.returncode != 0:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"zstd -d {zst} failed: {r.stderr.strip() or r.returncode}")
    os.replace(tmp, out)
    return out
