"""Three lab situations. Everything is generated from a seed, so the same name gives the same run."""
import random

from .sim import Device, Job

HORIZON = 600


def lab():
    return [
        Device("sm8650-a", "SM8650", 15), Device("sm8650-b", "SM8650", 15), Device("sm8650-c", "SM8650", 14),
        Device("sm8550-a", "SM8550", 14), Device("sm8550-b", "SM8550", 13),
    ]


def _jobs(rng, team, n, start, spread, chipsets=("SM8650", "SM8550"), prefix=""):
    return [Job(f"{prefix}{team}-{i:02d}", team, rng.choice(chipsets), rng.choice([8, 12, 20, 30]),
                start + rng.randrange(0, spread + 1)) for i in range(n)]


def build(name, seed=5):
    rng = random.Random(seed)
    devices = lab()
    if name == "balanced":
        jobs = _jobs(rng, "camera", 18, 0, 200) + _jobs(rng, "modem", 18, 0, 200) + _jobs(rng, "ai", 18, 0, 200)
    elif name == "noisy":
        jobs = _jobs(rng, "ai", 70, 0, 5) + _jobs(rng, "camera", 8, 20, 80) + _jobs(rng, "modem", 8, 20, 80)
    elif name == "flaky":
        devices[1].broken = (60, 240)  # sm8650-b fails everything fast between minute 60 and 240
        jobs = _jobs(rng, "camera", 25, 0, 300) + _jobs(rng, "modem", 25, 0, 300)
        hang = rng.choice(jobs)
        hang.outcome = "hang"
    else:
        raise ValueError(f"unknown scenario {name!r}, choose balanced, noisy or flaky")
    return jobs, devices
