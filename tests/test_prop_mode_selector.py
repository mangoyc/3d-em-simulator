"""Property 3: Mode Selector Resolution

Uses Hypothesis to generate random mode lists and selectors, verifying that
resolve_mode() correctly resolves valid selectors or reports descriptive errors.

**Validates: Requirements 6.3, 6.4**
"""

import importlib.util
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Import data_loader via importlib (hyphenated directory workaround)
# ---------------------------------------------------------------------------

_SCRIPTS_DIR = (
    Path(__file__).resolve().parents[1]
    / "skills"
    / "interactive-visualization"
    / "scripts"
)

_spec = importlib.util.spec_from_file_location("data_loader", _SCRIPTS_DIR / "data_loader.py")
_data_loader = importlib.util.module_from_spec(_spec)
sys.modules["data_loader"] = _data_loader
_spec.loader.exec_module(_data_loader)

DataLoader = _data_loader.DataLoader
ModeInfo = _data_loader.ModeInfo
VisualizationError = _data_loader.VisualizationError

# ---------------------------------------------------------------------------

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st


# ---------------------------------------------------------------------------
# Strategies
# ---------------------------------------------------------------------------

MODE_PREFIXES = ["TE", "TM", "TEM"]


@st.composite
def mode_label_strategy(draw):
    """Generate a realistic mode label string like 'TE101' or 'TM210'."""
    prefix = draw(st.sampled_from(MODE_PREFIXES))
    digits = draw(st.text(alphabet="0123456789", min_size=2, max_size=4))
    return f"{prefix}{digits}"


@st.composite
def mode_info_strategy(draw, index: int, label: str):
    """Generate a ModeInfo with a fixed index and label."""
    frequency = draw(
        st.floats(min_value=1e6, max_value=100e9, allow_nan=False, allow_infinity=False)
    )
    q_total = draw(
        st.one_of(
            st.none(),
            st.floats(min_value=1.0, max_value=1e6, allow_nan=False, allow_infinity=False),
        )
    )
    q_conductor = draw(
        st.one_of(
            st.none(),
            st.floats(min_value=1.0, max_value=1e6, allow_nan=False, allow_infinity=False),
        )
    )
    q_dielectric = draw(
        st.one_of(
            st.none(),
            st.floats(min_value=1.0, max_value=1e6, allow_nan=False, allow_infinity=False),
        )
    )
    return ModeInfo(
        index=index,
        label=label,
        frequency_hz=frequency,
        q_total=q_total,
        q_conductor=q_conductor,
        q_dielectric=q_dielectric,
        eigenvector=None,
    )


@st.composite
def modes_list_strategy(draw):
    """Generate a non-empty list of ModeInfo with unique labels (1-20 modes)."""
    n = draw(st.integers(min_value=1, max_value=20))
    labels = draw(st.lists(mode_label_strategy(), min_size=n, max_size=n, unique=True))
    modes = []
    for i, label in enumerate(labels):
        mode = draw(mode_info_strategy(index=i, label=label))
        modes.append(mode)
    return modes


# ---------------------------------------------------------------------------
# DataLoader instance (run_dir is not used by resolve_mode)
# ---------------------------------------------------------------------------


def _loader() -> DataLoader:
    """Create a DataLoader instance; run_dir is irrelevant for resolve_mode."""
    return DataLoader(run_dir=".")


# ---------------------------------------------------------------------------
# Property tests
# ---------------------------------------------------------------------------


class TestModeSelectorResolutionProperty:
    """Property 3: Mode Selector Resolution

    For any valid modes list and mode selector, the resolver SHALL return
    the correct mode if it exists, or report a descriptive error if the
    label is not found or the index is out of range.

    **Validates: Requirements 6.3, 6.4**
    """

    @given(modes=modes_list_strategy())
    @settings(max_examples=200)
    def test_none_selector_returns_zero(self, modes):
        """When selector is None, resolve_mode returns 0 (first mode)."""
        loader = _loader()
        result = loader.resolve_mode(modes, None)
        assert result == 0

    @given(modes=modes_list_strategy(), data=st.data())
    @settings(max_examples=200)
    def test_valid_int_index_returns_that_index(self, modes, data):
        """When selector is a valid int index, resolve_mode returns that index."""
        loader = _loader()
        valid_index = data.draw(st.integers(min_value=0, max_value=len(modes) - 1))
        result = loader.resolve_mode(modes, valid_index)
        assert result == valid_index

    @given(modes=modes_list_strategy(), data=st.data())
    @settings(max_examples=200)
    def test_invalid_int_negative_raises_error(self, modes, data):
        """Negative int selector raises VisualizationError('mode index out of range')."""
        loader = _loader()
        invalid_index = data.draw(st.integers(max_value=-1))
        with pytest.raises(VisualizationError, match="mode index out of range"):
            loader.resolve_mode(modes, invalid_index)

    @given(modes=modes_list_strategy(), data=st.data())
    @settings(max_examples=200)
    def test_invalid_int_too_large_raises_error(self, modes, data):
        """Int >= len(modes) raises VisualizationError('mode index out of range')."""
        loader = _loader()
        invalid_index = data.draw(
            st.integers(min_value=len(modes), max_value=len(modes) + 1000)
        )
        with pytest.raises(VisualizationError, match="mode index out of range"):
            loader.resolve_mode(modes, invalid_index)

    @given(modes=modes_list_strategy(), data=st.data())
    @settings(max_examples=200)
    def test_valid_label_returns_correct_index(self, modes, data):
        """Valid label string returns the correct matching index."""
        loader = _loader()
        chosen_index = data.draw(st.integers(min_value=0, max_value=len(modes) - 1))
        chosen_label = modes[chosen_index].label
        result = loader.resolve_mode(modes, chosen_label)
        assert result == chosen_index

    @given(modes=modes_list_strategy(), data=st.data())
    @settings(max_examples=200)
    def test_invalid_label_raises_error(self, modes, data):
        """Non-matching label string raises VisualizationError('mode not found: <label>')."""
        loader = _loader()
        existing_labels = {m.label for m in modes}
        # Generate a label that is NOT in the existing labels
        invalid_label = data.draw(
            mode_label_strategy().filter(lambda lbl: lbl not in existing_labels)
        )
        with pytest.raises(VisualizationError, match=f"mode not found: {invalid_label}"):
            loader.resolve_mode(modes, invalid_label)
