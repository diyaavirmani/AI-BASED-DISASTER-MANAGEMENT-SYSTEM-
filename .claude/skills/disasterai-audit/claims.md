# README claims to verify

The README's "What works today" table is the main list of claims. For each
row, check that the status is still accurate: not more optimistic than the
code, and not stale after a fix. Mark each **True**, **Partly** or **False**
with `file:line` evidence. When a claim is False, either fix the code or
change the README so it says what the code does.

| # | README says | How to verify |
|---|---|---|
| 1 | Each row of "What works today" | Re-check the evidence for that row. A row moves to "Works" only when a test or a run shows it. |
| 2 | Quick start: `make install` and `make check` work | Run them on a clean clone. Is the result of `make check` described correctly (red or green)? |
| 3 | `make run` starts the API; `make docker` starts API and dashboard | Only claim this once it works on a clean machine. |
| 4 | BRIGHT facts (14 disasters, 4,246 pairs, labels 0–3, licences) | Compare with the BRIGHT paper and dataset card. |
| 5 | Notebook scores (U-Net 0.4247, HRNet 0.4134) and the reasons they are not comparable | Still the latest numbers? Once the scoring script exists, report its results instead, with the command that reproduces them. |
| 6 | LSTM AUC 0.516 | Matches `models/checkpoints/LSTM_model_card.json`. |
| 7 | Limits section | Still true? Add new limits as features arrive. |
| 8 | Repository layout | Every folder listed exists, and no major folder is missing. |
| 9 | Roadmap phases | Match the current plan; mark finished phases. |
| 10 | The pinned-dependency notes (Intel-Mac pins) | `requirements.in` and `requirements-dev.in` still contain those pins. |

The old README (at commit `31efce1`) claimed Dijkstra routing, WebSockets,
ONNX serving and five-source fusion. None existed; `baseline.md` records
them. Do not let those claims come back until the code does it.
