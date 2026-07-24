"""Skill publishing validation for openclaw marketplace.

Requirements addressed:
- 1.7: Abort packaging if SKILL.md missing required fields or YAML parse fails
- 1.8: Abort packaging if scripts/ has no run_* Python file
- 8.1: _skillhub_meta.json required fields (name, version, description, author, tags, dependencies)
- 8.2: Validate structure: SKILL.md with YAML, scripts/ with executable, references/ exists
- 8.3: Abort publish and report each failed validation item
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

import yaml


@dataclass
class ValidationResult:
    """Result of skill publishing validation.

    Attributes:
        valid: True if all checks pass and skill is ready for publishing.
        errors: List of human-readable error messages for each failed check.
    """

    valid: bool
    errors: List[str] = field(default_factory=list)


# Allowed tool identifiers per openclaw spec
_ALLOWED_TOOLS_SET = {"Read", "Write", "Bash", "Glob"}

# Semver pattern: MAJOR.MINOR.PATCH
_SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")

# _skillhub_meta.json name: alphanumeric + hyphen only, 1-64 chars
_META_NAME_RE = re.compile(r"^[a-zA-Z0-9-]+$")


def _extract_yaml_frontmatter(content: str) -> str | None:
    """Extract YAML front-matter from markdown content.

    Returns the raw YAML text between the first and second ``---`` delimiters,
    or None if the delimiters are not found.
    """
    # Front-matter must start at the beginning of the file
    if not content.startswith("---"):
        return None

    # Find the closing delimiter (second ---)
    end_idx = content.find("---", 3)
    if end_idx == -1:
        return None

    return content[3:end_idx].strip()


def _validate_skill_md(skill_dir: Path, errors: List[str]) -> None:
    """Validate SKILL.md exists and contains valid YAML front-matter.

    Checks:
    - File exists
    - Contains valid YAML front-matter (between --- delimiters)
    - name: string, 1-64 characters
    - description: string, 1-256 characters
    - version: MAJOR.MINOR.PATCH format
    - allowed-tools: non-empty list, subset of {Read, Write, Bash, Glob}
    - metadata: dict with "author" and "license" keys
    """
    skill_md_path = skill_dir / "SKILL.md"

    if not skill_md_path.exists():
        errors.append("SKILL.md does not exist")
        return

    content = skill_md_path.read_text(encoding="utf-8")
    yaml_text = _extract_yaml_frontmatter(content)

    if yaml_text is None:
        errors.append("SKILL.md does not contain valid YAML front-matter (missing --- delimiters)")
        return

    try:
        fm = yaml.safe_load(yaml_text)
    except yaml.YAMLError as e:
        errors.append(f"SKILL.md YAML front-matter parse error: {e}")
        return

    if not isinstance(fm, dict):
        errors.append("SKILL.md YAML front-matter is not a mapping")
        return

    # Validate 'name' field
    name = fm.get("name")
    if name is None:
        errors.append("SKILL.md missing required field: name")
    elif not isinstance(name, str):
        errors.append("SKILL.md field 'name' must be a string")
    elif not (1 <= len(name) <= 64):
        errors.append(f"SKILL.md field 'name' must be 1-64 characters, got {len(name)}")

    # Validate 'description' field
    description = fm.get("description")
    if description is None:
        errors.append("SKILL.md missing required field: description")
    elif not isinstance(description, str):
        errors.append("SKILL.md field 'description' must be a string")
    elif not (1 <= len(description) <= 256):
        errors.append(
            f"SKILL.md field 'description' must be 1-256 characters, got {len(description)}"
        )

    # Validate 'version' field
    version = fm.get("version")
    if version is None:
        errors.append("SKILL.md missing required field: version")
    elif not isinstance(version, str):
        errors.append("SKILL.md field 'version' must be a string")
    elif not _SEMVER_RE.match(version):
        errors.append(
            f"SKILL.md field 'version' must be MAJOR.MINOR.PATCH format, got '{version}'"
        )

    # Validate 'allowed-tools' field
    allowed_tools = fm.get("allowed-tools")
    if allowed_tools is None:
        errors.append("SKILL.md missing required field: allowed-tools")
    elif not isinstance(allowed_tools, list):
        errors.append("SKILL.md field 'allowed-tools' must be an array")
    elif len(allowed_tools) == 0:
        errors.append("SKILL.md field 'allowed-tools' must be non-empty")
    else:
        invalid_tools = [t for t in allowed_tools if t not in _ALLOWED_TOOLS_SET]
        if invalid_tools:
            errors.append(
                f"SKILL.md field 'allowed-tools' contains invalid values: {invalid_tools}. "
                f"Allowed: {sorted(_ALLOWED_TOOLS_SET)}"
            )

    # Validate 'metadata' field
    metadata = fm.get("metadata")
    if metadata is None:
        errors.append("SKILL.md missing required field: metadata")
    elif not isinstance(metadata, dict):
        errors.append("SKILL.md field 'metadata' must be a mapping")
    else:
        if "author" not in metadata:
            errors.append("SKILL.md metadata missing required field: author")
        if "license" not in metadata:
            errors.append("SKILL.md metadata missing required field: license")


def _validate_scripts_dir(skill_dir: Path, errors: List[str]) -> None:
    """Validate scripts/ directory exists and contains at least one run_*.py file."""
    scripts_dir = skill_dir / "scripts"

    if not scripts_dir.exists():
        errors.append("scripts/ directory does not exist")
        return

    if not scripts_dir.is_dir():
        errors.append("scripts/ exists but is not a directory")
        return

    run_files = list(scripts_dir.glob("run_*.py"))
    if not run_files:
        errors.append("scripts/ directory does not contain any run_*.py entry point file")


def _validate_references_dir(skill_dir: Path, errors: List[str]) -> None:
    """Validate references/ directory exists."""
    references_dir = skill_dir / "references"

    if not references_dir.exists():
        errors.append("references/ directory does not exist")
    elif not references_dir.is_dir():
        errors.append("references/ exists but is not a directory")


def _validate_skillhub_meta(skill_dir: Path, errors: List[str]) -> None:
    """Validate _skillhub_meta.json exists and contains all required fields.

    Required fields:
    - name: 1-64 chars, alphanumeric + hyphen only
    - version: semver MAJOR.MINOR.PATCH
    - description: 1-256 chars
    - author: non-empty string
    - tags: list of 1-10 strings
    - dependencies: list of objects with name + version fields
    """
    meta_path = skill_dir / "_skillhub_meta.json"

    if not meta_path.exists():
        errors.append("_skillhub_meta.json does not exist")
        return

    try:
        content = meta_path.read_text(encoding="utf-8")
        meta = json.loads(content)
    except json.JSONDecodeError as e:
        errors.append(f"_skillhub_meta.json is not valid JSON: {e}")
        return

    if not isinstance(meta, dict):
        errors.append("_skillhub_meta.json root must be a JSON object")
        return

    # Validate 'name' field
    name = meta.get("name")
    if name is None:
        errors.append("_skillhub_meta.json missing required field: name")
    elif not isinstance(name, str):
        errors.append("_skillhub_meta.json field 'name' must be a string")
    elif not (1 <= len(name) <= 64):
        errors.append(
            f"_skillhub_meta.json field 'name' must be 1-64 characters, got {len(name)}"
        )
    elif not _META_NAME_RE.match(name):
        errors.append(
            f"_skillhub_meta.json field 'name' must contain only alphanumeric characters "
            f"and hyphens, got '{name}'"
        )

    # Validate 'version' field
    version = meta.get("version")
    if version is None:
        errors.append("_skillhub_meta.json missing required field: version")
    elif not isinstance(version, str):
        errors.append("_skillhub_meta.json field 'version' must be a string")
    elif not _SEMVER_RE.match(version):
        errors.append(
            f"_skillhub_meta.json field 'version' must be MAJOR.MINOR.PATCH format, "
            f"got '{version}'"
        )

    # Validate 'description' field
    description = meta.get("description")
    if description is None:
        errors.append("_skillhub_meta.json missing required field: description")
    elif not isinstance(description, str):
        errors.append("_skillhub_meta.json field 'description' must be a string")
    elif not (1 <= len(description) <= 256):
        errors.append(
            f"_skillhub_meta.json field 'description' must be 1-256 characters, "
            f"got {len(description)}"
        )

    # Validate 'author' field
    author = meta.get("author")
    if author is None:
        errors.append("_skillhub_meta.json missing required field: author")
    elif not isinstance(author, str):
        errors.append("_skillhub_meta.json field 'author' must be a string")
    elif len(author) == 0:
        errors.append("_skillhub_meta.json field 'author' must be non-empty")

    # Validate 'tags' field
    tags = meta.get("tags")
    if tags is None:
        errors.append("_skillhub_meta.json missing required field: tags")
    elif not isinstance(tags, list):
        errors.append("_skillhub_meta.json field 'tags' must be an array")
    elif not (1 <= len(tags) <= 10):
        errors.append(
            f"_skillhub_meta.json field 'tags' must have 1-10 items, got {len(tags)}"
        )
    else:
        non_string_tags = [t for t in tags if not isinstance(t, str)]
        if non_string_tags:
            errors.append("_skillhub_meta.json field 'tags' must contain only strings")

    # Validate 'dependencies' field
    deps = meta.get("dependencies")
    if deps is None:
        errors.append("_skillhub_meta.json missing required field: dependencies")
    elif not isinstance(deps, list):
        errors.append("_skillhub_meta.json field 'dependencies' must be an array")
    else:
        for i, dep in enumerate(deps):
            if not isinstance(dep, dict):
                errors.append(
                    f"_skillhub_meta.json dependencies[{i}] must be an object"
                )
            else:
                if "name" not in dep:
                    errors.append(
                        f"_skillhub_meta.json dependencies[{i}] missing 'name' field"
                    )
                if "version" not in dep:
                    errors.append(
                        f"_skillhub_meta.json dependencies[{i}] missing 'version' field"
                    )


def validate_skill_for_publishing(skill_dir: str) -> ValidationResult:
    """Validate a skill directory is ready for marketplace publishing.

    Performs all structural and metadata checks required before a skill can
    be published to the openclaw marketplace.

    Checks:
    1. SKILL.md exists and contains valid YAML front-matter with required fields:
       - name (1-64 chars)
       - description (1-256 chars)
       - version (MAJOR.MINOR.PATCH format)
       - allowed-tools (non-empty array, subset of {Read, Write, Bash, Glob})
       - metadata.author
       - metadata.license
    2. scripts/ directory exists and contains at least one run_*.py file
    3. references/ directory exists
    4. _skillhub_meta.json exists with required fields:
       - name (1-64 chars, alphanumeric + hyphen only)
       - version (semver)
       - description (1-256 chars)
       - author (non-empty)
       - tags (1-10 string items)
       - dependencies (list of {name, version} objects)

    Args:
        skill_dir: Path to the skill directory to validate.

    Returns:
        ValidationResult with valid=True if all checks pass,
        or valid=False with list of error messages describing each failure.
    """
    path = Path(skill_dir)
    errors: List[str] = []

    if not path.exists():
        return ValidationResult(valid=False, errors=[f"Skill directory does not exist: {skill_dir}"])

    if not path.is_dir():
        return ValidationResult(valid=False, errors=[f"Path is not a directory: {skill_dir}"])

    _validate_skill_md(path, errors)
    _validate_scripts_dir(path, errors)
    _validate_references_dir(path, errors)
    _validate_skillhub_meta(path, errors)

    return ValidationResult(valid=len(errors) == 0, errors=errors)
