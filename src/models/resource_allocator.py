"""Resource allocation: which resources to send to which damage zone first.

A "zone" is one DamageAssessment (one model run over one image). For each
zone this module:

1. scores priority from how badly its buildings are damaged and, when
   known, how many people live there;
2. picks resource types from the zone's overall damage class;
3. for each type, picks the nearest available resource that has stock;
4. estimates distance and travel time in a straight line.

Limits, stated plainly:
- Distances and times are straight-line estimates at an assumed average
  speed, not road routes. Real routing (OSRM on OpenStreetMap roads) is
  phase 4 of the roadmap.
- The priority weights are a starting guess, not tuned against real
  response data.
"""

import json
import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from src.core.damage import DamageClass, building_shares, damage_label

# Assumed average road speed for the travel-time estimate
AVERAGE_SPEED_KMH = 40.0

# Most units of one resource sent to a single zone in one recommendation
MAX_UNITS_PER_ZONE = 5

# Priority = damage score * DAMAGE_WEIGHT + population score * POPULATION_WEIGHT
DAMAGE_WEIGHT = 0.7
POPULATION_WEIGHT = 0.3
# Population at which the population score reaches 1.0
POPULATION_FOR_FULL_SCORE = 10_000

# Resource types to send, in order, for each overall damage class
RESOURCE_NEEDS: Dict[DamageClass, List[str]] = {
    DamageClass.DESTROYED: ["search_and_rescue", "medical", "heavy_equipment", "shelter", "water", "food"],
    DamageClass.DAMAGED: ["medical", "shelter", "water", "food"],
    DamageClass.INTACT: [],
    DamageClass.BACKGROUND: [],
}


@dataclass
class AllocationRecommendation:
    """Resources to send to one damage zone, with the reasons."""
    zone_id: int
    zone_damage_level: str  # background, intact, damaged, destroyed
    priority_score: float  # 0-1, higher = more urgent
    recommended_resources: List[Dict] = field(default_factory=list)
    estimated_arrival_minutes: Optional[int] = None  # slowest resource, straight-line estimate
    route_geojson: Optional[Dict] = None  # straight lines from each resource to the zone
    rationale: str = ""


# ============================================================================
# ZONE FACTS
# ============================================================================

def zone_damage_class(zone) -> DamageClass:
    try:
        return DamageClass(int(zone.damage_level))
    except (TypeError, ValueError):
        return DamageClass.BACKGROUND


def zone_damage_score(zone) -> float:
    """0-1 damage score from the zone's building pixels.

    Destroyed counts fully and damaged counts half. Falls back on the overall
    class when the per-class shares are missing.
    """
    shares = building_shares(
        getattr(zone, "pct_intact", None),
        getattr(zone, "pct_damaged", None),
        getattr(zone, "pct_destroyed", None),
    )
    if shares is not None:
        return min(1.0, (shares["destroyed"] + 0.5 * shares["damaged"]) / 100)
    return {DamageClass.DESTROYED: 1.0, DamageClass.DAMAGED: 0.5}.get(zone_damage_class(zone), 0.0)


def zone_center(zone) -> Optional[Tuple[float, float]]:
    """(lat, lon) at the mean of the zone's polygon points, or None."""
    raw = getattr(zone, "damage_zones_geojson", None)
    if not raw:
        return None
    try:
        geojson = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError:
        return None

    lons, lats = [], []
    for feature in geojson.get("features", []):
        geometry = feature.get("geometry") or {}
        if geometry.get("type") != "Polygon":
            continue
        for ring in geometry.get("coordinates", [])[:1]:  # outer ring only
            for lon, lat, *_ in ring:
                lons.append(lon)
                lats.append(lat)
    if not lats:
        return None
    return sum(lats) / len(lats), sum(lons) / len(lons)


def compute_priority_score(damage_score: float, population: Optional[int]) -> float:
    """0-1 priority. Without a population figure, damage alone decides."""
    damage_score = max(0.0, min(1.0, damage_score))
    if population is None:
        return damage_score
    population_score = min(1.0, max(0, population) / POPULATION_FOR_FULL_SCORE)
    return DAMAGE_WEIGHT * damage_score + POPULATION_WEIGHT * population_score


# ============================================================================
# DISTANCE
# ============================================================================

def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in km."""
    R = 6371.0
    lat1, lon1, lat2, lon2 = map(math.radians, [lat1, lon1, lat2, lon2])
    a = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * R * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def straight_line_minutes(distance_km: float) -> int:
    return max(1, round(distance_km / AVERAGE_SPEED_KMH * 60))


def resource_location(resource) -> Optional[Tuple[float, float]]:
    lat, lon = getattr(resource, "latitude", None), getattr(resource, "longitude", None)
    if lat is None or lon is None:
        return None
    return lat, lon


# ============================================================================
# MAIN ALLOCATION ENGINE
# ============================================================================

def allocate_resources(damage_zones: List, available_resources: List) -> List[AllocationRecommendation]:
    """Recommend resources for each zone, most urgent zone first.

    Args:
        damage_zones: DamageAssessment rows (or objects with the same fields)
        available_resources: Resource rows (or objects with the same fields)

    Returns:
        One AllocationRecommendation per zone that needs and can get at least
        one resource, sorted by priority. The inputs are not modified.
    """
    # Stock left to hand out, tracked here so the database rows stay untouched
    remaining = {
        r.id: r.quantity for r in available_resources
        if r.status == "available" and (r.quantity or 0) > 0
    }
    by_id = {r.id: r for r in available_resources}

    scored = []
    for zone in damage_zones:
        damage_score = zone_damage_score(zone)
        population = getattr(zone, "affected_population_estimate", None)
        scored.append((compute_priority_score(damage_score, population), zone))
    scored.sort(key=lambda item: item[0], reverse=True)

    recommendations = []
    for priority, zone in scored:
        level = zone_damage_class(zone)
        center = zone_center(zone)

        def distance_to_zone(resource) -> float:
            loc = resource_location(resource)
            if center is None or loc is None:
                return math.inf
            return haversine_km(loc[0], loc[1], center[0], center[1])

        picked = []
        for resource_type in RESOURCE_NEEDS[level]:
            candidates = [
                r for r in available_resources
                if r.resource_type == resource_type and remaining.get(r.id, 0) > 0
            ]
            if not candidates:
                continue

            best = min(candidates, key=distance_to_zone)
            quantity = min(remaining[best.id], MAX_UNITS_PER_ZONE)
            remaining[best.id] -= quantity

            distance = distance_to_zone(best)
            known = math.isfinite(distance)
            picked.append({
                "resource_id": best.id,
                "type": resource_type,
                "quantity": quantity,
                "distance_km": round(distance, 1) if known else None,
                "eta_minutes": straight_line_minutes(distance) if known else None,
            })

        if not picked:
            continue

        etas = [p["eta_minutes"] for p in picked if p["eta_minutes"] is not None]

        lines = []
        for p in picked:
            loc = resource_location(by_id[p["resource_id"]])
            if center is not None and loc is not None:
                lines.append({
                    "type": "Feature",
                    "geometry": {"type": "LineString",
                                 "coordinates": [[loc[1], loc[0]], [center[1], center[0]]]},
                    "properties": {"resource_id": p["resource_id"], "kind": "straight_line"},
                })

        population = getattr(zone, "affected_population_estimate", None)
        sent = ", ".join(f"{p['quantity']} {p['type']}" for p in picked)
        rationale = f"Zone with {damage_label(level)} buildings"
        if population is not None:
            rationale += f" and about {population} people"
        rationale += f". Sending {sent}."
        if etas:
            rationale += " Travel times are straight-line estimates, not road routes."
        else:
            rationale += " No travel estimate: the zone or resource locations are missing."

        recommendations.append(AllocationRecommendation(
            zone_id=zone.id,
            zone_damage_level=damage_label(level),
            priority_score=round(priority, 3),
            recommended_resources=picked,
            estimated_arrival_minutes=max(etas) if etas else None,
            route_geojson={"type": "FeatureCollection", "features": lines} if lines else None,
            rationale=rationale,
        ))

    return recommendations
