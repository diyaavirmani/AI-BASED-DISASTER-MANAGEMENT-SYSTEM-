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
| 2 | `resolve_from_satellite` | `pct_intact`, `pct_damaged`, `pct_destroyed` on each `DamageAssessment` for the event. The score is the share of building pixels that are damaged or destroyed, averaged over assessments. | Yes, once an assessment exists. It is only as good as the damage model. |
| 3 | `resolve_from_image` | `severity_label` and `severity_confidence` on each image result from `social_image_analyzer`. The first word of the label sets the score (`catastrophic` 1.0, `severe` 0.75, `moderate` 0.5, `minor` 0.25, `no` 0.0); results with confidence of 0.6 or less are ignored; the highest score wins. | Yes, with the analyzer's output. The CLIP labels are zero-shot and not checked against real damage. |
| 4 | `resolve_from_text` | Report text, matched against `SEVERITY_KEYWORDS` as whole words and phrases (highest score wins) | Partly. `"minority"` no longer matches `"minor"`, but negation is not handled: `"no severe damage"` still scores as severe (0.75). |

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

The tests use mock objects with the same field names as the real database
model and the real image-analyzer output. They do not run against a real
database yet.

## What phase 3 changes

- Combine all sources, weighting each by how sure it is, and record which
  source said what, instead of taking the first answer.
- Replace keyword matching with a trained crisis-text classifier that
  handles negation.
- Test against the real database models, not mocks.
