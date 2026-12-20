# DisasterAI audit, <DATE>

Commit `<SHORT_SHA>` on `<BRANCH>`. Mode: <full audit | branch review against main>.

## Summary

- Security: <n> FAIL (<high> high, <medium> medium, <low> low), <n> WARN, <n> PASS, <n> N/A
- Slop: <n> to delete, <n> to merge, <n> to replace, <n> to wire up or park
- README claims: <n> true, <n> partly, <n> false
- Since the baseline (<baseline commit>): <n> fixed, <n> still open, <n> new

**Fix these first:**
1. <one line, with file:line>
2. <one line, with file:line>
3. <one line, with file:line>

## Security

One block per check that is FAIL or WARN, most severe first. PASS and N/A go in the table at the end of this section.

### <#>. <Check name>: <FAIL | WARN>, <severity>
- **Where:** `file:line`
- **What's wrong:** <plain words>
- **Why it matters:** <who can do what, in plain words; no exploit payloads>
- **Fix:** <concrete change>
- **Effort:** <hours | days | weeks>
- **Status since baseline:** <new | still open | changed>

| # | Check | Verdict | Evidence |
|---|---|---|---|
| 1 | SQL injection | PASS | <file:line or reason> |

## Slop

| Item | Kind | Action | Where |
|---|---|---|---|

## README claims

| # | Claim | Verdict | Evidence |
|---|---|---|---|

## Routes

Paste the route inventory table, marking routes that change data without authentication.

## Notes

Anything that could not be checked, and why.
