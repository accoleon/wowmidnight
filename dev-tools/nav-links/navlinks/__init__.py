"""nav-links — offline validator for proposed bot routes and nav-link candidates.

Report mode only: every entry point here is read-only. `validate_pair` in
`mesh.py` is the single mesh-access function; swapping it for a Detour-backed
implementation (a C++ probe or a server command) would not change this package's
callers.
"""

from .mesh import (  # noqa: F401
    CORE_FAR_FROM_POLY,
    CORE_POLY_CAP,
    MapMesh,
    MeshFormatError,
    Verdict,
    read_mmap_params,
    read_tile,
    recast_to_world,
    validate_pair,
    world_to_recast,
)
from .candidates import Pair, load_links, load_routes  # noqa: F401

__all__ = [
    "CORE_FAR_FROM_POLY",
    "CORE_POLY_CAP",
    "MapMesh",
    "MeshFormatError",
    "Pair",
    "Verdict",
    "load_links",
    "load_routes",
    "read_mmap_params",
    "read_tile",
    "recast_to_world",
    "validate_pair",
    "world_to_recast",
]
