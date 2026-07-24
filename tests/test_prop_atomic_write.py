"""Property-based tests for Atomic Write Safety.

**Validates: Requirements 7.3**

Property 4: Atomic Write Safety
For any visualization artifact being written, if the process is interrupted mid-write,
the target file SHALL either contain the complete new content or not exist at all
(no partial writes).
"""

import os
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from hypothesis import given, settings, assume
from hypothesis import strategies as st

# Project root is added by conftest.py, but ensure it's available
project_root = Path(__file__).parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from skills._common.io import write_atomic


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

# Random binary content of varying sizes (0 to 10000 bytes)
binary_content = st.binary(min_size=0, max_size=10000)

# Random string content of varying sizes (0 to 5000 chars)
string_content = st.text(
    alphabet=st.characters(
        whitelist_categories=("L", "N", "P", "Z", "S"),
        blacklist_characters="\x00",
    ),
    min_size=0,
    max_size=5000,
)


# ---------------------------------------------------------------------------
# Property 4.1: Completeness on success
# ---------------------------------------------------------------------------


class TestAtomicWriteCompleteness:
    """After successful write_atomic, the file contains exactly the original content."""

    @given(content=binary_content)
    @settings(max_examples=100, deadline=5000)
    def test_binary_content_roundtrip(self, content: bytes, tmp_path):
        """**Validates: Requirements 7.3**

        For any binary content, after successful write_atomic the file
        contains exactly the original bytes.
        """
        target = str(tmp_path / "artifact.bin")
        write_atomic(target, content)

        with open(target, "rb") as f:
            actual = f.read()

        assert actual == content

    @given(content=string_content)
    @settings(max_examples=100, deadline=5000)
    def test_string_content_roundtrip(self, content: str, tmp_path):
        """**Validates: Requirements 7.3**

        For any string content, after successful write_atomic the file
        contains the UTF-8 encoded original string.
        """
        target = str(tmp_path / "artifact.txt")
        write_atomic(target, content)

        with open(target, "rb") as f:
            actual = f.read()

        assert actual == content.encode("utf-8")


# ---------------------------------------------------------------------------
# Property 4.2: No partial writes on interrupt
# ---------------------------------------------------------------------------


class TestAtomicWriteNoPartialOnInterrupt:
    """If write is interrupted, target is either complete (previous) or absent."""

    @given(content=binary_content)
    @settings(max_examples=50, deadline=5000)
    def test_interrupt_during_os_write_no_preexisting(self, content: bytes, tmp_path):
        """**Validates: Requirements 7.3**

        When os.write raises OSError mid-write (simulating interruption),
        and no previous file exists, the target file must NOT exist.
        """
        assume(len(content) > 0)
        target = str(tmp_path / "artifact.bin")

        original_write = os.write

        def failing_write(fd, data):
            # Write partial data then raise to simulate interruption
            partial_len = max(1, len(data) // 2)
            original_write(fd, data[:partial_len])
            raise OSError("Simulated write interruption")

        with patch("os.write", side_effect=failing_write):
            with pytest.raises(OSError, match="Simulated write interruption"):
                write_atomic(target, content)

        # Target file must not exist (no partial write visible)
        assert not os.path.exists(target)

    @given(content=binary_content, previous=binary_content)
    @settings(max_examples=50, deadline=5000)
    def test_interrupt_during_os_write_with_preexisting(
        self, content: bytes, previous: bytes, tmp_path
    ):
        """**Validates: Requirements 7.3**

        When os.write raises OSError mid-write and a previous file exists,
        the target file must contain the previous complete content.
        """
        assume(len(content) > 0)
        target = str(tmp_path / "artifact.bin")

        # Write the previous content first (successfully)
        write_atomic(target, previous)

        original_write = os.write

        def failing_write(fd, data):
            partial_len = max(1, len(data) // 2)
            original_write(fd, data[:partial_len])
            raise OSError("Simulated write interruption")

        with patch("os.write", side_effect=failing_write):
            with pytest.raises(OSError, match="Simulated write interruption"):
                write_atomic(target, content)

        # Target must still contain the previous complete content
        with open(target, "rb") as f:
            actual = f.read()
        assert actual == previous

    @given(content=binary_content)
    @settings(max_examples=50, deadline=5000)
    def test_interrupt_during_os_replace_no_preexisting(
        self, content: bytes, tmp_path
    ):
        """**Validates: Requirements 7.3**

        When os.replace raises OSError (simulating rename failure),
        and no previous file exists, the target file must NOT exist.
        """
        target = str(tmp_path / "artifact.bin")

        def failing_replace(src, dst):
            raise OSError("Simulated replace interruption")

        with patch("os.replace", side_effect=failing_replace):
            with pytest.raises(OSError, match="Simulated replace interruption"):
                write_atomic(target, content)

        # Target file must not exist
        assert not os.path.exists(target)

    @given(content=binary_content, previous=binary_content)
    @settings(max_examples=50, deadline=5000)
    def test_interrupt_during_os_replace_with_preexisting(
        self, content: bytes, previous: bytes, tmp_path
    ):
        """**Validates: Requirements 7.3**

        When os.replace raises OSError and a previous file exists,
        the target file must contain the previous complete content.
        """
        target = str(tmp_path / "artifact.bin")

        # Write previous content first
        write_atomic(target, previous)

        def failing_replace(src, dst):
            raise OSError("Simulated replace interruption")

        with patch("os.replace", side_effect=failing_replace):
            with pytest.raises(OSError, match="Simulated replace interruption"):
                write_atomic(target, content)

        # Target must still contain the previous content
        with open(target, "rb") as f:
            actual = f.read()
        assert actual == previous


# ---------------------------------------------------------------------------
# Property 4.3: Temp file cleanup after interrupted write
# ---------------------------------------------------------------------------


class TestAtomicWriteTempCleanup:
    """After an interrupted write, no temp files remain in the directory."""

    @given(content=binary_content)
    @settings(max_examples=50, deadline=5000)
    def test_no_temp_files_after_write_interrupt(self, content: bytes, tmp_path):
        """**Validates: Requirements 7.3**

        After os.write raises OSError, no temporary files remain in
        the target directory.
        """
        assume(len(content) > 0)
        target = str(tmp_path / "artifact.bin")

        original_write = os.write

        def failing_write(fd, data):
            partial_len = max(1, len(data) // 2)
            original_write(fd, data[:partial_len])
            raise OSError("Simulated write interruption")

        with patch("os.write", side_effect=failing_write):
            with pytest.raises(OSError):
                write_atomic(target, content)

        # No files should remain in the directory
        remaining = os.listdir(tmp_path)
        assert remaining == [], f"Temp files remain: {remaining}"

    @given(content=binary_content)
    @settings(max_examples=50, deadline=5000)
    def test_no_temp_files_after_replace_interrupt(self, content: bytes, tmp_path):
        """**Validates: Requirements 7.3**

        After os.replace raises OSError, no temporary files remain in
        the target directory.
        """
        target = str(tmp_path / "artifact.bin")

        def failing_replace(src, dst):
            raise OSError("Simulated replace interruption")

        with patch("os.replace", side_effect=failing_replace):
            with pytest.raises(OSError):
                write_atomic(target, content)

        # No files should remain in the directory
        remaining = os.listdir(tmp_path)
        assert remaining == [], f"Temp files remain: {remaining}"

    @given(content=binary_content, previous=binary_content)
    @settings(max_examples=50, deadline=5000)
    def test_no_temp_files_after_interrupt_with_preexisting(
        self, content: bytes, previous: bytes, tmp_path
    ):
        """**Validates: Requirements 7.3**

        After an interrupted write where a previous file exists,
        only the original target file remains (no temp files).
        """
        assume(len(content) > 0)
        target = str(tmp_path / "artifact.bin")

        # Write the previous content first
        write_atomic(target, previous)

        original_write = os.write

        def failing_write(fd, data):
            partial_len = max(1, len(data) // 2)
            original_write(fd, data[:partial_len])
            raise OSError("Simulated write interruption")

        with patch("os.write", side_effect=failing_write):
            with pytest.raises(OSError):
                write_atomic(target, content)

        # Only the original target file should remain
        remaining = os.listdir(tmp_path)
        assert remaining == ["artifact.bin"], f"Unexpected files: {remaining}"
