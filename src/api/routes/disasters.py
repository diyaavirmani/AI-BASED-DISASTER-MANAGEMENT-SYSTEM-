"""Disaster event routes.

All API endpoints for managing disaster events:
- Creating new events
- Retrieving event details and damage maps
- Listing disasters
- Getting aggregate statistics
- Listing alerts (crowdsourced reports) for an event

Damage zones are stored as GeoJSON text, so the map route only parses and
merges them.
"""

import json
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from src.api.schemas import (
    DisasterEventCreate,
    DisasterEventListResponse,
    DisasterEventResponse,
)
from src.core.damage import DamageClass, building_shares, damage_label
from src.database.connection import get_db
from src.database.models import CrowdsourceReport, DamageAssessment, DisasterEvent

router = APIRouter()


# ============================================================================
# LIST DISASTERS
# ============================================================================

@router.get("", response_model=DisasterEventListResponse)
def list_disasters(
    skip: int = Query(0, ge=0, description="Number of events to skip"),
    limit: int = Query(20, ge=1, le=100, description="Max events to return"),
    status: Optional[str] = Query(None, description="Filter by status: active, resolved, pending"),
    db: Session = Depends(get_db),
):
    """List disaster events, newest first, with optional filtering and pagination.
    
    Returns events of every status unless a status is given.
    
    Query Parameters:
    - skip: Number of results to skip (default 0)
    - limit: Max results (default 20, max 100)
    - status: Filter by status (active, resolved, pending)
    
    Returns:
        DisasterEventListResponse with total count and paginated events
    """
    query = db.query(DisasterEvent)
    
    if status:
        query = query.filter_by(status=status)

    total = query.count()
    events = query.order_by(DisasterEvent.id.desc()).offset(skip).limit(limit).all()
    
    return DisasterEventListResponse(
        total=total,
        page=skip // limit + 1,
        limit=limit,
        events=[DisasterEventResponse.model_validate(e) for e in events],
    )


# ============================================================================
# GET SINGLE DISASTER
# ============================================================================

@router.get("/{event_id}", response_model=DisasterEventResponse)
def get_disaster(
    event_id: int,
    db: Session = Depends(get_db),
):
    """Get details of a specific disaster event by ID.
    
    Path Parameters:
    - event_id: The disaster event ID
    
    Returns:
        DisasterEventResponse with all event details
        
    Raises:
        HTTPException 404: If event not found
    """
    event = db.query(DisasterEvent).filter_by(id=event_id).first()
    
    if not event:
        raise HTTPException(
            status_code=404,
            detail=f"Disaster event with ID {event_id} not found",
        )
    
    return DisasterEventResponse.model_validate(event)


# ============================================================================
# CREATE DISASTER
# ============================================================================

@router.post("", response_model=DisasterEventResponse, status_code=201)
def create_disaster(
    event_data: DisasterEventCreate,
    db: Session = Depends(get_db),
):
    """Create a new disaster event.
    
    Request Body:
        DisasterEventCreate with event_type, name, and optional fields
    
    Returns:
        DisasterEventResponse for the created event with auto-generated ID
        
    Status Code:
        201 Created — event successfully created
    """
    # Create new DisasterEvent ORM object
    db_event = DisasterEvent(
        event_type=event_data.event_type,
        name=event_data.name,
        magnitude=event_data.magnitude,
        start_time=event_data.start_time,
        source=event_data.source,
        status="pending",  # New events start as pending
    )
    
    # Add to session and commit
    db.add(db_event)
    db.commit()
    
    # Refresh to get auto-generated fields (id, created_at, etc.)
    db.refresh(db_event)
    
    return DisasterEventResponse.model_validate(db_event)


# ============================================================================
# DAMAGE MAP (GeoJSON)
# ============================================================================

@router.get("/{event_id}/damage-map")
def get_damage_map(
    event_id: int,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Get damage assessment results as a GeoJSON FeatureCollection.
    
    Merges the damage polygons of every assessment into one GeoJSON
    FeatureCollection for web maps (MapLibre, Leaflet, ...).
    
    Path Parameters:
    - event_id: The disaster event ID
    
    Returns:
        GeoJSON FeatureCollection with damage zones as features
        Each feature includes damage_level/damage_label (src/core/damage.py),
        assessment_id, confidence_score, affected_population_estimate
        
    Raises:
        HTTPException 404: If event not found
    """
    # Verify event exists
    event = db.query(DisasterEvent).filter_by(id=event_id).first()
    if not event:
        raise HTTPException(
            status_code=404,
            detail=f"Disaster event with ID {event_id} not found",
        )
    
    # Get all damage assessments for this event
    assessments = db.query(DamageAssessment).filter_by(event_id=event_id).all()
    
    # Merge every assessment's polygons into one FeatureCollection. Each
    # polygon keeps its own damage class; the assessment adds its details.
    features = []
    for assessment in assessments:
        if not assessment.damage_zones_geojson:
            continue
        try:
            geojson_data = json.loads(assessment.damage_zones_geojson)
        except ValueError as e:
            print(f"Warning: could not parse GeoJSON for assessment {assessment.id}: {e}")
            continue
        for feature in geojson_data.get("features", []):
            props = feature.setdefault("properties", {})
            props.setdefault("damage_level", assessment.damage_level)
            props["damage_label"] = damage_label(props["damage_level"])
            props.update({
                "assessment_id": assessment.id,
                "confidence_score": assessment.confidence_score,
                "affected_population_estimate": assessment.affected_population_estimate,
                "assessed_at": assessment.assessed_at.isoformat() if assessment.assessed_at else None,
            })
            features.append(feature)
    
    # Return FeatureCollection
    return {
        "type": "FeatureCollection",
        "features": features,
        "event_id": event_id,
        "event_name": event.name,
        "total_zones": len(features),
    }


# ============================================================================
# EVENT SUMMARY (AGGREGATE STATISTICS)
# ============================================================================

@router.get("/{event_id}/summary")
def get_event_summary(
    event_id: int,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Get damage statistics for a disaster event.

    The building damage breakdown comes from the latest assessment: the share
    of building pixels the model called intact, damaged or destroyed.

    Raises:
        HTTPException 404: If event not found
    """
    event = db.query(DisasterEvent).filter_by(id=event_id).first()
    if not event:
        raise HTTPException(
            status_code=404,
            detail=f"Disaster event with ID {event_id} not found",
        )

    assessments = (
        db.query(DamageAssessment)
        .filter_by(event_id=event_id)
        .order_by(DamageAssessment.assessed_at.desc(), DamageAssessment.id.desc())
        .all()
    )
    latest = assessments[0] if assessments else None

    populations = [a.affected_population_estimate for a in assessments
                   if a.affected_population_estimate is not None]

    return {
        "event_id": event_id,
        "event_name": event.name,
        "event_type": event.event_type,
        "status": event.status,
        "assessments": len(assessments),
        "latest_assessment_time": latest.assessed_at.isoformat() if latest and latest.assessed_at else None,
        "overall_damage_level": DamageClass(latest.damage_level).label if latest else None,
        "building_damage_pct": building_shares(
            latest.pct_intact, latest.pct_damaged, latest.pct_destroyed
        ) if latest else None,
        "model_confidence": latest.confidence_score if latest else None,
        "affected_population": sum(populations) if populations else None,
        "affected_area_km2": event.affected_area_km2,
        "event_created_at": event.created_at.isoformat() if event.created_at else None,
    }


# ============================================================================
# ALERTS (CROWDSOURCED REPORTS)
# ============================================================================

OFFICIAL_SOURCES = {"gdacs", "reliefweb", "usgs"}


@router.get("/{event_id}/alerts")
def get_event_alerts(
    event_id: int,
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
) -> List[Dict[str, Any]]:
    """Newest reports stored for an event, shaped for the dashboard's alert feed.

    Reports come from the crowdsource_reports table. Nothing fills that table
    yet (the social-media layer is not connected; phase 3), so this is
    usually an empty list.
    """
    event = db.query(DisasterEvent).filter_by(id=event_id).first()
    if not event:
        raise HTTPException(
            status_code=404,
            detail=f"Disaster event with ID {event_id} not found",
        )

    reports = (
        db.query(CrowdsourceReport)
        .filter_by(event_id=event_id)
        .order_by(CrowdsourceReport.reported_at.desc())
        .limit(limit)
        .all()
    )

    alerts = []
    for r in reports:
        source = (r.source or "").lower()
        location = None
        if r.latitude is not None and r.longitude is not None:
            location = f"{r.latitude:.4f}, {r.longitude:.4f}"
        alerts.append({
            "id": r.id,
            "type": "official" if source in OFFICIAL_SOURCES else "crowdsource",
            "source": r.source,
            "message": r.text,
            "timestamp": r.reported_at.isoformat() if r.reported_at else None,
            "severity": r.severity_label,
            "verified": bool(r.verified),
            "location": location,
        })
    return alerts


# ============================================================================
# UPDATE EVENT STATUS
# ============================================================================

@router.patch("/{event_id}/status")
def update_event_status(
    event_id: int,
    new_status: str = Query(..., description="New status: pending, active, resolved"),
    db: Session = Depends(get_db),
) -> DisasterEventResponse:
    """Update the status of a disaster event.
    
    Path Parameters:
    - event_id: The disaster event ID
    
    Query Parameters:
    - new_status: One of pending, active, resolved
    
    Returns:
        Updated DisasterEventResponse
        
    Raises:
        HTTPException 404: If event not found
        HTTPException 422: If status is invalid
    """
    # Validate status
    valid_statuses = {"pending", "active", "resolved"}
    if new_status not in valid_statuses:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid status '{new_status}'. Must be one of: {', '.join(valid_statuses)}",
        )
    
    # Get event
    event = db.query(DisasterEvent).filter_by(id=event_id).first()
    if not event:
        raise HTTPException(
            status_code=404,
            detail=f"Disaster event with ID {event_id} not found",
        )
    
    # Update status
    event.status = new_status
    db.commit()
    db.refresh(event)
    
    return DisasterEventResponse.model_validate(event)
