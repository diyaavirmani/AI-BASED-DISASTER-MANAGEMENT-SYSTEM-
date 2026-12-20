"""Resource management and allocation routes.

Endpoints for:
- Listing and creating resources
- Allocation recommendations (straight-line distance estimates, not road
  routing; see src/models/resource_allocator.py)
- Tracking resource deployments
"""

from dataclasses import asdict
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from src.api.schemas import DeployRequest, ResourceCreate, ResourceListResponse, ResourceResponse
from src.core.damage import damage_label
from src.database.connection import get_db
from src.database.models import DamageAssessment, Resource, ResourceDeployment
from src.models.resource_allocator import allocate_resources

router = APIRouter()


# ============================================================================
# LIST RESOURCES
# ============================================================================

@router.get("", response_model=ResourceListResponse)
def list_resources(
    resource_type: Optional[str] = Query(None, description="Filter by resource type"),
    status: Optional[str] = Query(None, description="Filter by status: available, deployed, exhausted"),
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    """List all resources with optional filtering.
    
    Query Parameters:
    - resource_type: Filter by type (shelter, water, medical, food, etc.)
    - status: Filter by deployment status (available, deployed, exhausted)
    - skip: Number of results to skip
    - limit: Max results to return
    
    Returns:
        ResourceListResponse with total count and paginated resources
    """
    query = db.query(Resource)
    
    # Apply filters
    if resource_type:
        query = query.filter_by(resource_type=resource_type)
    if status:
        query = query.filter_by(status=status)
    
    total = query.count()
    resources = query.offset(skip).limit(limit).all()
    
    return ResourceListResponse(
        total=total,
        page=skip // limit + 1,
        limit=limit,
        resources=[ResourceResponse.model_validate(r) for r in resources],
    )


# ============================================================================
# CREATE RESOURCE
# ============================================================================

@router.post("", response_model=ResourceResponse, status_code=201)
def create_resource(
    data: ResourceCreate,
    db: Session = Depends(get_db),
):
    """Create a new resource.
    
    Request Body:
        ResourceCreate with resource_type, quantity, and optional location
    
    Returns:
        ResourceResponse for the created resource
        
    Status Code:
        201 Created
    """
    # Create Resource ORM object
    db_resource = Resource(
        resource_type=data.resource_type,
        quantity=data.quantity,
        status="available",
        latitude=data.latitude,
        longitude=data.longitude,
    )
    
    db.add(db_resource)
    db.commit()
    db.refresh(db_resource)
    
    return ResourceResponse.model_validate(db_resource)


# ============================================================================
# GET ALLOCATION RECOMMENDATIONS
# ============================================================================

@router.get("/allocate/{event_id}")
def get_allocation_recommendations(
    event_id: int,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Recommend which available resources to send to which damage zones.

    Zones are the event's damage assessments, most urgent first. Distances
    and travel times are straight-line estimates, not road routes.
    """
    damage_zones = db.query(DamageAssessment).filter_by(event_id=event_id).all()
    available_resources = db.query(Resource).filter_by(status="available").all()

    response: Dict[str, Any] = {
        "event_id": event_id,
        "generated_at": datetime.utcnow().isoformat(),
        "recommendations": [],
    }
    if not damage_zones:
        response["warning"] = "No damage assessments for this event yet"
        return response
    if not available_resources:
        response["warning"] = "No available resources in the system"
        return response

    response["recommendations"] = [
        asdict(rec) for rec in allocate_resources(damage_zones, available_resources)
    ]
    return response


# ============================================================================
# DEPLOY RESOURCE
# ============================================================================

@router.post("/deploy")
def deploy_resource(
    request: DeployRequest,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Send some units of one resource to one damage zone.

    Creates a deployment record and takes the units out of the resource's
    stock. The arrival time is the caller's estimate, or 30 minutes.
    """
    resource = db.query(Resource).filter_by(id=request.resource_id).first()
    if not resource:
        raise HTTPException(status_code=404, detail=f"Resource {request.resource_id} not found")
    if resource.status != "available":
        raise HTTPException(status_code=409, detail=f"Resource {resource.id} is {resource.status}")
    if resource.quantity < request.quantity_deployed:
        raise HTTPException(
            status_code=422,
            detail=f"Insufficient quantity. Available: {resource.quantity}, requested: {request.quantity_deployed}",
        )

    zone = db.query(DamageAssessment).filter_by(id=request.zone_id).first()
    if not zone:
        raise HTTPException(status_code=404, detail=f"Zone {request.zone_id} not found")

    minutes = request.estimated_arrival_minutes
    if minutes is None:
        minutes = 30

    deployment = ResourceDeployment(
        resource_id=resource.id,
        event_id=zone.event_id,
        zone_id=zone.id,
        quantity_deployed=request.quantity_deployed,
        status="en_route",
        estimated_arrival=datetime.utcnow() + timedelta(minutes=minutes),
    )
    db.add(deployment)

    resource.quantity -= request.quantity_deployed
    if resource.quantity == 0:
        resource.status = "deployed"

    db.commit()
    db.refresh(deployment)
    db.refresh(resource)

    return {
        "deployment_id": deployment.id,
        "event_id": deployment.event_id,
        "resource_id": resource.id,
        "resource_type": resource.resource_type,
        "zone_id": zone.id,
        "quantity_deployed": deployment.quantity_deployed,
        "status": deployment.status,
        "estimated_arrival": deployment.estimated_arrival.isoformat(),
        "remaining_quantity": resource.quantity,
    }


# ============================================================================
# GET DEPLOYMENTS FOR EVENT
# ============================================================================

@router.get("/deployments/{event_id}")
def get_deployments(
    event_id: int,
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """All deployments for a disaster event, with their status."""
    deployments = db.query(ResourceDeployment).filter_by(event_id=event_id).all()

    deployment_data = []
    for dep in deployments:
        zone = db.query(DamageAssessment).filter_by(id=dep.zone_id).first() if dep.zone_id else None
        deployment_data.append({
            "deployment_id": dep.id,
            "resource_id": dep.resource_id,
            "resource_type": dep.resource.resource_type if dep.resource else None,
            "zone_id": dep.zone_id,
            "zone_damage_level": damage_label(zone.damage_level) if zone else None,
            "quantity_deployed": dep.quantity_deployed,
            "status": dep.status,
            "estimated_arrival": dep.estimated_arrival.isoformat() if dep.estimated_arrival else None,
            "deployed_at": dep.deployed_at.isoformat() if dep.deployed_at else None,
        })

    return {
        "event_id": event_id,
        "total_active": sum(1 for d in deployment_data if d["status"] != "completed"),
        "deployments": deployment_data,
    }


# ============================================================================
# UPDATE DEPLOYMENT STATUS
# ============================================================================

@router.patch("/deployments/{deployment_id}/status")
def update_deployment_status(
    deployment_id: int,
    new_status: str = Query(..., description="New status: en_route, arrived, distributed, completed"),
    db: Session = Depends(get_db),
) -> Dict[str, Any]:
    """Update the status of a resource deployment.
    
    Tracks deployment progress from dispatch through final distribution.
    
    Path Parameters:
    - deployment_id: The deployment record ID
    
    Query Parameters:
    - new_status: One of en_route, arrived, distributed, completed
    
    Returns:
        Updated deployment record
    """
    valid_statuses = {"en_route", "arrived", "distributed", "completed"}
    if new_status not in valid_statuses:
        raise HTTPException(
            status_code=422,
            detail=f"Invalid status. Must be one of: {', '.join(valid_statuses)}",
        )
    
    deployment = db.query(ResourceDeployment).filter_by(id=deployment_id).first()
    if not deployment:
        raise HTTPException(status_code=404, detail=f"Deployment {deployment_id} not found")
    
    deployment.status = new_status
    if new_status == "completed":
        deployment.completed_at = datetime.utcnow()
    
    db.commit()
    db.refresh(deployment)
    
    return {
        "deployment_id": deployment.id,
        "status": deployment.status,
        "completed_at": deployment.completed_at.isoformat() if deployment.completed_at else None,
    }
