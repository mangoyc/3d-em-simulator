"""Unit tests for Recipe YAML parser and skill parameter mapping.

Tests the recipe_parser module for:
- Parsing inline-map YAML subset format (backward compatible with C++ parse_recipe)
- Validation of required fields
- Mapping recipe config to skill input parameters
- Round-trip: config → YAML → config equivalence
- Error handling for missing/invalid files and fields

Requirements tested: 10.3, 10.4, 10.5, 10.6
"""

import importlib.util
import os
import tempfile
from pathlib import Path

import pytest

# Load recipe_parser module from hyphenated directory path
import sys

_module_path = (
    Path(__file__).resolve().parent.parent
    / "skills"
    / "simulation-orchestrator"
    / "scripts"
    / "recipe_parser.py"
)
_spec = importlib.util.spec_from_file_location("recipe_parser", _module_path)
_recipe_parser = importlib.util.module_from_spec(_spec)
sys.modules["recipe_parser"] = _recipe_parser
_spec.loader.exec_module(_recipe_parser)

RecipeConfig = _recipe_parser.RecipeConfig
config_to_recipe_yaml = _recipe_parser.config_to_recipe_yaml
parse_recipe = _recipe_parser.parse_recipe
parse_recipe_text = _recipe_parser.parse_recipe_text
recipe_to_skill_params = _recipe_parser.recipe_to_skill_params


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

SAMPLE_BOX_RECIPE = """\
recipe: box_te101
geometry: { type: box, w: 0.03, h: 0.02, d: 0.04 }
mesh: { nx: 3, ny: 3, nz: 3 }
solve: { n_modes: 6 }
verify: { benchmark: TE101_rectangular, mode: TE101, a: 0.03, b: 0.02, d: 0.04, tol_pct: 0.1 }
"""

SAMPLE_KEYED_RECIPE = """\
recipe: { name: test_box }
geometry: { type: box, w: 0.03, h: 0.02, d: 0.04 }
mesh: { nx: 2, ny: 1, nz: 1 }
solve: { n_modes: 3 }
verify: { benchmark: TE101_rectangular, mode: TE101, a: 0.03, b: 0.02, d: 0.04, tol_pct: 0.1 }
"""

SAMPLE_MINIMAL_RECIPE = """\
recipe: minimal
geometry: { type: box, w: 0.01, h: 0.01, d: 0.01 }
"""

SAMPLE_CYLINDER_RECIPE = """\
recipe: cyl_test
geometry: { type: cylinder, r: 0.02, h: 0.05 }
mesh: { nx: 2, ny: 2, nz: 2 }
solve: { n_modes: 4 }
"""


# ---------------------------------------------------------------------------
# parse_recipe_text tests
# ---------------------------------------------------------------------------


class TestParseRecipeText:
    """Tests for parse_recipe_text function."""

    def test_parse_standard_box_recipe(self):
        """Standard box recipe parses all fields correctly."""
        cfg = parse_recipe_text(SAMPLE_BOX_RECIPE)

        assert cfg.name == "box_te101"
        assert cfg.geometry["type"] == "box"
        assert cfg.geometry["w"] == 0.03
        assert cfg.geometry["h"] == 0.02
        assert cfg.geometry["d"] == 0.04
        assert cfg.mesh["nx"] == 3
        assert cfg.mesh["ny"] == 3
        assert cfg.mesh["nz"] == 3
        assert cfg.solve["n_modes"] == 6
        assert cfg.verify["benchmark"] == "TE101_rectangular"
        assert cfg.verify["mode"] == "TE101"
        assert cfg.verify["a"] == 0.03
        assert cfg.verify["b"] == 0.02
        assert cfg.verify["d"] == 0.04
        assert cfg.verify["tol_pct"] == 0.1

    def test_parse_keyed_recipe_name(self):
        """Recipe name specified as inline map { name: ... } is parsed."""
        cfg = parse_recipe_text(SAMPLE_KEYED_RECIPE)
        assert cfg.name == "test_box"
        assert cfg.geometry["type"] == "box"
        assert cfg.mesh["nx"] == 2
        assert cfg.solve["n_modes"] == 3

    def test_parse_minimal_recipe(self):
        """Minimal recipe with only required fields parses correctly."""
        cfg = parse_recipe_text(SAMPLE_MINIMAL_RECIPE)
        assert cfg.name == "minimal"
        assert cfg.geometry["type"] == "box"
        assert cfg.geometry["w"] == 0.01
        assert cfg.mesh == {}
        assert cfg.solve == {}
        assert cfg.verify == {}

    def test_parse_cylinder_recipe(self):
        """Cylinder geometry recipe parses radius and height."""
        cfg = parse_recipe_text(SAMPLE_CYLINDER_RECIPE)
        assert cfg.name == "cyl_test"
        assert cfg.geometry["type"] == "cylinder"
        assert cfg.geometry["r"] == 0.02
        assert cfg.geometry["h"] == 0.05

    def test_comments_and_empty_lines_ignored(self):
        """Comments and blank lines do not affect parsing."""
        text = """\
# This is a comment
recipe: commented

# Another comment
geometry: { type: box, w: 0.01, h: 0.01, d: 0.01 }

mesh: { nx: 2, ny: 2, nz: 2 }
"""
        cfg = parse_recipe_text(text)
        assert cfg.name == "commented"
        assert cfg.geometry["type"] == "box"
        assert cfg.mesh["nx"] == 2

    def test_defaults_for_missing_sections(self):
        """Missing sections default to empty dicts."""
        text = "recipe: defaults\ngeometry: { type: box, w: 0.01, h: 0.01, d: 0.01 }\n"
        cfg = parse_recipe_text(text)
        assert cfg.mesh == {}
        assert cfg.materials == {}
        assert cfg.solve == {}
        assert cfg.post == {}
        assert cfg.verify == {}

    def test_materials_section_parsing(self):
        """Materials section parses epsilon_r and mu_r."""
        text = """\
recipe: mat_test
geometry: { type: box, w: 0.01, h: 0.01, d: 0.01 }
materials: { epsilon_r: 2.2, mu_r: 1.0 }
"""
        cfg = parse_recipe_text(text)
        assert cfg.materials["epsilon_r"] == 2.2
        assert cfg.materials["mu_r"] == 1.0


# ---------------------------------------------------------------------------
# parse_recipe (file-based) tests
# ---------------------------------------------------------------------------


class TestParseRecipeFile:
    """Tests for the file-based parse_recipe function."""

    def test_parse_valid_file(self, tmp_path):
        """Valid YAML file is parsed successfully."""
        recipe_file = tmp_path / "recipe.yaml"
        recipe_file.write_text(SAMPLE_BOX_RECIPE, encoding="utf-8")

        cfg = parse_recipe(str(recipe_file))
        assert cfg.name == "box_te101"
        assert cfg.geometry["type"] == "box"

    def test_file_not_found_raises(self):
        """FileNotFoundError is raised for non-existent file."""
        with pytest.raises(FileNotFoundError, match="Recipe file not found"):
            parse_recipe("/nonexistent/path/recipe.yaml")

    def test_missing_recipe_name_raises(self, tmp_path):
        """ValueError raised when recipe name is missing."""
        recipe_file = tmp_path / "bad.yaml"
        recipe_file.write_text(
            "geometry: { type: box, w: 0.01, h: 0.01, d: 0.01 }\n",
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match="recipe"):
            parse_recipe(str(recipe_file))

    def test_missing_geometry_raises(self, tmp_path):
        """ValueError raised when geometry section is missing."""
        recipe_file = tmp_path / "bad.yaml"
        recipe_file.write_text("recipe: no_geo\n", encoding="utf-8")
        with pytest.raises(ValueError, match="geometry"):
            parse_recipe(str(recipe_file))

    def test_missing_box_dimension_raises(self, tmp_path):
        """ValueError raised when box geometry is missing a dimension."""
        recipe_file = tmp_path / "bad.yaml"
        recipe_file.write_text(
            "recipe: missing_d\ngeometry: { type: box, w: 0.01, h: 0.01 }\n",
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match="geometry.d"):
            parse_recipe(str(recipe_file))

    def test_zero_dimension_raises(self, tmp_path):
        """ValueError raised when geometry dimension is zero."""
        recipe_file = tmp_path / "bad.yaml"
        recipe_file.write_text(
            "recipe: zero\ngeometry: { type: box, w: 0.0, h: 0.01, d: 0.01 }\n",
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match="must be > 0"):
            parse_recipe(str(recipe_file))

    def test_missing_cylinder_radius_raises(self, tmp_path):
        """ValueError raised when cylinder is missing radius."""
        recipe_file = tmp_path / "bad.yaml"
        recipe_file.write_text(
            "recipe: cyl_bad\ngeometry: { type: cylinder, h: 0.05 }\n",
            encoding="utf-8",
        )
        with pytest.raises(ValueError, match="geometry.r"):
            parse_recipe(str(recipe_file))


# ---------------------------------------------------------------------------
# recipe_to_skill_params tests
# ---------------------------------------------------------------------------


class TestRecipeToSkillParams:
    """Tests for recipe_to_skill_params mapping function."""

    def test_standard_box_produces_7_steps(self):
        """Standard box recipe maps to all 7 skill steps."""
        cfg = parse_recipe_text(SAMPLE_BOX_RECIPE)
        run_dir = "/work/box_te101"
        steps = recipe_to_skill_params(cfg, run_dir)

        assert len(steps) == 7
        skill_names = [s["skill"] for s in steps]
        assert skill_names == [
            "geo", "mesh", "material", "discretize", "solve", "post", "verify"
        ]

    def test_geo_params_mapping(self):
        """Geometry params map directly from recipe config."""
        cfg = parse_recipe_text(SAMPLE_BOX_RECIPE)
        steps = recipe_to_skill_params(cfg, "/work/test")
        geo_step = steps[0]

        assert geo_step["skill"] == "geo"
        assert geo_step["params"]["type"] == "box"
        assert geo_step["params"]["w"] == 0.03
        assert geo_step["params"]["h"] == 0.02
        assert geo_step["params"]["d"] == 0.04

    def test_mesh_params_includes_brep_path_and_geo_dims(self):
        """Mesh params include brep_path and fallback geo dimensions."""
        cfg = parse_recipe_text(SAMPLE_BOX_RECIPE)
        run_dir = "/work/box_te101"
        steps = recipe_to_skill_params(cfg, run_dir)
        mesh_step = steps[1]

        assert mesh_step["skill"] == "mesh"
        assert mesh_step["params"]["brep_path"] == os.path.join(run_dir, "geometry.brep")
        assert mesh_step["params"]["nx"] == 3
        assert mesh_step["params"]["ny"] == 3
        assert mesh_step["params"]["nz"] == 3
        assert mesh_step["params"]["geo_w"] == 0.03
        assert mesh_step["params"]["geo_h"] == 0.02
        assert mesh_step["params"]["geo_d"] == 0.04

    def test_mesh_defaults_when_not_specified(self):
        """Mesh params use defaults (nx=ny=nz=2) when not in recipe."""
        cfg = parse_recipe_text(SAMPLE_MINIMAL_RECIPE)
        steps = recipe_to_skill_params(cfg, "/work/minimal")
        mesh_step = steps[1]

        assert mesh_step["params"]["nx"] == 2
        assert mesh_step["params"]["ny"] == 2
        assert mesh_step["params"]["nz"] == 2

    def test_solve_params_mapping(self):
        """Solve params map n_modes and auto-fill matrices_path."""
        cfg = parse_recipe_text(SAMPLE_BOX_RECIPE)
        run_dir = "/work/box_te101"
        steps = recipe_to_skill_params(cfg, run_dir)
        solve_step = steps[4]

        assert solve_step["skill"] == "solve"
        assert solve_step["params"]["n_modes"] == 6
        assert solve_step["params"]["matrices_path"] == os.path.join(run_dir, "matrices.npz")

    def test_verify_params_benchmark_mapping(self):
        """Verify params map benchmark fields into structured object."""
        cfg = parse_recipe_text(SAMPLE_BOX_RECIPE)
        steps = recipe_to_skill_params(cfg, "/work/box_te101")
        verify_step = steps[6]

        assert verify_step["skill"] == "verify"
        assert verify_step["params"]["benchmark"]["name"] == "TE101_rectangular"
        assert verify_step["params"]["benchmark"]["mode"] == "TE101"
        assert verify_step["params"]["benchmark"]["a"] == 0.03
        assert verify_step["params"]["benchmark"]["b"] == 0.02
        assert verify_step["params"]["benchmark"]["d"] == 0.04
        assert verify_step["params"]["tol_pct"] == 0.1

    def test_material_defaults(self):
        """Material params default to vacuum (epsilon_r=1, mu_r=1)."""
        cfg = parse_recipe_text(SAMPLE_MINIMAL_RECIPE)
        steps = recipe_to_skill_params(cfg, "/work/min")
        mat_step = steps[2]

        assert mat_step["skill"] == "material"
        assert mat_step["params"]["epsilon_r"] == 1.0
        assert mat_step["params"]["mu_r"] == 1.0


# ---------------------------------------------------------------------------
# config_to_recipe_yaml round-trip tests
# ---------------------------------------------------------------------------


class TestConfigToRecipeYaml:
    """Tests for round-trip: config → YAML → config."""

    def test_box_round_trip(self):
        """Box recipe survives config → YAML → config round-trip."""
        original = parse_recipe_text(SAMPLE_BOX_RECIPE)
        yaml_text = config_to_recipe_yaml(original)
        restored = parse_recipe_text(yaml_text)

        assert restored.name == original.name
        assert restored.geometry == original.geometry
        assert restored.mesh == original.mesh
        assert restored.solve == original.solve
        assert restored.verify == original.verify

    def test_keyed_name_round_trip(self):
        """Keyed recipe name (name: X) round-trips via plain format."""
        original = parse_recipe_text(SAMPLE_KEYED_RECIPE)
        yaml_text = config_to_recipe_yaml(original)
        restored = parse_recipe_text(yaml_text)

        assert restored.name == original.name
        assert restored.geometry == original.geometry

    def test_cylinder_round_trip(self):
        """Cylinder recipe round-trips correctly."""
        original = parse_recipe_text(SAMPLE_CYLINDER_RECIPE)
        yaml_text = config_to_recipe_yaml(original)
        restored = parse_recipe_text(yaml_text)

        assert restored.name == original.name
        assert restored.geometry["type"] == "cylinder"
        assert restored.geometry["r"] == original.geometry["r"]
        assert restored.geometry["h"] == original.geometry["h"]

    def test_minimal_round_trip(self):
        """Minimal recipe round-trips without adding extra sections."""
        original = parse_recipe_text(SAMPLE_MINIMAL_RECIPE)
        yaml_text = config_to_recipe_yaml(original)
        restored = parse_recipe_text(yaml_text)

        assert restored.name == "minimal"
        assert restored.geometry == original.geometry
        assert restored.mesh == {}
        assert restored.solve == {}
        assert restored.verify == {}

    def test_generated_yaml_parseable_by_c_style(self):
        """Generated YAML uses inline-map format compatible with C++ parser."""
        original = parse_recipe_text(SAMPLE_BOX_RECIPE)
        yaml_text = config_to_recipe_yaml(original)

        # Verify format: each section is on one line with { ... }
        for line in yaml_text.strip().splitlines():
            if ":" in line and "{" in line:
                # It's an inline-map line
                assert line.count("{") == 1
                assert line.count("}") == 1
