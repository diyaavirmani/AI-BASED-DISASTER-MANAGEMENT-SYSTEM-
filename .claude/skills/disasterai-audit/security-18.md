# The 18 security checks

Each check says what the hole is, where it can appear in DisasterAI, how to look for it, and the usual fix. Searches use `rg` (ripgrep) or `grep -rn`; run them from the repository root. A search hit is a lead: read the code before giving a verdict.

Roadmap phases mentioned below: 0 make it run, 1 damage model, 2 benchmark, 3 social and messaging (bots, webhooks, uploads), 4 impact and routing, 5 AI copilot and dashboard.

---

## 1. SQL injection
**What it is:** user input is pasted into a database query, so it can change the query.
**Where here:** `src/api/routes/*.py`, `src/database/`.
**Search:** `rg -n "text\(|\.execute\(|f\"(SELECT|INSERT|UPDATE|DELETE)|%s.*(SELECT|WHERE)" src`
**Fine when:** all access goes through the SQLAlchemy ORM (`query`, `filter_by`) or bound parameters.
**Fix:** never build SQL with f-strings; use `text("... :id").bindparams(id=...)` if raw SQL is unavoidable.

## 2. Cross-site scripting (XSS)
**What it is:** text from users or social posts runs as code in the dashboard.
**Where here:** `frontend/src/**` (map popups, alert feed), later the crowd-report layer (phase 3).
**Search:** `rg -n "dangerouslySetInnerHTML|innerHTML|setHTML|outerHTML|document.write|href=\{" frontend/src`
**Fine when:** React renders post text as text, and links taken from posts are checked to start with `https://`.
**Fix:** render as text; validate URL schemes; never insert HTML from posts.

## 3. Cross-site request forgery (CSRF)
**What it is:** another website makes a logged-in user's browser send requests to this API.
**Where here:** only relevant once login uses cookies.
**Search:** `rg -n "set_cookie|SessionMiddleware|Cookie\(" src`; check whether any GET route changes data.
**Fine when:** there are no cookie sessions, or cookies are `SameSite=Strict` with a CSRF token, and GET routes never change data.
**Fix:** bearer tokens in a header, or SameSite cookies plus a CSRF token.

## 4. Server-side request forgery (SSRF)
**What it is:** the server can be made to fetch a URL or open a path the attacker chooses (internal services, cloud metadata, local files).
**Where here:** `/api/predict` (`optical_path`, `sar_path` in `PredictRequest`, `src/api/schemas.py`), `rasterio.open` (GDAL opens URLs and `/vsicurl/` paths), `social_image_analyzer.download_image`, `crowdsource_fetcher`, later bot media downloads.
**Search:** `rg -n "rasterio.open|requests\.(get|post)|urlopen|httpx|Image.open|open\(" src`
**Fine when:** the API accepts only IDs or uploaded files, paths are resolved inside one data folder, and outbound fetches use an allow-list of hosts, block private IP ranges, set timeouts and cap size.
**Fix:** replace path fields with `event_id`; `Path(p).resolve().is_relative_to(DATA_DIR)`; reject `://` and `/vsi`; allow-list media hosts.

## 5. Misconfigured CORS
**What it is:** the API lets any website read its responses.
**Where here:** `src/api/main.py` (`CORSMiddleware`).
**Search:** `rg -n -A6 "CORSMiddleware" src/api/main.py`
**Fine when:** origins are an explicit list from settings; never `["*"]` together with `allow_credentials=True`.
**Fix:** read allowed origins from an environment variable per deployment.

## 6. Remote code execution (RCE)
**What it is:** data the attacker controls gets executed.
**Where here:** model checkpoints (`torch.load` unpickles), YAML configs, notebooks, any `eval`, `exec`, `subprocess` or `shell=True`.
**Search:** `rg -n "torch.load|pickle|joblib.load|yaml.load\(|yaml.unsafe|eval\(|exec\(|subprocess|os.system|shell=True" src scripts`
**Fine when:** `torch.load(..., weights_only=True)` or safetensors, `yaml.safe_load`, no shell commands built from input, and downloaded weights are checked against a known hash.
**Fix:** `weights_only=True`, pin `torch>=2.6`, store weights as safetensors, verify SHA-256 after download.

## 7. Prompt injection
**What it is:** text inside data (a social post, a bot message, a web page) tricks an AI model into ignoring its instructions.
**Where here:** none yet; phase 5 copilot reading crowd reports, situation reports and tool outputs.
**Search:** `rg -n "anthropic|openai|messages.create|system=|tool_use|mcp" src`
**Fine when:** untrusted text is passed as clearly marked data, the copilot cannot take actions on its own, and its tools are limited (see check 16).
**Fix:** wrap untrusted content in labelled blocks, never put it in the system prompt, require human approval for any action.

## 8. Session hijacking
**What it is:** someone steals or reuses a logged-in session.
**Where here:** none yet (no login). Applies when login is added.
**Search:** `rg -n "session|jwt|token|cookie" src --ignore-case`
**Fine when:** tokens are short-lived, cookies are `HttpOnly`, `Secure` and `SameSite`, sessions rotate on login and end on logout.
**Fix:** use a maintained auth library; never store tokens in `localStorage` for admin actions.

## 9. Exposed API keys
**What it is:** secrets committed to the repo, its history, or the browser bundle.
**Where here:** `.env`, `configs/`, `frontend/src/config.js` (`VITE_*` values are shipped to every browser), notebooks, git history.
**Search:** `bash .claude/skills/disasterai-audit/scripts/secret_scan.sh`
**Fine when:** no secret values in files or history, `.env` is git-ignored, and only public, URL-restricted tokens use `VITE_*`.
**Fix:** revoke and rotate any leaked key at once (deleting the commit is not enough); keep X, Telegram, WhatsApp and LLM keys on the server only.

## 10. Unauthenticated endpoints
**What it is:** routes anyone on the network can call.
**Where here:** every router in `src/api/routes/`.
**Search:** `python3 .claude/skills/disasterai-audit/scripts/route_inventory.py`
**Fine when:** every route that changes data or starts heavy work requires authentication, and `/predict` is rate-limited.
**Fix:** one auth dependency applied at router level; an API key is enough for a demo; bind to `127.0.0.1` in development.

## 11. Mass assignment
**What it is:** a request sets fields it should not, such as `status`, `id` or `verified`.
**Where here:** create and update handlers in `src/api/routes/`.
**Search:** `rg -n "\*\*.*(dict|model_dump)\(|setattr\(" src/api`
**Fine when:** handlers copy named fields only, and server-owned fields (status, ids, verification flags) are set by the server.
**Fix:** separate input schemas from database models; never `Model(**payload.dict())`.

## 12. Unverified webhooks
**What it is:** anyone can post fake events to a webhook route.
**Where here:** none yet; phase 3 Telegram and WhatsApp bots.
**Search:** `rg -n "webhook|X-Telegram-Bot-Api-Secret-Token|X-Hub-Signature-256|hub.verify_token" src`
**Fine when:** the Telegram route checks the `X-Telegram-Bot-Api-Secret-Token` header set with `setWebhook(secret_token=...)`; the WhatsApp route answers the `hub.verify_token` challenge and checks the `X-Hub-Signature-256` HMAC of the raw body with the app secret, using a constant-time compare.
**Fix:** reject the request before parsing it if the check fails.

## 13. Public storage buckets
**What it is:** files (citizen photos, reports, databases) readable by anyone.
**Where here:** none yet; phase 3 photo storage, any `data/` folder served by the API, Hugging Face repos.
**Search:** `rg -n "StaticFiles|app.mount|boto3|s3|gcs|bucket|public-read" src`; check what each Hugging Face repo contains.
**Fine when:** citizen photos live in private storage with short-lived signed links; only model weights and public data are public.
**Fix:** private bucket, signed URLs, strip EXIF GPS before anything is shown publicly.

## 14. No input validation
**What it is:** the API accepts any value, of any size, in any field.
**Where here:** `src/api/schemas.py`, query parameters such as `new_status`, `PredictRequest` in `src/api/schemas.py`.
**Search:** `rg -n "str = Field|: str = Query|: str$|List\[str\]" src/api`
**Fine when:** types and statuses are `Enum` or `Literal`, strings have `max_length`, numbers have ranges, and lists have a maximum length.
**Fix:** tighten the Pydantic models; share the damage-class `Enum` from `src/core/`.

## 15. No file upload validation
**What it is:** uploaded or downloaded files are trusted without checking type or size.
**Where here:** `social_image_analyzer.download_image`, phase 3 bot photos, any future upload route.
**Search:** `rg -n "UploadFile|File\(|Image.open|response.content|getFile" src`
**Fine when:** size is capped before reading, type is checked from the file's bytes, images are re-encoded, `Image.MAX_IMAGE_PIXELS` is set, and EXIF location is removed before storage or display.
**Fix:** stream with a byte limit, verify with Pillow, re-save as JPEG or PNG.

## 16. Excessive AI permissions
**What it is:** an AI agent or token can do far more than its job needs.
**Where here:** phase 5 copilot tools; also tokens given to coding agents and CI.
**Search:** list the copilot's tools and what each can change; check CI token permissions in `.github/workflows/`.
**Fine when:** copilot tools are read-only by default, dispatch and alerts need a human approval step, no shell or file-system tools, spending caps are set, and CI uses `permissions: contents: read`.
**Fix:** split read tools from action tools; route every action through an approval queue.

## 17. Privilege escalation
**What it is:** a low-privilege user performs high-privilege actions.
**Where here:** relevant once roles exist (viewer, analyst, dispatcher, admin); deployment status changes; event status changes.
**Search:** check each write route for a role check, not just a login check.
**Fine when:** each write route checks the role it needs, in one shared dependency, and tests prove a viewer gets 403.
**Fix:** role-based dependency per router; tests for each role.

## 18. Authentication bypass
**What it is:** a way around the login check (a route that forgot it, a debug flag, a default password).
**Where here:** all routers, `main.py`, Docker settings.
**Search:** route inventory (routes without auth); `rg -n "DEBUG|debug=True|--reload|default.*password|skip.*auth" src docker* Dockerfile docker-compose.yml`
**Fine when:** auth is applied at router or app level so new routes are covered by default, and CI calls every route without a token and expects 401.
**Fix:** app-level dependency plus an explicit allow-list of public routes (`/health`).

---

## Also check (not in the 18, but found here before)

- **Error messages leaking internals:** `rg -n "str\(e\)|detail=f\".*\{e" src/api`.
- **Container runs as root:** no `USER` line in `Dockerfile`.
- **Development settings in Docker:** `--reload` in `docker-compose.yml`; ports published on all interfaces.
- **Unpinned dependencies:** `requirements.txt` without versions hides known vulnerabilities; run `pip-audit` once versions are pinned.
- **Guessable IDs and unbounded memory:** task IDs built from event ID and time; the in-memory `TASK_STATUS` dict never shrinks.
