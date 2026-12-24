"""Vercel serverless entry point: POST /api/plan.

Thin wrapper only — all planning logic lives in the Django backend
package (backend/routing/: services, risk, recommend) and request
validation in backend/routing/plan_request.py, shared with the Django
view so behaviour is identical on both hosts.
"""
import json
import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from routing.plan_request import PlanRequestError, parse_plan_request
from routing.services import PlanError, plan_trip


class handler(BaseHTTPRequestHandler):
    def _send_json(self, status, payload):
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
            body = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, json.JSONDecodeError):
            return self._send_json(400, {"error": "Request body must be JSON."})
        try:
            origin, destination, departure, load_lb, interval = \
                parse_plan_request(body)
        except PlanRequestError as exc:
            return self._send_json(400, {"error": str(exc)})
        try:
            result = plan_trip(origin, destination, departure,
                               load_lb, interval)
        except PlanError as exc:
            return self._send_json(502, {"error": str(exc)})
        return self._send_json(200, result)

    def log_message(self, *args):  # keep function logs clean
        pass
