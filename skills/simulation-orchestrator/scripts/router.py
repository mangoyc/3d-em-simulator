#!/usr/bin/env python3
"""router.py - Entry point routing for the Simulation Orchestrator skill.

Classifies user input as either a Recipe YAML file path or natural language,
determining the execution flow:
- RECIPE_FILE: skip LLM planning and user confirmation, parse and execute directly
- NATURAL_LANGUAGE: invoke Company_LLM for plan generation with user confirmation

Requirements addressed: 10.1, 10.2
"""

from enum import Enum


class InputType(Enum):
    """Classification of orchestrator input."""

    RECIPE_FILE = "recipe_file"  # .yaml/.yml file path → direct parse & execute
    NATURAL_LANGUAGE = "natural_language"  # free-form text → LLM planning


def classify_input(input_str: str) -> InputType:
    """Classify input as either a Recipe YAML file path or natural language.

    Per Requirements 10.1, 10.2:
    - If the string ends with .yaml or .yml extension → RECIPE_FILE
      (skips NL interpretation and user confirmation, directly parsed & executed)
    - All other strings → NATURAL_LANGUAGE (requires LLM processing)

    Args:
        input_str: The input string to classify.

    Returns:
        InputType.RECIPE_FILE or InputType.NATURAL_LANGUAGE
    """
    stripped = input_str.strip()
    if not stripped:
        return InputType.NATURAL_LANGUAGE

    lower = stripped.lower()
    if lower.endswith(".yaml") or lower.endswith(".yml"):
        return InputType.RECIPE_FILE

    return InputType.NATURAL_LANGUAGE
