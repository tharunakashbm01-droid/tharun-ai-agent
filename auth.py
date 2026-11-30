"""Local account authentication for the THARUN AI dashboard.

Passwords are never stored in plain text. This module uses PBKDF2-HMAC-SHA256
with a per-user salt and constant-time verification, plus a small local
rate-limit to slow repeated login guesses.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import db
from .safety import strip_invisible

ITERATIONS = 200_000
SALT_BYTES = 16
MAX_FAILURES = 5
LOCK_SECONDS = 60
_USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,31}$")


class AuthError(ValueError):
    """Raised for invalid credentials or account rules."""


def ensure_schema(db_path: Path) -> None:
    db.init_db(db_path)


def normalize_username(value: str) -> str:
    name = strip_invisible(value or "").strip().lower()
    if not _USERNAME_RE.fullmatch(name):
        raise AuthError(
            "Username must be 3-32 characters: letters, numbers, dot, underscore or hyphen."
        )
    return name


def clean_password(value: str) -> str:
    password = strip_invisible(value or "")
    if len(password) < 8:
        raise AuthError("Password must be at least 8 characters.")
    if len(password) > 128:
        raise AuthError("Password must be 128 characters or fewer.")
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise AuthError("Password must include at least one letter and one number.")
    return password


def hash_password(password: str, salt: str | None = None) -> str:
    salt_hex = salt or secrets.token_hex(SALT_BYTES)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), ITERATIONS
    ).hex()
    return f"pbkdf2_sha256${ITERATIONS}${salt_hex}${digest}"


def verify_password(stored: str, password: str) -> bool:
    try:
        algorithm, iterations, salt_hex, expected = str(stored).split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations)
        ).hex()
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


_DUMMY_HASH = hash_password("not-a-real-account-1")


def _public_user(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "username": row["username"],
        "role": row["role"] if "role" in row.keys() else "member",
        "created_at": row["created_at"],
        "last_login": row["last_login"],
    }


def user_exists(db_path: Path, username: str) -> bool:
    ensure_schema(db_path)
    try:
        name = normalize_username(username)
    except AuthError:
        return False
    with db.connection(db_path) as conn:
        row = conn.execute("SELECT 1 FROM users WHERE username=?", (name,)).fetchone()
    return bool(row)


def get_user(db_path: Path, username: str) -> dict[str, Any] | None:
    ensure_schema(db_path)
    try:
        name = normalize_username(username)
    except AuthError:
        return None
    with db.connection(db_path) as conn:
        row = conn.execute("SELECT * FROM users WHERE username=?", (name,)).fetchone()
    return _public_user(row) if row else None


def signup(db_path: Path, username: str, password: str) -> dict[str, Any]:
    """Create a local account. Returns a user record without the password hash."""
    ensure_schema(db_path)
    name = normalize_username(username)
    secret = clean_password(password)
    with db._write_lock, db.connection(db_path) as conn:
        exists = conn.execute("SELECT 1 FROM users WHERE username=?", (name,)).fetchone()
        if exists:
            raise AuthError("That username is already taken.")
        total = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        role = "owner" if total == 0 else "member"
        ts = db.now()
        cursor = conn.execute(
            "INSERT INTO users (username,password_hash,role,created_at,last_login) VALUES (?,?,?,?,?)",
            (name, hash_password(secret), role, ts, ts),
        )
        row = conn.execute("SELECT * FROM users WHERE id=?", (cursor.lastrowid,)).fetchone()
    return _public_user(row)


def _lock_remaining(db_path: Path, username: str) -> int:
    with db.connection(db_path) as conn:
        row = conn.execute("SELECT locked_until FROM auth_attempts WHERE username=?", (username,)).fetchone()
    if not row or not row["locked_until"]:
        return 0
    try:
        until = datetime.strptime(row["locked_until"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return 0
    remaining = int((until - datetime.now(timezone.utc)).total_seconds())
    return max(0, remaining)


def _record_failure(db_path: Path, username: str) -> None:
    with db._write_lock, db.connection(db_path) as conn:
        row = conn.execute("SELECT failures FROM auth_attempts WHERE username=?", (username,)).fetchone()
        failures = int(row["failures"]) + 1 if row else 1
        locked_until = ""
        if failures >= MAX_FAILURES:
            locked_until = (datetime.now(timezone.utc) + timedelta(seconds=LOCK_SECONDS)).strftime(
                "%Y-%m-%d %H:%M:%S"
            )
            failures = 0
        conn.execute(
            "INSERT INTO auth_attempts (username,failures,locked_until) VALUES (?,?,?) "
            "ON CONFLICT(username) DO UPDATE SET failures=excluded.failures, "
            "locked_until=excluded.locked_until",
            (username, failures, locked_until),
        )


def login(db_path: Path, username: str, password: str) -> dict[str, Any]:
    """Verify credentials. Raises AuthError without revealing which field was wrong."""
    ensure_schema(db_path)
    try:
        name = normalize_username(username)
    except AuthError:
        raise AuthError("Invalid username or password.")
    password = strip_invisible(password or "")

    remaining = _lock_remaining(db_path, name)
    if remaining:
        raise AuthError(f"Too many failed attempts. Try again in {remaining} seconds.")

    with db.connection(db_path) as conn:
        row = conn.execute("SELECT * FROM users WHERE username=?", (name,)).fetchone()
    valid = verify_password(row["password_hash"], password) if row else verify_password(_DUMMY_HASH, password)
    if not row or not valid:
        _record_failure(db_path, name)
        raise AuthError("Invalid username or password.")

    with db._write_lock, db.connection(db_path) as conn:
        conn.execute("DELETE FROM auth_attempts WHERE username=?", (name,))
        conn.execute("UPDATE users SET last_login=? WHERE username=?", (db.now(), name))
        row = conn.execute("SELECT * FROM users WHERE username=?", (name,)).fetchone()
    return _public_user(row)
