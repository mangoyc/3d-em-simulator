"""Unit tests for skills._common.io — write_atomic and write_status."""

import json
import os
import tempfile

import pytest

from skills._common.io import write_atomic, write_status


class TestWriteAtomic:
    """Tests for the atomic file write function."""

    def test_write_bytes_content(self, tmp_path):
        """write_atomic writes bytes content to target path."""
        target = str(tmp_path / "output.bin")
        content = b"hello world"
        write_atomic(target, content)

        with open(target, "rb") as f:
            assert f.read() == content

    def test_write_str_content_encoded_utf8(self, tmp_path):
        """write_atomic encodes str content as UTF-8."""
        target = str(tmp_path / "output.txt")
        content = "你好世界 — unicode test"
        write_atomic(target, content)

        with open(target, "rb") as f:
            assert f.read() == content.encode("utf-8")

    def test_overwrites_existing_file(self, tmp_path):
        """write_atomic overwrites an existing file atomically."""
        target = str(tmp_path / "output.txt")
        write_atomic(target, "first")
        write_atomic(target, "second")

        with open(target, "r") as f:
            assert f.read() == "second"

    def test_creates_parent_directories(self, tmp_path):
        """write_atomic creates parent directories if they don't exist."""
        target = str(tmp_path / "sub" / "dir" / "output.txt")
        write_atomic(target, "nested")

        with open(target, "r") as f:
            assert f.read() == "nested"

    def test_no_temp_file_left_on_success(self, tmp_path):
        """No temporary files remain after successful write."""
        target = str(tmp_path / "output.txt")
        write_atomic(target, "clean")

        files = os.listdir(tmp_path)
        assert files == ["output.txt"]

    def test_empty_content(self, tmp_path):
        """write_atomic handles empty content correctly."""
        target = str(tmp_path / "empty.txt")
        write_atomic(target, b"")

        assert os.path.getsize(target) == 0


class TestWriteStatus:
    """Tests for the status JSON write function."""

    def test_success_status(self, tmp_path):
        """write_status produces valid success status JSON."""
        run_dir = str(tmp_path)
        path = write_status(run_dir, "geo", "success", ["geometry.brep"], 1.5)

        assert os.path.basename(path) == "geo_status.json"
        with open(path, "r") as f:
            status = json.load(f)

        assert status["result"] == "success"
        assert status["artifacts"] == ["geometry.brep"]
        assert status["elapsed_s"] == 1.5
        assert "error" not in status

    def test_failed_status_with_error(self, tmp_path):
        """write_status includes error field on failure."""
        run_dir = str(tmp_path)
        path = write_status(
            run_dir, "mesh", "failed", [], 0.3, error="gmsh not found"
        )

        with open(path, "r") as f:
            status = json.load(f)

        assert status["result"] == "failed"
        assert status["error"] == "gmsh not found"
        assert status["elapsed_s"] == 0.3

    def test_error_truncated_to_2048_chars(self, tmp_path):
        """write_status truncates error to 2048 characters."""
        long_error = "x" * 5000
        run_dir = str(tmp_path)
        path = write_status(run_dir, "solve", "failed", [], 10.0, error=long_error)

        with open(path, "r") as f:
            status = json.load(f)

        assert len(status["error"]) == 2048

    def test_invalid_result_raises_valueerror(self, tmp_path):
        """write_status raises ValueError for invalid result values."""
        with pytest.raises(ValueError, match="must be 'success' or 'failed'"):
            write_status(str(tmp_path), "geo", "unknown", [])

    def test_default_artifacts_empty_list(self, tmp_path):
        """write_status defaults artifacts to empty list."""
        run_dir = str(tmp_path)
        path = write_status(run_dir, "post", "success")

        with open(path, "r") as f:
            status = json.load(f)

        assert status["artifacts"] == []

    def test_negative_elapsed_clamped_to_zero(self, tmp_path):
        """write_status clamps negative elapsed_s to 0."""
        run_dir = str(tmp_path)
        path = write_status(run_dir, "verify", "success", [], -1.0)

        with open(path, "r") as f:
            status = json.load(f)

        assert status["elapsed_s"] == 0.0

    def test_error_not_included_on_success(self, tmp_path):
        """write_status does not include error field on success."""
        run_dir = str(tmp_path)
        path = write_status(run_dir, "geo", "success", [], 1.0, error="ignored")

        with open(path, "r") as f:
            status = json.load(f)

        # error field should not be present when result is success
        assert "error" not in status
