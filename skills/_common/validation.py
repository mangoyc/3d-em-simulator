"""JSON schema validation for inter-skill contracts.

Requirements addressed:
- 2.7: Skill scripts validate JSON input against Inter_Skill_Contract schema
        before calling C++ core; on failure raise exception with violated constraint.
"""

from __future__ import annotations

import json
from typing import Any, Dict

from jsonschema import validate, ValidationError


class ContractValidationError(Exception):
    """Raised when input JSON violates the inter-skill contract schema.

    Attributes:
        field: The JSON path to the field that violated the constraint.
        violation: A description of the violation type.
    """

    def __init__(self, field: str, violation: str, message: str) -> None:
        self.field = field
        self.violation = violation
        super().__init__(message)


def load_and_validate(input_path: str, schema: Dict[str, Any]) -> Dict[str, Any]:
    """Load a JSON file and validate it against the provided schema.

    Args:
        input_path: Path to the JSON input file.
        schema: JSON schema dict to validate against.

    Returns:
        The parsed and validated dict from the JSON file.

    Raises:
        ContractValidationError: If the JSON does not conform to the schema.
            The exception includes the field name and violation type.
        FileNotFoundError: If input_path does not exist.
        json.JSONDecodeError: If the file contains invalid JSON.
    """
    with open(input_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    try:
        validate(instance=data, schema=schema)
    except ValidationError as e:
        # Build a human-readable field path
        field = ".".join(str(p) for p in e.absolute_path) if e.absolute_path else "(root)"
        violation = e.validator  # e.g. "required", "type", "minimum", "enum"
        message = f"Contract validation failed: field='{field}', violation='{violation}': {e.message}"
        raise ContractValidationError(field=field, violation=violation, message=message) from e

    return data
