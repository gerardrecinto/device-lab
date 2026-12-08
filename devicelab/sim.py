"""A deterministic scheduler simulation for a shared device lab. Time is whole minutes.

Rules: a job runs only on a device with its chipset and a high enough OS. When several jobs fit a free
device, "fair" picks the team that has used the least device time, "fifo" picks the oldest. A device that
fails jobs for infrastructure reasons several times in a row is quarantined, then comes back on probation
(one more infrastructure failure quarantines it again). A job that hangs is killed at its lease."""
from dataclasses import dataclass, field

BROKEN_FAIL_MINUTES = 3  # a broken device fails the job this quickly


@dataclass
class Job:
    id: str
    team: str
    chipset: str
    duration: int
    submit: int
    min_os: int = 0
    outcome: str = "pass"  # pass, test_fail, hang
    attempts: int = 0
    avoid: set = field(default_factory=set)
    first_start: int | None = None
    end: int | None = None
    status: str = "pending"  # pending, running, passed, failed, failed_infra


@dataclass
class Device:
    id: str
    chipset: str
    os: int
    broken: tuple | None = None  # (from, until): every job started in this window fails fast
    state: str = "idle"  # idle, busy, quarantined
    job: Job | None = None
    ends: int = 0
    result: str = ""
    started: int = 0
    streak: int = 0
    q_until: int = 0
    quarantines: int = 0
    busy_minutes: int = 0
    quarantined_minutes: int = 0


def percentile(vals, p):
    vals = sorted(vals)
    if not vals:
        return 0
    return vals[min(len(vals) - 1, round(p / 100 * (len(vals) - 1)))]


def run(jobs, devices, horizon, policy="fair", quarantine_after=3, cooldown=60, lease=45, max_attempts=3):
    jobs = [Job(**{**j.__dict__, "avoid": set()}) if isinstance(j, Job) else Job(**j) for j in jobs]
    devices = [Device(**d.__dict__) if isinstance(d, Device) else Device(**d) for d in devices]
    used = {}
    segments, events = [], []

    def fits(job, dev, t):
        return job.status == "pending" and job.submit <= t and job.chipset == dev.chipset and dev.os >= job.min_os

    def alternatives(job, dev):
        return any(d.id != dev.id and d.chipset == job.chipset and d.os >= job.min_os and d.state != "quarantined"
                   and d.id not in job.avoid for d in devices)

    for t in range(horizon):
        for d in devices:
            if d.state == "busy" and d.ends == t:
                j = d.job
                segments.append({"device": d.id, "start": d.started, "end": t, "job": j.id, "team": j.team, "result": d.result})
                d.busy_minutes += t - d.started
                d.state, d.job = "idle", None
                if d.result == "infra_fail":
                    d.streak += 1
                    j.avoid.add(d.id)
                    j.status = "pending" if j.attempts < max_attempts else "failed_infra"
                    j.end = t if j.status == "failed_infra" else None
                    if d.streak >= quarantine_after:
                        d.state, d.q_until = "quarantined", t + cooldown
                        d.quarantines += 1
                        events.append({"t": t, "device": d.id, "event": "quarantined"})
                else:
                    d.streak = 0
                    j.status, j.end = ("passed" if d.result == "pass" else "failed"), t
            if d.state == "quarantined":
                d.quarantined_minutes += 1
                if t >= d.q_until:
                    d.state, d.streak = "idle", quarantine_after - 1
                    events.append({"t": t, "device": d.id, "event": "probation"})
        for d in sorted(devices, key=lambda d: d.id):
            if d.state != "idle":
                continue
            cands = [j for j in jobs if fits(j, d, t) and (d.id not in j.avoid or not alternatives(j, d))]
            if not cands:
                continue
            key = (lambda j: (j.submit, j.id)) if policy == "fifo" else (lambda j: (used.get(j.team, 0), j.submit, j.id))
            j = min(cands, key=key)
            j.attempts += 1
            j.status = "running"
            if j.first_start is None:
                j.first_start = t
            used[j.team] = used.get(j.team, 0) + j.duration
            if d.broken and d.broken[0] <= t < d.broken[1]:
                run_for, d.result = BROKEN_FAIL_MINUTES, "infra_fail"
            elif j.outcome == "hang":
                run_for, d.result = lease, "infra_fail"
            else:
                run_for, d.result = j.duration, j.outcome
            d.state, d.job, d.started, d.ends = "busy", j, t, t + run_for

    waits = {}
    for j in jobs:
        if j.first_start is not None:
            waits.setdefault(j.team, []).append(j.first_start - j.submit)
    return {
        "policy": policy, "horizon": horizon,
        "jobs": {s: sum(1 for j in jobs if j.status == s) for s in ("passed", "failed", "failed_infra", "pending", "running")},
        "waits": {t: {"p50": percentile(w, 50), "p95": percentile(w, 95), "jobs": len(w)} for t, w in sorted(waits.items())},
        "devices": {d.id: {"utilisation": round(d.busy_minutes / horizon, 3), "quarantines": d.quarantines} for d in devices},
        "segments": segments, "events": events,
    }
