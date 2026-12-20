"""Run FarmWeave locally and serve the operator console in a browser."""
from __future__ import annotations

import argparse
import ipaddress
import json
import logging
import socket
import sqlite3
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from socketserver import ThreadingMixIn
from wsgiref.simple_server import WSGIServer, WSGIRequestHandler, make_server

from app.config import settings
from app.operations.maintenance_worker import ScheduledMaintenanceWorker
from app.repositories.database import Database, SCHEMA_VERSION
from app.security.auth import AuthManager


class ThreadedWSGIServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True
    allow_reuse_address = True


def is_loopback(host: str) -> bool:
    if host.lower() == "localhost":
        return True
    try:
        addresses = socket.getaddrinfo(host, None)
        return bool(addresses) and all(ipaddress.ip_address(item[4][0]).is_loopback for item in addresses)
    except OSError:
        return False


def print_setup_token() -> int:
    """Legacy compatibility command; first-run setup no longer uses a token."""
    if not settings.AUTH_REQUIRED:
        print("Local authentication is disabled (FARMW_AUTH_REQUIRED=0).")
        return 0
    database = Database(settings.DB_PATH)
    database.migrate()
    manager = AuthManager(database, settings.DATA_DIR)
    manager.prepare_bootstrap()
    status = manager.bootstrap_status()
    if status["setup_required"]:
        print("No setup token is required.")
        print("Open FarmWeave in your browser and create the first local account.")
        print("That first account is automatically assigned the SUPERVISOR role.")
    else:
        print("Initial setup is already complete. Sign in with your existing local account.")
    print("This compatibility command does not start another server.")
    return 0



def run_doctor() -> int:
    """Run read-only local installation diagnostics (apart from a temporary write probe)."""
    checks: list[tuple[str, str, bool]] = []

    checks.append(("Python version", f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}", sys.version_info >= (3, 10)))
    checks.append(("Application version", settings.APP_VERSION, True))
    checks.append(("Browser entry point", str(settings.WEB_DIR / "index.html"), (settings.WEB_DIR / "index.html").is_file()))
    checks.append(("Browser stylesheet", str(settings.WEB_DIR / "css" / "styles.css"), (settings.WEB_DIR / "css" / "styles.css").is_file()))

    try:
        settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(prefix=".farmweave-doctor-", dir=settings.DATA_DIR, delete=True):
            pass
        checks.append(("Data directory writable", str(settings.DATA_DIR), True))
    except OSError as exc:
        checks.append(("Data directory writable", f"{settings.DATA_DIR}: {exc.__class__.__name__}", False))

    try:
        database = Database(settings.DB_PATH)
        database.migrate()
        with database.connection() as conn:
            integrity = str(conn.execute("PRAGMA integrity_check").fetchone()[0])
            schema_version = int(conn.execute("PRAGMA user_version").fetchone()[0])
            active_users = int(conn.execute("SELECT COUNT(*) FROM auth_users WHERE is_active=1").fetchone()[0])
        checks.append(("SQLite integrity", integrity, integrity.lower() == "ok"))
        checks.append(("Database schema", f"{schema_version} (expected {SCHEMA_VERSION})", schema_version == SCHEMA_VERSION))
        checks.append(("Local accounts", f"{active_users} active account(s)", True))
        if active_users == 0:
            state = "setup required; create the first local account in the browser (it becomes SUPERVISOR)"
        else:
            state = "initial setup completed"
        checks.append(("Supervisor setup state", state, True))
    except (sqlite3.Error, OSError) as exc:
        checks.append(("Database diagnostics", f"{exc.__class__.__name__}: {exc}", False))

    port_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        port_socket.bind(("127.0.0.1", settings.DEFAULT_PORT))
        port_state, port_ok = f"{settings.DEFAULT_PORT} available", True
    except OSError:
        port_state, port_ok = f"{settings.DEFAULT_PORT} occupied (close the existing server or choose another port)", False
    finally:
        port_socket.close()
    checks.append(("Local web port", port_state, port_ok))

    print(f"\nFarmWeave {settings.APP_VERSION} — Local diagnostics")
    print("=" * 58)
    failures = 0
    for label, detail, ok in checks:
        status = "OK" if ok else "FAIL"
        print(f"[{status}] {label}: {detail}")
        failures += 0 if ok else 1
    print("-" * 58)
    print("No credentials or setup-token values are displayed by diagnostics.")
    if failures:
        print(f"Result: {failures} check(s) need attention.")
        return 1
    print("Result: all critical local checks passed.")
    return 0


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run the FarmWeave local operator console.")
    parser.add_argument(
        "--show-setup-token", action="store_true",
        help="Legacy compatibility command; confirms that first-run setup no longer needs a token.",
    )
    parser.add_argument("--doctor", action="store_true", help="Run local installation diagnostics and exit.")
    parser.add_argument("--host", default=settings.DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=settings.DEFAULT_PORT)
    parser.add_argument("--no-browser", action="store_true", help="Do not open a browser automatically.")
    args = parser.parse_args(argv)

    if args.show_setup_token:
        raise SystemExit(print_setup_token())
    if args.doctor:
        raise SystemExit(run_doctor())

    if not is_loopback(args.host):
        raise SystemExit(
            "Refusing to bind to a non-loopback address. This FarmWeave build is strictly loopback-only; "
            "remote access requires a separately reviewed TLS, identity and network security deployment. "
            "Keep --host at 127.0.0.1 for local use."
        )

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    # Import/create the full service only for server mode. The compatibility and
    # doctor commands above intentionally avoid FarmWeaveService startup recovery,
    # so running a helper beside a live server cannot mark its in-flight work interrupted.
    from app.api.application import FarmWeaveApplication
    app = FarmWeaveApplication(auth_required=settings.AUTH_REQUIRED)
    app.prepare_auth_bootstrap()
    url = f"http://{args.host}:{args.port}"
    try:
        server = make_server(
            args.host,
            args.port,
            app,
            server_class=ThreadedWSGIServer,
            handler_class=WSGIRequestHandler,
        )
    except OSError as exc:
        if getattr(exc, "errno", None) in {48, 98, 10048} or getattr(exc, "winerror", None) == 10048:
            raise SystemExit(
                f"Port {args.port} is already in use. Close the other local server, "
                f"or start FarmWeave with a different port (for example: python run.py --port {args.port + 1})."
            ) from exc
        raise

    maintenance_worker = ScheduledMaintenanceWorker(
        lambda: app.service.run_maintenance_cycle("SCHEDULED"),
        interval_seconds=settings.MAINTENANCE_SWEEP_INTERVAL_SECONDS,
    )
    app.maintenance_worker = maintenance_worker
    maintenance_worker.start()

    print("\nFarmWeave local operator console")
    print(f"Open: {url}")
    print("Mode: LOCAL WORKSPACE · SIMULATED ASSETS ONLY")
    if settings.DEMO_MODE_ENABLED and settings.AUTH_REQUIRED:
        print("Guest access: click 'Continue in demo mode without an account' in the browser.")
        print("Guest access is temporary, loopback-only and restricted to built-in simulation.")
    if settings.AUTH_REQUIRED:
        print("Authentication: local accounts · operator/supervisor roles · 8-hour sessions")
        print("First run: create a username and password in the browser; the first account becomes SUPERVISOR.")
        print("No setup token is required.")
    print("Keep this terminal window open while using the application.")
    print("Press Ctrl+C to stop.\n")

    def open_browser_after_ready() -> None:
        health_url = f"{url}/api/health"
        for _ in range(60):
            try:
                with urllib.request.urlopen(health_url, timeout=0.5) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                    if response.status == 200 and payload.get("ok"):
                        webbrowser.open(url, new=2)
                        return
            except (OSError, urllib.error.URLError, json.JSONDecodeError):
                time.sleep(0.2)
        print(f"The server did not pass its readiness check. Open {url} manually after checking the terminal.")

    if not args.no_browser:
        threading.Thread(target=open_browser_after_ready, daemon=True, name="farmweave-browser-launch").start()

    try:
        with server:
            server.serve_forever()
    except KeyboardInterrupt:
        print("\nFarmWeave server stopped.")
    finally:
        maintenance_worker.stop()


if __name__ == "__main__":
    main()
