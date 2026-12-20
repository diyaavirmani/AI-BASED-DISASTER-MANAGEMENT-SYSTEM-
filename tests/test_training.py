import numpy as np
import pytest
import torch

from src.models.losses import CombinedLoss
from src.training.metrics import compute_all_metrics, compute_iou
from src.training.train_zone import train_zone_predictor


def test_combined_loss_is_lower_for_correct_predictions():
    target = torch.randint(0, 4, (2, 16, 16))
    correct = torch.nn.functional.one_hot(target, 4).permute(0, 3, 1, 2).float() * 10
    wrong = torch.roll(correct, shifts=1, dims=1)

    loss_fn = CombinedLoss()
    assert loss_fn(correct, target) < 0.1
    assert loss_fn(wrong, target) > loss_fn(correct, target)


def test_iou_is_one_for_identical_maps():
    labels = np.array([0, 1, 2, 3, 0, 1, 2, 3])
    assert compute_iou(labels, labels)["iou"]["mean_iou"] == 1.0


def test_metrics_on_a_known_example():
    preds = np.array([0, 0, 1, 1])
    target = np.array([0, 1, 1, 1])
    metrics = compute_all_metrics(preds, target, num_classes=2)
    assert metrics["iou"]["class_0"] == pytest.approx(1 / 2)
    assert metrics["iou"]["class_1"] == pytest.approx(2 / 3)
    assert metrics["accuracy"] == pytest.approx(3 / 4)


def test_zone_training_is_not_faked():
    with pytest.raises(NotImplementedError):
        train_zone_predictor()


def test_training_scripts_import():
    # These used to fail on import (a missing module and code that ran at import)
    import src.data_pipeline.dataset_builder  # noqa: F401
    import src.training.train_damage  # noqa: F401
