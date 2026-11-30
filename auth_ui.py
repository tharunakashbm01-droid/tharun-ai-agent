"""Streamlit sign-up / log-in gate for the THARUN AI dashboard."""
from __future__ import annotations

from pathlib import Path

import streamlit as st

from . import auth

USER_KEY = "auth_user"
ROLE_KEY = "auth_role"

AUTH_CSS = """
<style>
  .auth-wrap { max-width: 980px; margin: 7vh auto 40px; }
  .auth-head { text-align:center; margin-bottom:22px; }
  .auth-title { font-size:30px; font-weight:750; color:#e6edf3; letter-spacing:.4px; }
  .auth-sub { color:#9fb0c8; font-size:13px; margin-top:6px; }
  .auth-hint { color:#bfdbfe; font-size:13px; margin-top:10px; }
  .auth-lock { font-size:34px; }
  @media (max-width: 640px) {
    .auth-wrap { margin: 3vh auto 24px; }
    .auth-title { font-size:24px; }
    .stButton button { min-height:44px; }
    input[type="password"], input[type="text"] { font-size:16px !important; }
  }
</style>
"""


def init_session() -> None:
    st.session_state.setdefault(USER_KEY, "")
    st.session_state.setdefault(ROLE_KEY, "")
    st.session_state.setdefault("auth_login_error", "")
    st.session_state.setdefault("auth_signup_error", "")
    st.session_state.setdefault("auth_message", "")


def current_user() -> str:
    return str(st.session_state.get(USER_KEY) or "")


def current_role() -> str:
    return str(st.session_state.get(ROLE_KEY) or "")


def _reset_workspace_state() -> None:
    for key in (
        "active_task_id", "objective", "form_message", "form_message_kind",
        "voice_chat", "voice_last_reply", "voice_auto_reply", "voice_auto_ts",
        "voice_question", "voice_error", "knowledge_message",
    ):
        st.session_state.pop(key, None)
    st.session_state.pop(ROLE_KEY, None)
    for key in ("auth_login_error", "auth_signup_error"):
        st.session_state[key] = ""


def logout() -> None:
    user = current_user()
    _reset_workspace_state()
    st.session_state[USER_KEY] = ""
    st.session_state["auth_message"] = f"Signed out {user}." if user else ""
    st.rerun()


def render_gate(db_path: Path, signup_enabled: bool = True) -> bool:
    """Render the auth gate. Returns True when the user is signed in."""
    init_session()
    auth.ensure_schema(db_path)

    user = current_user()
    if user and not auth.user_exists(db_path, user):
        st.session_state[USER_KEY] = ""
        st.session_state[ROLE_KEY] = ""
        st.session_state["auth_login_error"] = "Your account no longer exists. Please log in again."
        user = ""
    elif user:
        account = auth.get_user(db_path, user)
        if account:
            st.session_state[ROLE_KEY] = account.get("role", "member")
        return True

    st.markdown(AUTH_CSS, unsafe_allow_html=True)
    st.markdown(
        """
        <div class="auth-wrap">
          <div class="auth-head">
            <div class="auth-lock">🛰️</div>
            <div class="auth-title">THARUN AI</div>
            <div class="auth-sub">Sign in to open your private research workspace.</div>
            <div class="auth-hint">Accounts are stored locally. Passwords are hashed, never saved as plain text.</div>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if st.session_state["auth_message"]:
        st.success(st.session_state["auth_message"])

    names = ["🔑 Sign in"]
    if signup_enabled:
        names.append("📝 Create account")
    tabs = st.tabs(names)

    with tabs[0]:
        st.markdown('<div class="card">', unsafe_allow_html=True)
        st.subheader("Sign in")
        st.caption("Use the username and password you created on this device.")
        if st.session_state["auth_login_error"]:
            st.error(st.session_state["auth_login_error"])
        with st.form("auth_login_form", clear_on_submit=False):
            username = st.text_input("Username", key="li_username", autocomplete="username")
            password = st.text_input("Password", type="password", key="li_password", autocomplete="current-password")
            if st.form_submit_button("🔑 Sign in", use_container_width=True):
                try:
                    account = auth.login(db_path, username, password)
                    _reset_workspace_state()
                    st.session_state[USER_KEY] = account["username"]
                    st.session_state[ROLE_KEY] = account.get("role", "member")
                    st.session_state["auth_message"] = f"Welcome back, {account['username']}."
                    st.session_state.pop("li_password", None)
                    st.rerun()
                except auth.AuthError as exc:
                    st.session_state["auth_login_error"] = str(exc)
                    st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)

    if signup_enabled:
        with tabs[1]:
            st.markdown('<div class="card">', unsafe_allow_html=True)
            st.subheader("Create account")
            st.caption("Create a local account. Use 3-32 characters for the username and a password with a letter and a number.")
            if st.session_state["auth_signup_error"]:
                st.error(st.session_state["auth_signup_error"])
            with st.form("auth_signup_form", clear_on_submit=False):
                new_username = st.text_input("Choose username", key="su_username", autocomplete="username")
                new_password = st.text_input("Password", type="password", key="su_password", autocomplete="new-password")
                confirm = st.text_input("Confirm password", type="password", key="su_confirm", autocomplete="new-password")
                if st.form_submit_button("📝 Create account", use_container_width=True):
                    try:
                        if (confirm or "") != new_password:
                            raise auth.AuthError("Passwords do not match.")
                        account = auth.signup(db_path, new_username, new_password)
                        _reset_workspace_state()
                        st.session_state[USER_KEY] = account["username"]
                        st.session_state[ROLE_KEY] = account.get("role", "member")
                        st.session_state["auth_message"] = f"Account created. Welcome, {account['username']}."
                        for key in ("su_password", "su_confirm"):
                            st.session_state.pop(key, None)
                        st.rerun()
                    except auth.AuthError as exc:
                        st.session_state["auth_signup_error"] = str(exc)
                        st.rerun()
            st.markdown("</div>", unsafe_allow_html=True)

    return False


def render_user_box(db_path: Path) -> None:
    """Show the signed-in user and logout button in the workspace sidebar."""
    user = current_user()
    if not user:
        return
    role = current_role() or "member"
    badge = "👑 Owner" if role == "owner" else "👤 Member"
    st.markdown(f"**Signed in:** `{user}` · {badge}")
    if st.button("🚪 Log out", key="auth_logout_button", use_container_width=True):
        logout()
