"""What `mplus-run report` keeps between runs, under $RUNTIME_ROOT/cache/mplus-run: a result by everything it was computed from, the tool's own
files and the data they read among them. An entry is a pickle of this tool's own objects, read back only from that directory."""
import hashlib
import os
import pickle


def file_hash(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def stamp(path):
    """A file's name, size and time of writing, None without the file."""
    try:
        s = os.stat(path)
    except OSError:
        return None
    return (os.path.basename(path), s.st_size, s.st_mtime_ns)


def digest(*parts):
    return hashlib.sha256(repr(parts).encode()).hexdigest()


def load(path):
    """(True, the kept result), else (False, None): no entry, or one that cannot be read."""
    if path is None:
        return False, None
    try:
        with open(path, "rb") as f:
            return True, pickle.load(f)
    except Exception:
        return False, None


def through(path, compute, *args):
    """The kept result at `path`, else `compute(*args)` kept there. `path` None: computed, nothing read or written."""
    found, out = load(path)
    if found:
        return out
    out = compute(*args)
    if path is not None:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            part = path.with_suffix(f".{os.getpid()}")
            part.write_bytes(pickle.dumps(out))
            part.replace(path)
        except OSError:
            pass
    return out
