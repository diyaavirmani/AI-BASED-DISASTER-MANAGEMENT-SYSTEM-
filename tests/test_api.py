"""Smoke tests: the app starts, and every route answers with the right shape."""

import json

import numpy as np
import pytest
import rasterio
import torch
from fastapi.testclient import TestClient
from rasterio.transform import from_origin
from rasterio.warp import transform as warp_transform

from src.api import main
from src.api.main import app
from src.core.damage import DamageClass
from src.database.connection import SessionLocal
from src.database.models import CrowdsourceReport, DamageAssessment

EXPECTED_ROUTES = {
    "/health",
    "/api/disasters",
    "/api/disasters/{event_id}",
    "/api/disasters/{event_id}/damage-map",
    "/api/disasters/{event_id}/summary",
    "/api/disasters/{event_id}/alerts",
    "/api/disasters/{event_id}/status",
    "/api/resources",
    "/api/resources/allocate/{event_id}",
    "/api/resources/deploy",
    "/api/resources/deployments/{event_id}",
    "/api/resources/deployments/{deployment_id}/status",
    "/api/predict",
    "/api/predict/status/{task_id}",
    "/api/predict/results/{event_id}",
    "/api/predict/stream/{task_id}",
}


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    # Point the app at a weights file that does not exist, whatever is on disk
    paths = main.CONFIG["paths"]
    original = paths["active_checkpoint"]
    paths["active_checkpoint"] = str(tmp_path_factory.mktemp("weights") / "missing.pth")
    try:
        with TestClient(app) as c:
            yield c
    finally:
        paths["active_checkpoint"] = original


def new_event(client, name="Test quake"):
    r = client.post("/api/disasters", json={"event_type": "earthquake", "name": name})
    assert r.status_code == 201, r.text
    return r.json()


def square_geojson(lon, lat, level, size=0.001):
    ring = [[lon, lat], [lon + size, lat], [lon + size, lat + size], [lon, lat + size], [lon, lat]]
    return {"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]},
            "properties": {"damage_level": level}}


def add_assessment(event_id):
    db = SessionLocal()
    try:
        a = DamageAssessment(
            event_id=event_id, damage_level=int(DamageClass.DESTROYED), confidence_score=0.8,
            total_pixels_assessed=1000, pct_background=50.0, pct_intact=10.0,
            pct_damaged=10.0, pct_destroyed=30.0,
            damage_zones_geojson=json.dumps({"type": "FeatureCollection", "features": [
                square_geojson(37.0, 37.0, 3), square_geojson(37.01, 37.0, 2)]}),
        )
        db.add(a)
        db.add(CrowdsourceReport(event_id=event_id, source="reddit", text="Bridge collapsed",
                                 severity_label="severe", latitude=37.0, longitude=37.0))
        db.commit()
        return a.id
    finally:
        db.close()


# ── Startup ──────────────────────────────────────────────────────────────

def test_every_route_is_registered_once_with_one_prefix(client):
    assert set(app.openapi()["paths"]) == EXPECTED_ROUTES


def test_health_explains_why_the_model_is_not_loaded(client):
    body = client.get("/health").json()
    assert body["status"] == "ok"
    assert body["model_loaded"] is False
    assert body["weights_found"] is False
    assert "no weights file" in body["model_error"]


# ── Events ───────────────────────────────────────────────────────────────

def test_new_events_are_listed_whatever_their_status(client):
    event = new_event(client, "Listed quake")
    assert event["status"] == "pending"
    listing = client.get("/api/disasters").json()
    assert event["id"] in [e["id"] for e in listing["events"]]
    assert client.get(f"/api/disasters/{event['id']}").json()["name"] == "Listed quake"
    assert client.get("/api/disasters/999999").status_code == 404


def test_event_status_can_be_changed(client):
    event = new_event(client)
    r = client.patch(f"/api/disasters/{event['id']}/status", params={"new_status": "active"})
    assert r.json()["status"] == "active"
    r = client.patch(f"/api/disasters/{event['id']}/status", params={"new_status": "bogus"})
    assert r.status_code == 422


def test_event_without_assessments_answers_with_empty_data(client):
    event_id = new_event(client)["id"]
    summary = client.get(f"/api/disasters/{event_id}/summary").json()
    assert summary["assessments"] == 0 and summary["building_damage_pct"] is None
    assert client.get(f"/api/disasters/{event_id}/damage-map").json()["features"] == []
    assert client.get(f"/api/disasters/{event_id}/alerts").json() == []
    allocation = client.get(f"/api/resources/allocate/{event_id}").json()
    assert allocation["recommendations"] == [] and "warning" in allocation
    assert client.get(f"/api/resources/deployments/{event_id}").json()["deployments"] == []
    assert client.get(f"/api/predict/results/{event_id}").status_code == 404


def test_event_with_an_assessment(client):
    event_id = new_event(client)["id"]
    zone_id = add_assessment(event_id)

    features = client.get(f"/api/disasters/{event_id}/damage-map").json()["features"]
    # Each polygon keeps its own class
    assert [f["properties"]["damage_label"] for f in features] == ["destroyed", "damaged"]

    summary = client.get(f"/api/disasters/{event_id}/summary").json()
    assert summary["overall_damage_level"] == "destroyed"
    assert summary["building_damage_pct"] == {"intact": 20.0, "damaged": 20.0, "destroyed": 60.0}
    assert summary["model_confidence"] == 0.8

    [alert] = client.get(f"/api/disasters/{event_id}/alerts").json()
    assert alert["message"] == "Bridge collapsed" and alert["type"] == "crowdsource"

    results = client.get(f"/api/predict/results/{event_id}").json()
    assert results["assessment_id"] == zone_id and results["damage_level"] == "destroyed"


# ── Resources ────────────────────────────────────────────────────────────

def test_allocate_deploy_and_track(client):
    event_id = new_event(client)["id"]
    zone_id = add_assessment(event_id)

    assert client.post("/api/resources", json={"resource_type": "unicorns", "quantity": 1}).status_code == 422
    rescue = client.post("/api/resources", json={
        "resource_type": "search_and_rescue", "quantity": 4, "latitude": 37.1, "longitude": 37.0,
    }).json()
    assert client.get("/api/resources").json()["total"] >= 1

    allocation = client.get(f"/api/resources/allocate/{event_id}").json()
    rec = next(r for r in allocation["recommendations"] if r["zone_id"] == zone_id)
    assert rec["zone_damage_level"] == "destroyed"
    assert any(p["resource_id"] == rescue["id"] for p in rec["recommended_resources"])
    assert isinstance(rec["estimated_arrival_minutes"], int)

    too_many = {"resource_id": rescue["id"], "zone_id": zone_id, "quantity_deployed": 99}
    assert client.post("/api/resources/deploy", json=too_many).status_code == 422

    r = client.post("/api/resources/deploy",
                    json={"resource_id": rescue["id"], "zone_id": zone_id, "quantity_deployed": 2})
    assert r.status_code == 200, r.text
    deployment = r.json()
    assert deployment["event_id"] == event_id and deployment["remaining_quantity"] == 2

    tracked = client.get(f"/api/resources/deployments/{event_id}").json()
    assert [d["deployment_id"] for d in tracked["deployments"]] == [deployment["deployment_id"]]

    r = client.patch(f"/api/resources/deployments/{deployment['deployment_id']}/status",
                     params={"new_status": "completed"})
    assert r.json()["completed_at"] is not None


# ── Prediction ───────────────────────────────────────────────────────────

def test_predict_without_a_model_fails_clearly(client):
    event_id = new_event(client)["id"]
    r = client.post("/api/predict", json={"event_id": event_id, "optical_path": "nowhere.tif"})
    assert r.status_code == 200 and r.json()["status"] == "PENDING"
    task_id = r.json()["task_id"]

    # TestClient runs background tasks before returning
    status = client.get(f"/api/predict/status/{task_id}").json()
    assert status["state"] == "FAILED" and "No model weights" in status["error"]

    stream = client.get(f"/api/predict/stream/{task_id}")
    assert '"state": "FAILED"' in stream.text

    assert client.get("/api/predict/status/unknown").status_code == 404
    assert client.post("/api/predict", json={"event_id": 999999, "optical_path": "x.tif"}).status_code == 404


class BrightIsDestroyed(torch.nn.Module):
    """Stand-in model: calls a pixel destroyed when its red channel is bright."""

    def forward(self, x):
        logits = torch.zeros(x.shape[0], 4, x.shape[2], x.shape[3])
        bright = x[:, 0] > 0.5
        logits[:, int(DamageClass.DESTROYED)] = bright.float() * 10
        logits[:, int(DamageClass.BACKGROUND)] = (~bright).float() * 10
        return logits


def test_inference_end_to_end_puts_damage_in_the_right_place(client, tmp_path):
    # 400 x 400 px image at 1 m per pixel in UTM zone 33N, with a bright
    # 100 x 100 px square at rows 100-199, columns 200-299
    left, top = 500_000.0, 4_000_000.0
    optical = np.full((3, 400, 400), 100, dtype=np.uint16)
    optical[0, 100:200, 200:300] = 1000
    path = tmp_path / "pre.tif"
    with rasterio.open(path, "w", driver="GTiff", height=400, width=400, count=3,
                       dtype="uint16", crs="EPSG:32633",
                       transform=from_origin(left, top, 1.0, 1.0)) as dst:
        dst.write(optical)

    event_id = new_event(client)["id"]
    saved = (app.state.model, app.state.config)
    app.state.model = BrightIsDestroyed()
    app.state.config = {"preprocessing": {"target_hw": 256}, "model": {"tile_size": 128}}
    try:
        r = client.post("/api/predict", json={"event_id": event_id, "optical_path": str(path)})
        status = client.get(f"/api/predict/status/{r.json()['task_id']}").json()
    finally:
        app.state.model, app.state.config = saved

    assert status["state"] == "SUCCESS", status
    result = status["result"]
    assert sum(result["stats"].values()) == pytest.approx(100.0)
    assert result["stats"]["pct_destroyed"] == pytest.approx(100 * 100 * 100 / 400 ** 2, rel=0.05)
    assert result["damage_level"] == "destroyed"
    assert 0.9 < result["confidence_score"] <= 1.0

    [feature] = client.get(f"/api/disasters/{event_id}/damage-map").json()["features"]
    assert feature["properties"]["damage_label"] == "destroyed"
    lons, lats = zip(*feature["geometry"]["coordinates"][0])

    # Where the bright square really is, in longitude/latitude
    xs = [left + 200, left + 300]
    ys = [top - 200, top - 100]
    exp_lons, exp_lats = warp_transform("EPSG:32633", "EPSG:4326", xs, ys)
    tol = 5e-5  # about 5 m
    assert min(lons) == pytest.approx(min(exp_lons), abs=tol)
    assert max(lons) == pytest.approx(max(exp_lons), abs=tol)
    assert min(lats) == pytest.approx(min(exp_lats), abs=tol)
    assert max(lats) == pytest.approx(max(exp_lats), abs=tol)
