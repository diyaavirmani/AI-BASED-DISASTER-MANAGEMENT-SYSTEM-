# src/api/main.py — FastAPI app: loads the config, the database and the model

from contextlib import asynccontextmanager
from pathlib import Path

import torch
import yaml
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api.routes import disasters, predict, resources

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = REPO_ROOT / "configs" / "config.yaml"


def load_config(path: Path = CONFIG_PATH) -> dict:
    with open(path) as f:
        return yaml.safe_load(f)


def resolve_path(path: str) -> Path:
    """Paths in the config are relative to the repo root."""
    p = Path(path)
    return p if p.is_absolute() else REPO_ROOT / p


CONFIG = load_config()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Set up the database and try to load the model on startup."""
    from src.database.connection import init_db
    init_db()

    arch = CONFIG["model"]["architecture"]
    weights_setting = CONFIG["paths"]["active_checkpoint"]
    weights = resolve_path(weights_setting)
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

    app.state.config = CONFIG
    app.state.device = device
    app.state.weights_path = weights
    app.state.weights_setting = weights_setting
    app.state.model = None
    app.state.model_error = None

    try:
        if arch == "unet":
            from src.models.unet import load_trained_model
        elif arch == "hrnet":
            from src.models.hrnet import load_trained_model
        else:
            raise ValueError(f"unknown model.architecture '{arch}' in config.yaml")
        app.state.model = load_trained_model(weights, CONFIG, device)
        print(f"Model loaded ({arch}) from {weights_setting} on {device}.")
    except Exception as e:
        # The API still starts without a model; /health says why.
        # Show the path as written in the config, not the full disk path
        app.state.model_error = f"{type(e).__name__}: {e}".replace(str(weights), weights_setting)
        print(f"Model not loaded: {app.state.model_error}")

    yield


app = FastAPI(title="DisasterAI API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CONFIG["api"]["cors_origins"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Each router's prefix is set here, once
app.include_router(disasters.router, prefix="/api/disasters", tags=["disasters"])
app.include_router(resources.router, prefix="/api/resources", tags=["resources"])
app.include_router(predict.router, prefix="/api/predict", tags=["predict"])


@app.get("/health")
def health():
    weights = getattr(app.state, "weights_path", None)
    return {
        "status": "ok",
        "model_loaded": getattr(app.state, "model", None) is not None,
        "model_error": getattr(app.state, "model_error", None),
        "weights_path": getattr(app.state, "weights_setting", None),
        "weights_found": bool(weights and Path(weights).is_file()),
        "device": str(getattr(app.state, "device", "cpu")),
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("src.api.main:app", host="127.0.0.1", port=8000, reload=True)
