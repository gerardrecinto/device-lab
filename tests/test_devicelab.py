import pytest

from devicelab import cli, scenarios, sim
from devicelab.sim import Device, Job


def run(jobs, devices, horizon=300, **kw):
    return sim.run(jobs, devices, horizon, **kw)


def test_job_runs_only_on_matching_chipset_and_os():
    r = run([Job("j1", "t", "SM8650", 5, 0, min_os=15), Job("j2", "t", "SM8550", 5, 0)],
            [Device("a", "SM8650", 14), Device("b", "SM8550", 14)])
    assert r["jobs"]["pending"] == 1            # j1 needs OS 15 and only a (OS 14) has the chipset
    assert [s["device"] for s in r["segments"]] == ["b"]


def test_conservation_every_job_ends_in_one_state():
    jobs, devices = scenarios.build("flaky")
    r = run(jobs, devices, scenarios.HORIZON)
    assert sum(r["jobs"].values()) == len(jobs)
    assert r["jobs"]["pending"] == 0 and r["jobs"]["running"] == 0


def test_a_device_runs_one_job_at_a_time():
    jobs, devices = scenarios.build("noisy")
    r = run(jobs, devices, scenarios.HORIZON)
    by_dev = {}
    for s in r["segments"]:
        by_dev.setdefault(s["device"], []).append((s["start"], s["end"]))
    for segs in by_dev.values():
        segs.sort()
        assert all(a[1] <= b[0] for a, b in zip(segs, segs[1:]))


def test_fair_policy_serves_quiet_teams_sooner_than_fifo():
    jobs, devices = scenarios.build("noisy")
    fifo = run(jobs, devices, scenarios.HORIZON, policy="fifo")["waits"]
    fair = run(jobs, devices, scenarios.HORIZON, policy="fair")["waits"]
    for team in ("camera", "modem"):
        assert fair[team]["p50"] * 5 < fifo[team]["p50"]
    assert fair["ai"]["p95"] >= fifo["ai"]["p95"]  # the noisy team pays for it


def test_same_input_gives_same_output():
    a = run(*scenarios.build("flaky"), horizon=scenarios.HORIZON)
    b = run(*scenarios.build("flaky"), horizon=scenarios.HORIZON)
    assert a == b


def test_device_is_quarantined_after_consecutive_infra_failures_and_stops_getting_work():
    devices = [Device("bad", "X", 1, broken=(0, 1000)), Device("ok", "X", 1)]
    jobs = [Job(f"j{i}", "t", "X", 10, 0) for i in range(12)]
    r = run(jobs, devices, 200, quarantine_after=3, cooldown=60)
    q = [e for e in r["events"] if e["event"] == "quarantined" and e["device"] == "bad"]
    assert q, "bad device should be quarantined"
    t0 = q[0]["t"]
    during = [s for s in r["segments"] if s["device"] == "bad" and t0 <= s["start"] < t0 + 60]
    assert during == []


def test_probation_means_one_more_failure_quarantines_again():
    devices = [Device("bad", "X", 1, broken=(0, 1000)), Device("ok", "X", 1)]
    jobs = [Job(f"j{i}", "t", "X", 10, 0) for i in range(40)]
    r = run(jobs, devices, 400, quarantine_after=3, cooldown=30)
    ev = [(e["event"]) for e in r["events"] if e["device"] == "bad"]
    assert ev[:4] == ["quarantined", "probation", "quarantined", "probation"]
    first_q, probation = [e["t"] for e in r["events"] if e["device"] == "bad"][:2]
    starts = [s for s in r["segments"] if s["device"] == "bad" and s["start"] >= probation]
    assert starts and starts[0]["result"] == "infra_fail"


def test_infra_failure_retries_on_another_device_and_passes():
    devices = [Device("bad", "X", 1, broken=(0, 1000)), Device("ok", "X", 1)]
    r = run([Job("j", "t", "X", 10, 0)], devices, 100)
    assert r["jobs"]["passed"] == 1
    assert r["segments"][-1]["device"] == "ok" and r["segments"][-1]["result"] == "pass"


def test_attempts_are_capped():
    r = run([Job("j", "t", "X", 10, 0)], [Device("only", "X", 1, broken=(0, 1000))], 200, max_attempts=3)
    assert r["jobs"]["failed_infra"] == 1
    assert len([s for s in r["segments"] if s["job"] == "j"]) == 3


def test_test_failure_is_not_retried_and_does_not_hurt_the_device():
    d = Device("a", "X", 1)
    r = run([Job(f"j{i}", "t", "X", 5, 0, outcome="test_fail") for i in range(5)], [d], 100)
    assert r["jobs"]["failed"] == 5 and r["events"] == []
    assert len(r["segments"]) == 5


def test_hung_job_is_killed_at_the_lease():
    r = run([Job("j", "t", "X", 500, 0, outcome="hang")], [Device("a", "X", 1), Device("b", "X", 1)], 200, lease=45)
    first = r["segments"][0]
    assert first["end"] - first["start"] == 45 and first["result"] == "infra_fail"


def test_utilisation_is_between_zero_and_one():
    r = run(*scenarios.build("balanced"), horizon=scenarios.HORIZON)
    assert all(0 <= d["utilisation"] <= 1 for d in r["devices"].values())


def test_cli_and_unknown_scenario(capsys):
    assert cli.main(["simulate", "noisy", "--policy", "fifo"]) == 0
    assert "noisy with fifo" in capsys.readouterr().out
    assert cli.main(["simulate", "nope"]) == 2
    assert "unknown scenario" in capsys.readouterr().err
