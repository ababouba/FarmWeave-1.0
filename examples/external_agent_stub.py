"""Local REST test-agent stub for exercising the FarmWeave Agent Gateway.

This is a deterministic contract fixture, not an agronomic recommendation system.
Run: python examples/external_agent_stub.py --host 127.0.0.1 --port 8787
Register an agent candidate named "FarmWeave Demo REST Agent" with transport
REST_ADAPTER and permission propose:missions, then set FARMW_TEST_AGENT_URL.
"""
from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    def _send(self, status: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            return self._send(200, {"ok": True, "agent_id": "FarmWeave Demo REST Agent", "version": "0.1.0"})
        return self._send(404, {"error": "not_found"})

    def do_POST(self):
        if self.path != "/propose":
            return self._send(404, {"error": "not_found"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length < 1 or length > 256_000:
                return self._send(413, {"error": "invalid_size"})
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if payload.get("contract") != "farmweave.external-agent-proposal.v1":
                return self._send(400, {"error": "unsupported_contract"})
            observation = payload.get("observation", {})
            value = observation.get("value")
            simulated = observation.get("evidence_class") == "SIMULATED"
            should_propose = simulated and observation.get("quantity") == "soil_moisture" and isinstance(value, (int, float)) and value <= 0.25
            return self._send(200, {
                "agent_id": "FarmWeave Demo REST Agent",
                "version": "0.1.0",
                "decision": "PROPOSE_INSPECTION" if should_propose else "NO_ACTION",
                "reason": "Deterministic software contract-test result only; not agronomic advice." if should_propose else "No advisory trigger for this test record; this stub does not issue device commands.",
                "requested_skill": "inspect_zone" if should_propose else None,
                "confidence": 0.5,
            })
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError, AttributeError):
            return self._send(400, {"error": "invalid_request"})

    def log_message(self, *_args):
        pass


def main():
    parser = argparse.ArgumentParser(description="FarmWeave local REST test-agent stub")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        raise SystemExit("The bundled test agent is loopback-only.")
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"FarmWeave Demo REST Agent listening at http://{args.host}:{args.port}")
    print("This fixture returns advisory-only test output and never controls devices.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nTest agent stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
