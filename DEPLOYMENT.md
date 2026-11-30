# Deploy THARUN AI publicly

This project is already complete. These steps only **package and publish** it; they do not rebuild it.

## 1. What will be uploaded

Main application: `app.py`

Backend package: `agent/`

Runtime files:

- `requirements.txt` — Python dependencies
- `runtime.txt` — Python 3.12 for Streamlit Cloud
- `.streamlit/config.toml` — dark theme and port settings
- `start.ps1`, `start.bat` — local launchers
- `tests/` — automated tests
- `README.md`, `.env.example`, `.streamlit/secrets.toml.example` — documentation

Files intentionally **not** uploaded by `.gitignore`:

- `.env`
- `.streamlit/secrets.toml`
- `.venv/`
- `research_agent.db`
- `reports/`
- `__pycache__/`

## 2. Push the existing folder to GitHub

Git is not currently on this machine's PATH, so either install Git or use GitHub Desktop.

### Option A — GitHub Desktop (simplest)

1. Install GitHub Desktop and sign in with your GitHub account.
2. In GitHub Desktop: **File → Add Local Repository**.
3. Choose this folder: `C:\Users\THARUN AKASH B M\OneDrive\Documents\Default Project`.
4. Click **Publish repository**.
5. Use a public repository name such as `tharun-ai-agent`.

### Option B — Git commands

```powershell
# Install Git if needed
winget install --id Git.Git -e --source winget

# Run inside the project folder
git init
git add .
git commit -m "Initial THARUN AI submission"
git branch -M main
git remote add origin https://github.com/<YOUR-GITHUB-USERNAME>/<REPO-NAME>.git
git push -u origin main
```

Create the GitHub repository first as an **empty** repository. Do not add a README, license, or `.gitignore` on GitHub, because this folder already has those files.

## 3. Deploy to Streamlit Community Cloud

1. Open <https://share.streamlit.io> and sign in with GitHub.
2. Click **New app**.
3. Select:
   - Repository: `<REPO-NAME>`
   - Branch: `main`
   - Main file path: `app.py`
4. Click **Deploy**.
5. Wait for the build. The shareable URL is shown when deployment finishes:

```text
https://<app-name>.streamlit.app
```

That is the public link you can submit or share.

## 4. Configure API keys securely

The app works without keys in **MOCK (offline demo)** mode. For a real AI agent, add keys in Streamlit Cloud:

1. Open the deployed app.
2. Click **⚙️ / Manage app → App settings → Secrets** (also shown as **Settings → Secrets**).
3. Paste this TOML and replace only the empty values with your own keys:

```toml
LLM_API_KEY = ""
LLM_BASE_URL = "https://api.openai.com/v1"
LLM_MODEL = "gpt-4o-mini"
STT_MODEL = "whisper-1"

TAVILY_API_KEY = ""

MOCK_MODE = "0"
REQUIRE_LOGIN = "1"
SIGNUP_ENABLED = "1"
```

4. Save. The app restarts automatically.
5. The sidebar should now show `live LLM` and/or `live search` instead of `MOCK`.

For local development, copy `.env.example` to `.env` and fill the same keys. `.env` is ignored by Git and must never be uploaded.

Key safety rules:

- Never paste a real key into `app.py`, README, screenshots, or chat.
- Use Streamlit Secrets on Streamlit Cloud and `.env` locally.
- Rotate/revoke any key that was accidentally exposed.

## 5. Owner account

The first account created on a fresh database becomes the **Owner**. Later accounts become Members.

1. Open the shareable URL.
2. Choose **📝 Create account**.
3. Create your username and password.
4. The dashboard opens and the sidebar shows `👑 Owner`.

The password rules are: username 3–32 characters, password at least 8 characters with at least one letter and one number.

If you want to block new users after your owner account is created, set:

```toml
SIGNUP_ENABLED = "0"
```

in Streamlit Secrets and restart the app.

## 6. Verify the deployment

On the public URL, confirm:

- The gate shows **🔑 Sign in** and **📝 Create account**.
- Creating an account opens the dashboard.
- The sidebar shows the expected mode and your role.
- A research task completes and **Download report** works.
- Typed Voice Chat works on phone; microphone input requires the HTTPS public URL.

## 7. Updating the deployed app

After changing code locally:

```powershell
git add .
git commit -m "Describe the change"
git push
```

Streamlit Cloud automatically rebuilds and redeploys the app.

## 8. Troubleshooting

| Problem | Fix |
|---|---|
| Git command not found | Install Git with the `winget` command above, or use GitHub Desktop. |
| App fails to build | Confirm main file path is `app.py` and `requirements.txt` is committed. |
| Still shows MOCK | Add keys to Streamlit Secrets, set `MOCK_MODE = "0"`, and restart the app. |
| Phone microphone blocked | Use the HTTPS `streamlit.app` URL; browser mic access requires HTTPS or localhost. |
| Accounts reset after redeploy | Streamlit Cloud's free filesystem can reset SQLite. Use a host with persistent storage, or accept this for a demo submission. |
