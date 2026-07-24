"""Unit tests for skills._common.publisher — validate_skill_for_publishing."""

import json
import os

import pytest

from skills._common.publisher import validate_skill_for_publishing, ValidationResult


def _create_valid_skill_dir(base_path):
    """Create a minimal valid skill directory structure for testing."""
    skill_dir = base_path / "test-skill"
    skill_dir.mkdir()

    # SKILL.md with valid YAML front-matter
    skill_md = skill_dir / "SKILL.md"
    skill_md.write_text(
        '---\n'
        'name: "test-skill"\n'
        'description: "A test skill for validation"\n'
        'version: "1.0.0"\n'
        'allowed-tools:\n'
        '  - Read\n'
        '  - Write\n'
        'metadata:\n'
        '  author: "test-author"\n'
        '  license: "MIT"\n'
        '---\n\n'
        '# Test Skill\n\nThis is a test skill.\n',
        encoding="utf-8",
    )

    # scripts/ with run_*.py
    scripts_dir = skill_dir / "scripts"
    scripts_dir.mkdir()
    (scripts_dir / "run_test.py").write_text("#!/usr/bin/env python3\nprint('hello')\n")

    # references/
    references_dir = skill_dir / "references"
    references_dir.mkdir()
    (references_dir / "readme.md").write_text("# References\n")

    # _skillhub_meta.json
    meta = {
        "name": "test-skill",
        "version": "1.0.0",
        "source": "local",
        "installedAt": 1720000000000,
        "description": "A test skill for validation",
        "author": "test-author",
        "tags": ["testing", "validation"],
        "dependencies": [],
    }
    (skill_dir / "_skillhub_meta.json").write_text(
        json.dumps(meta, indent=2), encoding="utf-8"
    )

    return skill_dir


class TestValidateSkillForPublishing:
    """Tests for the skill publishing validation function."""

    def test_valid_skill_passes(self, tmp_path):
        """A complete, valid skill directory passes validation."""
        skill_dir = _create_valid_skill_dir(tmp_path)
        result = validate_skill_for_publishing(str(skill_dir))
        assert result.valid is True
        assert result.errors == []

    def test_nonexistent_directory_fails(self, tmp_path):
        """A nonexistent path fails validation."""
        result = validate_skill_for_publishing(str(tmp_path / "nonexistent"))
        assert result.valid is False
        assert any("does not exist" in e for e in result.errors)

    def test_path_is_file_not_dir_fails(self, tmp_path):
        """A file path (not a directory) fails validation."""
        file_path = tmp_path / "not_a_dir.txt"
        file_path.write_text("hello")
        result = validate_skill_for_publishing(str(file_path))
        assert result.valid is False
        assert any("not a directory" in e for e in result.errors)

    # --- SKILL.md validation ---

    def test_missing_skill_md_fails(self, tmp_path):
        """Missing SKILL.md causes validation failure."""
        skill_dir = _create_valid_skill_dir(tmp_path)
        (skill_dir / "SKILL.md").unlink()
        result = validate_skill_for_publishing(str(skill_dir))
        assert result.valid is False
        assert any("SKILL.md does not exist" in e for e in result.errors)

    def test_skill_md_no_frontmatter_fails(self, tmp_path):
        """SKILL.md without YAML front-matter delimiters fails."""
        skill_dir = _create_valid_skill_dir(tmp_path)
        (skill_dir / "SKILL.md").write_text("# No frontmatter\n", encoding="utf-8")
        result = validate_skill_for_publishing(str(skill_dir))
        assert result.valid is False
        assert any("front-matter" in e.lower() for e in result.errors)

    def test_skill_md_invalid_yaml_fails(self, tmp_path):
        """SKILL.md with invalid YAML in front-matter fails."""
        skill_dir = _create_valid_skill_dir(tmp_path)
        (skill_dir / "SKILL.md").write_text(
            "---\ninvalid: yaml: [broken\n---\n# Skill\n", encoding="utf-8"
        )
        result = validate_skill_for_publishing(str(skill_dir))
        assert result.valid is False
        assert any("parse error" in e.lower() for e in result.errors)

    def test_skill_md_missing_name_fails(self, tmp_path):
        """SKILL.md without 'name' field fails."""
        skill_dir = _create_valid_skill_dir(tmp_path)
        (skill_dir / "SKILL.md").write_text(
            '---\n'
            'description: "desc"\n'
            'version: "1.0.0"\n'
            'allowed-tools:\n  - Read\n'
            'metadata:\n  author: "a"\n  license: "MIT"\n'
            '---\n',
            encoding="utf-8",
        )
        result = validate_skill_for_publishing(str(skill_dir))
        assert result.valid is False
        assert any("name" in e for e in result.errors)

    def test_skill_md_name_too_long_fails(self, tmp_path):
        """SKILL.md with name > 64 chars fails."""
        skill_dir = _create_valid_skill_dir(tmp_path)
        long_name = "x" * 65
        (skill_dir / "SKILL.md").write_text(
            f'---\n'
            f'name: "{long_name}"\n'
            f'description: "desc"\n'
            f'version: "1.0.0"\n'
            f'allowed-tools:\n  - Read\n'
            f'metadata:\n  author: "a"\n  license: "MIT"\n'
            f'---\n',
            encoding="utf-8",
        )
        result = validate_skill_for_publishing(str(skill_dir))
        assert result.valid is False
        assert any("1-64 characters" in e for e in result.errors)

    def test_skill_md_invalid_version_fails(self, tmp_path):
        """SKILL.md with non-semver version fails."""
        skill_dir = _create_valid_skill_dir(tmp_path)
        (skill_dir / "SKILL.md").write_text(
            '---\n'
            'name: "test"\n'
            'description: "desc"\n'
            'version: "1.0"\n'
            'allowed-tools:\n  - Read\n'
            'metadata:\n  author: "a"\n  license: "MIT"\n'
            '---\n',
            encoding="utf-8",
        )
        result = validate_skill_for_publishing(str(skill_dir))
        assert result.valid is False
        assert any("MAJOR.MINOR.PATCH" in e for e in result.errors)

    def test_skill_md_empty_allowed_tools_fails(self, tmp_path):
        """SKILL.md with empty allowed-tools array fails."""
        skill_dir = _create_valid_skill_dir(tmp_path)
        (skill_dir / "SKILL.md").write_text(
            '---\n'
            'name: "test"\n'
            'description: "desc"\n'
            'version: "1.0.0"\n'
            'allowed-tools: []\n'
            'metadata:\n  author: "a"\n  license: "MIT"\n'
            '---\n',
            encoding="utf-8",
        )
        result = validate_skill_for_publishing(str(skill_dir))
        assert result.valid is False
        assert any("non-empty" in e for e in result.errors)

    def test_skill_md_invalid_tool_name_fails(self, tmp_path):
        """SKILL.md with invalid tool in allowed-tools fails."""
        skill_dir = _create_valid_skill_dir(tmp_path)
        (skill_dir / "SKILL.md").write_text(
            '---\n'
            'name: "test"\n'
            'description: "desc"\n'
            'version: "1.0.0"\n'
            'allowed-tools:\n  - Read\n  - InvalidTool\n'
            'metadata:\n  author: "a"\n  license: "MIT"\n'
            '---\n',
            encoding="utf-8",
        )
        result = validate_skill_for_publishing(str(skill_dir))
        assert result.valid is False
        assert any("InvalidTool" in e for e in result.errors)

    def test_skill_md_missing_metadata_author_fails(self, tmp_path):
        """SKILL.md without metadata.author fails."""
        skill_dir = _create_valid_skill_dir(tmp_path)
        (skill_dir / "SKILL.md").write_text(
            '---\n'
            'name: "test"\n'
            'description: "desc"\n'
            'version: "1.0.0"\n'
            'allowed-tools:\n  - Read\n'
            'metadata:\n  license: "MIT"\n'
            '---\n',
            encoding="utf-8",
        )
        result = validate_skill_for_publishing(str(skill_dir))
        assert result.valid is False
        assert any("author" in e for e in result.errors)

    def test_skill_md_missing_metadata_license_fails(self, tmp_path):
        """SKILL.md without metadata.license fails."""
        skill_dir = _create_valid_skill_dir(tmp_path)
        (skill_dir / "SKILL.md").write_text(
            '---\n'
            'name: "test"\n'
            'description: "desc"\n'
            'version: "1.0.0"\n'
            'allowed-tools:\n  - Read\n'
            'metadata:\n  author: "a"\n'
            '---\n',
            encoding="utf-8",
        )
        result = validate_skill_for_publishing(str(skill_dir))
        assert result.valid is False
        assert any("license" in e for e in result.errors)

    # --- scripts/ validation ---

    def test_missing_scripts_dir_fails(self, tmp_path):
        """Missing scripts/ directory causes failure."""
        skill_dir = _create_valid_skill_dir(tmp_path)
        # Remove scripts directory
        for f in (skill_dir / "scripts").iterdir():
            f.unlink()
        (skill_dir / "scripts").rmdir()
        result = validate_skill_for_publishing(str(skill_dir))
        assert result.valid is False
        assert any("scripts/" in e for e in result.errors)

    def test_scripts_dir_no_run_file_fails(self, tmp_path):
        """scripts/ without any run_*.py file causes failure."""
        skill_dir = _create_valid_skill_dir(tmp_path)
        # Remove the run_ file and add a non-matching file
        (skill_dir / "scripts" / "run_test.py").unlink()
        (skill_dir / "scripts" / "helper.py").write_text("# helper\n")
        result = validate_skill_for_publishing(str(skill_dir))
        assert result.valid is False
        assert any("run_" in e for e in result.errors)

    # --- references/ validation ---

    def test_missing_references_dir_fails(self, tmp_path):
        """Missing references/ directory causes failure."""
        skill_dir = _create_valid_skill_dir(tmp_path)
        for f in (skill_dir / "references").iterdir():
            f.unlink()
        (skill_dir / "references").rmdir()
        result = validate_skill_for_publishing(str(skill_dir))
        assert result.valid is False
        assert any("references/" in e for e in result.errors)

    # --- _skillhub_meta.json validation ---

    def test_missing_meta_json_fails(self, tmp_path):
        """Missing _skillhub_meta.json causes failure."""
        skill_dir = _create_valid_skill_dir(tmp_path)
        (skill_dir / "_skillhub_meta.json").unlink()
        result = validate_skill_for_publishing(str(skill_dir))
        assert result.valid is False
        assert any("_skillhub_meta.json does not exist" in e for e in result.errors)

    def test_invalid_json_in_meta_fails(self, tmp_path):
        """Invalid JSON in _skillhub_meta.json causes failure."""
        skill_dir = _create_valid_skill_dir(tmp_path)
        (skill_dir / "_skillhub_meta.json").write_text("{invalid json}", encoding="utf-8")
        result = validate_skill_for_publishing(str(skill_dir))
        assert result.valid is False
        assert any("not valid JSON" in e for e in result.errors)

    def test_meta_name_with_invalid_chars_fails(self, tmp_path):
        """_skillhub_meta.json name with spaces/special chars fails."""
        skill_dir = _create_valid_skill_dir(tmp_path)
        meta = {
            "name": "invalid name!",
            "version": "1.0.0",
            "description": "desc",
            "author": "a",
            "tags": ["t"],
            "dependencies": [],
        }
        (skill_dir / "_skillhub_meta.json").write_text(
            json.dumps(meta), encoding="utf-8"
        )
        result = validate_skill_for_publishing(str(skill_dir))
        assert result.valid is False
        assert any("alphanumeric" in e for e in result.errors)

    def test_meta_missing_author_fails(self, tmp_path):
        """_skillhub_meta.json without author field fails."""
        skill_dir = _create_valid_skill_dir(tmp_path)
        meta = {
            "name": "test-skill",
            "version": "1.0.0",
            "description": "desc",
            "tags": ["t"],
            "dependencies": [],
        }
        (skill_dir / "_skillhub_meta.json").write_text(
            json.dumps(meta), encoding="utf-8"
        )
        result = validate_skill_for_publishing(str(skill_dir))
        assert result.valid is False
        assert any("author" in e for e in result.errors)

    def test_meta_empty_tags_fails(self, tmp_path):
        """_skillhub_meta.json with empty tags array fails."""
        skill_dir = _create_valid_skill_dir(tmp_path)
        meta = {
            "name": "test-skill",
            "version": "1.0.0",
            "description": "desc",
            "author": "a",
            "tags": [],
            "dependencies": [],
        }
        (skill_dir / "_skillhub_meta.json").write_text(
            json.dumps(meta), encoding="utf-8"
        )
        result = validate_skill_for_publishing(str(skill_dir))
        assert result.valid is False
        assert any("1-10 items" in e for e in result.errors)

    def test_meta_too_many_tags_fails(self, tmp_path):
        """_skillhub_meta.json with more than 10 tags fails."""
        skill_dir = _create_valid_skill_dir(tmp_path)
        meta = {
            "name": "test-skill",
            "version": "1.0.0",
            "description": "desc",
            "author": "a",
            "tags": [f"tag{i}" for i in range(11)],
            "dependencies": [],
        }
        (skill_dir / "_skillhub_meta.json").write_text(
            json.dumps(meta), encoding="utf-8"
        )
        result = validate_skill_for_publishing(str(skill_dir))
        assert result.valid is False
        assert any("1-10 items" in e for e in result.errors)

    def test_meta_dependency_missing_name_fails(self, tmp_path):
        """_skillhub_meta.json dependency without name fails."""
        skill_dir = _create_valid_skill_dir(tmp_path)
        meta = {
            "name": "test-skill",
            "version": "1.0.0",
            "description": "desc",
            "author": "a",
            "tags": ["t"],
            "dependencies": [{"version": ">=1.0.0"}],
        }
        (skill_dir / "_skillhub_meta.json").write_text(
            json.dumps(meta), encoding="utf-8"
        )
        result = validate_skill_for_publishing(str(skill_dir))
        assert result.valid is False
        assert any("name" in e and "dependencies" in e for e in result.errors)

    def test_meta_dependency_missing_version_fails(self, tmp_path):
        """_skillhub_meta.json dependency without version fails."""
        skill_dir = _create_valid_skill_dir(tmp_path)
        meta = {
            "name": "test-skill",
            "version": "1.0.0",
            "description": "desc",
            "author": "a",
            "tags": ["t"],
            "dependencies": [{"name": "other-skill"}],
        }
        (skill_dir / "_skillhub_meta.json").write_text(
            json.dumps(meta), encoding="utf-8"
        )
        result = validate_skill_for_publishing(str(skill_dir))
        assert result.valid is False
        assert any("version" in e and "dependencies" in e for e in result.errors)

    def test_meta_valid_dependencies_pass(self, tmp_path):
        """_skillhub_meta.json with valid dependencies passes."""
        skill_dir = _create_valid_skill_dir(tmp_path)
        meta = {
            "name": "test-skill",
            "version": "1.0.0",
            "description": "desc",
            "author": "a",
            "tags": ["t"],
            "dependencies": [
                {"name": "mesh", "version": ">=0.1.0"},
                {"name": "material", "version": ">=0.1.0"},
            ],
        }
        (skill_dir / "_skillhub_meta.json").write_text(
            json.dumps(meta), encoding="utf-8"
        )
        result = validate_skill_for_publishing(str(skill_dir))
        assert result.valid is True

    # --- Multiple errors reported ---

    def test_multiple_errors_reported(self, tmp_path):
        """Multiple validation failures are all reported in one result."""
        skill_dir = tmp_path / "broken-skill"
        skill_dir.mkdir()
        # Only create an empty SKILL.md with no frontmatter, no scripts/, no references/, no meta
        (skill_dir / "SKILL.md").write_text("# Empty\n", encoding="utf-8")

        result = validate_skill_for_publishing(str(skill_dir))
        assert result.valid is False
        # Should have errors for: frontmatter, scripts/, references/, _skillhub_meta.json
        assert len(result.errors) >= 4

    # --- Validation against real skill directory ---

    def test_existing_geo_skill_passes(self):
        """The existing geo skill directory passes publishing validation."""
        geo_dir = os.path.join(
            os.path.dirname(os.path.dirname(__file__)), "skills", "geo"
        )
        if not os.path.exists(geo_dir):
            pytest.skip("geo skill directory not found")
        result = validate_skill_for_publishing(geo_dir)
        assert result.valid is True, f"geo skill failed: {result.errors}"
