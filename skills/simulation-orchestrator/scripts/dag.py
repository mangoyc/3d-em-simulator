"""DAG validation and topological sort for skill dependency graphs.

Provides cycle detection and topological ordering of skill execution order
based on declared dependencies between skills.

The standard simulation DAG:
    geo → mesh → discretize → solve → post → verify
    material → discretize
"""

from __future__ import annotations

from typing import Dict, List, Tuple

# Node coloring for DFS-based cycle detection
_WHITE = 0  # unvisited
_GRAY = 1   # in current DFS path (on recursion stack)
_BLACK = 2  # fully processed


def validate_dag(dependencies: Dict[str, List[str]]) -> Tuple[bool, List[str]]:
    """Validate that a dependency graph is a valid DAG (no cycles).

    Args:
        dependencies: Dict mapping skill names to their dependency lists.
            Example: {"discretize": ["mesh", "material"], "mesh": ["geo"]}
            A skill with no dependencies can map to an empty list or be omitted.

    Returns:
        Tuple of (is_valid, cycle_skills):
            - (True, []) if the graph is a valid DAG
            - (False, cycle_skills) if a cycle is detected, where cycle_skills
              is the list of skill names forming the cycle
    """
    # Collect all nodes (skills mentioned as keys or in dependency lists)
    all_nodes: set[str] = set(dependencies.keys())
    for deps in dependencies.values():
        all_nodes.update(deps)

    # Build adjacency list: edge from dependency → dependent
    # For cycle detection, we traverse the graph in dependency direction:
    # an edge A → B means "A depends on B", so we look for back-edges
    # in the DFS traversal of the "depends-on" graph.
    # Actually, for cycle detection we traverse edges as given:
    # node → its dependencies. A cycle means A depends on B depends on ... depends on A.
    color: Dict[str, int] = {node: _WHITE for node in all_nodes}
    parent: Dict[str, str | None] = {node: None for node in all_nodes}
    cycle_path: List[str] = []

    def _dfs(node: str) -> bool:
        """DFS visit. Returns True if a cycle is found."""
        color[node] = _GRAY

        for neighbor in dependencies.get(node, []):
            if neighbor not in color:
                # Neighbor is not in the graph as a key, treat as leaf
                color[neighbor] = _BLACK
                continue

            if color[neighbor] == _GRAY:
                # Back edge found — cycle detected
                # Reconstruct cycle path
                cycle_path.append(neighbor)
                cycle_path.append(node)
                current = node
                while current != neighbor:
                    current = parent[current]
                    if current is None:
                        break
                    cycle_path.append(current)
                # Clean up: keep only the cycle
                _extract_cycle(node, neighbor, parent, cycle_path)
                return True

            if color[neighbor] == _WHITE:
                parent[neighbor] = node
                if _dfs(neighbor):
                    return True

        color[node] = _BLACK
        return False

    for node in all_nodes:
        if color[node] == _WHITE:
            if _dfs(node):
                return (False, cycle_path)

    return (True, [])


def _extract_cycle(
    current: str, target: str, parent: Dict[str, str | None], cycle_path: List[str]
) -> None:
    """Extract the cycle path from DFS parent pointers.

    Modifies cycle_path in place to contain only the nodes forming the cycle.
    """
    # Clear and rebuild: trace from current back to target via parent pointers
    cycle_path.clear()
    path = [current]
    node = current
    while node != target:
        node = parent[node]
        if node is None:
            # Fallback: shouldn't happen in a valid cycle detection
            break
        path.append(node)
    # The cycle is target → ... → current → target (via dependency)
    # Include target at the end to show the cycle closes
    cycle_path.extend(path)


def topological_sort(dependencies: Dict[str, List[str]]) -> List[str]:
    """Compute a valid topological order for skill execution.

    Returns skills ordered such that all dependencies come before dependents.
    Uses Kahn's algorithm (BFS with in-degree tracking).

    Args:
        dependencies: Dict mapping skill names to their dependency lists.
            Example: {"discretize": ["mesh", "material"], "mesh": ["geo"]}

    Returns:
        List of skill names in valid execution order (dependencies first).

    Raises:
        ValueError: If the dependency graph contains a cycle, with a message
            indicating which skills form the cycle.
    """
    # Collect all nodes
    all_nodes: set[str] = set(dependencies.keys())
    for deps in dependencies.values():
        all_nodes.update(deps)

    # Build adjacency list and compute in-degrees
    # Edge direction: dependency → dependent (if B depends on A, edge A→B)
    # This means "A must come before B"
    adj: Dict[str, List[str]] = {node: [] for node in all_nodes}
    in_degree: Dict[str, int] = {node: 0 for node in all_nodes}

    for node, deps in dependencies.items():
        for dep in deps:
            # dep must come before node
            adj.setdefault(dep, []).append(node)
            in_degree[node] = in_degree.get(node, 0) + 1

    # Kahn's algorithm
    # Start with nodes that have no dependencies (in-degree 0)
    queue: List[str] = sorted(
        [node for node, degree in in_degree.items() if degree == 0]
    )
    result: List[str] = []

    while queue:
        # Pick the first node (sorted for deterministic output)
        node = queue.pop(0)
        result.append(node)

        for neighbor in sorted(adj.get(node, [])):
            in_degree[neighbor] -= 1
            if in_degree[neighbor] == 0:
                queue.append(neighbor)
        # Keep queue sorted for deterministic ordering
        queue.sort()

    if len(result) != len(all_nodes):
        # Some nodes have remaining in-degree > 0 — cycle exists
        # Find the cycle nodes
        is_valid, cycle_skills = validate_dag(dependencies)
        if not is_valid:
            raise ValueError(
                f"Dependency graph contains a cycle: {cycle_skills}"
            )
        else:
            # Shouldn't reach here, but handle gracefully
            remaining = all_nodes - set(result)
            raise ValueError(
                f"Dependency graph contains a cycle involving: {sorted(remaining)}"
            )

    return result
