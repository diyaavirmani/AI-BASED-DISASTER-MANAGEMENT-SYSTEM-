# src/data_pipeline/preprocessor.py
# Turns raw optical + SAR images into the 9-channel input the damage model
# expects, and splits/stitches tiles for inference. The steps here must match
# the training notebook (notebooks/DisasterAI_Training.ipynb, cell 8) exactly,
# or the model sees different numbers from the ones it learned on.

import numpy as np
import rasterio
import cv2
from scipy.ndimage import uniform_filter


def load_geotiff(path):
    """Read a GeoTIFF. Returns (array of shape (bands, H, W), rasterio profile)."""
    with rasterio.open(path) as src:
        return src.read(), src.profile.copy()


def normalize_channel(ch):
    """Min-max scale a 2D array to [0, 1], the same formula as the notebook."""
    ch = ch.astype(np.float32)
    mn, mx = np.nanmin(ch), np.nanmax(ch)
    return (ch - mn) / (mx - mn + 1e-8)


# np.where computes both branches, so zero denominators raise warnings even
# though those pixels get 0.0; the errstate blocks silence just that.

def compute_ndvi(red, nir):
    d = nir + red
    with np.errstate(divide='ignore', invalid='ignore'):
        return np.clip(np.where(d > 0, (nir - red) / d, 0.0), -1.0, 1.0)

def compute_ndwi(green, nir):
    d = green + nir
    with np.errstate(divide='ignore', invalid='ignore'):
        return np.clip(np.where(d > 0, (green - nir) / d, 0.0), -1.0, 1.0)

def compute_sar_coherence(vv, vh, window=5):
    a = vv.astype(np.complex64)
    b = vh.astype(np.complex64)
    cross = uniform_filter(np.abs(a * np.conj(b)), size=window)
    pa    = uniform_filter(np.real(a * np.conj(a)), size=window)
    pb    = uniform_filter(np.real(b * np.conj(b)), size=window)
    denom = np.sqrt(pa * pb)
    with np.errstate(divide='ignore', invalid='ignore'):
        coh = np.where(denom > 0, cross / denom, 0.0)
    return np.clip(np.abs(coh), 0.0, 1.0).astype(np.float32)


def build_9channel_input(optical_array, sar_array, target_hw=512):
    """
    Converts raw optical + SAR arrays into the exact 9-channel
    input format the trained model expects.

    CHANNEL LAYOUT (same as the training notebook):
      ch 0: R          (optical, min-max)
      ch 1: G          (optical, min-max)
      ch 2: B          (optical, min-max)
      ch 3: VV_SAR     (SAR, min-max)
      ch 4: VH_SAR     (SAR, min-max)
      ch 5: NDVI       (from an estimated NIR, rescaled to [0,1])
      ch 6: NDWI       (from an estimated NIR, rescaled to [0,1])
      ch 7: |NIR_est - VV|, min-max (the notebook calls it pseudo NBR)
      ch 8: Coherence  ([0,1])

    Args:
      optical_array: (H, W, 3+) numpy array, pre-event RGB
      sar_array:     (H, W, 2) numpy array, post-event SAR (VV, VH), or None.
                     None fills the SAR channels with zeros; the model was
                     always trained with SAR, so expect worse results.
      target_hw:     resize to this square size (the notebook used 512)

    Returns:
      stacked: (target_hw, target_hw, 9) float32, values in [0,1]
    """

    H = target_hw

    # ── Resize optical to target_hw ───────────────────────────
    opt = optical_array.astype(np.float32)
    if opt.ndim == 2:
        opt = np.stack([opt, opt, opt], axis=-1)
    opt = opt[:, :, :3]  # Keep only RGB

    if opt.shape[0] != H or opt.shape[1] != H:
        opt = cv2.resize(opt, (H, H), interpolation=cv2.INTER_LINEAR)

    # ── Resize SAR or create zeros ────────────────────────────
    if sar_array is not None:
        sar = sar_array.astype(np.float32)
        if sar.ndim == 2:
            sar = np.stack([sar, sar], axis=-1)
        sar = sar[:, :, :2]
        if sar.shape[0] != H or sar.shape[1] != H:
            sar = np.stack([
                cv2.resize(sar[:,:,c], (H,H), interpolation=cv2.INTER_LINEAR)
                for c in range(2)
            ], axis=-1)
    else:
        # No SAR available: fill with zeros (see the docstring)
        sar = np.zeros((H, H, 2), dtype=np.float32)

    # ── Normalize optical and SAR (min-max per channel) ───────
    opt_norm = np.stack([normalize_channel(opt[:,:,c]) for c in range(3)], axis=-1)
    sar_norm = np.stack([normalize_channel(sar[:,:,c]) for c in range(2)], axis=-1)

    # ── Spectral indices ──────────────────────────────────────
    R, G, B = opt_norm[:,:,0], opt_norm[:,:,1], opt_norm[:,:,2]
    # BRIGHT has no NIR band, so NIR is estimated from RGB (as in training)
    NIR_approx = R * 0.4 + G * 0.3 + B * 0.3

    ndvi = (compute_ndvi(R, NIR_approx) + 1) / 2
    ndwi = (compute_ndwi(G, NIR_approx) + 1) / 2
    pseudo_nbr = normalize_channel(np.abs(NIR_approx - sar_norm[:,:,0]))
    coh  = compute_sar_coherence(sar_norm[:,:,0], sar_norm[:,:,1])

    # ── Stack into 9 channels ─────────────────────────────────
    stacked = np.concatenate([
        opt_norm,                       # ch 0,1,2
        sar_norm,                       # ch 3,4
        ndvi[:,:,np.newaxis],           # ch 5
        ndwi[:,:,np.newaxis],           # ch 6
        pseudo_nbr[:,:,np.newaxis],     # ch 7
        coh[:,:,np.newaxis]             # ch 8
    ], axis=-1).astype(np.float32)

    return stacked


def tile_array(array, tile_size=256, overlap=32):
    """Split array into overlapping tiles. Returns tiles + positions."""
    H, W   = array.shape[:2]
    if H < tile_size or W < tile_size:
        raise ValueError(f"image {H}x{W} is smaller than the tile size {tile_size}")
    if not 0 <= overlap < tile_size:
        raise ValueError(f"overlap must be between 0 and tile_size - 1, got {overlap}")
    stride = tile_size - overlap
    tiles, positions = [], []
    y = 0
    while y < H:
        ys = min(y, H - tile_size)
        ye = ys + tile_size
        x  = 0
        while x < W:
            xs = min(x, W - tile_size)
            xe = xs + tile_size
            tiles.append(array[ys:ye, xs:xe])
            positions.append((ys, ye, xs, xe))
            x += stride
        y += stride
    return tiles, positions


def stitch_probabilities(tile_predictions, positions,
                          full_h, full_w, num_classes=4, overlap=32):
    """
    Reassembles per-tile class probabilities into one (num_classes, H, W) map.

    Each tile drops a margin of overlap // 2 pixels on the sides it shares
    with a neighbour, to avoid tile-edge artefacts. Sides on the image border
    are kept, so every pixel gets a prediction.
    """
    margin = overlap // 2
    output = np.zeros((num_classes, full_h, full_w), dtype=np.float32)
    count  = np.zeros((full_h, full_w), dtype=np.float32)

    for pred, (ys, ye, xs, xe) in zip(tile_predictions, positions):
        # pred shape: (num_classes, tile_h, tile_w)
        top    = margin if ys > 0 else 0
        bottom = margin if ye < full_h else 0
        left   = margin if xs > 0 else 0
        right  = margin if xe < full_w else 0

        tile_h, tile_w = ye - ys, xe - xs
        output[:, ys + top:ye - bottom, xs + left:xe - right] += \
            pred[:, top:tile_h - bottom, left:tile_w - right]
        count[ys + top:ye - bottom, xs + left:xe - right] += 1

    # Average overlapping regions
    count = np.maximum(count, 1)
    return output / count[np.newaxis, :, :]


def stitch_tiles(tile_predictions, positions,
                  full_h, full_w, num_classes=4, overlap=32):
    """Like stitch_probabilities, but returns the (H, W) class map."""
    probs = stitch_probabilities(tile_predictions, positions,
                                 full_h, full_w, num_classes, overlap)
    return probs.argmax(axis=0).astype(np.uint8)
