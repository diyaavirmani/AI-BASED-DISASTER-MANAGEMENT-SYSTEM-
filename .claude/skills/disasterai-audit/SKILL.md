---
name: disasterai-audit
description: Audit this DisasterAI repository for the 18 common security holes of AI-written ("vibe-coded") apps, for slop code (dead modules, stubs, duplicates, AI-instruction leftovers), and for README claims the code does not back up. Use when asked to "audit the project", "security check", "find slop", "check before merging", or "review my branch" in this repo. Read-only unless the user asks for a fix.
---

# DisasterAI audit

This skill checks the DisasterAI codebase (FastAPI backend in `src/`, React frontend in `frontend/`, PyTorch models, Docker) and writes a plain-language report. It is built for this repository only.

## Rules

- **Read-only.** Do not edit code, commit, push, or open issues unless the user asks for that specific action.
- **Evidence or it didn't happen.** Every finding names `file:line`, quotes the relevant code, and says how an attacker or a user would hit it. Read the code at each search hit before deciding; a pattern match alone is not a finding.
- **Never print a secret.** If a secret is found, show only its type, file and line, and the first 4 characters followed by `****`. Tell the user to revoke it.
- **Keep reports private.** This repository is public. Write reports to `.audit/` (git-ignored) and do not commit a report that lists unfixed security findings.
- **Plain language.** The owner wants reports a non-specialist can act on: what is wrong, why it matters, the fix, and the effort.

## Choose a mode

| The user asks | Mode |
|---|---|
| "audit the project", "security check", "find slop" | **Full audit**: every step below |
| "review my branch", "check this PR", "before I merge" | **Branch review**: run step 1, then only the checks that touch files in `git diff --name-only main...HEAD`, plus the route check (step 3) if any file in `src/api/` changed |
| A question about one check ("is CORS ok?") | Answer from the matching section of `security-18.md` and the code; no report file |

## Full audit

1. **Set up.** Confirm you are at the repository root (`src/api/main.py` exists). Record `git rev-parse --short HEAD` and today's date. Create `.audit/` if missing.
2. **Run the scripts** (standard library only; they only read files):
   ```bash
   python3 .claude/skills/disasterai-audit/scripts/route_inventory.py
   python3 .claude/skills/disasterai-audit/scripts/slop_scan.py
   bash    .claude/skills/disasterai-audit/scripts/secret_scan.sh
   ```
3. **Routes.** From the route inventory, list every route that changes data (POST, PUT, PATCH, DELETE) or starts heavy work (`/predict`) and has no authentication. Flag doubled prefixes such as `/api/disasters/api/disasters`.
4. **Security: the 18 checks.** Work through `security-18.md` in order. For each check, run its searches, read the code at each hit, and give a verdict:
   - `FAIL`: a real, reachable problem (give severity: high, medium or low)
   - `WARN`: a weakness that becomes a problem under a stated condition
   - `PASS`: checked and fine, with the evidence
   - `N/A`: the feature does not exist yet; say which roadmap phase adds it and what to do then
5. **Slop.** Work through `slop.md` using the slop scan output. Sort findings into Delete, Merge, Replace (stub that pretends to work) and Wire up (real code the app never calls).
6. **Claims.** Check each README claim in `claims.md` against the code. Mark each True, Partly or False.
7. **Compare with the baseline.** Read `baseline.md`. For each earlier finding, mark Fixed, Still open or Changed. List new findings separately.
8. **Write the report** to `.audit/REPORT-<YYYY-MM-DD>.md`, following `report-template.md`. Then give the user a short summary in chat: counts by verdict, the top three fixes, and the report path.
9. **Offer to update the baseline.** If the user agrees, update `baseline.md` with the new commit, date and statuses (this file contains no secrets and no exploit steps, so it may be committed).

## Files in this skill

- `security-18.md`: the 18 checks, with what each means, where to look in this repo, searches, and fixes
- `slop.md`: what counts as slop here, and how to sort it
- `claims.md`: README claims to verify
- `baseline.md`: findings from the last audit
- `report-template.md`: the report layout
- `scripts/route_inventory.py`: lists every API route with its full path, method and authentication
- `scripts/slop_scan.py`: files that don't parse, modules nothing imports, duplicate definitions, stubs, AI-instruction markers, empty notebooks
- `scripts/secret_scan.sh`: secret patterns in tracked files and in the full git history, with values masked
