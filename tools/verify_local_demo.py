#!/usr/bin/env python3
"""Run an isolated end-to-end smoke test of the local guest simulator mode.

This launches FarmWeave in a temporary directory and on an ephemeral loopback
port, exercises the browser/API entry, completes one simulated mission, verifies
that external device ingress is denied to a guest, signs out, then deletes the
temporary database. No user data or credentials are touched.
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
    with tempfile.TemporaryDirectory(prefix="farmweave-demo-check-") as temporary:
        data_dir = Path(temporary) / "data"
        db_path = data_dir / "farmweave.sqlite3"
        port = reserve_port()
        base = f"http://127.0.0.1:{port}"
        environment = os.environ.copy()
        environment.update({
            "FARMW_HOST": "127.0.0.1",
            "FARMW_PORT": str(port),
            "FARMW_DATA_DIR": str(data_dir),
            "FARMW_DB_PATH": str(db_path),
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

        def request(path: str, method: str = "GET", payload: dict | None = None, csrf: bool = False):
            data = None if payload is None else json.dumps(payload).encode("utf-8")
            headers = {"Accept": "application/json"}
            if data is not None:
                headers["Content-Type"] = "application/json"
            if csrf:
                token = next((cookie.value for cookie in cookie_jar if cookie.name == "fw_csrf"), "")
                headers["X-CSRF-Token"] = token
            req = urllib.request.Request(base + path, data=data, headers=headers, method=method)
            try:
                with opener.open(req, timeout=3) as response:
                    raw = response.read()
                    content_type = response.headers.get_content_type()
                    body = json.loads(raw.decode("utf-8")) if content_type == "application/json" else raw.decode("utf-8", "replace")
                    return response.status, body
            except urllib.error.HTTPError as exc:
                raw = exc.read()
                try:
                    body = json.loads(raw.decode("utf-8"))
                except Exception:
                    body = raw.decode("utf-8", "replace")
                return exc.code, body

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

            status, html = request("/")
            expected_version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
            if status != 200 or expected_version not in html or "demoModeBanner" not in html:
                raise RuntimeError("Browser entry page or version marker failed.")
            status, auth_status = request("/api/auth/status")
            data = auth_status.get("data", {})
            if status != 200 or not data.get("setup_required") or not data.get("demo_mode_available"):
                raise RuntimeError("First-run status did not expose the demo route.")

            status, started = request("/api/auth/demo", "POST", {})
            if status != 200 or started.get("data", {}).get("scope") != "LOCAL_SIMULATOR_ONLY":
                raise RuntimeError("Guest demo session could not be created.")
            status, current = request("/api/auth/me")
            if status != 200 or current.get("data", {}).get("user", {}).get("role") != "DEMO":
                raise RuntimeError("Guest session authentication failed.")

            status, observation = request("/api/observations/simulate", "POST", {}, csrf=True)
            if status != 201:
                raise RuntimeError("Simulated observation creation failed.")
            status, proposal = request("/api/agents/run", "POST", {"observation_id": observation["data"]["id"]}, csrf=True)
            if status != 200:
                raise RuntimeError("Built-in inspection agent failed.")
            orchestration = proposal.get("data", {}).get("orchestration")
            if not isinstance(orchestration, dict) or orchestration.get("status") != "COMPLETED":
                raise RuntimeError("Persisted multi-agent orchestration did not complete.")
            if len(orchestration.get("steps", [])) != 10:
                raise RuntimeError("Multi-agent specialist trace did not contain the expected ten steps.")
            step_statuses = {item.get("step_key"): item.get("status") for item in orchestration["steps"]}
            if step_statuses.get("llm_field_analyst") != "SKIPPED" or step_statuses.get("llm_challenger") != "SKIPPED":
                raise RuntimeError("Guest demo unexpectedly invoked optional model reviewers.")
            status, detail = request(f"/api/agent-orchestration/runs/{orchestration['id']}")
            if status != 200 or len(detail.get("data", {}).get("events", [])) < 18:
                raise RuntimeError("Persisted multi-agent run detail or event trace failed.")
            mission = proposal["data"]["mission"]
            status, approved = request(f"/api/missions/{mission['id']}/approve", "POST", {"reason": "Local demo smoke test"}, csrf=True)
            if status != 200:
                raise RuntimeError("Simulator mission approval failed.")
            status, dispatched = request(f"/api/missions/{mission['id']}/dispatch", "POST", {}, csrf=True)
            if status != 200 or not dispatched.get("data", {}).get("commands"):
                raise RuntimeError("Simulator dispatch failed.")
            command_id = dispatched["data"]["commands"][0]["id"]
            status, first = request(f"/api/robot-connect/commands/{command_id}/simulator/advance", "POST", {"sequence_no": 1}, csrf=True)
            if status != 200 or first["data"].get("status") != "RUNNING":
                raise RuntimeError("Simulator RUNNING event failed.")
            status, second = request(f"/api/robot-connect/commands/{command_id}/simulator/advance", "POST", {"sequence_no": 2}, csrf=True)
            if status != 200 or second["data"].get("status") != "COMPLETED":
                raise RuntimeError("Simulator COMPLETED event failed.")

            status, denied = request("/api/robot-connect/heartbeats", "POST", {"source_id": "external-test"}, csrf=True)
            if status != 403 or denied.get("error", {}).get("code") != "demo_external_ingress_blocked":
                raise RuntimeError("Guest session was not restricted from external device ingress.")

            status, logout = request("/api/auth/logout", "POST", {}, csrf=True)
            if status != 200 or not logout.get("data", {}).get("logged_out"):
                raise RuntimeError("Guest logout failed.")
            status, after_logout = request("/api/auth/status")
            if status != 200 or after_logout.get("data", {}).get("authenticated"):
                raise RuntimeError("Guest session remained authenticated after logout.")

            print("FarmWeave local demo verification: PASS")
            print("- first-run page and guest bypass: PASS")
            print("- guest session and CSRF: PASS")
            print("- simulated observation -> agent proposal -> approval -> dispatch: PASS")
            print("- ten-step multi-agent DAG and persisted event trace: PASS")
            print("- asynchronous RUNNING -> COMPLETED events: PASS")
            print("- external robot heartbeat blocked for guest: PASS")
            print("- logout revokes guest session: PASS")
            print("- all data stored in temporary database; no real devices contacted")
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
