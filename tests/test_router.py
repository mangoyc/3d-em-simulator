"""Unit tests for skills/simulation-orchestrator/scripts/router.py module.

Tests classify_input() which determines whether user input is a Recipe YAML
file path (direct execution) or natural language (LLM planning).

Requirements addressed: 10.1, 10.2
"""

import importlib.util
from pathlib import Path

# Load router module from hyphenated directory path
_router_path = (
    Path(__file__).resolve().parent.parent
    / "skills"
    / "simulation-orchestrator"
    / "scripts"
    / "router.py"
)
_spec = importlib.util.spec_from_file_location("router", _router_path)
_router = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_router)

InputType = _router.InputType
classify_input = _router.classify_input


class TestYamlExtensionClassification:
    """Tests for RECIPE_FILE classification (Req 10.1)."""

    def test_yaml_extension_classified_as_recipe(self):
        assert classify_input("recipe.yaml") == InputType.RECIPE_FILE

    def test_yml_extension_classified_as_recipe(self):
        assert classify_input("path/to/config.yml") == InputType.RECIPE_FILE

    def test_absolute_path_yaml(self):
        assert classify_input("/home/user/sims/box_te101.yaml") == InputType.RECIPE_FILE

    def test_windows_path_yaml(self):
        assert classify_input("C:\\sims\\recipe.yaml") == InputType.RECIPE_FILE

    def test_relative_path_yml(self):
        assert classify_input("../recipes/cylinder.yml") == InputType.RECIPE_FILE

    def test_case_insensitive_yaml_upper(self):
        assert classify_input("file.YAML") == InputType.RECIPE_FILE

    def test_case_insensitive_yml_upper(self):
        assert classify_input("file.YML") == InputType.RECIPE_FILE

    def test_case_insensitive_mixed(self):
        assert classify_input("file.Yaml") == InputType.RECIPE_FILE

    def test_path_with_spaces(self):
        assert classify_input("path with spaces/my recipe.yaml") == InputType.RECIPE_FILE

    def test_url_ending_in_yaml(self):
        assert classify_input("https://example.com/recipe.yaml") == InputType.RECIPE_FILE


class TestNaturalLanguageClassification:
    """Tests for NATURAL_LANGUAGE classification (Req 10.2)."""

    def test_natural_language_string(self):
        assert classify_input("simulate a 3cm box") == InputType.NATURAL_LANGUAGE

    def test_empty_string(self):
        assert classify_input("") == InputType.NATURAL_LANGUAGE

    def test_whitespace_only(self):
        assert classify_input("   ") == InputType.NATURAL_LANGUAGE

    def test_yaml_in_middle_not_extension(self):
        assert classify_input("yaml file for simulation") == InputType.NATURAL_LANGUAGE

    def test_yml_in_middle_not_extension(self):
        assert classify_input("use yml format please") == InputType.NATURAL_LANGUAGE

    def test_dot_yaml_in_middle(self):
        assert classify_input("load .yaml and run") == InputType.NATURAL_LANGUAGE

    def test_no_extension(self):
        assert classify_input("run_simulation") == InputType.NATURAL_LANGUAGE

    def test_other_extension(self):
        assert classify_input("config.json") == InputType.NATURAL_LANGUAGE

    def test_chinese_natural_language(self):
        assert classify_input("模拟一个3cm×2cm×4cm的矩形腔体") == InputType.NATURAL_LANGUAGE

    def test_yaml_as_substring_in_path(self):
        assert classify_input("yaml_configs/readme.txt") == InputType.NATURAL_LANGUAGE


class TestEdgeCases:
    """Edge case tests for the router."""

    def test_leading_trailing_whitespace_yaml(self):
        assert classify_input("  recipe.yaml  ") == InputType.RECIPE_FILE

    def test_leading_trailing_whitespace_yml(self):
        assert classify_input("\tconfig.yml\n") == InputType.RECIPE_FILE

    def test_just_extension_yaml(self):
        assert classify_input(".yaml") == InputType.RECIPE_FILE

    def test_just_extension_yml(self):
        assert classify_input(".yml") == InputType.RECIPE_FILE
