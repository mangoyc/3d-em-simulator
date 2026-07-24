"""Unit tests for skills._common.dependency_resolver module.

Covers:
- parse_version: valid and invalid version strings
- version_satisfies: all constraint formats (>=, ^, range, exact, *)
- resolve_dependencies: all satisfied, missing skill, version mismatch
- parse_dependency_declaration: valid/invalid dicts
- parse_all_dependencies: list parsing
"""

import pytest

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


# =============================================================================
# parse_version tests
# =============================================================================


class TestParseVersion:
    def test_basic_version(self):
        assert parse_version("1.2.3") == (1, 2, 3)

    def test_zero_version(self):
        assert parse_version("0.0.0") == (0, 0, 0)

    def test_large_numbers(self):
        assert parse_version("10.20.300") == (10, 20, 300)

    def test_strips_whitespace(self):
        assert parse_version("  1.0.0  ") == (1, 0, 0)

    def test_invalid_format_no_dots(self):
        with pytest.raises(ValueError, match="Invalid semantic version"):
            parse_version("123")

    def test_invalid_format_two_parts(self):
        with pytest.raises(ValueError, match="Invalid semantic version"):
            parse_version("1.2")

    def test_invalid_format_non_numeric(self):
        with pytest.raises(ValueError, match="Invalid semantic version"):
            parse_version("1.2.x")

    def test_invalid_format_extra_parts(self):
        with pytest.raises(ValueError, match="Invalid semantic version"):
            parse_version("1.2.3.4")

    def test_invalid_format_prerelease(self):
        with pytest.raises(ValueError, match="Invalid semantic version"):
            parse_version("1.2.3-beta")


# =============================================================================
# version_satisfies tests
# =============================================================================


class TestVersionSatisfies:
    # --- Wildcard ---
    def test_wildcard_any_version(self):
        assert version_satisfies("0.0.1", "*") is True
        assert version_satisfies("99.99.99", "*") is True

    # --- Exact match ---
    def test_exact_match_equal(self):
        assert version_satisfies("1.2.3", "1.2.3") is True

    def test_exact_match_not_equal(self):
        assert version_satisfies("1.2.4", "1.2.3") is False

    def test_exact_match_major_diff(self):
        assert version_satisfies("2.2.3", "1.2.3") is False

    # --- Minimum (>=) ---
    def test_gte_equal(self):
        assert version_satisfies("1.0.0", ">=1.0.0") is True

    def test_gte_above(self):
        assert version_satisfies("1.1.0", ">=1.0.0") is True

    def test_gte_below(self):
        assert version_satisfies("0.9.9", ">=1.0.0") is False

    def test_gte_patch_above(self):
        assert version_satisfies("1.0.1", ">=1.0.0") is True

    # --- Caret (^) ---
    def test_caret_same_major_equal(self):
        assert version_satisfies("1.0.0", "^1.0.0") is True

    def test_caret_same_major_above(self):
        assert version_satisfies("1.5.3", "^1.0.0") is True

    def test_caret_same_major_below(self):
        assert version_satisfies("0.9.0", "^1.0.0") is False

    def test_caret_different_major(self):
        assert version_satisfies("2.0.0", "^1.0.0") is False

    def test_caret_zero_major(self):
        # ^0.1.0 means same major (0) and >= 0.1.0
        assert version_satisfies("0.1.0", "^0.1.0") is True
        assert version_satisfies("0.2.0", "^0.1.0") is True
        assert version_satisfies("0.0.9", "^0.1.0") is False
        assert version_satisfies("1.0.0", "^0.1.0") is False

    # --- Range (>=X.Y.Z,<A.B.C) ---
    def test_range_within(self):
        assert version_satisfies("1.5.0", ">=1.0.0,<2.0.0") is True

    def test_range_lower_bound_inclusive(self):
        assert version_satisfies("1.0.0", ">=1.0.0,<2.0.0") is True

    def test_range_upper_bound_exclusive(self):
        assert version_satisfies("2.0.0", ">=1.0.0,<2.0.0") is False

    def test_range_below(self):
        assert version_satisfies("0.9.9", ">=1.0.0,<2.0.0") is False

    def test_range_above(self):
        assert version_satisfies("3.0.0", ">=1.0.0,<2.0.0") is False

    # --- Edge cases ---
    def test_whitespace_handling(self):
        assert version_satisfies("1.0.0", " >=1.0.0 ") is True

    def test_invalid_constraint_format(self):
        with pytest.raises(ValueError):
            version_satisfies("1.0.0", ">>1.0.0")


# =============================================================================
# resolve_dependencies tests
# =============================================================================


class TestResolveDependencies:
    def test_all_satisfied(self):
        deps = [
            DependencySpec(name="geo", version_range=">=0.1.0"),
            DependencySpec(name="mesh", version_range="^1.0.0"),
        ]
        installed = [
            InstalledSkill(name="geo", version="0.2.0"),
            InstalledSkill(name="mesh", version="1.3.0"),
        ]
        result = resolve_dependencies(deps, installed)

        assert result.satisfied is True
        assert result.unsatisfied == []
        assert result.reasons == {}

    def test_empty_dependencies(self):
        result = resolve_dependencies([], [])
        assert result.satisfied is True

    def test_missing_skill(self):
        deps = [
            DependencySpec(name="geo", version_range=">=0.1.0"),
            DependencySpec(name="solve", version_range="*"),
        ]
        installed = [
            InstalledSkill(name="geo", version="1.0.0"),
        ]
        result = resolve_dependencies(deps, installed)

        assert result.satisfied is False
        assert len(result.unsatisfied) == 1
        assert result.unsatisfied[0].name == "solve"
        assert result.reasons["solve"] == "not_installed"

    def test_version_too_low(self):
        deps = [
            DependencySpec(name="mesh", version_range=">=2.0.0"),
        ]
        installed = [
            InstalledSkill(name="mesh", version="1.5.0"),
        ]
        result = resolve_dependencies(deps, installed)

        assert result.satisfied is False
        assert len(result.unsatisfied) == 1
        assert result.unsatisfied[0].name == "mesh"
        assert result.reasons["mesh"] == "version_mismatch"

    def test_multiple_failures(self):
        deps = [
            DependencySpec(name="geo", version_range=">=1.0.0"),
            DependencySpec(name="mesh", version_range="^2.0.0"),
            DependencySpec(name="solve", version_range="*"),
        ]
        installed = [
            InstalledSkill(name="geo", version="0.5.0"),
            # mesh not installed
            InstalledSkill(name="solve", version="0.1.0"),
        ]
        result = resolve_dependencies(deps, installed)

        assert result.satisfied is False
        assert len(result.unsatisfied) == 2
        names = {d.name for d in result.unsatisfied}
        assert names == {"geo", "mesh"}
        assert result.reasons["geo"] == "version_mismatch"
        assert result.reasons["mesh"] == "not_installed"

    def test_caret_constraint_satisfied(self):
        deps = [
            DependencySpec(name="material", version_range="^1.0.0"),
        ]
        installed = [
            InstalledSkill(name="material", version="1.9.9"),
        ]
        result = resolve_dependencies(deps, installed)
        assert result.satisfied is True

    def test_caret_constraint_major_mismatch(self):
        deps = [
            DependencySpec(name="material", version_range="^1.0.0"),
        ]
        installed = [
            InstalledSkill(name="material", version="2.0.0"),
        ]
        result = resolve_dependencies(deps, installed)
        assert result.satisfied is False
        assert result.reasons["material"] == "version_mismatch"

    def test_range_constraint(self):
        deps = [
            DependencySpec(name="post", version_range=">=1.0.0,<2.0.0"),
        ]
        installed = [
            InstalledSkill(name="post", version="1.5.3"),
        ]
        result = resolve_dependencies(deps, installed)
        assert result.satisfied is True

    def test_exact_version(self):
        deps = [
            DependencySpec(name="verify", version_range="1.0.0"),
        ]
        installed = [
            InstalledSkill(name="verify", version="1.0.0"),
        ]
        result = resolve_dependencies(deps, installed)
        assert result.satisfied is True

    def test_exact_version_mismatch(self):
        deps = [
            DependencySpec(name="verify", version_range="1.0.0"),
        ]
        installed = [
            InstalledSkill(name="verify", version="1.0.1"),
        ]
        result = resolve_dependencies(deps, installed)
        assert result.satisfied is False
        assert result.reasons["verify"] == "version_mismatch"


# =============================================================================
# parse_dependency_declaration tests
# =============================================================================


class TestParseDependencyDeclaration:
    def test_valid_declaration(self):
        dep = parse_dependency_declaration({"name": "geo", "version": ">=0.1.0"})
        assert dep.name == "geo"
        assert dep.version_range == ">=0.1.0"

    def test_valid_hyphenated_name(self):
        dep = parse_dependency_declaration(
            {"name": "mesh-parse", "version": "^1.0.0"}
        )
        assert dep.name == "mesh-parse"

    def test_missing_name(self):
        with pytest.raises(ValueError, match="missing 'name'"):
            parse_dependency_declaration({"version": ">=1.0.0"})

    def test_missing_version(self):
        with pytest.raises(ValueError, match="missing 'version'"):
            parse_dependency_declaration({"name": "geo"})

    def test_empty_name(self):
        with pytest.raises(ValueError, match="non-empty string"):
            parse_dependency_declaration({"name": "", "version": ">=1.0.0"})

    def test_name_too_long(self):
        with pytest.raises(ValueError, match="1-64 chars"):
            parse_dependency_declaration({"name": "a" * 65, "version": ">=1.0.0"})

    def test_name_invalid_chars(self):
        with pytest.raises(ValueError, match="alphanumeric and hyphens"):
            parse_dependency_declaration({"name": "geo_mesh", "version": ">=1.0.0"})

    def test_name_starts_with_hyphen(self):
        with pytest.raises(ValueError, match="starting with alphanumeric"):
            parse_dependency_declaration({"name": "-geo", "version": ">=1.0.0"})


# =============================================================================
# parse_all_dependencies tests
# =============================================================================


class TestParseAllDependencies:
    def test_valid_list(self):
        deps = parse_all_dependencies([
            {"name": "geo", "version": ">=0.1.0"},
            {"name": "mesh", "version": "^1.0.0"},
        ])
        assert len(deps) == 2
        assert deps[0].name == "geo"
        assert deps[1].name == "mesh"

    def test_empty_list(self):
        deps = parse_all_dependencies([])
        assert deps == []

    def test_not_a_list(self):
        with pytest.raises(TypeError, match="Expected a list"):
            parse_all_dependencies("not a list")  # type: ignore

    def test_invalid_entry(self):
        with pytest.raises(ValueError):
            parse_all_dependencies([
                {"name": "geo", "version": ">=0.1.0"},
                {"name": "", "version": "bad"},  # invalid
            ])
