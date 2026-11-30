# THARUN AI — Autonomous Research Agent

Working Streamlit dashboard + Python backend that plans a research task, searches the web, analyzes sources, writes a verified markdown report, and persists everything in SQLite.

## Quick start (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
streamlit run app.py
```

Open http://localhost:8501. With no API keys, the app automatically runs in **mock mode** so the entire workflow is demonstrable offline. Mock sources are clearly labeled as synthetic.

One-command launcher (creates the venv, installs dependencies, starts the dashboard):

```powershell
.\start.ps1
```

The launcher prints both `http://localhost:8501` and your laptop's Wi-Fi address for phone access.

## Accounts

THARUN AI opens with a **Sign in / Create account** gate. Create a local account on the **Create account** tab, then use **Sign in** on later visits. Passwords are hashed with PBKDF2-SHA256 and a per-user salt; they are never stored as plain text. Five failed sign-in attempts trigger a 60-second lockout.

- `REQUIRE_LOGIN=1` enables the gate. Set it to `0` only on a private single-user machine.
- `SIGNUP_ENABLED=1` allows new accounts. Set it to `0` after creating your account to lock sign-ups.
- The first account created on this database becomes the **Owner**; later accounts are Members. The sidebar and app bar show the role.
- Use **🚪 Log out** in the sidebar to clear the session and private workspace state.

## Use it on your phone

1. Start THARUN AI with `.\start.ps1` (or `.\start.bat`) while the laptop and phone are on the same Wi-Fi.
2. Allow Python/Streamlit through Windows Firewall if Windows asks.
3. On the phone, open `http://<laptop-IP>:8501` (the launcher prints the IP; `ipconfig` also shows it).
4. Use your browser's **Add to Home Screen** option for an app-like icon.

Research, history, downloads and typed chat work over this local address. Phone microphone access requires a secure context, so for voice input use the laptop at `localhost` or expose the app through an HTTPS tunnel (for example `cloudflared tunnel --url http://localhost:8501`).

Terminal-only runner (uses the same database and report folder):

```powershell
.\.venv\Scripts\python cli.py "Research objective here"
```

## Live mode

Edit `.env`:

- `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` — any OpenAI-compatible chat API.
- `TAVILY_API_KEY` — Tavily search API key.

Restart the app. The sidebar shows which keys are active, never the key values. Without keys, THARUN AI stays in **MOCK (offline demo)** mode; local math, time/date and knowledge-library answers still work.

For public hosting, use the hosting provider's secret manager instead of `.env`. On Streamlit Community Cloud, add the same names under **App settings → Secrets**. `agent/config.py` reads environment variables first, then Streamlit secrets.

## Deploy publicly and get a shareable URL

Full exact steps are in [DEPLOYMENT.md](DEPLOYMENT.md). Short version:

1. Push this folder to a GitHub repository. The local app starts at `http://localhost:8501`.
2. Open <https://share.streamlit.io>, sign in with GitHub, and create a new app.
3. Select the repository, branch `main`, and main file `app.py`.
4. Click **Deploy**. Streamlit provides a public link like `https://<app-name>.streamlit.app`.
5. Add API keys in **App settings → Secrets** to switch from demo mode to live mode.

Never commit `.env`, `.streamlit/secrets.toml`, `.venv/`, `research_agent.db`, or `reports/`. The included `.gitignore` already excludes them.

## How the agent works

1. **Sign in / Create account** — local SQLite accounts, PBKDF2-SHA256 password hashes, role badges, and logout.
2. **Plan** — the user objective is normalized and checked for unsafe instructions. The LLM (or mock planner) creates bounded research steps.
3. **Search / retrieve** — Tavily search and the local RSS/Wikipedia knowledge library supply evidence. Web text is sanitized and treated as untrusted data.
4. **Analyze** — bounded tool calls gather notes; stop, runtime, step and query limits are enforced throughout.
5. **Report** — a markdown report with sources is generated; mock mode labels synthetic sources clearly.
6. **Verify and save** — the result is checked, logged, and persisted in SQLite; the report is downloadable from the dashboard.
7. **Resume** — interrupted tasks can be recovered from the sidebar, while user-stopped tasks are not auto-restarted.

## Voice chat

The **Voice Chat** card supports speech or typed input in 16 languages, including English (US/UK), Tamil, Hindi, Spanish, French, German, Japanese, Mandarin, Arabic and more.

- **Voice-to-text** uses the browser's built-in Web Speech API (`Start speaking` button), so it needs no transcription API key. Allow microphone access when the browser asks.
- **Speaking back** is automatic after each answer, using the browser's built-in text-to-speech. There is no TTS API key; available voices depend on the operating system/browser. Use **Repeat reply** if audio is blocked.
- If speech recognition is unavailable in a browser, the typed input still works. `LLM_API_KEY` only controls whether answers are live or simulated.
- **Reply style:** choose `Clear`, `Quick` (short, fast answers) or `Slang` (casual everyday language, no profanity or stereotypes).
- Even without an API key, THARUN AI computes real answers locally for math (`1+1=` → `2`), time/date, and factual questions matched in the local knowledge library. General open-domain answers need `LLM_API_KEY`.

## News & knowledge library

The **Knowledge** tab refreshes public RSS headlines and Wikipedia summaries, sanitizes them, stores them in SQLite, and lets THARUN AI retrieve them as evidence for research and voice answers. This is source-backed retrieval, not sentience and not literal knowledge of everything in the world.

- No API key is required. Defaults cover world, technology, science, business, health and environment news plus general encyclopedia topics.
- Set `KNOWLEDGE_FEEDS` in `.env` to add your own RSS feeds (comma-separated).
- `KNOWLEDGE_REFRESH_HOURS` controls how often auto-refresh runs; `KNOWLEDGE_MAX_ITEMS` caps storage.
- On a phone, typed chat works over local Wi-Fi; microphone access requires HTTPS or `localhost`.

## Safety and reliability

- Web content is wrapped as `<untrusted_web_data>` and instruction-like text is filtered before reaching the model.
- User objectives are validated; unsafe objectives are rejected.
- API keys come only from environment variables, are sent only to their own provider, are redacted from logs, and are never rendered in the UI.
- Tool permissions are restricted to two tools (LLM chat, web search) with fixed endpoints and bounded inputs.
- Limits: max steps, results/query, queries/step, runtime, and response sizes.
- Failed API calls retry up to 3 times with backoff; step failures are logged and do not abort the whole run.
- Stop button sets a persistent flag checked before every tool call and retry.
- Progress, plan, sources, logs and reports are saved after each step; interrupted tasks can be resumed from the sidebar.

## Tests

```powershell
pytest -q
```

Tests need no keys or network: they cover mock mode plus the **live client code paths** using a fake OpenAI-compatible/Tavily provider, including retries, request shape, unsafe-result filtering, duplicate prevention, emergency stop and resume.

## Files

- `app.py` — main Streamlit dashboard: auth gate, research, voice chat, history, knowledge, live logs, progress, downloads and stop controls.
- `agent/auth.py`, `agent/auth_ui.py` — local accounts, password hashing, role assignment, sign-in/create-account pages and logout.
- `agent/config.py` — environment/Streamlit-secrets configuration and mock/live mode detection.
- `agent/db.py` — SQLite schema and helpers for tasks, steps, sources, logs, knowledge, users and login attempts.
- `agent/safety.py` — validation, URL allowlist, prompt-injection filtering, invisible-character removal and key redaction.
- `agent/llm.py` — OpenAI-compatible chat client with retries and mock mode.
- `agent/search.py` — Tavily client with retries and mock mode.
- `agent/knowledge.py` — public RSS/Wikipedia retrieval, sanitization and local storage.
- `agent/answers.py`, `agent/voice.py` — local math/time/date answers, multilingual quick/slang replies and voice helpers.
- `agent/engine.py` — autonomous workflow, progress, verification, stop and recovery.
- `voice_component/index.html`, `agent/voice_component.py` — browser speech recognition/text-to-speech component.
- `cli.py` — terminal runner.
- `start.ps1`, `start.bat` — one-command local launchers with phone LAN access.
- `.streamlit/config.toml` — dark theme and server settings.
- `.env.example`, `.streamlit/secrets.toml.example` — credential templates; real secrets are never committed.
- `.gitignore` — excludes secrets, virtual environments, databases and generated reports.
- `.github/workflows/tests.yml` — runs `pytest` on GitHub push/pull request.
- `requirements.txt`, `runtime.txt` — Python dependencies and deployment Python version.
- `tests/` — automated tests for auth, mock workflow, safety, database, API clients, knowledge and voice helpers.
- `DEPLOYMENT.md` — exact GitHub upload and public deployment instructions.
- `research_agent.db`, `reports/` — created at runtime and excluded from GitHub.
