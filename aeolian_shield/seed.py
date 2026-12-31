"""Seed data: a fictional volcanic island for training simulations.

The island is *inspired by* Aeolian islands such as Stromboli/Vulcano but
is entirely synthetic: invented names, populations and geography.  It is
not a model of any real place and must not be used for real emergencies.
"""
from __future__ import annotations

from .domain import (Island, PopulationGroup, Port, Route, Shelter,
                     TransportMode, Zone, ZoneKind)
from .patterns import ScenarioFactory


def build_synthetic_island() -> Island:
    """~10 zones, 13 routes, 4 shelters (1 closed), 2 ports, 6 groups."""
    island = Island("isola-finta", "Isola Finta (synthetic)")
    zones = [
        Zone("summit", "Summit Crater", ZoneKind.SUMMIT, 50, 14),
        Zone("north-coast", "North Coast Village", ZoneKind.RESIDENTIAL,
             30, 30, 800, 160),
        Zone("east-village", "East Village", ZoneKind.RESIDENTIAL,
             73, 36, 1200, 240),
        Zone("west-village", "West Village", ZoneKind.RESIDENTIAL,
             22, 52, 900, 180),
        Zone("central-town", "Central Town", ZoneKind.COMMERCIAL,
             50, 54, 2000, 400),
        Zone("south-town", "South Town", ZoneKind.RESIDENTIAL,
             46, 78, 1500, 300),
        Zone("port-zone", "Main Port", ZoneKind.PORT, 63, 88, 300, 60),
        Zone("shelter-hill", "Shelter Hill", ZoneKind.SHELTER, 36, 68),
        Zone("east-fields", "East Fields", ZoneKind.AGRICULTURAL, 80, 62),
        Zone("north-jetty", "North Jetty", ZoneKind.PORT, 18, 24),
    ]
    for zone in zones:
        island.add_zone(zone)

    routes = [
        # id, from, to, km, people/tick, mode, base ticks
        Route("r-summit-north", "summit", "north-coast", 2.5, 120,
              TransportMode.WALK, 2),
        Route("r-summit-east", "summit", "east-village", 3.0, 120,
              TransportMode.WALK, 2),
        Route("r-north-central", "north-coast", "central-town", 4.0, 350,
              TransportMode.BUS, 2),
        Route("r-north-west", "north-coast", "west-village", 3.5, 250,
              TransportMode.BUS, 2),
        Route("r-north-jetty", "north-coast", "north-jetty", 2.0, 200,
              TransportMode.WALK, 1),
        Route("r-east-central", "east-village", "central-town", 4.5, 350,
              TransportMode.BUS, 2),
        Route("r-east-fields", "east-village", "east-fields", 3.0, 300,
              TransportMode.BUS, 1),
        Route("r-west-central", "west-village", "central-town", 4.0, 350,
              TransportMode.BUS, 2),
        Route("r-west-hill", "west-village", "shelter-hill", 3.0, 300,
              TransportMode.BUS, 1),
        Route("r-central-hill", "central-town", "shelter-hill", 2.5, 450,
              TransportMode.BUS, 1),
        Route("r-central-south", "central-town", "south-town", 4.0, 450,
              TransportMode.BUS, 2),
        Route("r-central-fields", "central-town", "east-fields", 5.0, 300,
              TransportMode.BUS, 2),
        Route("r-hill-south", "shelter-hill", "south-town", 3.0, 400,
              TransportMode.BUS, 1),
        Route("r-south-port", "south-town", "port-zone", 3.0, 500,
              TransportMode.BUS, 1),
        Route("r-fields-port", "east-fields", "port-zone", 5.5, 300,
              TransportMode.BUS, 2),
        Route("r-fields-south", "east-fields", "south-town", 6.0, 250,
              TransportMode.BUS, 2),
    ]
    for route in routes:
        island.add_route(route)

    island.add_shelter(Shelter("hill-shelter", "Hill Shelter",
                               "shelter-hill", 1800, accessible=True,
                               supplies=1800, open=True))
    island.add_shelter(Shelter("east-school", "East School Shelter",
                               "east-fields", 1500, accessible=True,
                               supplies=1400, open=True))
    island.add_shelter(Shelter("south-gym", "South Gymnasium",
                               "south-town", 1200, accessible=False,
                               supplies=1200, open=True))
    # Closed by default: the "open shelter" what-if opens this one.
    island.add_shelter(Shelter("west-hall", "West Community Hall",
                               "west-village", 1000, accessible=True,
                               supplies=1000, open=False))

    island.add_port(Port("main-port", "Main Port Ferries", "port-zone", 150))
    island.add_port(Port("north-jetty-port", "North Jetty Boats",
                         "north-jetty", 50))

    groups = [
        PopulationGroup("g-north", "North Coast residents", "north-coast",
                        800, 160, needs_accessible=True),
        PopulationGroup("g-east", "East Village residents", "east-village",
                        1200, 240),
        PopulationGroup("g-west", "West Village residents", "west-village",
                        900, 180, needs_accessible=True),
        PopulationGroup("g-central", "Central Town residents",
                        "central-town", 2000, 400),
        PopulationGroup("g-south", "South Town residents", "south-town",
                        1500, 300),
        PopulationGroup("g-port", "Port workers & residents", "port-zone",
                        300, 60),
    ]
    for group in groups:
        island.add_group(group)
    return island


def build_default_scenario(name="Baseline ash-fall scenario", **kwargs):
    """Default scenario: ash fall over summit/north/east sector."""
    island = build_synthetic_island()
    kwargs.setdefault("seed", 42)
    kwargs.setdefault("max_ticks", 60)
    return ScenarioFactory.create(
        name, island, hazard_kind="ash_fall",
        sector_zone_ids=["summit", "north-coast", "east-village"],
        start_tick=0, peak_tick=12, max_intensity=0.8, **kwargs)
