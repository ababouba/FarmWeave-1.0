#!/usr/bin/env python3
"""Verify tokenless first-Supervisor setup using an isolated local FarmWeave process.

The script uses a temporary SQLite database and temporary data directory. It
never reads or modifies the user's configured FarmWeave database or credentials.
"""
from __future__ import annotations

import http.cookiejar
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]


def reserve_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="farmweave-first-supervisor-check-") as temporary:
        data_dir = Path(temporary) / "data"
        port = reserve_port()
        base = f"http://127.0.0.1:{port}"
        environment = os.environ.copy()
        environment.update({
            "FARMW_HOST": "127.0.0.1",
            "FARMW_PORT": str(port),
            "FARMW_DATA_DIR": str(data_dir),
            "FARMW_DB_PATH": str(data_dir / "farmweave.sqlite3"),
            "FARMW_AUTH_REQUIRED": "1",
            "FARMW_DEMO_MODE": "1",
            "FARMW_MODEL_PROVIDER": "mock",
            "FARMW_MAINTENANCE_SWEEP_INTERVAL_SECONDS": "300",
            "PYTHONUTF8": "1",
            "PYTHONUNBUFFERED": "1",
        })
        cookie_jar = http.cookiejar.CookieJar()
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cookie_jar))
        process = subprocess.Popen(
            [sys.executable, "run.py", "--no-browser", "--port", str(port)],
            cwd=ROOT,
            env=environment,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        def request(path: str, method: str = "GET", payload: dict | None = None, host: str | None = None):
            body = None if payload is None else json.dumps(payload).encode("utf-8")
            headers = {"Accept": "application/json"}
            if body is not None:
                headers["Content-Type"] = "application/json"
            if host:
                headers["Host"] = host
            req = urllib.request.Request(base + path, data=body, headers=headers, method=method)
            try:
                with opener.open(req, timeout=4) as response:
                    raw = response.read()
                    return response.status, json.loads(raw.decode("utf-8"))
            except urllib.error.HTTPError as exc:
                raw = exc.read()
                try:
                    result = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    result = raw.decode("utf-8", "replace")
                return exc.code, result

        try:
            ready = False
            for _ in range(100):
                if process.poll() is not None:
                    raise RuntimeError("FarmWeave server exited before readiness.")
                try:
                    status, health = request("/api/health")
                    if status == 200 and health.get("ok"):
                        ready = True
                        break
                except (OSError, TimeoutError):
                    time.sleep(0.1)
            if not ready:
                raise RuntimeError("FarmWeave health endpoint did not become ready.")

            status, auth_status = request("/api/auth/status")
            auth_data = auth_status.get("data", {})
            if status != 200 or not auth_data.get("setup_required") or auth_data.get("first_account_role") != "SUPERVISOR":
                raise RuntimeError("First-run status did not advertise tokenless Supervisor enrollment.")

            status, created = request("/api/auth/bootstrap", "POST", {
                "username": "farm.owner",
                "display_name": "Farm Owner",
                "password": "A-Temporary-Test-Password-2026!",
            })
            if status != 201 or created.get("data", {}).get("user", {}).get("role") != "SUPERVISOR":
                raise RuntimeError("Tokenless first account did not become Supervisor.")

            status, me = request("/api/auth/me")
            if status != 200 or me.get("data", {}).get("user", {}).get("role") != "SUPERVISOR":
                raise RuntimeError("First account did not receive an authenticated Supervisor session.")

            status, catalog = request("/api/models/providers")
            providers = catalog.get("data", {}).get("providers", [])
            if status != 200 or len(providers) < 20:
                raise RuntimeError("Supervisor could not access the multi-provider Model Gateway catalog.")

            status, duplicate = request("/api/auth/bootstrap", "POST", {
                "username": "second.owner",
                "password": "A-Second-Test-Password-2026!",
            })
            if status != 409 or duplicate.get("error", {}).get("code") != "bootstrap_already_completed":
                raise RuntimeError("A second first-run account was not rejected.")

            status, rejected = request("/api/auth/bootstrap", "POST", {
                "username": "remote.claim",
                "password": "A-Remote-Test-Password-2026!",
            }, host="farmweave.example")
            if status != 403:
                raise RuntimeError("Non-loopback Host header was not rejected.")

            if (data_dir / "bootstrap-token.txt").exists():
                raise RuntimeError("A legacy bootstrap token file was unexpectedly created.")

            print("FarmWeave tokenless first-Supervisor verification: PASS")
            print("- first account creation without token: PASS")
            print("- automatic SUPERVISOR assignment and session: PASS")
            print(f"- Model Gateway access ({len(providers)} catalogue entries): PASS")
            print("- second first-run signup blocked: PASS")
            print("- non-loopback Host rejected: PASS")
            print("- no setup token file created; temporary database removed at exit")
            return 0
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)


if __name__ == "__main__":
    raise SystemExit(main())
