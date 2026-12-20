# DisasterAI: damage mapping for disaster response

DisasterAI compares satellite images from before and after a disaster,
including radar images that see through clouds and at night, to find
damaged and destroyed buildings. The goal is a tool that a district disaster
cell or a relief organisation's mapping team could use to see where help is
needed first, combined with reports from people on the ground and a plan for
sending response teams.

> **Status: research prototype, being rebuilt.** The API starts, every
> address answers, and the dashboard shows whatever is in the database. No
> trained weights are published yet, so out of the box the app runs without
> a damage model and says so at `/health`. The table below is strict about
> what works. The rebuild is happening in this repository, one reviewed
> change at a time.

## What works today

| Part | Status | Notes |
|---|---|---|
| Damage model training (`notebooks/DisasterAI_Training.ipynb`) | Works, with known issues | U-Net and HRNet train on BRIGHT in Colab. The notebook's class names are wrong (see Results) and the scores are not comparable with published ones yet. |
| API server (`src/api/`) | Works | Starts, and every address answers; a test calls each one. Inference runs as a background task whose status is kept in memory, so run a single process. |
| Damage model inside the app | Works once weights are added | Put the weights at `models/checkpoints/active_model.pth` (none are published yet). The loader reads the notebook's checkpoint, and images are prepared exactly as in training (a test compares the two). `/health` says whether the model loaded and, if not, why. |
| Dashboard (`frontend/`) | Works | Map, damage metrics, alert feed and resource panel read the API and refresh every 30 seconds. The map uses free OpenFreeMap tiles, so no key is needed. It is empty until an event has an assessment. |
| Resource planner (`src/models/resource_allocator.py`) | Works, simple | Ranks zones by building damage (and population when known) and picks the nearest resource of each needed type. Distances and times are straight-line estimates; no road network is used yet. |
| LSTM risk predictor | Experimental, not usable | Trained on 32 examples and scored AUC 0.516, no better than chance. Its feature builder in `src/models/zone_predictor.py` used random numbers; it now raises an error instead. |
| Satellite and Landsat fetchers (`src/data_pipeline/`) | Written, not connected | Not called by the app. They save images without map coordinates and fetch only dates before the disaster. |
| Social media collection | Written, not connected | X and Reddit clients exist but are not called. X is now paid and Reddit's public API is closing. |
| Severity resolver | Experimental, not used | First answer wins, and the text layer does not understand negation ("no severe damage"). See [docs/SEVERITY.md](docs/SEVERITY.md). |
| Text filter (`nlp_filter.py`) | Basic | Whole-word keyword filter; a trained classifier comes later. |
| Tests and CI | Passing | `make check` and GitHub Actions run lint, compile, import and 84 tests, including a call to every API address and a full inference run on a small test image. |

## Quick start

You need Python 3.11 and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/diyaavirmani/AI-BASED-DISASTER-MANAGEMENT-SYSTEM-.git
cd AI-BASED-DISASTER-MANAGEMENT-SYSTEM-
make install   # creates .venv and installs the pinned packages
make check     # lint, compile, import the API, run the tests
```

`make help` lists the other commands. Copy `.env.example` to `.env` and
fill in only the keys you need; never commit `.env`.

To run the app:

```bash
make run   # API at http://127.0.0.1:8000, interactive docs at /docs
make web   # dashboard at http://localhost:5173 (needs Node.js 20 or newer)
```

`make docker` is meant to start both with Docker Compose instead.

The dashboard stays empty until there is data. Create an event, then run
an assessment on a pre-event optical image and a post-event SAR image (this
needs the model weights):

```bash
curl -X POST http://127.0.0.1:8000/api/disasters \
  -H 'Content-Type: application/json' \
  -d '{"event_type": "earthquake", "name": "Test event"}'

curl -X POST http://127.0.0.1:8000/api/predict \
  -H 'Content-Type: application/json' \
  -d '{"event_id": 1, "optical_path": "data/raw/pre.tif", "sar_path": "data/raw/post.tif"}'
```

A "replay mode" that loads one past disaster from BRIGHT onto the map in
one step is the next milestone of the rebuild.

Dependencies are pinned in `requirements.txt` (the app) and
`requirements-dev.txt` (adds training, export and test tools). To change
them, edit `requirements.in` or `requirements-dev.in` and run `make lock`.
Intel Macs get older builds of a few packages (PyTorch 2.2.2 among them)
because newer ones are not published for that platform.

## Data

### BRIGHT (damage model)

The damage model is trained on **BRIGHT**, an open dataset of before and
after image pairs from 14 disasters worldwide: 4,246 pairs of
1024 × 1024 tiles at 0.3–1 m per pixel, covering about 385,000 buildings.
Each pair has an optical (normal colour) image from before the event and a
SAR (radar) image from after it. Every pixel is labelled:

| Label | Meaning |
|---|---|
| 0 | Background (not a building) |
| 1 | Intact building |
| 2 | Damaged building |
| 3 | Destroyed building |

BRIGHT's code is Apache-2.0. The data licence depends on the source. The
dataset card's licence section says most optical images (from Maxar) and
their labels are **CC BY-NC 4.0, so non-commercial use only**; the SAR
images and La Palma's optical images are CC BY 4.0. (The card's metadata tag
says CC BY-SA 4.0, but the licence section is more specific.) To be safe,
treat the data, and models trained on it, as non-commercial. Optical images
for three events (Ukraine, Myanmar and Mexico) are not in the download and
must be fetched separately, as BRIGHT's tutorial explains.
Paper: Chen et al., *BRIGHT*, Earth System Science Data, 2025
(arXiv 2501.06019). Code: github.com/ChenHongruixuan/BRIGHT.

![BRIGHT dataset overview](docs/images/bright_dataset.png)

### Weather and seismic series (LSTM experiment)

The LSTM notebook built 30-day series of 22 weather and earthquake features
for 16 places (8 with a disaster, 8 without) from Open-Meteo, USGS and
GDACS. This is far too little data to learn from, and one of the
"disasters" is an explosion that no weather could predict, so the
experiment is kept only as a record.

## Results so far

These are the notebook's own numbers. Treat them as a starting point, not
as results to compare with papers.

| Model | Validation mIoU (notebook) |
|---|---|
| U-Net (ResNet-50 encoder) | 0.4247 |
| HRNet (W32) | 0.4134 |

Why they are not comparable yet:

- The notebook names the classes `no_damage, minor, major, destroyed`, but
  BRIGHT's labels are background, intact, damaged and destroyed. So "minor
  damage" in the old outputs means "intact building". The app now uses
  BRIGHT's names everywhere (`src/core/damage.py`); the notebook keeps the
  old ones until the model is retrained.
- The score is averaged over batches of four tiles, validation tiles with
  little building area are dropped, and the official test split is never
  used. Published BRIGHT scores use the whole test split at once.
- Images are shrunk from 1024 to 512 pixels before training, which hides
  small buildings and fine damage.

The sample predictions below show only class 1 (intact buildings), so they
show building detection, not damage detection.

![Sample predictions](docs/images/prediction_examples.png)

For reference, the BRIGHT paper reports about 64–68 mIoU (on a 0–100 scale)
on its standard split, and below 40 when a disaster is held out of training
entirely.

The LSTM risk model scored AUC 0.516 on its validation set, which is chance
level; its ROC curve below is the diagonal of a random guess.

![LSTM evaluation](docs/images/lstm_evaluation.png)

## Limits

- Damage mapping needs images sharper than about 1 m per pixel. Free
  Sentinel-2 images are 10 m per pixel, where a house is about one pixel.
- Models trained on past disasters do much worse on new ones. Any output
  for a new event needs a human check.
- Posts from social media are unverified and are never used on their own.
- This is a research prototype, not a tool for real emergencies.

## Repository layout

```
src/
  api/              FastAPI app, routes and request schemas
  core/             damage class names shared by every part
  database/         SQLAlchemy models and the SQLite connection
  data_pipeline/    satellite, Landsat and social media fetchers, image
                    preprocessing, text filter, severity resolver
  models/           U-Net, HRNet, LSTM risk model, resource planner
  training/         training loops, augmentation, metrics, evaluation
frontend/           React and Vite dashboard
notebooks/          Colab training notebooks (damage model, LSTM)
configs/            config.yaml
scripts/            ONNX export
tests/              pytest tests
docs/               SEVERITY.md, images, archive/ (old build logs)
.claude/skills/     project audit skill (security, slop and README checks)
.github/workflows/  CI
```

## Roadmap

1. **Make it run and make it honest** (weeks 1–2): fix the start-up crashes
   and addresses, load the trained model, fix the class names, connect the
   dashboard, close basic security gaps, and add replay mode. Done so far:
   everything except the security fixes and replay mode.
2. **Fix the damage model** (weeks 3–6): full-resolution training, honest
   inputs, BRIGHT's own scoring code, and a held-out-disaster test.
3. **Model benchmark** (weeks 7–11): compare many vision models fairly,
   including on disasters they never saw.
4. **Social media and messaging** (weeks 12–15): free and paid sources
   through one connector pattern, and a Telegram reporting bot.
5. **From damage to decisions** (weeks 16–19): building footprints,
   people affected, real road routes and a hazard-watch layer.
6. **Copilot and dashboard** (weeks 20–24): an AI assistant that cites its
   tools, a statistics dashboard and a write-up.

## Project history

The project began in March 2026 as a prototype. The tag
`prototype-jun-2026` marks the code as it stood in June 2026, before the
rebuild. Some early commits are placeholders from that period. Since
December 2026 the project is being rebuilt in the open: each commit makes
one described change, and this README changes only when the code does.

Old build logs that described plans rather than working code are kept in
[docs/archive/](docs/archive/).

## Licence

MIT, see [LICENSE](LICENSE). BRIGHT data and code keep their own licences.
