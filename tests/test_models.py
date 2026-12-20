import numpy as np
import pytest
import torch

import src.models.unet as unet_module
from src.models.hrnet import HRNetSegmentationModel
from src.models.unet import DamageSegmentationModel, get_model, load_trained_model
from src.models.zone_predictor import ZonePredictorLSTM, prepare_zone_features

# Small encoders and no ImageNet download, so the tests run fast and offline
UNET_CONFIG = {"model": {"encoder_name": "resnet18", "encoder_weights": None, "in_channels": 9}}


def test_unet_outputs_four_classes_per_pixel():
    model = DamageSegmentationModel(UNET_CONFIG).eval()
    with torch.no_grad():
        out = model(torch.randn(1, 9, 64, 64))
    assert out.shape == (1, 4, 64, 64)


def test_hrnet_outputs_four_classes_per_pixel():
    config = {"model": {"hrnet_width": "18_small", "encoder_weights": None, "in_channels": 9}}
    model = HRNetSegmentationModel(config).eval()
    with torch.no_grad():
        out = model(torch.randn(1, 9, 64, 64))
    assert out.shape == (1, 4, 64, 64)


@pytest.mark.parametrize("wrap", [
    lambda sd: sd,                                    # bare weights
    lambda sd: {"epoch": 3, "model_state": sd},       # training notebook bundle
    lambda sd: {"model_state_dict": sd},              # train_damage.py bundle
])
def test_load_trained_model_accepts_each_save_format(tmp_path, monkeypatch, wrap):
    source = get_model(UNET_CONFIG)
    path = tmp_path / "weights.pth"
    torch.save(wrap(source.state_dict()), path)

    # encoder_weights "imagenet" must not trigger a download when loading
    real_unet = unet_module.smp.Unet

    def unet_without_download(*args, **kwargs):
        assert kwargs["encoder_weights"] is None
        return real_unet(*args, **kwargs)

    monkeypatch.setattr(unet_module.smp, "Unet", unet_without_download)
    config = {"model": {**UNET_CONFIG["model"], "encoder_weights": "imagenet"}}
    loaded = load_trained_model(path, config, "cpu")

    x = torch.randn(1, 9, 64, 64)
    source.eval()
    with torch.no_grad():
        torch.testing.assert_close(loaded(x), source(x))
    assert not loaded.training


def test_load_trained_model_reports_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError, match="no weights file"):
        load_trained_model(tmp_path / "missing.pth", UNET_CONFIG, "cpu")


def test_zone_lstm_outputs_one_risk_score_per_sequence():
    model = ZonePredictorLSTM({"zone_input_size": 8, "zone_hidden_size": 16, "zone_num_layers": 2})
    out = model(torch.randn(3, 30, 8))
    assert out.shape == (3, 1)
    assert torch.all((out >= 0) & (out <= 1))


def test_zone_features_are_not_faked():
    with pytest.raises(NotImplementedError):
        prepare_zone_features("zone_1", np.datetime64("2026-01-01"))
