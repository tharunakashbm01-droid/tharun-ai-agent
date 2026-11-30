"""Tests for local account sign-up, login, hashing and rate limiting."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agent import auth, db  # noqa: E402


def test_signup_hashes_password_and_login_works(tmp_path):
    path = tmp_path / "auth.db"
    account = auth.signup(path, "Tharun_AI", "research123")
    assert account["username"] == "tharun_ai"

    with db.connection(path) as conn:
        row = conn.execute("SELECT password_hash FROM users WHERE username=?", ("tharun_ai",)).fetchone()
    assert "research123" not in row["password_hash"]
    assert row["password_hash"].startswith("pbkdf2_sha256$")

    logged = auth.login(path, "tharun_ai", "research123")
    assert logged["username"] == "tharun_ai"


def test_signup_rejects_weak_or_duplicate_accounts(tmp_path):
    path = tmp_path / "auth.db"
    auth.signup(path, "user.one", "strong123")
    with pytest.raises(auth.AuthError, match="already taken"):
        auth.signup(path, "USER.ONE", "strong123")
    with pytest.raises(auth.AuthError, match="at least 8"):
        auth.signup(path, "user.two", "abc1")
    with pytest.raises(auth.AuthError, match="letter and one number"):
        auth.signup(path, "user.two", "abcdefgh")


def test_username_strips_invisible_characters(tmp_path):
    path = tmp_path / "auth.db"
    account = auth.signup(path, "  tharun\u200bai  ", "strong123")
    assert account["username"] == "tharunai"
    assert auth.login(path, "tharun\u200eai", "strong123")["username"] == "tharunai"


def test_bad_password_does_not_reveal_username(tmp_path):
    path = tmp_path / "auth.db"
    auth.signup(path, "known_user", "strong123")
    with pytest.raises(auth.AuthError) as unknown:
        auth.login(path, "unknown_user", "wrong123")
    with pytest.raises(auth.AuthError) as wrong:
        auth.login(path, "known_user", "wrong123")
    assert str(unknown.value) == str(wrong.value) == "Invalid username or password."


def test_repeated_failures_trigger_lockout(tmp_path):
    path = tmp_path / "auth.db"
    auth.signup(path, "locked_user", "strong123")
    for _ in range(auth.MAX_FAILURES):
        with pytest.raises(auth.AuthError, match="Invalid username or password"):
            auth.login(path, "locked_user", "badpass1")
    with pytest.raises(auth.AuthError, match="Too many failed attempts"):
        auth.login(path, "locked_user", "strong123")


def test_first_account_is_owner_second_is_member(tmp_path):
    path = tmp_path / "roles.db"
    first = auth.signup(path, "first_user", "strong123")
    second = auth.signup(path, "second_user", "strong123")
    assert first["role"] == "owner"
    assert second["role"] == "member"
    assert auth.get_user(path, "first_user")["role"] == "owner"


def test_get_user_never_returns_password_hash(tmp_path):
    path = tmp_path / "auth.db"
    auth.signup(path, "safe_user", "strong123")
    user = auth.get_user(path, "safe_user")
    assert user and "password_hash" not in user
    assert not auth.user_exists(path, "missing_user")
