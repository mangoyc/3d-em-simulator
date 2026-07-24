"""Atomic file I/O and status JSON helpers for openclaw skills.

Requirements addressed:
- 3.2: Skill outputs use "write to temp file + atomic rename" pattern
- 3.6: Each skill produces a status JSON with required fields
"""

from __future__ import annotations

import json
import os
import tempfile
from typing import List, Optional


def write_atomic(target_path: str, content: bytes | str) -> None:
    """Write content to target_path atomically via temp file + rename.

    The file is first written to a temporary file in the same directory,
    then atomically renamed to the target path. This prevents downstream
    consumers from reading incomplete files.

    Args:
        target_path: Final destination path for the file.
        content: File content as bytes or str. Strings are encoded as UTF-8.

    Raises:
        OSError: If the write or rename operation fails.
    """
    if isinstance(content, str):
        content = content.encode("utf-8")

    dir_path = os.path.dirname(os.path.abspath(target_path))
    os.makedirs(dir_path, exist_ok=True)

    fd, tmp = tempfile.mkstemp(dir=dir_path)
    try:
        os.write(fd, content)
        os.close(fd)
        fd = -1  # mark as closed
        os.replace(tmp, target_path)  # atomic rename
    except BaseException:
        if fd >= 0:
            os.close(fd)
        # Clean up temp file if it still exists
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def write_status(
    run_dir: str,
    skill_name: str,
    result: str,
    artifacts: Optional[List[str]] = None,
    elapsed_s: float = 0.0,
    error: Optional[str] = None,
) -> str:
    """Write a skill status JSON file to the run directory.

    The status file is written atomically to ``<run_dir>/<skill_name>_status.json``.

    Args:
        run_dir: The execution run directory path.
        skill_name: Name of the skill (used in filename).
        result: Execution result — must be "success" or "failed".
        artifacts: List of relative paths to output artifacts.
        elapsed_s: Execution time in seconds (>= 0).
        error: Error message when result is "failed". Truncated to 2048 chars.

    Returns:
        The path to the written status JSON file.

    Raises:
        ValueError: If result is not "success" or "failed".
        OSError: If the file write fails.
    """
    if result not in ("success", "failed"):
        raise ValueError(f"result must be 'success' or 'failed', got '{result}'")

    if artifacts is None:
        artifacts = []

    status: dict = {
        "result": result,
        "artifacts": artifacts,
        "elapsed_s": max(0.0, elapsed_s),
    }

    if result == "failed" and error is not None:
        # Truncate error to 2048 characters as per spec
        status["error"] = error[:2048]

    status_json = json.dumps(status, indent=2, ensure_ascii=False)
    status_path = os.path.join(run_dir, f"{skill_name}_status.json")
    write_atomic(status_path, status_json)
    return status_path
