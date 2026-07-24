#!/usr/bin/env python3
"""recipe_parser.py - Recipe YAML parsing and skill parameter mapping.

Parses the inline-map YAML subset format used by the existing C++ parse_recipe
function and maps fields to individual skill input parameters for the new
skill-based architecture.

Recipe YAML format (inline-map YAML subset):
    recipe: box_te101
    geometry: { type: box, w: 0.03, h: 0.02, d: 0.04 }
    mesh: { nx: 3, ny: 3, nz: 3 }
    solve: { n_modes: 6 }
    verify: { benchmark: TE101_rectangular, mode: TE101, a: 0.03, b: 0.02, d: 0.04, tol_pct: 0.1 }

Also supports the keyed recipe form:
    recipe: { name: box_te101 }

Requirements addressed: 10.3, 10.4, 10.5, 10.6
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


@dataclass
class RecipeConfig:
    """Structured representation of a parsed Recipe YAML.

    Attributes:
        name: Recipe / run identifier (required).
        geometry: Geometry skill parameters (required, must have 'type').
        mesh: Mesh skill parameters (optional).
        materials: Material skill parameters (optional).
        solve: Solve skill parameters (optional).
        post: Post-processing skill parameters (optional).
        verify: Verification skill parameters (optional).
    """

    name: str = ""
    geometry: dict = field(default_factory=dict)
    mesh: dict = field(default_factory=dict)
    materials: dict = field(default_factory=dict)
    solve: dict = field(default_factory=dict)
    post: dict = field(default_factory=dict)
    verify: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Internal parsing helpers (mirrors C++ parse_kv logic)
# ---------------------------------------------------------------------------


def _trim(s: str) -> str:
    """Strip whitespace from both ends."""
    return s.strip()


def _parse_inline_map(body: str) -> Dict[str, str]:
    """Parse an inline map body 'k: v, k2: v2' into key→value dict.

    This replicates the C++ parse_kv logic for backward compatibility.
    """
    result: Dict[str, str] = {}
    for token in body.split(","):
        colon = token.find(":")
        if colon == -1:
            continue
        key = _trim(token[:colon])
        value = _trim(token[colon + 1:])
        if key:
            result[key] = value
    return result


def _to_float(value: str, default: float = 0.0) -> float:
    """Convert string to float with fallback default."""
    try:
        return float(value)
    except (ValueError, TypeError):
        return default


def _to_int(value: str, default: int = 0) -> int:
    """Convert string to int with fallback default."""
    try:
        return int(value)
    except (ValueError, TypeError):
        return default


# ---------------------------------------------------------------------------
# Recipe text parser
# ---------------------------------------------------------------------------


def parse_recipe_text(text: str) -> RecipeConfig:
    """Parse recipe YAML text (inline-map subset) into RecipeConfig.

    Supports the same format as the C++ parse_recipe function:
    - Lines starting with # are comments
    - Empty lines are ignored
    - Top-level keys map to recipe sections
    - Values can be plain strings or inline maps { k: v, k2: v2 }

    Args:
        text: Recipe YAML content as a string.

    Returns:
        Populated RecipeConfig.

    Raises:
        ValueError: If required fields are missing after parsing.
    """
    cfg = RecipeConfig()

    for line in text.splitlines():
        line = _trim(line)
        if not line or line.startswith("#"):
            continue

        colon_pos = line.find(":")
        if colon_pos == -1:
            continue

        key = _trim(line[:colon_pos])
        rest = _trim(line[colon_pos + 1:])

        # Check if the value is an inline map
        if rest.startswith("{"):
            close = rest.find("}")
            body = rest[1:close] if close != -1 else rest[1:]
            kv = _parse_inline_map(body)
        else:
            # Plain scalar value
            kv = {}
            if key == "recipe" and rest:
                cfg.name = rest
            continue

        # Map parsed key-value pairs to config sections
        if key == "recipe":
            cfg.name = kv.get("name", cfg.name)
        elif key == "geometry":
            geo: dict = {}
            if "type" in kv:
                geo["type"] = kv["type"]
            if "w" in kv:
                geo["w"] = _to_float(kv["w"])
            if "h" in kv:
                geo["h"] = _to_float(kv["h"])
            if "d" in kv:
                geo["d"] = _to_float(kv["d"])
            if "r" in kv:
                geo["r"] = _to_float(kv["r"])
            if "step_path" in kv:
                geo["step_path"] = kv["step_path"]
            cfg.geometry = geo
        elif key == "mesh":
            mesh: dict = {}
            if "nx" in kv:
                mesh["nx"] = _to_int(kv["nx"], 2)
            if "ny" in kv:
                mesh["ny"] = _to_int(kv["ny"], 2)
            if "nz" in kv:
                mesh["nz"] = _to_int(kv["nz"], 2)
            if "use_gmsh" in kv:
                mesh["use_gmsh"] = kv["use_gmsh"].lower() in ("true", "1", "yes")
            cfg.mesh = mesh
        elif key == "materials":
            mats: dict = {}
            if "epsilon_r" in kv:
                mats["epsilon_r"] = _to_float(kv["epsilon_r"], 1.0)
            if "mu_r" in kv:
                mats["mu_r"] = _to_float(kv["mu_r"], 1.0)
            cfg.materials = mats
        elif key == "solve":
            solve: dict = {}
            if "n_modes" in kv:
                solve["n_modes"] = _to_int(kv["n_modes"], 6)
            if "c" in kv:
                solve["c"] = _to_float(kv["c"], 299792458.0)
            cfg.solve = solve
        elif key == "post":
            post: dict = {}
            # Post section has no commonly specified params in recipes,
            # but accept arbitrary keys for forward-compatibility
            for pk, pv in kv.items():
                post[pk] = pv
            cfg.post = post
        elif key == "verify":
            verify: dict = {}
            if "benchmark" in kv:
                verify["benchmark"] = kv["benchmark"]
            if "mode" in kv:
                verify["mode"] = kv["mode"]
            if "a" in kv:
                verify["a"] = _to_float(kv["a"])
            if "b" in kv:
                verify["b"] = _to_float(kv["b"])
            if "d" in kv:
                verify["d"] = _to_float(kv["d"])
            if "tol_pct" in kv:
                verify["tol_pct"] = _to_float(kv["tol_pct"], 0.1)
            if "c" in kv:
                verify["c"] = _to_float(kv["c"], 299792458.0)
            cfg.verify = verify

    return cfg


# ---------------------------------------------------------------------------
# File-based parser
# ---------------------------------------------------------------------------


def parse_recipe(yaml_path: str) -> RecipeConfig:
    """Parse a Recipe YAML file into a RecipeConfig.

    Reads the file and delegates to parse_recipe_text for parsing.

    Args:
        yaml_path: Path to the recipe YAML file.

    Returns:
        Populated and validated RecipeConfig.

    Raises:
        FileNotFoundError: If yaml_path doesn't exist.
        ValueError: If required fields are missing (recipe name, geometry).
    """
    path = Path(yaml_path)
    if not path.exists():
        raise FileNotFoundError(f"Recipe file not found: {yaml_path}")

    text = path.read_text(encoding="utf-8")
    cfg = parse_recipe_text(text)

    # Validate required fields (Req 10.6)
    _validate_config(cfg)

    return cfg


def _validate_config(cfg: RecipeConfig) -> None:
    """Validate that a RecipeConfig has all required fields.

    Args:
        cfg: The config to validate.

    Raises:
        ValueError: If required fields are missing or invalid.
    """
    errors: List[str] = []

    if not cfg.name:
        errors.append("Missing required field: 'recipe' (run name/identifier)")

    if not cfg.geometry:
        errors.append("Missing required field: 'geometry'")
    else:
        if "type" not in cfg.geometry:
            errors.append("Missing required field: 'geometry.type'")
        geo_type = cfg.geometry.get("type", "")
        if geo_type == "box":
            for dim in ("w", "h", "d"):
                if dim not in cfg.geometry:
                    errors.append(f"Missing required dimension: 'geometry.{dim}' for box type")
                elif cfg.geometry[dim] <= 0:
                    errors.append(
                        f"Invalid dimension: 'geometry.{dim}' must be > 0, "
                        f"got {cfg.geometry[dim]}"
                    )
        elif geo_type == "cylinder":
            for dim in ("r", "h"):
                if dim not in cfg.geometry:
                    errors.append(f"Missing required dimension: 'geometry.{dim}' for cylinder type")
                elif cfg.geometry[dim] <= 0:
                    errors.append(
                        f"Invalid dimension: 'geometry.{dim}' must be > 0, "
                        f"got {cfg.geometry[dim]}"
                    )
        elif geo_type == "step":
            if "step_path" not in cfg.geometry:
                errors.append("Missing required field: 'geometry.step_path' for step type")

    if errors:
        raise ValueError(
            "Recipe validation failed:\n  - " + "\n  - ".join(errors)
        )


# ---------------------------------------------------------------------------
# Skill parameter mapping (RecipeConfig → skill input JSONs)
# ---------------------------------------------------------------------------


def recipe_to_skill_params(config: RecipeConfig, run_dir: str) -> List[dict]:
    """Convert RecipeConfig to ordered list of skill input parameters.

    Maps recipe fields to the correct skill input contracts, filling in
    inter-skill file paths based on the run_dir convention.

    The returned list follows the standard pipeline order:
    geo → mesh → material → discretize → solve → post → verify

    Args:
        config: Parsed recipe configuration.
        run_dir: The execution run directory for file path resolution.

    Returns:
        Ordered list of dicts, each with 'skill' and 'params' keys.
        Only skills that have parameters (explicit or implied) are included.
    """
    steps: List[dict] = []

    # --- 1. Geo skill ---
    geo_params: dict = dict(config.geometry)  # type, w/h/d or r/h or step_path
    steps.append({"skill": "geo", "params": geo_params})

    # --- 2. Mesh skill ---
    brep_path = os.path.join(run_dir, "geometry.brep")
    mesh_params: dict = {
        "brep_path": brep_path,
        "nx": config.mesh.get("nx", 2),
        "ny": config.mesh.get("ny", 2),
        "nz": config.mesh.get("nz", 2),
    }
    # Pass geometry dimensions for fallback box mesher
    if config.geometry.get("type") == "box":
        mesh_params["geo_w"] = config.geometry.get("w", 0)
        mesh_params["geo_h"] = config.geometry.get("h", 0)
        mesh_params["geo_d"] = config.geometry.get("d", 0)
    if "use_gmsh" in config.mesh:
        mesh_params["use_gmsh"] = config.mesh["use_gmsh"]
    steps.append({"skill": "mesh", "params": mesh_params})

    # --- 3. Material skill ---
    mat_params: dict = {
        "epsilon_r": config.materials.get("epsilon_r", 1.0),
        "mu_r": config.materials.get("mu_r", 1.0),
    }
    steps.append({"skill": "material", "params": mat_params})

    # --- 4. Discretize skill ---
    # NOTE: run_discretize re-prefixes msh_path/material_path relative to
    # run_dir, so we pass bare relative names here (matching
    # _inject_upstream_artifacts). Passing joined paths would double-prefix.
    disc_params: dict = {
        "msh_path": "mesh.msh",
        "material_path": "material.json",
    }
    steps.append({"skill": "discretize", "params": disc_params})

    # --- 5. Solve skill ---
    # run_solve re-prefixes matrices_path relative to run_dir.
    solve_params: dict = {
        "matrices_path": "matrices.npz",
        # ndof is deliberately omitted so _inject_upstream_artifacts fills it
        # from discretize_meta.json at runtime (the explicit 0 here would
        # survive schema validation with minimum=1 and hard-fail the solve).
        "n_modes": config.solve.get("n_modes", 6),
    }
    if "c" in config.solve:
        solve_params["c"] = config.solve["c"]
    steps.append({"skill": "solve", "params": solve_params})

    # --- 6. Post skill ---
    # run_post re-prefixes all of its paths relative to run_dir.
    post_params: dict = {
        "modes_path": "modes.json",
        "msh_path": "mesh.msh",
        "matrices_path": "matrices.npz",
        "material_path": "material.json",
        # ndof omitted -> filled from discretize_meta.json at runtime
    }
    # Include any explicit post params from recipe
    for pk, pv in config.post.items():
        post_params[pk] = pv
    steps.append({"skill": "post", "params": post_params})

    # --- 7. Verify skill ---
    # Pass a bare relative name; run_verify re-prefixes it with run_dir.
    # Pre-joining run_dir here would double-prefix (run_dir/run_dir/...).
    verify_params: dict = {
        "post_summary_path": "post_summary.json",
    }
    if config.verify:
        benchmark: dict = {}
        if "benchmark" in config.verify:
            benchmark["name"] = config.verify["benchmark"]
        if "mode" in config.verify:
            benchmark["mode"] = config.verify["mode"]
        if "a" in config.verify:
            benchmark["a"] = config.verify["a"]
        if "b" in config.verify:
            benchmark["b"] = config.verify["b"]
        if "d" in config.verify:
            benchmark["d"] = config.verify["d"]
        if "c" in config.verify:
            benchmark["c"] = config.verify["c"]
        if benchmark:
            verify_params["benchmark"] = benchmark
        if "tol_pct" in config.verify:
            verify_params["tol_pct"] = config.verify["tol_pct"]
    steps.append({"skill": "verify", "params": verify_params})

    return steps


# ---------------------------------------------------------------------------
# Recipe generation (RecipeConfig → YAML text)
# ---------------------------------------------------------------------------


def config_to_recipe_yaml(config: RecipeConfig) -> str:
    """Generate Recipe YAML text from a RecipeConfig.

    Produces the inline-map YAML subset format compatible with the C++
    parse_recipe function. This enables round-trip: parse → modify → emit.

    Args:
        config: The recipe configuration to serialize.

    Returns:
        Recipe YAML string in inline-map format.
    """
    lines: List[str] = []

    # Recipe name
    lines.append(f"recipe: {config.name}")

    # Geometry
    if config.geometry:
        geo_parts: List[str] = []
        if "type" in config.geometry:
            geo_parts.append(f"type: {config.geometry['type']}")
        for key in ("w", "h", "d", "r"):
            if key in config.geometry:
                geo_parts.append(f"{key}: {config.geometry[key]}")
        if "step_path" in config.geometry:
            geo_parts.append(f"step_path: {config.geometry['step_path']}")
        lines.append(f"geometry: {{ {', '.join(geo_parts)} }}")

    # Mesh
    if config.mesh:
        mesh_parts: List[str] = []
        for key in ("nx", "ny", "nz"):
            if key in config.mesh:
                mesh_parts.append(f"{key}: {config.mesh[key]}")
        if "use_gmsh" in config.mesh:
            mesh_parts.append(f"use_gmsh: {str(config.mesh['use_gmsh']).lower()}")
        if mesh_parts:
            lines.append(f"mesh: {{ {', '.join(mesh_parts)} }}")

    # Materials (only if non-default)
    if config.materials:
        mat_parts: List[str] = []
        for key in ("epsilon_r", "mu_r"):
            if key in config.materials:
                mat_parts.append(f"{key}: {config.materials[key]}")
        if mat_parts:
            lines.append(f"materials: {{ {', '.join(mat_parts)} }}")

    # Solve
    if config.solve:
        solve_parts: List[str] = []
        if "n_modes" in config.solve:
            solve_parts.append(f"n_modes: {config.solve['n_modes']}")
        if "c" in config.solve:
            solve_parts.append(f"c: {config.solve['c']}")
        if solve_parts:
            lines.append(f"solve: {{ {', '.join(solve_parts)} }}")

    # Post (optional, usually empty)
    if config.post:
        post_parts = [f"{k}: {v}" for k, v in config.post.items()]
        if post_parts:
            lines.append(f"post: {{ {', '.join(post_parts)} }}")

    # Verify
    if config.verify:
        verify_parts: List[str] = []
        for key in ("benchmark", "mode"):
            if key in config.verify:
                verify_parts.append(f"{key}: {config.verify[key]}")
        for key in ("a", "b", "d", "tol_pct", "c"):
            if key in config.verify:
                verify_parts.append(f"{key}: {config.verify[key]}")
        if verify_parts:
            lines.append(f"verify: {{ {', '.join(verify_parts)} }}")

    return "\n".join(lines) + "\n"
