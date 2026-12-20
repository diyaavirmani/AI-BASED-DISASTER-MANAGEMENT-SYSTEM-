# Slop code: what it is here, and how to sort it

"Slop" is code or text that looks like work but does nothing, or claims more than it does. It was often written by an AI assistant and never run. It makes the project harder to trust and hides real bugs. One broken slop file can stop the server: `src/models/__init__.py` used to import every model module, so a syntax error in any of them crashed the API on start. Package `__init__.py` files now import nothing; keep it that way.

Run `python3 .claude/skills/disasterai-audit/scripts/slop_scan.py` first, then read each hit.

## Kinds of slop to look for

The examples are from commit `31efce1`. Most were removed in the December 2026 clean-up (branch `chore/repo-cleanup`); they show the patterns to watch for.

| Kind | How to spot it | Example seen here |
|---|---|---|
| Files that don't parse | slop scan: "does not parse" | `src/training/lossess.py`, `src/training/mterics.py` |
| Misspelled or duplicate files | two files with nearly the same name or the same contents | `lossess.py` beside `losses.py`; `src/schemas.py` (1 line) beside `src/api/schemas.py`; `Dockerfile` beside `docker/Dockerfile` |
| Duplicate definitions | slop scan: same class or function defined twice | `SocialMediaScraper` twice in `crowdsource_fetcher.py`; `PredictRequest` in both `predict.py` and `src/api/schemas.py`, with different fields |
| Stubs that pretend to work | a function that returns its input, `[]`, a constant, or random numbers, with a docstring promising more | `nlp_filter.load_social_data` returns `[]`; `filter_relevant_reports` returns its input; `fusion_model.fuse_data` returns `sar + optical`; `sam_prompter.prompt_sam` returns the image; `zone_predictor.prepare_zone_features` uses `np.random` |
| Hardcoded fake values | constants where real values should be | confidence `0.85` in `predict.py`; arrival time `30` and Buenos Aires coordinates in `resource_allocator.py` |
| AI-instruction leftovers | `INSTRUCTION 107`, `# CELL 13`, `# 141. TRAIN ONE EPOCH` | 22 markers in `src/` and `tests/` |
| Placeholder tests | tests that check nothing or only check mocks | `tests/test_dummy.py` (`assert 1 + 1 == 2`) |
| Empty or scaffolding files | tiny files, generators of placeholder files | `notebooks/01–03` (71 bytes each); `template.py` |
| Docs that overclaim | docs saying "implemented and tested" for code that never runs | `docs/IMPLEMENTATION_SUMMARY.md`, `docs/INSTRUCTION_*.md`; four `SEVERITY_*.md` files for one module |
| Unwired features | real code that nothing calls | `crowdsource_fetcher`, `satellite_fetcher`, `landsat_fetcher`, `index_calculator`, `social_image_analyzer`, `scripts/export_onnx.py` |

## How to sort each finding

- **Delete:** broken duplicates, placeholders, scaffolding, empty notebooks, dead stubs nobody needs.
- **Merge:** two versions of the same thing (schemas, Dockerfiles, loss files, severity docs). Keep one, update imports.
- **Replace:** stubs that pretend to work. Either implement them for real, or make them fail loudly with `raise NotImplementedError("planned for phase N")` so nothing silently uses fake output.
- **Wire up or park:** real but unused code. If the roadmap needs it soon, wire it in with a test; if not, move it to a clearly named folder or delete it. Git keeps the history.
- **Archive:** overclaiming docs go to `docs/archive/` with a one-line note at the top saying they describe plans, not working code.

## Before deleting anything

- Search for every import and string reference: `rg -n "<module_name>" .` (include notebooks, Dockerfiles, docs and tests).
- Delete in a separate commit per kind, so each is easy to review and revert.
- Run the server import check and the tests after each deletion: `python -c "import src.api.main"` and `pytest -q`.
