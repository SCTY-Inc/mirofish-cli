"""Single-platform runs must use the script that writes the action log."""

import json

import pytest

from app.services import simulation_runner
from app.services.simulation_runner import SimulationRunner


class _Launched(Exception):
    """Raised in place of spawning the simulation subprocess."""


@pytest.mark.parametrize(
    "platform, expected_flag",
    [("twitter", "--twitter-only"), ("reddit", "--reddit-only"), ("parallel", None)],
)
def test_every_platform_runs_the_action_logging_script(tmp_path, monkeypatch, platform, expected_flag):
    sim_id = "sim_test"
    sim_dir = tmp_path / sim_id
    sim_dir.mkdir()
    (sim_dir / "simulation_config.json").write_text(
        json.dumps({"time_config": {"total_simulation_hours": 2, "minutes_per_round": 60}})
    )
    monkeypatch.setattr(SimulationRunner, "RUN_STATE_DIR", str(tmp_path))

    captured = {}

    def fake_popen(cmd, **kwargs):
        captured["cmd"] = cmd
        raise _Launched()

    monkeypatch.setattr(simulation_runner.subprocess, "Popen", fake_popen)

    with pytest.raises(_Launched):
        SimulationRunner.start_simulation(simulation_id=sim_id, platform=platform)

    cmd = captured["cmd"]
    # run_parallel_simulation.py is the only script that writes <platform>/actions.jsonl,
    # which the monitor needs to count actions and to see simulation_end.
    assert cmd[1].endswith("run_parallel_simulation.py")
    only_flags = [arg for arg in cmd if arg.endswith("-only")]
    assert only_flags == ([expected_flag] if expected_flag else [])
