"""Command-line interface.

``python3 -m aeolian_shield demo|serve|export|policy|weather``
The demo runs baseline vs what-if vs policy-DSL-driven scenario and
shows the third-party weather adapter (offline fallback, no network
dependency).  ``policy validate <file>`` checks DSL source with
line/column feedback; ``weather`` prints the Open-Meteo snapshot.
"""
from __future__ import annotations

import argparse
import json
import sys

from .config import AppConfig
from .services import AeolianShieldFacade

_TABLE_KEYS = [
    ("evacuation_time_ticks", "Evacuation time (ticks)"),
    ("evacuated", "Evacuated"),
    ("unassigned", "Unassigned at end"),
    ("allocation_unassigned", "No shelter place (to ferry)"),
    ("sheltered", "Sheltered"),
    ("ferried", "Ferried off island"),
    ("vulnerable_coverage", "Vulnerable coverage"),
    ("evacuation_rate", "Evacuation rate"),
]


def _print_comparison(comparison):
    scenarios = comparison["scenarios"]
    header = f"{'Metric':<34}" + "".join(
        f"{s['scenario_name'][:28]:>30}" for s in scenarios)
    print(header)
    print("-" * len(header))
    for key, label in _TABLE_KEYS:
        row = f"{label:<34}"
        for entry in scenarios:
            row += f"{str(entry['metrics'].get(key)):>30}"
        print(row)
    for entry in scenarios:
        print(f"\n{entry['scenario_name']}: shelter loads "
              f"{entry['shelter_loads']}")
        print(f"  bottlenecks: "
              f"{[(b['route_id'], b['max_congestion']) for b in entry['bottleneck_routes']]}")


def run_demo(facade=None) -> dict:
    """Seed, run baseline + one what-if (extra ferry), print comparison."""
    facade = facade or AeolianShieldFacade()
    print(AppConfig.get_instance().synthetic_label)
    baseline = facade.create_scenario(
        "Baseline ash-fall", hazard_kind="ash_fall",
        sector_zone_ids=["summit", "north-coast", "east-village"],
        start_tick=0, peak_tick=12, max_intensity=0.8)
    facade.validate(baseline.id)
    variant = facade.add_ferry(baseline.id, capacity=200)
    facade.validate(variant.id)
    comparison = facade.compare_scenarios([baseline.id, variant.id])
    print("\nWhat-if comparison: baseline vs +200 ferry capacity/tick\n")
    _print_comparison(comparison)
    alerts = facade.list_alerts(baseline.id)
    print(f"\nSimulated alerts (baseline): {len(alerts)}")
    for alert in alerts:
        print(f"  [tick {alert.tick}] {alert.level.value}: {alert.message}")

    # Policy DSL demo: same scenario, behaviour from a stored policy.
    policy = facade.seed_demo_policy()
    driven = facade.create_scenario(
        "Policy-driven (ash_response)", hazard_kind="ash_fall",
        sector_zone_ids=["summit", "north-coast", "east-village"],
        start_tick=0, peak_tick=12, max_intensity=0.8)
    facade.attach_policy(driven.id, policy["id"])
    facade.validate(driven.id)
    result = facade.run_simulation(driven.id)
    print(f"\nPolicy DSL demo: '{result.metrics['policy_name']}' fired "
          f"{result.metrics['policy_firing_count']} rules; evacuation "
          f"{result.metrics['evacuation_time_ticks']} ticks "
          f"(baseline 15), west-hall load "
          f"{result.metrics['shelter_loads'].get('west-hall', 0)}.")
    for firing in result.policy_firings:
        actions = ", ".join(
            f"{a['kind']} {a['target'] or a['value'] or ''}".strip()
            for a in firing["actions"])
        print(f"  [tick {firing['tick']}] WHEN "
              f"{firing['condition_text']} -> {actions}")

    # Third-party weather (Open-Meteo) with deterministic offline fallback.
    snapshot = facade.get_weather(allow_network=False)
    drift = snapshot.plume_drift()
    print(f"\nWeather adapter (source={snapshot.source}): wind "
          f"{snapshot.wind_speed_kmh:.0f} km/h from "
          f"{snapshot.wind_direction_deg:.0f} deg, plume drift "
          f"{drift['compass']} ({drift['bearing_deg']:.0f} deg). "
          f"Use 'weather' command / ?use_weather for live Open-Meteo data.")
    return comparison


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="aeolian_shield",
        description="Aeolian Shield - synthetic volcanic island "
                    "evacuation & shelter coordination simulator")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("demo", help="seed, run baseline + what-if, compare")

    serve_parser = sub.add_parser("serve", help="start the web UI/API")
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--port", type=int, default=8000)
    serve_parser.add_argument("--seed", action="store_true",
                              help="create a validated baseline scenario")

    export_parser = sub.add_parser(
        "export", help="run the baseline and export the result")
    export_parser.add_argument("--format", choices=["json", "csv", "ics"],
                               default="json")
    export_parser.add_argument("--output", default=None,
                               help="output file (default: stdout)")

    policy_parser = sub.add_parser(
        "policy", help="validate an evacuation policy DSL file")
    policy_parser.add_argument("action", choices=["validate", "demo"])
    policy_parser.add_argument("file", nargs="?", default=None,
                               help="policy source file (validate)")

    weather_parser = sub.add_parser(
        "weather", help="Open-Meteo weather for Stromboli (live, "
                        "with synthetic fallback)")
    weather_parser.add_argument("--offline", action="store_true",
                                help="skip network, use fallback")

    args = parser.parse_args(argv)
    if args.command == "demo":
        run_demo()
        return 0
    if args.command == "serve":
        from .api import serve
        serve(host=args.host, port=args.port, seed=args.seed)
        return 0
    if args.command == "policy":
        facade = AeolianShieldFacade()
        if args.action == "demo":
            from .policy import DEMO_POLICY_SOURCE
            print(DEMO_POLICY_SOURCE)
            source = DEMO_POLICY_SOURCE
        else:
            if not args.file:
                parser.error("policy validate needs a file")
            with open(args.file, encoding="utf-8") as fh:
                source = fh.read()
        feedback = facade.validate_policy_source(source)
        if feedback["valid"]:
            print(f"valid policy: {feedback['policy']['name']} "
                  f"({feedback['policy']['rule_count']} rules)")
            return 0
        for error in feedback["errors"]:
            where = (f"line {error['line']}, col {error['column']}: "
                     if error["line"] else "")
            print(f"invalid: {where}{error['message']}")
        return 1
    if args.command == "weather":
        facade = AeolianShieldFacade()
        snapshot = facade.get_weather(allow_network=not args.offline)
        payload = snapshot.to_dict()
        payload["plume_drift"] = snapshot.plume_drift()
        print(json.dumps(payload, indent=2))
        return 0
    if args.command == "export":
        facade = AeolianShieldFacade()
        scenario = facade.create_scenario(
            "Baseline ash-fall", hazard_kind="ash_fall",
            sector_zone_ids=["summit", "north-coast", "east-village"],
            start_tick=0, peak_tick=12, max_intensity=0.8)
        facade.validate(scenario.id)
        facade.run_simulation(scenario.id)
        text = {"json": facade.export_json,
                "csv": facade.export_csv,
                "ics": facade.export_alert_log}[args.format](scenario.id)
        if args.output:
            with open(args.output, "w", encoding="utf-8") as fh:
                fh.write(text)
            print(f"wrote {args.output}", file=sys.stderr)
        else:
            print(text)
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
