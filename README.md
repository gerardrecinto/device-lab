# device-lab

**Live site: [https://gerardrecinto.github.io/device-lab/](https://gerardrecinto.github.io/device-lab/)**

Schedule test jobs onto a shared lab of phones and dev boards. It matches jobs to devices by chipset and OS, shares devices fairly between teams, quarantines devices that keep failing for infrastructure reasons, retries on a different device, and kills hung jobs at a lease. A deterministic simulation, Python 3 standard library only.

```
python3 -m devicelab simulate noisy --policy fifo
python3 -m devicelab simulate noisy --policy fair
python3 -m devicelab simulate flaky
```

One team floods the lab with 70 jobs while two others submit 8 each. Wait time in minutes, median:

| Team | FIFO | Fair share |
|---|---|---|
| ai (the flood) | 118 | 186 |
| camera | 193 | 5 |
| modem | 262 | 8 |

The flooding team waits longer, and everyone else waits far less. That is the trade.

## Rules

| Rule | Behavior |
|---|---|
| Match | Same chipset, device OS at least the job's minimum |
| Pick (fair) | Of the jobs that fit a free device, the team that has used the least device time goes first, then oldest |
| Pick (fifo) | Oldest first |
| Infra failure | Counts against the device. A test failure does not, and is not retried |
| Quarantine | After 3 infra failures in a row the device is pulled for 60 minutes |
| Probation | It returns with one strike left: the next infra failure quarantines it again |
| Retry | Up to 3 attempts, preferring a different device |
| Lease | A job that hangs is killed after 45 minutes and counted as an infra failure |

Scenarios: `balanced`, `noisy`, and `flaky` (one device fails everything between minute 60 and 240, and one job hangs). Thresholds are arguments of `sim.run`.

## Decisions

- **Fair by device-minutes used, not by job count.** A team with long jobs would otherwise take most of the lab. The cost is that usage is counted when a job is assigned, so a long job slightly front-loads a team's bill.
- **Test failures never touch device health.** Otherwise a bad commit would quarantine good devices and take the lab down with it. The cost is that a device that is genuinely broken in a way that looks like a test failure stays in rotation.
- **Quarantine, then probation with one strike.** A broken device costs a retry each time, and a fixed one should rejoin without a human. The cost is one more wasted job per probation.
- **Retry on a different device, but only if one exists.** With one device of a chipset the job runs there rather than waiting forever.
- **Simulation first.** The scheduler is pure logic on a clock, so every rule has a test and a replay. It does not talk to real devices.

## Verified

`python3 -m pytest tests` (13 tests): matching, one job per device at a time, conservation of jobs, fair against fifo, determinism, quarantine and probation, retries and caps, test failures, lease kill, utilisation bounds, CLI. CI runs them.

Not verified: it has not scheduled real devices, and the jobs, devices and chipset names are invented.

Contributing: see [CONTRIBUTING.md](CONTRIBUTING.md). Good first issues are labelled.

MIT licensed.
