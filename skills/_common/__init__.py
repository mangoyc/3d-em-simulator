"""skills._common — shared utilities for openclaw skill scripts.

Provides:
- io: atomic file writing and status JSON production
- validation: JSON schema validation for inter-skill contracts
- publisher: skill publishing validation for marketplace
- dependency_resolver: dependency declaration parsing and satisfaction verification
"""

from skills._common.io import write_atomic, write_status
from skills._common.validation import load_and_validate
from skills._common.publisher import validate_skill_for_publishing, ValidationResult
from skills._common.dependency_resolver import (
    DependencySpec,
    InstalledSkill,
    ResolutionResult,
    parse_version,
    version_satisfies,
    resolve_dependencies,
    parse_dependency_declaration,
    parse_all_dependencies,
)

__all__ = [
    "write_atomic",
    "write_status",
    "load_and_validate",
    "validate_skill_for_publishing",
    "ValidationResult",
    "DependencySpec",
    "InstalledSkill",
    "ResolutionResult",
    "parse_version",
    "version_satisfies",
    "resolve_dependencies",
    "parse_dependency_declaration",
    "parse_all_dependencies",
]
