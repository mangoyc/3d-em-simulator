"""Unit tests for the executor module (fail-fast pipeline engine).

Tests the fail-fast pipeline execution engine with mock skill scripts
that simulate success, failure, and timeout scenarios.

Requirements validated: 6.1, 6.2, 6.3, 6.4, 6.5
"""

import importlib.util
import json
import os
import sys
import textwrap
import time
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# Import executor module directly (directory name has hyphen, can't use dotted import)
# ---------------------------------------------------------------------------
_executor_path = Path(__file__).parent.parent / "skills" / "simulation-orchestrator" / "scripts" / "executor.py"
_spec = importlib.util.spec_from_file_location("executor", str(_executor_path))
executor_mod = importlib.util.module_from_spec(_spec)
sys.modules["executor"] = executor_mod  # register so dataclass can resolve __module__
_spec.loader.exec_module(executor_mod)

SkillState = executor_mod.SkillState
SkillStep = executor_mod.SkillStep
SkillStatus = executor_mod.SkillStatus
execute_pipeline = executor_mod.execute_pipeline
_generate_report = executor_mod._generate_report
_log_transition = executor_mod._log_transition
_write_skill_input = executor_mod._write_skill_input
_read_skill_status = executor_mod._read_skill_status
_resolve_skill_script = executor_mod._resolve_skill_script


# ---------------------------------------------------------------------------
# Fixtures: mock skill scripts
# ---------------------------------------------------------------------------


MOCK_SKILL_SUCCESS = textwrap.dedent("""\
    #!/usr/bin/env python3
    \"\"\"Mock skill that always succeeds.\"\"\"
    import json
    import os
    import sys
    import time

    def main():
        input_path = sys.argv[1]
        run_dir = sys.argv[2]

        start = time.perf_counter()
        with open(input_path) as f:
            params = json.load(f)

        # Simulate some work
        time.sleep(0.01)

        elapsed = time.perf_counter() - start
        skill_name = params.get("_skill_name", "mock")

        status = {
            "result": "success",
            "artifacts": [f"{skill_name}_output.dat"],
            "elapsed_s": elapsed,
        }
        status_path = os.path.join(run_dir, f"{skill_name}_status.json")
        with open(status_path, "w") as f:
            json.dump(status, f)

    if __name__ == "__main__":
        main()
""")


MOCK_SKILL_FAILURE = textwrap.dedent("""\
    #!/usr/bin/env python3
    \"\"\"Mock skill that always fails.\"\"\"
    import json
    import os
    import sys
    import time

    def main():
        input_path = sys.argv[1]
        run_dir = sys.argv[2]

        start = time.perf_counter()
        with open(input_path) as f:
            params = json.load(f)

        elapsed = time.perf_counter() - start
        skill_name = params.get("_skill_name", "mock")

        status = {
            "result": "failed",
            "artifacts": [],
            "elapsed_s": elapsed,
            "error": f"Simulated failure in {skill_name}",
        }
        status_path = os.path.join(run_dir, f"{skill_name}_status.json")
        with open(status_path, "w") as f:
            json.dump(status, f)
        sys.exit(1)

    if __name__ == "__main__":
        main()
""")


MOCK_SKILL_TIMEOUT = textwrap.dedent("""\
    #!/usr/bin/env python3
    \"\"\"Mock skill that sleeps longer than timeout.\"\"\"
    import time
    import sys

    if __name__ == "__main__":
        # Sleep long enough to be killed by timeout
        time.sleep(600)
""")


@pytest.fixture
def mock_skills_dir(tmp_path):
    """Create a temporary skill directory structure with mock scripts."""
    skills_root = tmp_path / "skills"

    def create_mock_skill(name: str, script_content: str):
        skill_dir = skills_root / name / "scripts"
        skill_dir.mkdir(parents=True)
        script_path = skill_dir / f"run_{name}.py"
        script_path.write_text(script_content, encoding="utf-8")
        return str(script_path)

    create_mock_skill("geo", MOCK_SKILL_SUCCESS)
    create_mock_skill("mesh", MOCK_SKILL_SUCCESS)
    create_mock_skill("material", MOCK_SKILL_SUCCESS)
    create_mock_skill("fail_skill", MOCK_SKILL_FAILURE)
    create_mock_skill("timeout_skill", MOCK_SKILL_TIMEOUT)

    return skills_root


@pytest.fixture
def run_dir(tmp_path):
    """Create a temporary run directory."""
    rd = tmp_path / "work" / "test_run"
    rd.mkdir(parents=True)
    return str(rd)


# ---------------------------------------------------------------------------
# Tests: SkillState and data models
# ---------------------------------------------------------------------------


class TestSkillState:
    """Tests for SkillState enum."""

    def test_enum_values(self):
        assert SkillState.PENDING.value == "pending"
        assert SkillState.RUNNING.value == "running"
        assert SkillState.COMPLETED.value == "completed"
        assert SkillState.FAILED.value == "failed"


class TestSkillStep:
    """Tests for SkillStep dataclass."""

    def test_default_timeout(self):
        step = SkillStep(skill="geo", params={"type": "box"})
        assert step.timeout_s == 300.0

    def test_custom_timeout(self):
        step = SkillStep(skill="mesh", params={}, timeout_s=60.0)
        assert step.timeout_s == 60.0


class TestSkillStatus:
    """Tests for SkillStatus dataclass."""

    def test_defaults(self):
        status = SkillStatus(skill="geo", state=SkillState.COMPLETED)
        assert status.artifacts == []
        assert status.error is None
        assert status.elapsed_s == 0.0


# ---------------------------------------------------------------------------
# Tests: helper functions
# ---------------------------------------------------------------------------


class TestWriteSkillInput:
    """Tests for _write_skill_input."""

    def test_writes_json_file(self, run_dir):
        params = {"type": "box", "w": 0.03, "h": 0.02, "d": 0.04}
        path = _write_skill_input(run_dir, "geo", params)

        assert os.path.exists(path)
        assert os.path.basename(path) == "input_geo.json"
        with open(path) as f:
            data = json.load(f)
        assert data == params


class TestReadSkillStatus:
    """Tests for _read_skill_status."""

    def test_returns_none_when_missing(self, run_dir):
        result = _read_skill_status(run_dir, "nonexistent")
        assert result is None

    def test_reads_existing_status(self, run_dir):
        status = {"result": "success", "artifacts": ["a.brep"], "elapsed_s": 1.0}
        path = os.path.join(run_dir, "geo_status.json")
        with open(path, "w") as f:
            json.dump(status, f)

        result = _read_skill_status(run_dir, "geo")
        assert result == status


# ---------------------------------------------------------------------------
# Tests: report generation
# ---------------------------------------------------------------------------


class TestGenerateReport:
    """Tests for _generate_report."""

    def test_success_report_format(self):
        statuses = [
            SkillStatus("geo", SkillState.COMPLETED, ["geometry.brep"], elapsed_s=0.5),
            SkillStatus("mesh", SkillState.COMPLETED, ["mesh.msh", "mesh_meta.json"], elapsed_s=2.1),
        ]
        report = _generate_report("box_te101", True, statuses)

        assert "=== Orchestrator Report ===" in report
        assert "Run: box_te101" in report
        assert "Status: SUCCESS" in report
        assert "[geo] completed (0.5s)" in report
        assert "[mesh] completed (2.1s)" in report
        assert "Failure Details" not in report

    def test_failure_report_includes_details(self):
        statuses = [
            SkillStatus("geo", SkillState.COMPLETED, ["geometry.brep"], elapsed_s=0.5),
            SkillStatus("mesh", SkillState.FAILED, [], error="gmsh timeout exceeded 60s", elapsed_s=60.0),
        ]
        report = _generate_report("box_te101", False, statuses)

        assert "Status: FAILED" in report
        assert "--- Failure Details ---" in report
        assert "Skill: mesh" in report
        assert "Error: gmsh timeout exceeded 60s" in report

    def test_empty_pipeline_report(self):
        report = _generate_report("empty_run", True, [])
        assert "Status: SUCCESS" in report
        assert "--- Skill Results ---" in report


# ---------------------------------------------------------------------------
# Tests: state transition logging
# ---------------------------------------------------------------------------


class TestLogTransition:
    """Tests for _log_transition output."""

    def test_prints_transition_to_stdout(self, capsys):
        _log_transition("geo", SkillState.PENDING, SkillState.RUNNING)
        captured = capsys.readouterr()
        assert "geo: pending → running" in captured.out

    def test_prints_completed_transition(self, capsys):
        _log_transition("mesh", SkillState.RUNNING, SkillState.COMPLETED)
        captured = capsys.readouterr()
        assert "mesh: running → completed" in captured.out

    def test_prints_failed_transition(self, capsys):
        _log_transition("solve", SkillState.RUNNING, SkillState.FAILED)
        captured = capsys.readouterr()
        assert "solve: running → failed" in captured.out


# ---------------------------------------------------------------------------
# Tests: execute_pipeline integration with mock scripts
# ---------------------------------------------------------------------------


class TestExecutePipeline:
    """Integration tests for execute_pipeline using mock skill scripts."""

    def _make_steps(self, skill_names):
        """Create steps with _skill_name in params for mock scripts."""
        return [
            SkillStep(skill=name, params={"_skill_name": name})
            for name in skill_names
        ]

    def test_all_skills_succeed(self, mock_skills_dir, tmp_path, monkeypatch):
        """Pipeline with all successful skills returns success."""
        run_dir = str(tmp_path / "run")
        steps = self._make_steps(["geo", "mesh", "material"])

        def mock_resolve(skill):
            p = Path(mock_skills_dir) / skill / "scripts" / f"run_{skill}.py"
            if not p.exists():
                raise FileNotFoundError(f"Skill script not found: {p}")
            return str(p)

        monkeypatch.setattr(executor_mod, "_resolve_skill_script", mock_resolve)

        success, statuses, report = execute_pipeline(
            steps, run_dir, run_id="test_all_succeed"
        )

        assert success is True
        assert len(statuses) == 3
        assert all(s.state == SkillState.COMPLETED for s in statuses)
        assert "SUCCESS" in report

        # Report file written to run_dir
        report_path = os.path.join(run_dir, "orchestrator_report.txt")
        assert os.path.exists(report_path)

    def test_fail_fast_stops_at_failure(self, mock_skills_dir, tmp_path, monkeypatch):
        """Pipeline stops immediately when a skill fails (Req 6.2)."""
        run_dir = str(tmp_path / "run")
        steps = self._make_steps(["geo", "fail_skill", "mesh"])

        def mock_resolve(skill):
            p = Path(mock_skills_dir) / skill / "scripts" / f"run_{skill}.py"
            if not p.exists():
                raise FileNotFoundError(f"Skill script not found: {p}")
            return str(p)

        monkeypatch.setattr(executor_mod, "_resolve_skill_script", mock_resolve)

        success, statuses, report = execute_pipeline(
            steps, run_dir, run_id="test_fail_fast"
        )

        assert success is False
        # Only 2 skills executed (geo + fail_skill), mesh was NOT executed
        assert len(statuses) == 2
        assert statuses[0].state == SkillState.COMPLETED
        assert statuses[1].state == SkillState.FAILED
        assert "FAILED" in report
        assert "Failure Details" in report

    def test_timeout_kills_skill(self, mock_skills_dir, tmp_path, monkeypatch):
        """Skill exceeding timeout is terminated and marked failed (Req 6.5)."""
        run_dir = str(tmp_path / "run")
        # Use a very short timeout for test speed
        steps = [SkillStep(skill="timeout_skill", params={"_skill_name": "timeout_skill"}, timeout_s=0.5)]

        def mock_resolve(skill):
            p = Path(mock_skills_dir) / skill / "scripts" / f"run_{skill}.py"
            if not p.exists():
                raise FileNotFoundError(f"Skill script not found: {p}")
            return str(p)

        monkeypatch.setattr(executor_mod, "_resolve_skill_script", mock_resolve)

        success, statuses, report = execute_pipeline(
            steps, run_dir, run_id="test_timeout"
        )

        assert success is False
        assert len(statuses) == 1
        assert statuses[0].state == SkillState.FAILED
        assert "timeout" in statuses[0].error.lower()

    def test_missing_skill_script_fails(self, tmp_path):
        """Pipeline fails gracefully when skill script doesn't exist."""
        run_dir = str(tmp_path / "run")
        steps = [SkillStep(skill="nonexistent_skill", params={})]

        success, statuses, report = execute_pipeline(
            steps, run_dir, run_id="test_missing"
        )

        assert success is False
        assert len(statuses) == 1
        assert statuses[0].state == SkillState.FAILED
        assert "not found" in statuses[0].error.lower()

    def test_empty_pipeline_succeeds(self, tmp_path):
        """Empty step list results in success."""
        run_dir = str(tmp_path / "run")

        success, statuses, report = execute_pipeline(
            [], run_dir, run_id="test_empty"
        )

        assert success is True
        assert len(statuses) == 0
        assert "SUCCESS" in report

    def test_state_transitions_printed(self, mock_skills_dir, tmp_path, monkeypatch, capsys):
        """State transitions are printed to stdout for each skill (Req 6.1)."""
        run_dir = str(tmp_path / "run")
        steps = self._make_steps(["geo"])

        def mock_resolve(skill):
            p = Path(mock_skills_dir) / skill / "scripts" / f"run_{skill}.py"
            if not p.exists():
                raise FileNotFoundError(f"Skill script not found: {p}")
            return str(p)

        monkeypatch.setattr(executor_mod, "_resolve_skill_script", mock_resolve)

        execute_pipeline(steps, run_dir, run_id="test_transitions")

        captured = capsys.readouterr()
        assert "geo: pending → running" in captured.out
        assert "geo: running → completed" in captured.out

    def test_report_written_to_run_dir(self, mock_skills_dir, tmp_path, monkeypatch):
        """orchestrator_report.txt is written to run_dir (Req 6.4)."""
        run_dir = str(tmp_path / "run")
        steps = self._make_steps(["geo"])

        def mock_resolve(skill):
            p = Path(mock_skills_dir) / skill / "scripts" / f"run_{skill}.py"
            if not p.exists():
                raise FileNotFoundError(f"Skill script not found: {p}")
            return str(p)

        monkeypatch.setattr(executor_mod, "_resolve_skill_script", mock_resolve)

        success, statuses, report = execute_pipeline(
            steps, run_dir, run_id="test_report"
        )

        report_path = os.path.join(run_dir, "orchestrator_report.txt")
        assert os.path.exists(report_path)
        with open(report_path, "r", encoding="utf-8") as f:
            content = f.read()
        assert content == report

    def test_fail_fast_no_subsequent_skills_executed(self, mock_skills_dir, tmp_path, monkeypatch):
        """When skill N fails, no skill at position > N is invoked (Req 6.2)."""
        run_dir = str(tmp_path / "run")
        # fail_skill at position 1, geo and mesh should NOT execute after it
        steps = self._make_steps(["fail_skill", "geo", "mesh"])

        def mock_resolve(skill):
            p = Path(mock_skills_dir) / skill / "scripts" / f"run_{skill}.py"
            if not p.exists():
                raise FileNotFoundError(f"Skill script not found: {p}")
            return str(p)

        monkeypatch.setattr(executor_mod, "_resolve_skill_script", mock_resolve)

        success, statuses, report = execute_pipeline(
            steps, run_dir, run_id="test_no_subsequent"
        )

        assert success is False
        # Only 1 skill was executed (fail_skill)
        assert len(statuses) == 1
        assert statuses[0].skill == "fail_skill"
        assert statuses[0].state == SkillState.FAILED

        # Verify geo and mesh input files were NOT created
        assert not os.path.exists(os.path.join(run_dir, "input_geo.json"))
        assert not os.path.exists(os.path.join(run_dir, "input_mesh.json"))
