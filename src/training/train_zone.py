"""Training script for zone/area prediction models.

This module handles training and validation of LSTM-based models that predict
geographic zones likely to be affected by disasters using time-series satellite
data and historical event patterns.
"""

import logging
from typing import Optional, Tuple, Dict, Any

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def train_zone_predictor(
    train_data: Optional[list] = None,
    val_data: Optional[list] = None,
    epochs: int = 20,
    sequence_length: int = 10
) -> Tuple[str, Dict[str, Any]]:
    """Train a zone prediction model using LSTM architecture.

    Parameters
    ----------
    train_data : Optional[list]
        Training time-series data with zone labels.
    val_data : Optional[list]
        Validation time-series data.
    epochs : int
        Number of training epochs. Default is 20.
    sequence_length : int
        Length of input time sequences. Default is 10.

    Returns
    -------
    Tuple[str, Dict[str, Any]]
        Tuple of (model_path, metrics) where metrics contains validation loss
        and accuracy.

    Notes
    -----
    Not implemented. This used to return a made-up path and zero metrics.
    The LSTM is trained in notebooks/DisasterAI_LSTM_Training.ipynb for now;
    a real training script comes with the phase 4 risk model.
    """
    raise NotImplementedError(
        "train_zone_predictor is not implemented; the LSTM is trained in "
        "notebooks/DisasterAI_LSTM_Training.ipynb (phase 4 replaces it)"
    )
