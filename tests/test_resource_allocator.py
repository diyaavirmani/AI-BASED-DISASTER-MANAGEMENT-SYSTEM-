import json
from types import SimpleNamespace
from typing import get_args

import pytest

from src.api.schemas import ResourceType
from src.core.damage import DamageClass
from src.models.resource_allocator import (
    RESOURCE_NEEDS,
    allocate_resources,
    haversine_km,
    zone_center,
)


def square(lat, lon, size=0.001):
    ring = [[lon, lat], [lon + size, lat], [lon + size, lat + size], [lon, lat + size], [lon, lat]]
    return json.dumps({"type": "FeatureCollection", "features": [
        {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]}, "properties": {}}
    ]})


def zone(id, level, intact=0.0, damaged=0.0, destroyed=0.0, population=None, geojson=None):
    return SimpleNamespace(
        id=id, damage_level=int(level), pct_intact=intact, pct_damaged=damaged,
        pct_destroyed=destroyed, affected_population_estimate=population,
        damage_zones_geojson=geojson,
    )


def resource(id, type, quantity=10, lat=None, lon=None, status="available"):
    return SimpleNamespace(id=id, resource_type=type, quantity=quantity, status=status,
                           latitude=lat, longitude=lon)


def test_no_zones_gives_no_recommendations():
    assert allocate_resources([], [resource(1, "medical")]) == []


def test_most_damaged_zone_comes_first():
    zones = [
        zone(1, DamageClass.DAMAGED, intact=80, damaged=20),
        zone(2, DamageClass.DESTROYED, intact=20, damaged=10, destroyed=70),
    ]
    recs = allocate_resources(zones, [resource(1, "medical"), resource(2, "search_and_rescue")])
    assert [r.zone_id for r in recs] == [2, 1]
    assert recs[0].zone_damage_level == "destroyed"
    assert recs[0].recommended_resources[0]["type"] == "search_and_rescue"
    assert recs[0].priority_score > recs[1].priority_score


def test_intact_zones_get_nothing():
    recs = allocate_resources([zone(1, DamageClass.INTACT, intact=100)], [resource(1, "medical")])
    assert recs == []


def test_stock_is_shared_between_zones_without_touching_the_inputs():
    zones = [zone(i, DamageClass.DAMAGED, damaged=50) for i in (1, 2, 3)]
    medical = resource(1, "medical", quantity=8)
    recs = allocate_resources(zones, [medical])
    sent = [p["quantity"] for r in recs for p in r.recommended_resources]
    assert sent == [5, 3]          # at most 5 per zone, and never more than the stock
    assert medical.quantity == 8   # the database row is not modified


def test_nearest_resource_is_chosen_and_eta_is_a_straight_line_estimate():
    z = zone(1, DamageClass.DAMAGED, damaged=50, geojson=square(10.0, 20.0))
    far = resource(1, "medical", lat=12.0, lon=20.0)
    near = resource(2, "medical", lat=10.1, lon=20.0)
    [rec] = allocate_resources([z], [far, near])

    picked = rec.recommended_resources[0]
    assert picked["resource_id"] == 2
    center = zone_center(z)
    expected_km = haversine_km(10.1, 20.0, center[0], center[1])
    assert picked["distance_km"] == pytest.approx(expected_km, abs=0.1)
    assert picked["eta_minutes"] == round(expected_km / 40 * 60)
    assert rec.route_geojson["features"][0]["properties"]["kind"] == "straight_line"
    assert "straight-line" in rec.rationale


def test_missing_locations_give_no_eta_instead_of_a_made_up_one():
    [rec] = allocate_resources([zone(1, DamageClass.DAMAGED, damaged=50)], [resource(1, "medical")])
    assert rec.estimated_arrival_minutes is None
    assert rec.recommended_resources[0]["eta_minutes"] is None
    assert rec.route_geojson is None


def test_haversine_one_degree_of_latitude():
    assert haversine_km(0, 0, 1, 0) == pytest.approx(111.19, abs=0.1)


def test_api_accepts_every_resource_type_the_planner_uses():
    planner_types = {t for types in RESOURCE_NEEDS.values() for t in types}
    assert planner_types <= set(get_args(ResourceType))
