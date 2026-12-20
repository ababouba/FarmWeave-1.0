"""Local account, session and role management for the FarmWeave operator console.

This module is intentionally scoped to a loopback-hosted local application. It is
not a substitute for an enterprise identity provider, TLS termination, MFA, or a
site-specific security review.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.repositories.database import Database
from app.services.farmweave_service import ServiceError, new_id, utc_now

PASSWORD_ITERATIONS = 310_000
SESSION_HOURS = 8
LOGIN_WINDOW_MINUTES = 15
LOGIN_FAILURE_LIMIT = 5
USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{3,48}$")
ROLES = {"OPERATOR", "SUPERVISOR"}


def _iso_after(delta: timedelta) -> str:
    return (datetime.now(timezone.utc) + delta).isoformat(timespec="seconds").replace("+00:00", "Z")


def _token_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _password_hash(password: str, salt: bytes, iterations: int = PASSWORD_ITERATIONS) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations).hex()


class AuthManager:
    def __init__(self, database: Database, data_dir: Path):
        self.db = database
        self.data_dir = Path(data_dir)
        self.bootstrap_token_path = self.data_dir / "bootstrap-token.txt"
        self.bootstrap_token_for_console: str | None = None

    def prepare_bootstrap(self) -> str | None:
        """Disable the legacy one-time token flow for local first-account setup.

        The first account is claimed through the loopback-only setup page and is
        assigned SUPERVISOR atomically by :meth:`bootstrap`. Any legacy token file
        and unconsumed token row are invalidated so an expired token cannot block
        setup or be reused after upgrading.
        """
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.bootstrap_token_path.unlink(missing_ok=True)
        self.bootstrap_token_for_console = None
        with self.db.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE auth_bootstrap SET consumed_at=COALESCE(consumed_at, ?) WHERE id='global'",
                (utc_now(),),
            )
        return None

    @staticmethod
    def _validate_credentials(username: Any, password: Any) -> tuple[str, str]:
        normalized = str(username or "").strip()
        secret = str(password or "")
        if not USERNAME_RE.fullmatch(normalized):
            raise ServiceError("Username must be 3–48 characters using letters, numbers, dot, underscore or hyphen.", 400, "invalid_username")
        if len(secret) < 12 or len(secret) > 128:
            raise ServiceError("Password must contain between 12 and 128 characters.", 400, "weak_password")
        return normalized, secret

    def _create_session(self, conn: sqlite3.Connection, user_id: str) -> tuple[dict[str, Any], list[tuple[str, str]]]:
        session_token = secrets.token_urlsafe(32)
        csrf_token = secrets.token_urlsafe(24)
        now = utc_now()
        expires = _iso_after(timedelta(hours=SESSION_HOURS))
        conn.execute(
            """INSERT INTO auth_sessions(token_hash,user_id,csrf_hash,created_at,last_seen_at,expires_at,revoked_at)
               VALUES(?,?,?,?,?,?,NULL)""",
            (_token_hash(session_token), user_id, _token_hash(csrf_token), now, now, expires),
        )
        row = conn.execute("SELECT id,username,display_name,role FROM auth_users WHERE id=?", (user_id,)).fetchone()
        user = {"id": row["id"], "username": row["username"], "display_name": row["display_name"], "role": row["role"]}
        headers = [
            ("Set-Cookie", f"fw_session={session_token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={SESSION_HOURS * 3600}"),
            ("Set-Cookie", f"fw_csrf={csrf_token}; Path=/; SameSite=Strict; Max-Age={SESSION_HOURS * 3600}"),
        ]
        return user, headers

    def bootstrap(self, token: Any, username: Any, password: Any, display_name: Any = "") -> tuple[dict[str, Any], list[tuple[str, str]]]:
        """Create the first local account as Supervisor without a setup token.

        The HTTP application restricts this endpoint to loopback Host/Origin
        values. An immediate transaction ensures that concurrent first-run
        requests cannot claim more than one initial account.
        ``token`` remains in the signature for compatibility with older clients,
        but is intentionally ignored and never required.
        """
        normalized, secret = self._validate_credentials(username, password)
        salt = secrets.token_bytes(16)
        password_digest = _password_hash(secret, salt)
        now = utc_now()
        with self.db.transaction(immediate=True) as conn:
            if conn.execute("SELECT 1 FROM auth_users WHERE is_active=1 LIMIT 1").fetchone():
                raise ServiceError("Initial setup has already been completed. Sign in with the existing account.", 409, "bootstrap_already_completed")
            user_id = new_id("user")
            title = str(display_name or normalized).strip()[:80] or normalized
            conn.execute(
                """INSERT INTO auth_users(id,username,display_name,role,password_salt,password_hash,password_iterations,
                   is_active,created_at,updated_at,last_login_at)
                   VALUES(?,?,?,?,?,?,?,1,?,?,?)""",
                (user_id, normalized, title, "SUPERVISOR", salt.hex(), password_digest, PASSWORD_ITERATIONS, now, now, now),
            )
            # Retire any legacy token record left by an earlier version.
            conn.execute("UPDATE auth_bootstrap SET consumed_at=COALESCE(consumed_at, ?) WHERE id='global'", (now,))
            self._audit(conn, user_id, "AUTH_INITIAL_SUPERVISOR_CREATED", user_id, {
                "role": "SUPERVISOR", "bootstrap_mode": "first_local_account_no_token",
            })
            user, headers = self._create_session(conn, user_id)
        self.bootstrap_token_path.unlink(missing_ok=True)
        self.bootstrap_token_for_console = None
        return user, headers

    def _login_bucket(self, username: str, remote_addr: str) -> str:
        return _token_hash(f"{username.casefold()}|{remote_addr or 'unknown'}")

    def login(self, username: Any, password: Any, remote_addr: str = "") -> tuple[dict[str, Any], list[tuple[str, str]]]:
        normalized = str(username or "").strip()
        secret = str(password or "")
        bucket = self._login_bucket(normalized, remote_addr)
        now = utc_now()
        invalid = False
        blocked = False
        user = None
        headers: list[tuple[str, str]] = []
        with self.db.transaction(immediate=True) as conn:
            attempt = conn.execute("SELECT * FROM auth_login_attempts WHERE bucket=?", (bucket,)).fetchone()
            if attempt and attempt["blocked_until"] and attempt["blocked_until"] > now:
                blocked = True
            else:
                if attempt:
                    try:
                        window_age = (datetime.now(timezone.utc) - datetime.fromisoformat(attempt["window_started_at"].replace("Z", "+00:00"))).total_seconds()
                        block_expired = bool(attempt["blocked_until"] and attempt["blocked_until"] <= now)
                        if block_expired or window_age > LOGIN_WINDOW_MINUTES * 60:
                            attempt = None
                    except ValueError:
                        attempt = None
                row = conn.execute("SELECT * FROM auth_users WHERE username=? COLLATE NOCASE", (normalized,)).fetchone()
                # Perform a comparable PBKDF2 operation even for unknown usernames.
                salt = bytes.fromhex(row["password_salt"]) if row else bytes(16)
                iterations = int(row["password_iterations"]) if row else PASSWORD_ITERATIONS
                try:
                    derived = _password_hash(secret[:128], salt, iterations)
                    valid = bool(row and row["is_active"] and len(secret) <= 128 and hmac.compare_digest(derived, row["password_hash"]))
                except (ValueError, TypeError):
                    valid = False
                if not valid:
                    invalid = True
                    failures = int(attempt["failures"] if attempt else 0) + 1
                    blocked_until = _iso_after(timedelta(minutes=LOGIN_WINDOW_MINUTES)) if failures >= LOGIN_FAILURE_LIMIT else None
                    window_started = attempt["window_started_at"] if attempt else now
                    conn.execute(
                        """INSERT INTO auth_login_attempts(bucket,failures,window_started_at,blocked_until)
                           VALUES(?,?,?,?) ON CONFLICT(bucket) DO UPDATE SET failures=excluded.failures,
                           window_started_at=excluded.window_started_at,blocked_until=excluded.blocked_until""",
                        (bucket, failures, window_started, blocked_until),
                    )
                else:
                    conn.execute("DELETE FROM auth_login_attempts WHERE bucket=?", (bucket,))
                    conn.execute("DELETE FROM auth_sessions WHERE expires_at<? OR (revoked_at IS NOT NULL AND revoked_at<?)", (now, now))
                    conn.execute("DELETE FROM auth_login_attempts WHERE window_started_at<? AND (blocked_until IS NULL OR blocked_until<?)", (now, now))
                    conn.execute("UPDATE auth_users SET last_login_at=?,updated_at=? WHERE id=?", (now, now, row["id"]))
                    self._audit(conn, row["id"], "AUTH_LOGIN_SUCCEEDED", row["id"], {"role": row["role"]})
                    user, headers = self._create_session(conn, row["id"])
        if blocked:
            raise ServiceError("Too many sign-in attempts. Wait before trying again.", 429, "login_rate_limited")
        if invalid or user is None:
            raise ServiceError("Username or password is incorrect.", 401, "invalid_credentials")
        return user, headers

    def authenticate(self, session_token: str) -> dict[str, Any] | None:
        if not session_token:
            return None
        now = utc_now()
        with self.db.transaction() as conn:
            row = conn.execute(
                """SELECT s.token_hash,s.csrf_hash,s.expires_at,s.last_seen_at,
                          u.id,u.username,u.display_name,u.role,u.is_active
                   FROM auth_sessions s JOIN auth_users u ON u.id=s.user_id
                   WHERE s.token_hash=? AND s.revoked_at IS NULL""",
                (_token_hash(session_token),),
            ).fetchone()
            if not row or not row["is_active"] or row["expires_at"] <= now:
                return None
            # Avoid a write on every request while retaining a useful activity marker.
            last_seen = row["last_seen_at"] or ""
            try:
                last_dt = datetime.fromisoformat(last_seen.replace("Z", "+00:00"))
                current_dt = datetime.now(timezone.utc)
                should_touch = (current_dt - last_dt).total_seconds() >= 300
            except ValueError:
                should_touch = True
            if should_touch:
                conn.execute("UPDATE auth_sessions SET last_seen_at=? WHERE token_hash=?", (now, row["token_hash"]))
            return {
                "id": row["id"], "username": row["username"], "display_name": row["display_name"],
                "role": row["role"], "session_hash": row["token_hash"], "csrf_hash": row["csrf_hash"],
            }

    def verify_csrf(self, user: dict[str, Any], cookie_token: str, header_token: str) -> bool:
        if not cookie_token or not header_token or not hmac.compare_digest(cookie_token, header_token):
            return False
        return hmac.compare_digest(_token_hash(cookie_token), user.get("csrf_hash", ""))

    def logout(self, user: dict[str, Any]) -> list[tuple[str, str]]:
        now = utc_now()
        with self.db.transaction(immediate=True) as conn:
            conn.execute("UPDATE auth_sessions SET revoked_at=? WHERE token_hash=? AND revoked_at IS NULL", (now, user["session_hash"]))
            self._audit(conn, user["id"], "AUTH_LOGOUT", user["id"], {})
        return [
            ("Set-Cookie", "fw_session=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"),
            ("Set-Cookie", "fw_csrf=; Path=/; SameSite=Strict; Max-Age=0"),
        ]

    def create_user(self, actor: dict[str, Any], username: Any, password: Any, role: Any, display_name: Any = "") -> dict[str, Any]:
        normalized, secret = self._validate_credentials(username, password)
        normalized_role = str(role or "").upper()
        if normalized_role not in ROLES:
            raise ServiceError("Role must be OPERATOR or SUPERVISOR.", 400, "invalid_role")
        salt = secrets.token_bytes(16)
        now = utc_now()
        user_id = new_id("user")
        with self.db.transaction(immediate=True) as conn:
            try:
                conn.execute(
                    """INSERT INTO auth_users(id,username,display_name,role,password_salt,password_hash,password_iterations,
                       is_active,created_at,updated_at,last_login_at) VALUES(?,?,?,?,?,?,?,1,?,?,NULL)""",
                    (user_id, normalized, str(display_name or normalized).strip()[:80], normalized_role,
                     salt.hex(), _password_hash(secret, salt), PASSWORD_ITERATIONS, now, now),
                )
            except sqlite3.IntegrityError as exc:
                raise ServiceError("That username is already in use.", 409, "username_exists") from exc
            self._audit(conn, actor["id"], "AUTH_USER_CREATED", user_id, {"username": normalized, "role": normalized_role})
        return self.get_user(user_id)

    def list_users(self) -> list[dict[str, Any]]:
        with self.db.connection() as conn:
            rows = conn.execute("SELECT id,username,display_name,role,is_active,created_at,last_login_at FROM auth_users ORDER BY created_at").fetchall()
        return [dict(row) | {"is_active": bool(row["is_active"])} for row in rows]

    def get_user(self, user_id: str) -> dict[str, Any]:
        with self.db.connection() as conn:
            row = conn.execute("SELECT id,username,display_name,role,is_active,created_at,last_login_at FROM auth_users WHERE id=?", (user_id,)).fetchone()
        if not row:
            raise ServiceError("User was not found.", 404, "user_not_found")
        return dict(row) | {"is_active": bool(row["is_active"])}

    def set_password(self, actor: dict[str, Any], user_id: str, password: Any) -> dict[str, Any]:
        secret = str(password or "")
        if len(secret) < 12 or len(secret) > 128:
            raise ServiceError("Password must contain between 12 and 128 characters.", 400, "weak_password")
        salt = secrets.token_bytes(16)
        now = utc_now()
        with self.db.transaction(immediate=True) as conn:
            row = conn.execute("SELECT id FROM auth_users WHERE id=? AND is_active=1", (user_id,)).fetchone()
            if not row:
                raise ServiceError("Active user was not found.", 404, "user_not_found")
            conn.execute("UPDATE auth_users SET password_salt=?,password_hash=?,password_iterations=?,updated_at=? WHERE id=?",
                         (salt.hex(), _password_hash(secret, salt), PASSWORD_ITERATIONS, now, user_id))
            conn.execute("UPDATE auth_sessions SET revoked_at=? WHERE user_id=? AND revoked_at IS NULL", (now, user_id))
            self._audit(conn, actor["id"], "AUTH_PASSWORD_RESET", user_id, {})
        return self.get_user(user_id)

    def change_password(self, user: dict[str, Any], current_password: Any, new_password: Any) -> list[tuple[str, str]]:
        current_secret = str(current_password or "")
        new_secret = str(new_password or "")
        if len(new_secret) < 12 or len(new_secret) > 128:
            raise ServiceError("New password must contain between 12 and 128 characters.", 400, "weak_password")
        now = utc_now()
        with self.db.transaction(immediate=True) as conn:
            row = conn.execute(
                "SELECT id,password_salt,password_hash,password_iterations,is_active FROM auth_users WHERE id=?",
                (user["id"],),
            ).fetchone()
            if not row or not row["is_active"]:
                raise ServiceError("Active account was not found.", 401, "authentication_required")
            try:
                salt = bytes.fromhex(row["password_salt"])
                expected = str(row["password_hash"])
                iterations = int(row["password_iterations"])
                supplied = _password_hash(current_secret[:128], salt, iterations)
                valid = len(current_secret) <= 128 and hmac.compare_digest(supplied, expected)
            except (ValueError, TypeError):
                valid = False
            if not valid:
                raise ServiceError("Current password is incorrect.", 401, "current_password_invalid")
            new_salt = secrets.token_bytes(16)
            conn.execute(
                "UPDATE auth_users SET password_salt=?,password_hash=?,password_iterations=?,updated_at=? WHERE id=?",
                (new_salt.hex(), _password_hash(new_secret, new_salt), PASSWORD_ITERATIONS, now, user["id"]),
            )
            conn.execute("UPDATE auth_sessions SET revoked_at=? WHERE user_id=? AND revoked_at IS NULL", (now, user["id"]))
            self._audit(conn, user["id"], "AUTH_PASSWORD_CHANGED", user["id"], {})
        return [
            ("Set-Cookie", "fw_session=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0"),
            ("Set-Cookie", "fw_csrf=; Path=/; SameSite=Strict; Max-Age=0"),
        ]

    def deactivate_user(self, actor: dict[str, Any], user_id: str) -> dict[str, Any]:
        now = utc_now()
        with self.db.transaction(immediate=True) as conn:
            row = conn.execute("SELECT id,role,is_active FROM auth_users WHERE id=?", (user_id,)).fetchone()
            if not row or not row["is_active"]:
                raise ServiceError("Active user was not found.", 404, "user_not_found")
            if row["id"] == actor["id"]:
                raise ServiceError("You cannot deactivate your own account.", 409, "self_deactivation_not_allowed")
            if row["role"] == "SUPERVISOR":
                supervisors = int(conn.execute("SELECT COUNT(*) FROM auth_users WHERE role='SUPERVISOR' AND is_active=1").fetchone()[0])
                if supervisors <= 1:
                    raise ServiceError("The last active supervisor cannot be deactivated.", 409, "last_supervisor_required")
            conn.execute("UPDATE auth_users SET is_active=0,updated_at=? WHERE id=?", (now, user_id))
            conn.execute("UPDATE auth_sessions SET revoked_at=? WHERE user_id=? AND revoked_at IS NULL", (now, user_id))
            self._audit(conn, actor["id"], "AUTH_USER_DEACTIVATED", user_id, {})
        return self.get_user(user_id)

    def bootstrap_status(self) -> dict[str, Any]:
        with self.db.connection() as conn:
            count = int(conn.execute("SELECT COUNT(*) FROM auth_users WHERE is_active=1").fetchone()[0])
        return {"setup_required": count == 0, "authentication_required": True, "first_account_role": "SUPERVISOR"}

    @staticmethod
    def _audit(conn: sqlite3.Connection, actor: str, action: str, entity_id: str, details: dict[str, Any]) -> None:
        conn.execute(
            """INSERT INTO audit_events(id,actor_id,action,entity_type,entity_id,details_json,created_at)
               VALUES(?,?,?,?,?,?,?)""",
            (new_id("audit"), f"user:{actor}", action, "user", entity_id, json.dumps(details, ensure_ascii=False, separators=(",", ":")), utc_now()),
        )
