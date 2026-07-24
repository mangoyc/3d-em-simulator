"""Unit tests for skills._common.validation — load_and_validate."""

import json
import os

import pytest

from skills._common.validation import load_and_validate, ContractValidationError


# A sample schema resembling a simplified geo skill input contract
GEO_SCHEMA = {
    "type": "object",
    "required": ["type"],
    "properties": {
        "type": {"enum": ["box", "cylinder", "step"]},
        "w": {"type": "number", "exclusiveMinimum": 0},
        "h": {"type": "number", "exclusiveMinimum": 0},
        "d": {"type": "number", "exclusiveMinimum": 0},
    },
}


class TestLoadAndValidate:
    """Tests for the JSON schema validation function."""

    def test_valid_input_returns_dict(self, tmp_path):
        """load_and_validate returns parsed dict for valid input."""
        data = {"type": "box", "w": 0.03, "h": 0.02, "d": 0.04}
        input_path = str(tmp_path / "input.json")
        with open(input_path, "w") as f:
            json.dump(data, f)

        result = load_and_validate(input_path, GEO_SCHEMA)
        assert result == data

    def test_missing_required_field_raises_error(self, tmp_path):
        """load_and_validate raises ContractValidationError for missing required field."""
        data = {"w": 0.03}  # missing 'type'
        input_path = str(tmp_path / "input.json")
        with open(input_path, "w") as f:
            json.dump(data, f)

        with pytest.raises(ContractValidationError) as exc_info:
            load_and_validate(input_path, GEO_SCHEMA)

        assert exc_info.value.violation == "required"

    def test_wrong_type_raises_error(self, tmp_path):
        """load_and_validate raises ContractValidationError for wrong value type."""
        data = {"type": "box", "w": "not_a_number"}
        input_path = str(tmp_path / "input.json")
        with open(input_path, "w") as f:
            json.dump(data, f)

        with pytest.raises(ContractValidationError) as exc_info:
            load_and_validate(input_path, GEO_SCHEMA)

        assert exc_info.value.violation == "type"
        assert exc_info.value.field == "w"

    def test_invalid_enum_value_raises_error(self, tmp_path):
        """load_and_validate raises ContractValidationError for invalid enum value."""
        data = {"type": "sphere"}  # not in enum
        input_path = str(tmp_path / "input.json")
        with open(input_path, "w") as f:
            json.dump(data, f)

        with pytest.raises(ContractValidationError) as exc_info:
            load_and_validate(input_path, GEO_SCHEMA)

        assert exc_info.value.violation == "enum"
        assert exc_info.value.field == "type"

    def test_value_below_minimum_raises_error(self, tmp_path):
        """load_and_validate raises ContractValidationError for out-of-range value."""
        data = {"type": "box", "w": 0, "h": 0.02, "d": 0.04}  # w must be > 0
        input_path = str(tmp_path / "input.json")
        with open(input_path, "w") as f:
            json.dump(data, f)

        with pytest.raises(ContractValidationError) as exc_info:
            load_and_validate(input_path, GEO_SCHEMA)

        assert exc_info.value.field == "w"
        assert exc_info.value.violation == "exclusiveMinimum"

    def test_file_not_found_raises(self, tmp_path):
        """load_and_validate raises FileNotFoundError for missing file."""
        with pytest.raises(FileNotFoundError):
            load_and_validate(str(tmp_path / "nonexistent.json"), GEO_SCHEMA)

    def test_invalid_json_raises(self, tmp_path):
        """load_and_validate raises JSONDecodeError for malformed JSON."""
        input_path = str(tmp_path / "bad.json")
        with open(input_path, "w") as f:
            f.write("{not valid json}")

        with pytest.raises(json.JSONDecodeError):
            load_and_validate(input_path, GEO_SCHEMA)

    def test_error_message_contains_field_and_violation(self, tmp_path):
        """ContractValidationError message includes field name and violation type."""
        data = {"type": "box", "w": -1}
        input_path = str(tmp_path / "input.json")
        with open(input_path, "w") as f:
            json.dump(data, f)

        with pytest.raises(ContractValidationError) as exc_info:
            load_and_validate(input_path, GEO_SCHEMA)

        msg = str(exc_info.value)
        assert "field=" in msg
        assert "violation=" in msg
