import argparse
import json
import sys

from . import scenarios, sim


def main(argv=None):
    p = argparse.ArgumentParser(prog="devicelab", description="Simulate scheduling on a shared device lab")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("simulate")
    s.add_argument("scenario", help="balanced, noisy or flaky")
    s.add_argument("--policy", choices=("fair", "fifo"), default="fair")
    s.add_argument("--json", action="store_true")
    args = p.parse_args(argv)
    try:
        jobs, devices = scenarios.build(args.scenario)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    r = sim.run(jobs, devices, scenarios.HORIZON, args.policy)
    if args.json:
        print(json.dumps(r))
        return 0
    print(f"{args.scenario} with {args.policy}: " + ", ".join(f"{k}={v}" for k, v in r["jobs"].items() if v))
    print(f"{'team':<8}{'jobs':>5}{'wait p50':>10}{'wait p95':>10}")
    for team, w in r["waits"].items():
        print(f"{team:<8}{w['jobs']:>5}{w['p50']:>9}m{w['p95']:>9}m")
    for dev, d in r["devices"].items():
        print(f"{dev:<10} utilisation {d['utilisation']:.0%}  quarantines {d['quarantines']}")
    for e in r["events"]:
        print(f"minute {e['t']}: {e['device']} {e['event']}")
    return 0
