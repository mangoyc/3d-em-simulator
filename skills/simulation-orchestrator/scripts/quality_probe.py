#!/usr/bin/env python3
"""quality_probe.py — Passive per-skill quality detection for the cavity pipeline.

Each simulation skill emits artifacts (status JSON, meta JSON, matrices, modes,
...). This module reads those artifacts *after* a skill runs and computes a
structured quality assessment WITHOUT re-running the physics:

  - structural / health checks  (always available, no reference needed)
  - physics-accuracy checks      (only when a reference is supplied in the plan)

Per-skill output contract:
  {
    "skill":   str,
    "status":  "healthy" | "degraded" | "failed",
    "score":   float in [0,1],
    "metrics": {...},                       # raw indicators, for the report
    "flags":   [{"level": "warning"|"error", "msg": str}, ...]
  }

The orchestrator aggregates per-skill results into <run_dir>/quality_report.json
and uses `status` to drive fault-tolerance (retry / skip / degrade / fallback).

Design notes:
  * Read-only: never mutates skill outputs. Any probe exception is caught and
    reported as a `failed` status so the pipeline never crashes on the probe.
  * No reference needed for the generic health checks, so quality detection works
    for ARBITRARY geometry, not just box/cylinder cases with known analytic forms.
"""

from __future__ import annotations

import json
import math
import os
from typing import Any, Dict, List, Optional


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------

def _read_json(path: str) -> Optional[dict]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def _grade(skill: str, status: str, score: float, metrics: dict,
           flags: List[dict]) -> dict:
    return {
        "skill": skill,
        "status": status,
        "score": round(score, 3),
        "metrics": metrics,
        "flags": flags,
    }


def _coo(d, name):
    """Rebuild a scipy COO matrix from a matrices.npz-style archive."""
    import numpy as np
    from scipy.sparse import coo_matrix

    i = d.get(name + "_i")
    j = d.get(name + "_j")
    v = d.get(name + "_v")
    if i is None or j is None or v is None:
        return None
    n = int(d.get("ndof", int(max(int(i.max()), int(j.max())) + 1)))
    return coo_matrix((v, (i, j)), shape=(n, n))


# ---------------------------------------------------------------------------
# per-skill probes
# ---------------------------------------------------------------------------

def probe_geo(run_dir: str) -> dict:
    flags: List[dict] = []
    meta = _read_json(os.path.join(run_dir, "input_geo.json")) or {}
    brep = os.path.join(run_dir, "geometry.brep")
    exists = os.path.isfile(brep)
    size = os.path.getsize(brep) if exists else 0
    if not exists or size == 0:
        flags.append({"level": "error", "msg": "geometry.brep missing or empty"})
    for k in ("w", "h", "d", "r"):
        v = meta.get(k)
        if isinstance(v, (int, float)) and (v <= 0 or v > 10):
            flags.append({"level": "warning", "msg": f"unusual dimension {k}={v}"})
    status = "failed" if any(f["level"] == "error" for f in flags) else (
        "degraded" if flags else "healthy")
    score = 0.0 if status == "failed" else (0.6 if status == "degraded" else 1.0)
    return _grade("geo", status, score, {"brep_bytes": size, "params": meta}, flags)


def probe_mesh(run_dir: str) -> dict:
    flags: List[dict] = []
    meta = _read_json(os.path.join(run_dir, "mesh_meta.json"))
    if meta is None:
        flags.append({"level": "error", "msg": "mesh_meta.json not found"})
        return _grade("mesh", "failed", 0.0, {}, flags)
    n_nodes = meta.get("n_nodes", meta.get("num_nodes", 0)) or 0
    n_tets = meta.get("n_tets", meta.get("num_tetrahedra", 0)) or 0
    if n_nodes <= 0 or n_tets <= 0:
        flags.append({"level": "error", "msg": "mesh has no nodes/tets"})
    if meta.get("self_contained") or meta.get("no_gmsh"):
        flags.append({"level": "warning",
                      "msg": "mesh from self-contained generator (gmsh unavailable)"})
    status = "failed" if any(f["level"] == "error" for f in flags) else (
        "degraded" if flags else "healthy")
    score = 0.0 if status == "failed" else (0.7 if status == "degraded" else 1.0)
    return _grade("mesh", status, score, meta, flags)


def probe_material(run_dir: str) -> dict:
    flags: List[dict] = []
    mat = _read_json(os.path.join(run_dir, "material.json"))
    if mat is None:
        flags.append({"level": "error", "msg": "material.json not found"})
        return _grade("material", "failed", 0.0, {}, flags)
    regions = mat.get("regions", mat.get("materials", {}))
    if isinstance(regions, dict):
        for name, r in regions.items():
            epsr = r.get("epsr", r.get("epsilon_r"))
            mur = r.get("mur", r.get("mu_r"))
            if epsr is not None and epsr <= 0:
                flags.append({"level": "warning", "msg": f"{name}: epsr<=0"})
            if mur is not None and mur <= 0:
                flags.append({"level": "warning", "msg": f"{name}: mur<=0"})
    status = "failed" if any(f["level"] == "error" for f in flags) else (
        "degraded" if flags else "healthy")
    score = 0.0 if status == "failed" else (0.8 if status == "degraded" else 1.0)
    return _grade("material", status, score, mat, flags)


def probe_discretize(run_dir: str) -> dict:
    flags: List[dict] = []
    meta = _read_json(os.path.join(run_dir, "discretize_meta.json")) or {}
    ndof = meta.get("ndof", 0)
    if ndof <= 0:
        flags.append({"level": "error", "msg": "ndof<=0"})
    metrics: Dict[str, Any] = dict(meta)
    npz = os.path.join(run_dir, "matrices.npz")
    if not os.path.isfile(npz):
        flags.append({"level": "error", "msg": "matrices.npz missing"})
        return _grade("discretize", "failed", 0.0, metrics, flags)
    try:
        import numpy as np
        d = np.load(npz)
        A = _coo(d, "A")
        B = _coo(d, "B")
        if A is None or B is None:
            flags.append({"level": "error", "msg": "A/B not present in matrices.npz"})
        else:
            if not np.isfinite(A.data).all() or not np.isfinite(B.data).all():
                flags.append({"level": "error", "msg": "NaN/Inf in A or B"})
            As = A.tocsr()
            asym = float(abs((As - As.T)).max()) if As.nnz else 0.0
            metrics["A_asym_max"] = asym
            amax = float(abs(As).max()) or 1.0
            if asym > 1e-6 * amax:
                flags.append({"level": "warning",
                              "msg": f"A not symmetric (asym={asym:.2e})"})
            bd = B.tocsr().diagonal()
            if (bd <= 0).any():
                flags.append({"level": "warning", "msg": "B has non-positive diagonal"})
            metrics["A_nnz"] = int(A.nnz)
            metrics["B_nnz"] = int(B.nnz)
    except Exception as e:
        flags.append({"level": "error", "msg": f"failed to load matrices: {e}"})
    status = "failed" if any(f["level"] == "error" for f in flags) else (
        "degraded" if flags else "healthy")
    score = 0.0 if status == "failed" else (0.7 if status == "degraded" else 1.0)
    return _grade("discretize", status, score, metrics, flags)


def probe_solve(run_dir: str) -> dict:
    flags: List[dict] = []
    summ = _read_json(os.path.join(run_dir, "solve_summary.json"))
    modes = _read_json(os.path.join(run_dir, "modes.json"))
    metrics: Dict[str, Any] = {}
    if summ is None and modes is None:
        flags.append({"level": "error",
                      "msg": "no solve output (solve_summary.json / modes.json)"})
        return _grade("solve", "failed", 0.0, metrics, flags)
    if summ and isinstance(summ.get("modes"), list):
        mlist = summ["modes"]
        metrics["n_modes"] = len(mlist)
        max_err = 0.0
        for m in mlist:
            f = m.get("f_numeric_Hz") or m.get("frequency_hz")
            if f is None or not math.isfinite(f) or f <= 0:
                flags.append({"level": "error",
                              "msg": f"bad frequency in mode {m.get('label')}"})
                continue
            err = m.get("error_pct")
            if err is not None:
                max_err = max(max_err, abs(err))
                if abs(err) > 1.0:
                    flags.append({"level": "warning",
                                  "msg": f"{m.get('label')} error {err:.2f}%"})
        metrics["max_error_pct"] = round(max_err, 4)
    elif modes and isinstance(modes.get("modes"), list):
        for m in modes["modes"]:
            f = m.get("frequency_hz") or m.get("frequency")
            if f is None or not math.isfinite(f) or f <= 0:
                flags.append({"level": "error",
                              "msg": f"bad frequency in mode {m.get('label')}"})
    status = "failed" if any(f["level"] == "error" for f in flags) else (
        "degraded" if flags else "healthy")
    score = 0.0 if status == "failed" else (0.8 if status == "degraded" else 1.0)
    return _grade("solve", status, score, metrics, flags)


def probe_post(run_dir: str) -> dict:
    flags: List[dict] = []
    summ = _read_json(os.path.join(run_dir, "post_summary.json"))
    if summ is None:
        flags.append({"level": "warning", "msg": "post_summary.json missing"})
        return _grade("post", "degraded", 0.6, {}, flags)
    qbad = any(isinstance(v, float) and not math.isfinite(v)
               for v in summ.values() if isinstance(v, (int, float)))
    if qbad:
        flags.append({"level": "warning",
                      "msg": "non-finite Q value (VTK field bug suspected)"})
    status = "failed" if any(f["level"] == "error" for f in flags) else (
        "degraded" if flags else "healthy")
    score = 0.0 if status == "failed" else (0.7 if status == "degraded" else 1.0)
    return _grade("post", status, score, {}, flags)


def probe_verify(run_dir: str) -> dict:
    data = _read_json(os.path.join(run_dir, "verify_report.json"))
    if data is None:
        return _grade("verify", "degraded", 0.5, {},
                      [{"level": "warning", "msg": "no verify_report.json (gate skipped)"}])
    passed = data.get("gate_pass", data.get("passed"))
    if passed is True:
        return _grade("verify", "healthy", 1.0, data, [])
    return _grade("verify", "degraded", 0.5, data,
                  [{"level": "warning",
                    "msg": f"gate not passed (err={data.get('relative_error')})"}])


_PROBES = {
    "geo": probe_geo,
    "mesh": probe_mesh,
    "material": probe_material,
    "discretize": probe_discretize,
    "solve": probe_solve,
    "post": probe_post,
    "verify": probe_verify,
}


def probe_skill(skill: str, run_dir: str) -> dict:
    """Run the probe for one skill; never raises."""
    fn = _PROBES.get(skill)
    if fn is None:
        return _grade(skill, "healthy", 1.0, {}, [])
    try:
        return fn(run_dir)
    except Exception as e:  # probe must not crash the pipeline
        return _grade(skill, "failed", 0.0, {},
                      [{"level": "error", "msg": f"probe crashed: {e}"}])


def run_quality_report(run_dir: str, skills: List[str]) -> dict:
    """Probe every listed skill and write <run_dir>/quality_report.json."""
    results = {s: probe_skill(s, run_dir) for s in skills}
    overall = "healthy"
    if any(r["status"] == "failed" for r in results.values()):
        overall = "failed"
    elif any(r["status"] == "degraded" for r in results.values()):
        overall = "degraded"
    report = {"run_dir": run_dir, "overall": overall, "skills": results}
    out = os.path.join(run_dir, "quality_report.json")
    try:
        with open(out, "w", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=False)
    except OSError:
        pass
    return report


if __name__ == "__main__":
    import sys
    rd = sys.argv[1] if len(sys.argv) > 1 else "work"
    all_sk = ["geo", "mesh", "material", "discretize", "solve", "post", "verify"]
    rep = run_quality_report(rd, all_sk)
    print(json.dumps(rep, indent=2, ensure_ascii=False))
