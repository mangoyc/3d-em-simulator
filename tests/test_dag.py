"""Unit tests for skills/simulation-orchestrator/scripts/dag.py module.

Tests DAG validation (cycle detection) and topological sort for skill
dependency graphs.
"""

import importlib.util
import sys
from pathlib import Path

import pytest

# Load dag module from hyphenated directory path
_dag_path = (
    Path(__file__).resolve().parent.parent
    / "skills"
    / "simulation-orchestrator"
    / "scripts"
    / "dag.py"
)
_spec = importlib.util.spec_from_file_location("dag", _dag_path)
_dag = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_dag)

validate_dag = _dag.validate_dag
topological_sort = _dag.topological_sort


class TestValidateDag:
    """Tests for validate_dag cycle detection."""

    def test_linear_chain_no_cycle(self):
        """A simple linear chain geo→mesh→discretize has no cycle."""
        deps = {
            "mesh": ["geo"],
            "discretize": ["mesh"],
        }
        is_valid, cycle = validate_dag(deps)
        assert is_valid is True
        assert cycle == []

    def test_diamond_no_cycle(self):
        """A diamond graph A→B, A→C, B→D, C→D has no cycle."""
        deps = {
            "B": ["A"],
            "C": ["A"],
            "D": ["B", "C"],
        }
        is_valid, cycle = validate_dag(deps)
        assert is_valid is True
        assert cycle == []

    def test_simple_cycle_detected(self):
        """A simple cycle A→B→A is detected."""
        deps = {
            "A": ["B"],
            "B": ["A"],
        }
        is_valid, cycle = validate_dag(deps)
        assert is_valid is False
        assert len(cycle) > 0
        # Both A and B must be in the cycle
        assert "A" in cycle
        assert "B" in cycle

    def test_self_loop_detected(self):
        """A self-loop A→A is detected."""
        deps = {
            "A": ["A"],
        }
        is_valid, cycle = validate_dag(deps)
        assert is_valid is False
        assert "A" in cycle

    def test_standard_simulation_dag_no_cycle(self):
        """The standard simulation DAG has no cycle.

        geo → mesh → discretize → solve → post → verify
        material → discretize
        """
        deps = {
            "mesh": ["geo"],
            "discretize": ["mesh", "material"],
            "solve": ["discretize"],
            "post": ["solve"],
            "verify": ["post"],
        }
        is_valid, cycle = validate_dag(deps)
        assert is_valid is True
        assert cycle == []

    def test_empty_graph_is_valid(self):
        """An empty dependency graph is a valid DAG."""
        deps = {}
        is_valid, cycle = validate_dag(deps)
        assert is_valid is True
        assert cycle == []

    def test_single_node_no_deps_is_valid(self):
        """A single node with no dependencies is a valid DAG."""
        deps = {"geo": []}
        is_valid, cycle = validate_dag(deps)
        assert is_valid is True
        assert cycle == []

    def test_three_node_cycle_detected(self):
        """A three-node cycle A→B→C→A is detected."""
        deps = {
            "A": ["B"],
            "B": ["C"],
            "C": ["A"],
        }
        is_valid, cycle = validate_dag(deps)
        assert is_valid is False
        assert len(cycle) > 0
        # All three nodes participate in the cycle
        cycle_set = set(cycle)
        assert "A" in cycle_set
        assert "B" in cycle_set
        assert "C" in cycle_set


class TestTopologicalSort:
    """Tests for topological_sort execution order."""

    def test_linear_chain_order(self):
        """Linear chain produces correct order: geo before mesh before discretize."""
        deps = {
            "mesh": ["geo"],
            "discretize": ["mesh"],
        }
        order = topological_sort(deps)
        assert order.index("geo") < order.index("mesh")
        assert order.index("mesh") < order.index("discretize")

    def test_diamond_order(self):
        """Diamond: A before B and C, both B and C before D."""
        deps = {
            "B": ["A"],
            "C": ["A"],
            "D": ["B", "C"],
        }
        order = topological_sort(deps)
        assert order.index("A") < order.index("B")
        assert order.index("A") < order.index("C")
        assert order.index("B") < order.index("D")
        assert order.index("C") < order.index("D")

    def test_standard_simulation_dag_order(self):
        """Standard simulation DAG produces valid execution order.

        geo → mesh → discretize → solve → post → verify
        material → discretize
        """
        deps = {
            "mesh": ["geo"],
            "discretize": ["mesh", "material"],
            "solve": ["discretize"],
            "post": ["solve"],
            "verify": ["post"],
        }
        order = topological_sort(deps)

        # geo and material have no deps, they come first
        assert order.index("geo") < order.index("mesh")
        assert order.index("mesh") < order.index("discretize")
        assert order.index("material") < order.index("discretize")
        assert order.index("discretize") < order.index("solve")
        assert order.index("solve") < order.index("post")
        assert order.index("post") < order.index("verify")

    def test_cycle_raises_value_error(self):
        """topological_sort raises ValueError when a cycle exists."""
        deps = {
            "A": ["B"],
            "B": ["A"],
        }
        with pytest.raises(ValueError, match="cycle"):
            topological_sort(deps)

    def test_self_loop_raises_value_error(self):
        """topological_sort raises ValueError for a self-loop."""
        deps = {
            "A": ["A"],
        }
        with pytest.raises(ValueError, match="cycle"):
            topological_sort(deps)

    def test_empty_graph_returns_empty(self):
        """An empty graph produces an empty order."""
        deps = {}
        order = topological_sort(deps)
        assert order == []

    def test_single_node_returns_single(self):
        """Single node with no deps returns that node."""
        deps = {"geo": []}
        order = topological_sort(deps)
        assert order == ["geo"]

    def test_all_nodes_present_in_result(self):
        """All nodes (both keys and values) appear in the result."""
        deps = {
            "mesh": ["geo"],
            "discretize": ["mesh", "material"],
        }
        order = topological_sort(deps)
        assert set(order) == {"geo", "mesh", "material", "discretize"}

    def test_independent_nodes_all_included(self):
        """Multiple independent nodes (no edges) are all included."""
        deps = {
            "A": [],
            "B": [],
            "C": [],
        }
        order = topological_sort(deps)
        assert set(order) == {"A", "B", "C"}
