"""Client for the current desktop user's private geminid socket."""
import http.client
import json
import os
from pathlib import Path
import socket


def socket_path():
    return str(Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "geminid/api.sock")


class LocalConnection(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(self.timeout)
        self.sock.connect(socket_path())


def request(path, payload=None, timeout=120):
    conn = LocalConnection("localhost", timeout=timeout)
    try:
        body = None if payload is None else json.dumps(payload).encode()
        conn.request("GET" if body is None else "POST", path, body, {"Content-Type": "application/json"})
        response = conn.getresponse()
        data = json.load(response)
        if response.status >= 400:
            data["ok"] = False
            data.setdefault("response", data.get("error", response.reason))
        return data
    except (OSError, http.client.HTTPException, ValueError) as exc:
        return {"ok": False, "response": f"geminid unavailable: {exc}"}
    finally:
        conn.close()
