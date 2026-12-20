"""Loading trained damage-model weights.

The training notebook saves a bundle such as
{"epoch": ..., "model_state": ..., "optimizer_state": ...}, and
src/training/train_damage.py saves {"model_state_dict": ...}. Both, and a
bare state dict, are accepted here.
"""

import copy
from pathlib import Path

import torch

STATE_DICT_KEYS = ("model_state", "model_state_dict", "state_dict")


def require_weights_file(checkpoint_path) -> Path:
    path = Path(checkpoint_path)
    if not path.is_file():
        raise FileNotFoundError(f"no weights file at '{path}'")
    return path


def config_without_pretrained(config: dict) -> dict:
    """Copy of the config with encoder_weights set to None.

    When trained weights are about to be loaded, downloading ImageNet
    weights first is wasted time and fails offline.
    """
    config = copy.deepcopy(config)
    section = config["model"] if "model" in config else config
    section["encoder_weights"] = None
    return config


def extract_state_dict(checkpoint):
    if not isinstance(checkpoint, dict):
        raise TypeError(f"expected a dict of weights, got {type(checkpoint).__name__}")
    for key in STATE_DICT_KEYS:
        if isinstance(checkpoint.get(key), dict):
            return checkpoint[key]
    return checkpoint


def load_weights(model, checkpoint_path, device="cpu"):
    path = require_weights_file(checkpoint_path)
    checkpoint = torch.load(path, map_location=device)
    model.load_state_dict(extract_state_dict(checkpoint))
    model.to(device)
    model.eval()
    return model
