"""Dependency resolution and installation verification for openclaw skills.

Requirements addressed:
- 8.4: _skillhub_meta.json declares skill dependencies (name + version range)
- 8.5: Installation places skill into Skills_Directory and verifies dependencies
- 8.6: Abort installation if dependencies unsatisfied, listing missing/incompatible
- 8.7: Published skills include installation metadata with version constraints
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


@dataclass
class DependencySpec:
    """A declared dependency on another skill.

    Attributes:
        name: The skill name (1-64 chars, alphanumeric and hyphens).
        version_range: Version constraint string, e.g. ">=0.1.0", "^1.0.0",
            ">=1.0.0,<2.0.0", "*", or exact "1.2.3".
    """

    name: str
    version_range: str


@dataclass
class InstalledSkill:
    """Represents a skill already installed in the Skills_Directory.

    Attributes:
        name: The skill name.
        version: Semantic version string (MAJOR.MINOR.PATCH).
    """

    name: str
    version: str


@dataclass
class ResolutionResult:
    """Result of dependency resolution.

    Attributes:
        satisfied: True if all dependencies are met by installed skills.
        unsatisfied: List of dependency specs that were not satisfied.
        reasons: Map from dependency name to reason string:
            "not_installed" or "version_mismatch".
    """

    satisfied: bool
    unsatisfied: List[DependencySpec] = field(default_factory=list)
    reasons: Dict[str, str] = field(default_factory=dict)


# Regex for semantic version: MAJOR.MINOR.PATCH
_SEMVER_RE = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


def parse_version(version_str: str) -> Tuple[int, int, int]:
    """Parse a semantic version string into (major, minor, patch) tuple.

    Args:
        version_str: A string like "1.2.3".

    Returns:
        Tuple of (major, minor, patch) integers.

    Raises:
        ValueError: If the string does not match MAJOR.MINOR.PATCH format.
    """
    m = _SEMVER_RE.match(version_str.strip())
    if not m:
        raise ValueError(
            f"Invalid semantic version '{version_str}': "
            f"expected MAJOR.MINOR.PATCH format"
        )
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def version_satisfies(installed_version: str, version_range: str) -> bool:
    """Check if an installed version satisfies a version range constraint.

    Supported constraint formats:
    - "*"              — any version satisfies
    - "X.Y.Z"         — exact match
    - ">=X.Y.Z"       — minimum version (inclusive)
    - "^X.Y.Z"        — compatible with (same major version, >= specified)
    - ">=X.Y.Z,<A.B.C" — range constraint (min inclusive, max exclusive)

    Args:
        installed_version: The installed skill's version (e.g. "1.2.3").
        version_range: The version constraint string.

    Returns:
        True if the installed version satisfies the constraint.

    Raises:
        ValueError: If either version string is malformed or the constraint
            format is not recognized.
    """
    version_range = version_range.strip()

    # Wildcard — any version
    if version_range == "*":
        return True

    installed = parse_version(installed_version)

    # Range constraint: ">=X.Y.Z,<A.B.C"
    if ">=" in version_range and ",<" in version_range:
        parts = version_range.split(",")
        min_part = parts[0].strip()
        max_part = parts[1].strip()

        if not min_part.startswith(">="):
            raise ValueError(f"Invalid range constraint: '{version_range}'")
        if not max_part.startswith("<"):
            raise ValueError(f"Invalid range constraint: '{version_range}'")

        min_ver = parse_version(min_part[2:])
        max_ver = parse_version(max_part[1:])

        return min_ver <= installed < max_ver

    # Caret constraint: "^X.Y.Z" — same major, >= specified version
    if version_range.startswith("^"):
        target = parse_version(version_range[1:])
        # Must be same major version and >= target
        return installed[0] == target[0] and installed >= target

    # Minimum constraint: ">=X.Y.Z"
    if version_range.startswith(">="):
        target = parse_version(version_range[2:])
        return installed >= target

    # Exact match: "X.Y.Z"
    target = parse_version(version_range)
    return installed == target


def resolve_dependencies(
    target_dependencies: List[DependencySpec],
    installed_skills: List[InstalledSkill],
) -> ResolutionResult:
    """Check if all declared dependencies are satisfied by installed skills.

    For each declared dependency, checks whether a matching installed skill
    exists and whether its version satisfies the version range constraint.

    Args:
        target_dependencies: Dependencies declared by the skill being installed.
        installed_skills: Currently installed skills with their versions.

    Returns:
        ResolutionResult with satisfied=True if all deps met,
        or satisfied=False with list of unsatisfied deps and reasons.
    """
    # Build lookup: skill name -> installed version
    installed_map: Dict[str, str] = {
        skill.name: skill.version for skill in installed_skills
    }

    unsatisfied: List[DependencySpec] = []
    reasons: Dict[str, str] = {}

    for dep in target_dependencies:
        if dep.name not in installed_map:
            unsatisfied.append(dep)
            reasons[dep.name] = "not_installed"
        else:
            installed_ver = installed_map[dep.name]
            if not version_satisfies(installed_ver, dep.version_range):
                unsatisfied.append(dep)
                reasons[dep.name] = "version_mismatch"

    return ResolutionResult(
        satisfied=len(unsatisfied) == 0,
        unsatisfied=unsatisfied,
        reasons=reasons,
    )


def parse_dependency_declaration(dep_dict: dict) -> DependencySpec:
    """Parse a dependency declaration dict into a DependencySpec.

    Expected format: {"name": "geo", "version": ">=0.1.0"}

    Args:
        dep_dict: Dictionary with "name" and "version" keys.

    Returns:
        A DependencySpec instance.

    Raises:
        ValueError: If required keys are missing or values are invalid.
    """
    if "name" not in dep_dict:
        raise ValueError("Dependency declaration missing 'name' field")
    if "version" not in dep_dict:
        raise ValueError("Dependency declaration missing 'version' field")

    name = dep_dict["name"]
    version = dep_dict["version"]

    if not isinstance(name, str) or not name:
        raise ValueError(f"Dependency 'name' must be a non-empty string, got: {name!r}")
    if not isinstance(version, str) or not version:
        raise ValueError(
            f"Dependency 'version' must be a non-empty string, got: {version!r}"
        )

    # Validate name format: 1-64 chars, alphanumeric and hyphens
    if len(name) > 64 or not re.match(r"^[a-zA-Z0-9][a-zA-Z0-9-]*$", name):
        raise ValueError(
            f"Dependency name '{name}' must be 1-64 chars, "
            f"alphanumeric and hyphens, starting with alphanumeric"
        )

    return DependencySpec(name=name, version_range=version)


def parse_all_dependencies(dep_list: list) -> List[DependencySpec]:
    """Parse a list of dependency declaration dicts.

    Args:
        dep_list: List of dicts, each with "name" and "version" keys.

    Returns:
        List of DependencySpec instances.

    Raises:
        ValueError: If any entry is invalid.
        TypeError: If dep_list is not a list.
    """
    if not isinstance(dep_list, list):
        raise TypeError(f"Expected a list of dependency declarations, got: {type(dep_list).__name__}")

    return [parse_dependency_declaration(d) for d in dep_list]
