#!/usr/bin/env bash
# Look for secrets in tracked files and in the whole git history of DisasterAI.
# Read-only. Values are masked: only the first 4 characters are shown.
# Run from the repository root:
#   bash .claude/skills/disasterai-audit/scripts/secret_scan.sh
set -u

PATTERN='AKIA[0-9A-Z]{16}|sk-ant-[A-Za-z0-9_-]{20,}|sk-[A-Za-z0-9]{20,}|gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|AIza[0-9A-Za-z_-]{30,}|pk\.eyJ[A-Za-z0-9._-]{20,}|sk\.eyJ[A-Za-z0-9._-]{20,}|AAAAAAAAAAAAAAAAAAAA[A-Za-z0-9%]{20,}|xox[abprs]-[A-Za-z0-9-]{10,}|EAA[A-Za-z0-9]{40,}|[0-9]{8,10}:AA[A-Za-z0-9_-]{33}|-----BEGIN [A-Z ]*PRIVATE KEY-----|(api[_-]?key|secret|token|password|passwd)["'"'"']?[[:space:]]*[:=][[:space:]]*["'"'"'][^"'"'"'[:space:]$]{8,}["'"'"']'

mask() {
  # keep file:line and the first 4 characters of anything that looks like a value
  perl -pe 's/((?:AKIA|sk-ant-|sk-|gh[pousr]_|github_pat_|AIza|pk\.eyJ|sk\.eyJ|AAAAAAAAAAAAAAAAAAAA|xox[abprs]-|EAA)[A-Za-z0-9]{0,4})[A-Za-z0-9._%\/+-]*/$1****/g; s/([0-9]{4})[0-9]{4,6}:AA[A-Za-z0-9_-]{33}/$1****:AA****/g; s/([:=]\s*["\x27][^"\x27\s]{4})[^"\x27\s]*/$1****/g'
}

echo "== Tracked files that look like secrets"
git ls-files | grep -E -i '(^|/)\.env($|\.)|\.pem$|\.key$|id_rsa|credentials|secret' | grep -v -E '\.env\.example$|\.env\.sample$' || echo "  none"

echo
echo "== Is .env ignored?"
if git check-ignore -q .env; then echo "  yes"; else echo "  NO: add .env to .gitignore"; fi

echo
echo "== Secret patterns in the current tree (values masked)"
# notebook outputs embed base64 images, which can match token patterns by chance
SKIP_EMBEDDED='"image/(png|jpeg|gif|svg\+xml)"|data:image/'
TREE=$(git grep -n -I -E "$PATTERN" -- . ':!*package-lock.json' ':!*.lock' ':!.claude/skills/disasterai-audit/*' | grep -v -E "$SKIP_EMBEDDED" | mask)
if [ -n "$TREE" ]; then echo "$TREE" | head -50; else echo "  none"; fi

echo
echo "== Secret patterns added anywhere in git history (values masked)"
HITS=$(git log --all -p --no-color -G "$PATTERN" --format='@@commit %h %ad %s' --date=short -- . ':!*package-lock.json' ':!.claude/skills/disasterai-audit/*' 2>/dev/null \
  | grep -E "^@@commit|^\+.*($PATTERN)" | grep -v -E "$SKIP_EMBEDDED" | grep -B1 -E "^\+" | grep -v '^--$' | mask)
if [ -n "$HITS" ]; then echo "$HITS" | head -80; else echo "  none"; fi

echo
echo "== Frontend variables shipped to every browser (VITE_* / REACT_APP_*)"
grep -rn -E "VITE_[A-Z_]+|REACT_APP_[A-Z_]+" frontend/src 2>/dev/null | grep -o -E "(VITE|REACT_APP)_[A-Z_]+" | sort -u | sed 's/^/  /' || true
echo "  Only public, URL-restricted tokens belong here."
