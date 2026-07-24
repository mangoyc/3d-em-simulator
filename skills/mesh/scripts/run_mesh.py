#!/usr/bin/env python3
"""run_mesh.py - Mesh openclaw skill entry point.

Generates a tetrahedral mesh from a B-rep geometry file. Uses the gmsh CLI
via subprocess (GPL isolation - no libgmsh linking) with automatic fallback
to the reference box mesh generator when gmsh is unavailable or fails.

Requirements addressed:
- 3.5: Mesh skill communicates only via .msh files and JSON metadata (GPL isolation)
- 7.1: Only subprocess call to gmsh, no imports of gmsh Python API or headers
- 7.3: gmsh interaction fully within subprocess, communication via files only
- 7.4: Python script contains only subprocess call logic and path management;
       .msh parsing resides in C++ core via pybind11
- 7.5: Fallback to reference box mesh generator on gmsh failure
- 7.6: 60-second timeout with proper process termination
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

# Add project root to path for skills._common imports
sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from skills._common.io import write_atomic, write_status  # noqa: E402
from skills._common.validation import load_and_validate, ContractValidationError  # noqa: E402

# ---------------------------------------------------------------------------
# Skill identity
# ---------------------------------------------------------------------------
SKILL_NAME = "mesh"

# ---------------------------------------------------------------------------
# Input contract schema (Inter_Skill_Contract)
# ---------------------------------------------------------------------------
MESH_INPUT_SCHEMA: dict = {
    "type": "object",
    "required": ["brep_path"],
    "properties": {
        "brep_path": {"type": "string"},
        "nx": {"type": "integer", "minimum": 1, "default": 2},
        "ny": {"type": "integer", "minimum": 1, "default": 2},
        "nz": {"type": "integer", "minimum": 1, "default": 2},
        "use_gmsh": {"type": "boolean", "default": True},
        "geo_w": {"type": "number", "exclusiveMinimum": 0},
        "geo_h": {"type": "number", "exclusiveMinimum": 0},
        "geo_d": {"type": "number", "exclusiveMinimum": 0},
    },
}

# gmsh subprocess timeout in seconds (Requirement 7.6)
GMSH_TIMEOUT_S = 60


def _run_gmsh(brep_path: str, msh_output: str) -> bool:
    """Attempt to mesh via gmsh CLI subprocess.

    Returns True if gmsh succeeded and produced output, False if gmsh was
    not found or exited with non-zero code (triggering fallback).

    Raises:
        RuntimeError: If gmsh process exceeds 60-second timeout.
    """
    try:
        result = subprocess.run(
            ["gmsh", brep_path, "-3", "-format", "msh2", "-o", msh_output],
            timeout=GMSH_TIMEOUT_S,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        # gmsh not found in PATH - fall through to fallback
        return False
    except subprocess.TimeoutExpired:
        # subprocess.run with timeout already kills the child process
        raise RuntimeError("gmsh timeout exceeded 60s")

    if result.returncode != 0:
        # Non-zero exit code - fall through to fallback
        return False

    # Verify output file was created
    if not os.path.isfile(msh_output):
        return False

    return True


def _write_msh_from_mesh(mesh, msh_path: str) -> None:
    """Serialize a cavity.mesh_parse.Mesh object to MSH 2.2 ASCII format.

    This produces a minimal valid .msh file conforming to the same output
    contract as the gmsh production path.
    """
    lines: list[str] = []

    # Header
    lines.append("$MeshFormat")
    lines.append("2.2 0 8")
    lines.append("$EndMeshFormat")

    # Nodes section (1-based indexing in MSH format)
    node_count = len(mesh.nodes)
    lines.append("$Nodes")
    lines.append(str(node_count))
    for i, node in enumerate(mesh.nodes):
        # node is a Vec3 with .x, .y, .z attributes
        lines.append(f"{i + 1} {node.x:.15g} {node.y:.15g} {node.z:.15g}")
    lines.append("$EndNodes")

    # Elements section (tetrahedra only, type 4)
    tet_count = len(mesh.tets)
    lines.append("$Elements")
    lines.append(str(tet_count))
    for i, tet in enumerate(mesh.tets):
        # MSH element: id type num_tags node1 node2 node3 node4
        # type 4 = tetrahedron, 0 tags, 1-based node indices
        n1, n2, n3, n4 = tet[0] + 1, tet[1] + 1, tet[2] + 1, tet[3] + 1
        lines.append(f"{i + 1} 4 0 {n1} {n2} {n3} {n4}")
    lines.append("$EndElements")
    lines.append("")  # trailing newline

    content = "\n".join(lines)
    write_atomic(msh_path, content)


def _run_fallback(params: dict, msh_output: str):
    """Generate mesh via reference box mesh generator (no gmsh dependency).

    Requires geo_w, geo_h, geo_d parameters for box dimensions.
    Returns the generated Mesh object for direct metadata extraction.

    Raises:
        ValueError: If geometry dimensions are missing from params.
        ImportError: If cavity.mesh_parse module is unavailable.
    """
    # Validate that fallback geometry dimensions are provided
    missing = []
    for key in ("geo_w", "geo_h", "geo_d"):
        if key not in params:
            missing.append(key)

    if missing:
        raise ValueError(
            f"Fallback mesh generation requires geometry dimensions: "
            f"missing {', '.join(missing)}"
        )

    import cavity.mesh_parse  # pybind11 bridge

    # Build BoxMeshSpec and generate mesh
    spec = cavity.mesh_parse.BoxMeshSpec()
    spec.w = params["geo_w"]
    spec.h = params["geo_h"]
    spec.d = params["geo_d"]
    spec.nx = params.get("nx", 2)
    spec.ny = params.get("ny", 2)
    spec.nz = params.get("nz", 2)

    mesh = cavity.mesh_parse.generate_box_mesh(spec)

    # Write the mesh to .msh format so downstream skills get a .msh file
    _write_msh_from_mesh(mesh, msh_output)

    return mesh


def main() -> int:
    """Mesh skill entry point.

    Usage: python run_mesh.py <input_json_path> <run_dir>

    Returns:
        0 on success, 1 on failure.
    """
    if len(sys.argv) < 3:
        print(
            f"Usage: {sys.argv[0]} <input_json_path> <run_dir>",
            file=sys.stderr,
        )
        return 1

    input_path = sys.argv[1]
    run_dir = sys.argv[2]

    # Ensure run_dir exists
    Path(run_dir).mkdir(parents=True, exist_ok=True)

    start_time = time.perf_counter()

    # ------------------------------------------------------------------
    # 1. Load and validate input JSON against schema
    # ------------------------------------------------------------------
    try:
        params = load_and_validate(input_path, MESH_INPUT_SCHEMA)
    except ContractValidationError as e:
        elapsed = time.perf_counter() - start_time
        write_status(run_dir, SKILL_NAME, "failed", elapsed_s=elapsed, error=str(e))
        return 1
    except (FileNotFoundError, json.JSONDecodeError, Exception) as e:
        elapsed = time.perf_counter() - start_time
        write_status(run_dir, SKILL_NAME, "failed", elapsed_s=elapsed, error=str(e))
        return 1

    brep_path = params["brep_path"]
    use_gmsh = params.get("use_gmsh", True)
    msh_output = os.path.join(run_dir, "mesh.msh")
    source = "gmsh"
    fallback_mesh = None

    # ------------------------------------------------------------------
    # 2. Attempt gmsh CLI subprocess (GPL-isolated, Req 7.1, 7.3)
    # ------------------------------------------------------------------
    gmsh_succeeded = False
    if use_gmsh:
        try:
            gmsh_succeeded = _run_gmsh(brep_path, msh_output)
        except RuntimeError as e:
            # Timeout (Req 7.6) - hard error, no fallback
            elapsed = time.perf_counter() - start_time
            write_status(
                run_dir, SKILL_NAME, "failed", elapsed_s=elapsed, error=str(e)
            )
            return 1

    # ------------------------------------------------------------------
    # 3. Fallback to reference box mesh generator (Req 7.5)
    # ------------------------------------------------------------------
    if not gmsh_succeeded:
        source = "box_fallback"
        try:
            fallback_mesh = _run_fallback(params, msh_output)
        except (ValueError, ImportError, RuntimeError) as e:
            elapsed = time.perf_counter() - start_time
            write_status(run_dir, SKILL_NAME, "failed", elapsed_s=elapsed, error=str(e))
            return 1

    # ------------------------------------------------------------------
    # 4. Obtain mesh metadata
    #    - gmsh path: parse .msh via C++ MeshParser to derive edges
    #    - fallback path: use the Mesh object directly (already has edges)
    # ------------------------------------------------------------------
    if source == "gmsh":
        # Parse the gmsh-produced .msh file via C++ core (Req 7.4)
        try:
            import cavity.mesh_parse

            parse_result = cavity.mesh_parse.MeshParser.parse(msh_output)
            if not parse_result.ok:
                elapsed = time.perf_counter() - start_time
                write_status(
                    run_dir,
                    SKILL_NAME,
                    "failed",
                    elapsed_s=elapsed,
                    error=f"Mesh parse failed: {parse_result.error}",
                )
                return 1

            mesh = parse_result.mesh
        except ImportError as e:
            elapsed = time.perf_counter() - start_time
            write_status(
                run_dir,
                SKILL_NAME,
                "failed",
                elapsed_s=elapsed,
                error=f"Failed to import cavity.mesh_parse: {e}",
            )
            return 1
    else:
        # Fallback: mesh object already available from generate_box_mesh
        mesh = fallback_mesh

    # ------------------------------------------------------------------
    # 5. Write mesh_meta.json
    # ------------------------------------------------------------------
    meta = {
        "node_count": len(mesh.nodes),
        "tet_count": len(mesh.tets),
        "edge_count": len(mesh.edges),
        "source": source,
        "format_version": "msh2.2",
    }
    meta_path = os.path.join(run_dir, "mesh_meta.json")
    write_atomic(meta_path, json.dumps(meta, indent=2, ensure_ascii=False))

    # ------------------------------------------------------------------
    # 6. Write status JSON
    # ------------------------------------------------------------------
    elapsed = time.perf_counter() - start_time
    artifacts = ["mesh.msh", "mesh_meta.json"]
    write_status(run_dir, SKILL_NAME, "success", artifacts=artifacts, elapsed_s=elapsed)

    return 0


if __name__ == "__main__":
    sys.exit(main())
