# src/api/routes/predict.py
# Runs damage inference with FastAPI BackgroundTasks (no Celery). Task status
# lives in memory, so run the API as a single process: a restart loses tasks,
# and several workers would not share them.

import asyncio
import json
import time
import uuid
from datetime import datetime
from typing import AsyncGenerator

import numpy as np
import torch
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse

from src.api.schemas import PredictRequest, PredictResponse
from src.core.damage import BUILDING_CLASSES, DamageClass, building_shares, overall_level
from src.data_pipeline.preprocessor import build_9channel_input, stitch_probabilities, tile_array
from src.database.connection import SessionLocal, get_db
from src.database.models import DamageAssessment, DisasterEvent

router = APIRouter()

TASK_STATUS = {}

TILE_OVERLAP = 32


def run_inference_background(task_id: str, event_id: int,
                             optical_path: str, sar_path: str,
                             model, device, config):
    """Runs after the response is sent. Saves one DamageAssessment."""
    try:
        TASK_STATUS[task_id] = {"state": "RUNNING", "progress": 0}

        if model is None:
            raise ValueError("No model weights are loaded. GET /health shows why.")

        import rasterio

        with rasterio.open(optical_path) as src:
            optical = src.read().transpose(1, 2, 0)
            geo_transform = src.transform
            crs = src.crs
            src_h, src_w = src.height, src.width

        sar = None
        if sar_path:
            with rasterio.open(sar_path) as src:
                sar = src.read().transpose(1, 2, 0)

        target_hw = config.get('preprocessing', {}).get('target_hw', 512)
        tile_size = config.get('model', {}).get('tile_size', 256)

        stacked = build_9channel_input(optical, sar, target_hw=target_hw)
        full_h, full_w = stacked.shape[:2]
        TASK_STATUS[task_id]["progress"] = 20

        tiles, positions = tile_array(stacked, tile_size=tile_size, overlap=TILE_OVERLAP)
        tile_predictions = []

        model.eval()
        batch_size = 4

        with torch.no_grad():
            for i in range(0, len(tiles), batch_size):
                batch = tiles[i:i + batch_size]
                batch_tensor = torch.stack([
                    torch.from_numpy(t.transpose(2, 0, 1)).float()
                    for t in batch
                ]).to(device)
                probs = torch.softmax(model(batch_tensor), dim=1)
                tile_predictions.extend(probs[j].cpu().numpy() for j in range(len(batch)))
                TASK_STATUS[task_id]["progress"] = min(90, 20 + int((i / len(tiles)) * 60))

        probs = stitch_probabilities(tile_predictions, positions, full_h, full_w,
                                     num_classes=len(DamageClass), overlap=TILE_OVERLAP)
        damage_map = probs.argmax(axis=0).astype(np.uint8)
        top_prob = probs.max(axis=0)

        total = damage_map.size
        stats = {
            f"pct_{cls.label}": float((damage_map == cls).sum() / total * 100)
            for cls in DamageClass
        }

        # How sure the model was, averaged over pixels it called buildings
        building = damage_map != DamageClass.BACKGROUND
        confidence = float(top_prob[building].mean() if building.any() else top_prob.mean())

        level = overall_level(stats["pct_intact"], stats["pct_damaged"], stats["pct_destroyed"])

        # The model ran on a resized image; map its pixels back to the original
        pixel_to_crs = geo_transform @ rasterio.Affine.scale(src_w / full_w, src_h / full_h)
        geojson = damage_map_to_simple_geojson(damage_map, pixel_to_crs, crs)

        db = SessionLocal()
        try:
            assessment = DamageAssessment(
                event_id=event_id,
                assessed_at=datetime.utcnow(),
                damage_level=int(level),
                confidence_score=confidence,
                damage_zones_geojson=json.dumps(geojson),
                total_pixels_assessed=total,
                **stats,
            )
            db.add(assessment)
            db.commit()
            assessment_id = assessment.id
        finally:
            db.close()

        result = {
            "event_id": event_id,
            "assessment_id": assessment_id,
            "damage_level": level.label,
            "confidence_score": confidence,
            "zones_detected": len(geojson["features"]),
            "stats": stats,
        }
        if crs is None:
            result["warning"] = "The image has no CRS, so map positions are not real coordinates."
        TASK_STATUS[task_id] = {"state": "SUCCESS", "progress": 100, "result": result}

    except Exception as e:
        TASK_STATUS[task_id] = {"state": "FAILED", "error": str(e), "progress": 100}
        print(f"Inference task {task_id} failed: {e}")


def damage_map_to_simple_geojson(damage_map, pixel_to_crs, crs=None):
    """Outlines each building class as polygons, in longitude/latitude.

    pixel_to_crs maps (column, row) in damage_map to the image's CRS; points
    are then reprojected to EPSG:4326, which web maps expect.
    """
    import cv2
    from rasterio.warp import transform as warp_transform

    features = []
    for damage_class in BUILDING_CLASSES:
        mask = (damage_map == damage_class).astype(np.uint8)
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for contour in contours:
            if cv2.contourArea(contour) < 10:
                continue
            points = contour.reshape(-1, 2)
            if len(points) < 3:
                continue
            xs, ys = zip(*(pixel_to_crs @ (float(c) + 0.5, float(r) + 0.5) for c, r in points))
            if crs is not None and crs.to_epsg() != 4326:
                xs, ys = warp_transform(crs, "EPSG:4326", list(xs), list(ys))
            coords = [[float(x), float(y)] for x, y in zip(xs, ys)]
            coords.append(coords[0])
            features.append({
                "type": "Feature",
                "geometry": {"type": "Polygon", "coordinates": [coords]},
                "properties": {
                    "damage_level": int(damage_class),
                    "damage_label": damage_class.label,
                },
            })

    return {"type": "FeatureCollection", "features": features}


@router.post("", response_model=PredictResponse)
def trigger_inference(request: PredictRequest,
                      background_tasks: BackgroundTasks,
                      req: Request,
                      db=Depends(get_db)):

    event = db.query(DisasterEvent).filter_by(id=request.event_id).first()
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")

    task_id = f"task_{request.event_id}_{uuid.uuid4().hex[:12]}"
    TASK_STATUS[task_id] = {"state": "PENDING", "progress": 0}

    background_tasks.add_task(
        run_inference_background,
        task_id=task_id,
        event_id=request.event_id,
        optical_path=request.optical_path,
        sar_path=request.sar_path,
        model=getattr(req.app.state, 'model', None),
        device=getattr(req.app.state, 'device', torch.device('cpu')),
        config=getattr(req.app.state, 'config', {}),
    )

    return PredictResponse(
        event_id=request.event_id,
        task_id=task_id,
        status="PENDING",
        message="Inference queued as background task",
    )


@router.get("/status/{task_id}")
def get_task_status(task_id: str):
    status = TASK_STATUS.get(task_id)
    if not status:
        raise HTTPException(status_code=404, detail="Task not found")
    return status


@router.get("/results/{event_id}")
def get_results(event_id: int, db=Depends(get_db)):
    assessment = db.query(DamageAssessment)\
                   .filter_by(event_id=event_id)\
                   .order_by(DamageAssessment.assessed_at.desc())\
                   .first()
    if not assessment:
        raise HTTPException(status_code=404, detail="No assessment found")

    return {
        "event_id": event_id,
        "assessment_id": assessment.id,
        "assessed_at": assessment.assessed_at,
        "damage_level": DamageClass(assessment.damage_level).label,
        "confidence_score": assessment.confidence_score,
        "stats": {
            "pct_background": assessment.pct_background,
            "pct_intact": assessment.pct_intact,
            "pct_damaged": assessment.pct_damaged,
            "pct_destroyed": assessment.pct_destroyed,
        },
        "building_damage_pct": building_shares(
            assessment.pct_intact, assessment.pct_damaged, assessment.pct_destroyed
        ),
        "damage_zones": json.loads(assessment.damage_zones_geojson or "{}"),
    }


async def progress_generator(task_id: str, poll_seconds: float = 1.5,
                             max_duration: float = 3600) -> AsyncGenerator[str, None]:
    """Server-Sent Events stream of a task's progress."""
    start_time = time.time()

    while time.time() - start_time < max_duration:
        status = TASK_STATUS.get(task_id)
        if not status:
            yield f"data: {json.dumps({'state': 'NOT_FOUND', 'progress_percent': 0})}\n\n"
            break

        state = status.get("state", "PENDING")
        event_data = {
            "state": state,
            "progress_percent": status.get("progress", 0),
            "timestamp": datetime.utcnow().isoformat(),
        }
        if "error" in status:
            event_data["error"] = status["error"]
        if "result" in status:
            event_data["result"] = status["result"]

        yield f"data: {json.dumps(event_data)}\n\n"

        if state in ("SUCCESS", "FAILED"):
            break

        await asyncio.sleep(poll_seconds)


@router.get("/stream/{task_id}")
async def stream_progress(task_id: str):
    """Stream live inference progress via Server-Sent Events."""
    return StreamingResponse(
        progress_generator(task_id),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
