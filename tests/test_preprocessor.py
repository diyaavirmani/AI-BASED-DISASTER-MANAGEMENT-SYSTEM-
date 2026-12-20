"""The app must prepare images exactly as the training notebook did."""

import cv2
import numpy as np
import pytest
from scipy.ndimage import uniform_filter

from src.data_pipeline.preprocessor import (
    build_9channel_input,
    stitch_probabilities,
    stitch_tiles,
    tile_array,
)


# ── Reference: copied from notebooks/DisasterAI_Training.ipynb, cell 8 ──────

def nb_load_resize(arr, target_hw):
    interp = cv2.INTER_NEAREST if arr.ndim == 2 else cv2.INTER_LINEAR
    return cv2.resize(arr.astype(np.float32), (target_hw, target_hw), interpolation=interp)


def nb_normalize_channel(ch):
    mn = np.nanmin(ch)
    mx = np.nanmax(ch)
    return (ch - mn) / (mx - mn + 1e-8)


def nb_compute_ndvi(red, nir):
    d = red + nir
    return np.where(d > 0, (nir - red) / d, 0.0)


def nb_compute_ndwi(green, nir):
    d = green + nir
    return np.where(d > 0, (green - nir) / d, 0.0)


def nb_compute_sar_coherence(vv, vh, window=5):
    a = vv.astype(np.complex64)
    b = vh.astype(np.complex64)
    cross = uniform_filter(np.abs(a * np.conj(b)), size=window)
    pa = uniform_filter(np.real(a * np.conj(a)), size=window)
    pb = uniform_filter(np.real(b * np.conj(b)), size=window)
    denom = np.sqrt(pa * pb)
    coh = np.where(denom > 0, cross / denom, 0.0)
    return np.clip(np.abs(coh), 0.0, 1.0)


def notebook_stack(optical, sar, target_hw):
    opt = nb_load_resize(optical, target_hw)[:, :, :3]
    sar = nb_load_resize(sar, target_hw)[:, :, :2]
    opt_norm = np.stack([nb_normalize_channel(opt[:, :, c]) for c in range(3)], axis=-1)
    sar_norm = np.stack([nb_normalize_channel(sar[:, :, c]) for c in range(2)], axis=-1)
    R, G, B = opt_norm[:, :, 0], opt_norm[:, :, 1], opt_norm[:, :, 2]
    nir_approx = 0.4 * R + 0.3 * G + 0.3 * B
    ndvi = (nb_compute_ndvi(R, nir_approx) + 1) / 2
    ndwi = (nb_compute_ndwi(G, nir_approx) + 1) / 2
    pseudo_nbr = nb_normalize_channel(np.abs(nir_approx - sar_norm[:, :, 0]))
    coh = nb_compute_sar_coherence(sar_norm[:, :, 0], sar_norm[:, :, 1])
    return np.concatenate([
        opt_norm, sar_norm, ndvi[:, :, None], ndwi[:, :, None],
        pseudo_nbr[:, :, None], coh[:, :, None],
    ], axis=-1).astype(np.float32)


# ── Tests ────────────────────────────────────────────────────────────────

def test_nine_channels_match_the_training_notebook():
    rng = np.random.default_rng(0)
    optical = rng.integers(0, 2048, size=(300, 280, 4)).astype(np.float32)
    sar = rng.normal(-12, 4, size=(300, 280, 2)).astype(np.float32)  # dB-like values

    app = build_9channel_input(optical, sar, target_hw=128)
    ref = notebook_stack(optical, sar, target_hw=128)

    assert app.shape == (128, 128, 9)
    np.testing.assert_allclose(app, ref, atol=1e-5)


def test_missing_sar_gives_zero_sar_channels():
    rng = np.random.default_rng(1)
    optical = rng.random((64, 64, 3)).astype(np.float32)
    out = build_9channel_input(optical, None, target_hw=64)
    assert out.shape == (64, 64, 9)
    assert np.all(out[:, :, 3:5] == 0)


@pytest.mark.parametrize("overlap", [0, 32])
def test_tiles_stitch_back_to_every_pixel(overlap):
    rng = np.random.default_rng(2)
    h, w, tile = 300, 260, 128
    truth = rng.integers(0, 4, size=(h, w))
    image = np.zeros((h, w, 9), dtype=np.float32)

    tiles, positions = tile_array(image, tile_size=tile, overlap=overlap)
    assert all(t.shape == (tile, tile, 9) for t in tiles)

    one_hot = np.eye(4, dtype=np.float32)[truth].transpose(2, 0, 1)  # (4, H, W)
    preds = [one_hot[:, ys:ye, xs:xe] for ys, ye, xs, xe in positions]

    probs = stitch_probabilities(preds, positions, h, w, num_classes=4, overlap=overlap)
    np.testing.assert_allclose(probs.sum(axis=0), 1.0)  # every pixel, edges included
    np.testing.assert_array_equal(stitch_tiles(preds, positions, h, w, 4, overlap), truth)


def test_tile_array_rejects_images_smaller_than_a_tile():
    with pytest.raises(ValueError):
        tile_array(np.zeros((100, 300, 9)), tile_size=128)
