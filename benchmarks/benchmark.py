"""Performance benchmarks for Aeolian Shield (NFR evidence).

Measures, on this machine:
  * Dijkstra shortest path on generated grid islands of 100/500/1000 zones
  * naive per-chunk path planning vs the engine's per-tick path cache
    (the optimisation shipped in simulation.py)
  * full simulation throughput (ticks/second) on the synthetic island
  * REST API latency (in-process server, login + scenario list)

Run:  python3 benchmarks/benchmark.py [--json]
No network access is required (weather uses its offline fallback).
"""
from __future__ import annotations

import json
import statistics
import sys
import threading
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from aeolian_shield.domain import (Island, PopulationGroup, Port, Route,
                                   Shelter, TransportMode, Zone, ZoneKind)
from aeolian_shield.graph import IslandGraph, dijkstra
from aeolian_shield.seed import build_default_scenario
from aeolian_shield.services import AeolianShieldFacade
from aeolian_shield.simulation import SimulationEngine


def grid_island(n_zones: int) -> Island:
    """Square-ish grid island with ~2 routes per zone (generated)."""
    side = int(n_zones ** 0.5) + 1
    island = Island(f"grid-{n_zones}", f"Generated grid ({n_zones} zones)")
    for i in range(n_zones):
        island.add_zone(Zone(f"z{i}", f"Zone {i}", ZoneKind.RESIDENTIAL,
                             (i % side) * 100.0 / side,
                             (i // side) * 100.0 / side, 10, 2))
    rid = 0
    for i in range(n_zones):
        for j in (i + 1, i + side):
            if j < n_zones and not (j == i + 1 and (i + 1) % side == 0):
                island.add_route(Route(f"r{rid}", f"z{i}", f"z{j}", 1.0,
                                       500, TransportMode.BUS, 1))
                rid += 1
    island.add_shelter(Shelter("s0", "Shelter", f"z{n_zones - 1}",
                               10 ** 9, accessible=True, supplies=10 ** 9))
    island.add_port(Port("p0", "Port", f"z{n_zones - 1}", 1000))
    island.add_group(PopulationGroup("g0", "All", "z0", n_zones * 10,
                                     n_zones * 2))
    return island


def bench_dijkstra(n_zones: int, repeats: int = 20) -> dict:
    island = grid_island(n_zones)
    graph = IslandGraph.build(island)
    times = []
    for _ in range(repeats):
        start = time.perf_counter()
        path, cost = dijkstra(graph, "z0", f"z{n_zones - 1}")
        times.append((time.perf_counter() - start) * 1000)
    return {"zones": n_zones, "routes": len(island.routes),
            "path_length": len(path), "cost": round(cost, 2),
            "median_ms": round(statistics.median(times), 3),
            "min_ms": round(min(times), 3)}


def bench_path_cache(n_zones: int = 500, chunks: int = 200) -> dict:
    """Naive: one Dijkstra per chunk. Cached: one per (zone, dest) pair,
    as the simulation engine now does within a tick."""
    island = grid_island(n_zones)
    graph = IslandGraph.build(island)
    pairs = [(f"z{(i * 7) % 50}", f"z{n_zones - 1}")
             for i in range(chunks)]  # 50 distinct origins, 200 chunks
    start = time.perf_counter()
    for a, b in pairs:
        dijkstra(graph, a, b)
    naive = (time.perf_counter() - start) * 1000
    cache = {}
    start = time.perf_counter()
    for a, b in pairs:
        if (a, b) not in cache:
            cache[(a, b)] = dijkstra(graph, a, b)[0]
    cached = (time.perf_counter() - start) * 1000
    return {"zones": n_zones, "chunks": chunks,
            "distinct_pairs": len(cache),
            "naive_ms": round(naive, 2), "cached_ms": round(cached, 2),
            "speedup": round(naive / cached, 2) if cached else None}


def bench_simulation(repeats: int = 10) -> dict:
    engine = SimulationEngine()
    times, ticks = [], 0
    for _ in range(repeats):
        scenario = build_default_scenario()
        scenario.validate(); scenario.start()
        start = time.perf_counter()
        result = engine.run(scenario)
        times.append(time.perf_counter() - start)
        ticks = result.metrics["ticks_run"]
    median = statistics.median(times)
    return {"ticks": ticks, "median_seconds": round(median, 4),
            "ticks_per_second": round(ticks / median, 1),
            "runs_per_second": round(1 / median, 2)}


def bench_api(requests_n: int = 50) -> dict:
    from aeolian_shield.api import create_server
    facade = AeolianShieldFacade()
    scenario = facade.create_scenario("bench")
    facade.validate(scenario.id)
    server = create_server("127.0.0.1", 0, facade)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        def call(path, payload=None, token=None):
            data = json.dumps(payload).encode() if payload else None
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}{path}", data=data,
                headers={"Content-Type": "application/json",
                         **({"Authorization": f"Bearer {token}"}
                            if token else {})},
                method="POST" if payload is not None else "GET")
            start = time.perf_counter()
            with urllib.request.urlopen(req, timeout=5) as resp:
                body = json.loads(resp.read())
            return body, (time.perf_counter() - start) * 1000

        login, login_ms = call("/api/auth/login",
                               {"username": "planner",
                                "password": "planner-demo-pass"})
        token = login["token"]
        latencies = [call("/api/scenarios", token=token)[1]
                     for _ in range(requests_n)]
        _, run_ms = call(f"/api/scenarios/{scenario.id}/run", {},
                         token=token)
        return {"login_ms": round(login_ms, 2),
                "list_scenarios_median_ms": round(
                    statistics.median(latencies), 2),
                "list_scenarios_p95_ms": round(
                    sorted(latencies)[int(0.95 * len(latencies)) - 1], 2),
                "run_scenario_ms": round(run_ms, 2)}
    finally:
        server.shutdown(); server.server_close()


def main() -> int:
    results = {
        "dijkstra": [bench_dijkstra(n) for n in (100, 500, 1000)],
        "path_cache": bench_path_cache(),
        "simulation": bench_simulation(),
        "api": bench_api(),
    }
    if "--json" in sys.argv:
        print(json.dumps(results, indent=2))
        return 0
    print("# Aeolian Shield benchmarks (this machine)\n")
    print("| Zones | Routes | Path | Dijkstra median (ms) |")
    print("|---|---|---|---|")
    for row in results["dijkstra"]:
        print(f"| {row['zones']} | {row['routes']} | "
              f"{row['path_length']} | {row['median_ms']} |")
    pc = results["path_cache"]
    print(f"\nPath planning, {pc['chunks']} chunks / "
          f"{pc['distinct_pairs']} distinct pairs on {pc['zones']} zones: "
          f"naive {pc['naive_ms']} ms vs per-tick cache "
          f"{pc['cached_ms']} ms ({pc['speedup']}x speedup).")
    sim = results["simulation"]
    print(f"Simulation: {sim['ticks']} ticks in "
          f"{sim['median_seconds']} s median "
          f"({sim['ticks_per_second']} ticks/s).")
    api = results["api"]
    print(f"API: login {api['login_ms']} ms, list scenarios median "
          f"{api['list_scenarios_median_ms']} ms "
          f"(p95 {api['list_scenarios_p95_ms']} ms), "
          f"run scenario {api['run_scenario_ms']} ms.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
