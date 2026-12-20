# Severity resolver

`src/data_pipeline/severity_resolver.py` gives a disaster report a severity
score from 0 to 1, a label and the source the score came from.

**Status: experimental, and not used by the app yet.** The API never calls
it. Its only caller is `nlp_filter.filter_and_enrich`, and nothing in the
app calls that either. Phase 3 of the roadmap rebuilds it.

## How it works today

It checks four sources in a fixed order, and **the first one that returns a
score wins**. The others are not consulted, so this is not a blend of
sources.

| Order | Function | Reads | Works today? |
|---|---|---|---|
| 1 | `resolve_from_gdacs` | `DisasterEvent.gdacs_alert_score` | Yes, when an event was created with a GDACS score. |
| 2 | `resolve_from_satellite` | `major_damage_pixels`, `destroyed_pixels`, `total_pixels` on `DamageAssessment` | **No.** The table has `total_pixels_assessed`, `pct_major` and `pct_destroyed` instead, so this layer never returns a score. |
| 3 | `resolve_from_image` | `severity` and `severity_confidence` on each image result (keeps the highest score with confidence above 0.6) | **No, with real input.** `social_image_analyzer` writes `severity_label`, not `severity`, and its labels are whole phrases such as `"severe widespread major damage"` rather than the single words this layer expects. |
| 4 | `resolve_from_text` | Report text, matched against `SEVERITY_KEYWORDS` (highest score wins) | Partly. It matches substrings, so `"no severe damage"` scores as severe (0.75) and `"minority"` matches `"minor"` (0.25). |

If no layer returns a score, the result is `(None, "unresolved", "unknown")`.

Scores become labels like this:

| Score | Label |
|---|---|
| 0.8 and above | `critical` |
| 0.6 to 0.8 | `severe` |
| 0.4 to 0.6 | `moderate` |
| 0.2 to 0.4 | `minor` |
| below 0.2 | `minimal` |

## Example

```python
from src.data_pipeline.severity_resolver import resolve_severity, format_severity_result

score, source, label = resolve_severity(
    text_result="Catastrophic flooding, whole street destroyed",
    image_results=[],
    event_id="1",
    db_session=None,   # without a session, layers 1 and 2 are skipped
)
# (1.0, 'text_keywords', 'critical')

format_severity_result(score, source, label)
# {'severity_score': 1.0, 'severity_source': 'text_keywords',
#  'severity_label': 'critical', 'severity_resolved': True}
```

## Tests

```bash
python -m pytest tests/test_severity_resolver.py -v
```

Most of these tests use mock objects that have the fields the resolver
expects, not the real database models, which is why they pass even though
layers 2 and 3 cannot work with real data.

## What phase 3 changes

- Combine all sources, weighting each by how sure it is, and record which
  source said what, instead of taking the first answer.
- Fix the field names so layers 2 and 3 read real data.
- Replace substring matching with a trained crisis-text classifier.
- Test against the real database models, not mocks.
