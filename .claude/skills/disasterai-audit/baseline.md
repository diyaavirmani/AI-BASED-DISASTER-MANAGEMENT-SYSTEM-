# Baseline: findings from the last audit

- **Commit:** `31efce1` (main)
- **Date:** 20 December 2026
- **How:** a manual review of every file, a run of the backend in a clean Python 3.11 setup, and a masked secret scan of all 199 commits. This was done before the skill existed; the next run of the skill should confirm or update every line.

Statuses: `open`, `fixed`, `n/a` (feature not built yet). Severity: high, medium, low.

Since this baseline, the December 2026 clean-up (branch `chore/repo-cleanup`) removed most of the slop below and rewrote the README. The fix round after it (branch `fix/make-it-run`) made the app run; for this file that means:

- #5 CORS: origins now come from `configs/config.yaml` (`api.cors_origins`).
- #14 input validation: partly better. Resource types are a fixed list and `/deploy` takes a typed body; other free-text fields are unchanged.
- Also found: task IDs are now random; Compose binds to 127.0.0.1 and no longer uses `--reload`; dependencies are pinned; `/allocate` no longer returns internal error text.
- Still open, for the security phase: #4 (`/predict` opens any path or URL it is given), #6 (`torch.load` without `weights_only=True`), #10 and #18 (no authentication).

Line numbers in the tables refer to `31efce1`. The next audit should re-check every line and then update this file.

## Security (the 18 checks)

| # | Check | Verdict | Severity | Where | Note |
|---|---|---|---|---|---|
| 1 | SQL injection | PASS | – | `src/api/routes/*.py` | All database access uses the SQLAlchemy ORM. |
| 2 | Cross-site scripting | PASS | – | `frontend/src/` | No raw HTML insertion; map popups render JSX. Re-check when crowd reports are shown (phase 3). |
| 3 | CSRF | N/A | – | – | No cookie sessions yet. GET routes do not change data. |
| 4 | Server-side request forgery | FAIL | high | `src/api/routes/predict.py:27-30, 59, 66`; `src/data_pipeline/social_image_analyzer.py:33` | `/predict` takes file paths from the request and opens them with rasterio, which also opens URLs. Image download fetches any URL with no host allow-list or size cap. |
| 5 | CORS | PASS | – | `src/api/main.py:54-60` | Explicit localhost origins. Make them configurable before deployment. |
| 6 | Remote code execution | WARN | medium | `src/models/unet.py:42`, `src/models/hrnet.py:39`, `src/training/train_damage.py:89` | `torch.load` without `weights_only=True`, and torch is unpinned. A malicious checkpoint could run code. `yaml.safe_load` is used everywhere (good). |
| 7 | Prompt injection | N/A | – | – | No LLM yet (phase 5). |
| 8 | Session hijacking | N/A | – | – | No login yet. |
| 9 | Exposed API keys | PASS | – | whole repo and history | No secret values found; keys come from environment variables; `.env` is git-ignored. Only put public, URL-restricted tokens in `VITE_*`. |
| 10 | Unauthenticated endpoints | FAIL | high | all routers | Every route is open, including create, update, deploy and `/predict`, which starts heavy inference. |
| 11 | Mass assignment | PASS | – | `src/api/routes/disasters.py:129-135` | Named fields only; status set by the server. |
| 12 | Unverified webhooks | N/A | – | – | No webhooks yet (phase 3 bots must verify signatures). |
| 13 | Public storage buckets | N/A | – | – | No cloud storage yet; `data/` is not served. |
| 14 | No input validation | FAIL | medium | `src/api/schemas.py:30-34, 72`; `disasters.py:317`; `resources.py:334` | Free-text types and statuses with no allowed values or length limits. |
| 15 | No file upload validation | WARN | low | `social_image_analyzer.py:33-43` | Downloaded images are read whole with no size or type check. No upload route yet. |
| 16 | Excessive AI permissions | N/A | – | – | No AI agent yet (phase 5). |
| 17 | Privilege escalation | N/A | – | – | No roles yet; everyone can do everything (see 10). |
| 18 | Authentication bypass | FAIL | high | all routers | There is no authentication to bypass; covered by the fix for 10. |

## Also found

| Finding | Severity | Where |
|---|---|---|
| Internal error text returned to clients | low | `predict.py:144`, `resources.py:156` |
| Containers run as root; two Dockerfiles | low | `Dockerfile`, `docker/Dockerfile` |
| Development `--reload` and all-interface ports in Compose | low | `docker-compose.yml:12-19` |
| Unpinned dependencies; seven imported packages missing | medium | `requirements.txt` |
| Guessable task IDs; task table grows without limit | low | `predict.py` (`TASK_STATUS`) |

## Slop

| Item | Action | Where |
|---|---|---|
| Misspelled duplicates that don't parse | Delete | `src/training/lossess.py`, `src/training/mterics.py` |
| One-line duplicate schema file | Delete | `src/schemas.py` |
| Unused loss module | Use in training or delete | `src/models/losses.py` |
| Scaffolding generator | Delete | `template.py` |
| Placeholder test | Delete | `tests/test_dummy.py` |
| Empty notebooks | Delete | `notebooks/01_*`, `02_*`, `03_*` |
| Stubs that pretend to work | Replace or raise `NotImplementedError` | `src/models/fusion_model.py`, `src/models/sam_prompter.py`, `nlp_filter.py:31, 54`, `zone_predictor.py:70-77` |
| Duplicate class definitions | Merge | `SocialMediaScraper` (`crowdsource_fetcher.py:18, 48`); `PredictRequest` (`predict.py:27`, `schemas.py:160`) |
| Eager package imports that spread one crash everywhere | Import only what is used | `src/models/__init__.py`, `src/training/__init__.py` |
| AI-instruction markers (22) | Remove | `src/`, `tests/` |
| Overclaiming docs | Archive | `docs/IMPLEMENTATION_SUMMARY.md`, `docs/INSTRUCTION_*.md`; merge `docs/SEVERITY_*.md` |
| Unused ONNX export script | Wire up or delete | `scripts/export_onnx.py` |
| Unwired pipeline modules | Wire up in phases 1 and 3, or park | `crowdsource_fetcher`, `satellite_fetcher`, `landsat_fetcher`, `index_calculator`, `social_image_analyzer` |

## README claims

False at this commit: 1 (LSTM risk), 3 (verified social signals), 5 and 6 (WebSocket), 7 (ONNX serving), 8 (Dijkstra routing), 9 (5-layer fusion), 10 (NER and geocoding), 12 (Compose runs on a clean clone). Partly true: 2 (fetchers exist but are not wired, and write no coordinates), 4 (models exist, the API cannot load the notebook checkpoint, class names are wrong), 11 (CLIP exists, OCR exists, neither is called), 13, 14, 15. See `claims.md`.
