"""Static checks for the app-style dashboard and phone access setup."""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_streamlit_binds_all_interfaces():
    config = (ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    assert 'address = "0.0.0.0"' in config
    assert "port = 8501" in config


def test_app_has_phone_breakpoint():
    app = (ROOT / "app.py").read_text(encoding="utf-8")
    assert "@media (max-width: 640px)" in app
    assert "flex-direction:column" in app
    assert "font-size:16px !important" in app


def test_launchers_allow_phone_access():
    ps = (ROOT / "start.ps1").read_text(encoding="utf-8")
    bat = (ROOT / "start.bat").read_text(encoding="utf-8")
    assert "--server.address 0.0.0.0" in ps
    assert "--server.address 0.0.0.0" in bat


def test_readme_documents_phone_voice_limit():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "Use it on your phone" in readme
    assert "microphone access requires a secure context" in readme


def test_dashboard_exposes_knowledge_and_reply_styles():
    app = (ROOT / "app.py").read_text(encoding="utf-8")
    assert "📚 Knowledge" in app
    assert "Reply style" in app
    assert '"Quick"' in app and '"Slang"' in app


def test_dashboard_has_authentication_gate():
    app = (ROOT / "app.py").read_text(encoding="utf-8")
    auth_ui = (ROOT / "agent" / "auth_ui.py").read_text(encoding="utf-8")
    env = (ROOT / ".env.example").read_text(encoding="utf-8")
    assert "render_gate" in app
    assert "render_user_box" in app
    assert "🔑 Sign in" in auth_ui
    assert "📝 Create account" in auth_ui
    assert "REQUIRE_LOGIN=1" in env
    assert "SIGNUP_ENABLED=1" in env


def test_project_is_ready_for_github_deployment():
    gitignore = (ROOT / ".gitignore").read_text(encoding="utf-8")
    deployment = (ROOT / "DEPLOYMENT.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    config = (ROOT / "agent" / "config.py").read_text(encoding="utf-8")
    secrets_example = (ROOT / ".streamlit" / "secrets.toml.example").read_text(encoding="utf-8")
    workflow = (ROOT / ".github" / "workflows" / "tests.yml").read_text(encoding="utf-8")

    for ignored in (".env", ".venv/", "research_agent.db", "reports/", ".streamlit/secrets.toml"):
        assert ignored in gitignore
    assert "share.streamlit.io" in deployment
    assert "`app.py`" in deployment
    assert "App settings → Secrets" in deployment
    assert "python-3.12" in (ROOT / "runtime.txt").read_text(encoding="utf-8")
    assert "LLM_API_KEY" in secrets_example
    assert "st.secrets" in config
    assert "python -m pytest -q" in workflow
    assert "DEPLOYMENT.md" in readme
    assert "How the agent works" in readme
