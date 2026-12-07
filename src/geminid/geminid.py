#!/usr/bin/env python3
"""Per-user assistant. HTTP framing over a private Unix socket, no TCP listener."""
import argparse
import json
import os
from http.server import BaseHTTPRequestHandler
from pathlib import Path
import socketserver
import key_store
import threading
import tomllib

from agent import AGENT_SYSTEM_PROMPT, extract_json_plan
from backends import HybridBackend
from gemini_client import socket_path
from hwcheck import evaluate_gemma_capability, install_ollama_and_pull_gemma

DEFAULTS = Path("/etc/geminid/geminid.conf")
MAX_BODY = 1024 * 1024


class DaemonState:
    def __init__(self, conf_path):
        self.conf_path = conf_path
        self.lock = threading.Lock()
        self.install_lock = threading.Lock()
        source = conf_path if conf_path.exists() else DEFAULTS
        self.text = source.read_text(encoding="utf-8")
        self.backend = HybridBackend(tomllib.loads(self.text))

    def update_config(self, api_key=None, fallback_enabled=None, fallback_model=None):
        if fallback_enabled is not None and type(fallback_enabled) is not bool:
            raise ValueError("Invalid fallback setting")
        if fallback_model is not None and fallback_model not in ("auto", "gemma3:1b", "gemma3:4b", "gemma3:12b"):
            raise ValueError("Unsupported model")
        values = {("fallback", "enabled"): fallback_enabled,
                  ("fallback", "user_consented"): fallback_enabled, ("fallback", "model"): fallback_model}
        with self.lock:
            lines = []
            section = ""
            for line in self.text.splitlines():
                if line.strip().startswith("["):
                    section = line.strip().strip("[]")
                key = line.partition("=")[0].strip()
                value = values.pop((section, key), None)
                lines.append(line if value is None else f"{key} = {json.dumps(value)}")
            if any(v is not None for v in values.values()):
                raise ValueError("Incomplete configuration template")
            new_text = "\n".join(lines) + "\n"
            if api_key is not None:
                keys, active = key_store.profiles(self.backend.config)
                if api_key == "":
                    if active:
                        new_text = key_store.change(new_text, "delete", active)
                else:
                    name = active or next(f"Ключ {n}" for n in range(1, 34) if f"Ключ {n}" not in keys)
                    action = "replace" if active else "add"
                    new_text = key_store.change(new_text, action, name, api_key)
            self._commit(new_text)

    def _commit(self, text):
        backend = HybridBackend(tomllib.loads(text))
        key_store.save(self.conf_path, text)
        self.text, self.backend = text, backend

    def manage_key(self, action, name, api_key=None):
        with self.lock:
            self._commit(key_store.change(self.text, action, name, api_key))
            return key_store.summary(self.backend.config)


def make_handler(state):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, status, payload):
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            backend = state.backend
            cfg = backend.config
            fb = cfg.get("fallback", {})
            if self.path == "/v1/health":
                self.reply(200, {"status": "ok", "service": "geminid", "version": "2.2.2"})
            elif self.path == "/v1/status":
                self.reply(200, {
                    "cloud_configured": bool(backend.get_api_key()),
                    "pro_model": cfg["gemini"].get("pro_model"),
                    "cloud_model": cfg["gemini"]["model"],
                    "fallback_enabled": bool(fb.get("enabled") and fb.get("user_consented")),
                    "fallback_model": fb.get("model", "auto"),
                    "agent_enabled": cfg.get("agent", {}).get("enabled", False),
                })
            elif self.path == "/v1/keys":
                self.reply(200, {"ok": True, **key_store.summary(cfg)})
            elif self.path == "/v1/models":
                self.reply(200, backend.list_models())
            elif self.path == "/v1/hwcheck":
                self.reply(200, evaluate_gemma_capability())
            else:
                self.send_error_json(404, "Unknown endpoint")

        def send_error_json(self, code, message):
            self.reply(code, {"ok": False, "response": message})

        def do_POST(self):
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= MAX_BODY:
                    return self.send_error_json(413, "Expected 1 byte to 1 MiB")
                body = json.loads(self.rfile.read(length))
                if not isinstance(body, dict):
                    raise ValueError
                self.dispatch(body)
            except (ValueError, TypeError, RecursionError):
                self.send_error_json(400, "Invalid request or configuration value")
            except OSError:
                self.send_error_json(500, "Local operation failed")

        def dispatch(self, body):
            backend = state.backend
            if self.path == "/v1/keys":
                return self.reply(200, {"ok": True, **state.manage_key(**body)})
            if self.path == "/v1/config":
                state.update_config(**body)
                return self.reply(200, {"ok": True})
            if self.path == "/v1/gemma/install":
                if not state.install_lock.acquire(blocking=False):
                    return self.send_error_json(409, "Download already in progress")
                try:
                    result = install_ollama_and_pull_gemma(body.get("model", "auto"))
                    if result["ok"]:
                        state.update_config(fallback_enabled=True, fallback_model=result["model"])
                    return self.reply(200 if result["ok"] else 502, result)
                finally:
                    state.install_lock.release()
            if self.path not in ("/v1/chat", "/v1/agent/plan"):
                return self.send_error_json(404, "Unknown endpoint")
            planning = self.path.endswith("/plan")
            prompt = body.get("goal" if planning else "prompt")
            prefer = body.get("prefer", "auto")
            messages = body.get("messages", [])
            if (not isinstance(prompt, str) or not prompt.strip() or prefer not in ("local", "cloud", "auto")
                    or not isinstance(messages, list) or len(messages) > 100
                    or any(not isinstance(m, dict) or not isinstance(m.get("content"), str)
                           or m.get("role") not in ("user", "assistant", "model") for m in messages)):
                raise ValueError
            if planning:
                agent = backend.config.get("agent", {})
                if not agent.get("enabled"):
                    return self.send_error_json(403, "Agent disabled")
                result = backend.generate(prompt, system_prompt=AGENT_SYSTEM_PROMPT, prefer=prefer,
                                          model=body.get("model"), messages=messages, use_pro=body.get("pro") is True)
                if result["ok"]:
                    plan = extract_json_plan(result.pop("response"))
                    plan["steps"] = plan["steps"][:agent.get("max_steps", 8)]
                    result["plan"] = plan
            else:
                result = backend.generate(prompt, messages=messages, prefer=prefer,
                                          model=body.get("model"), use_pro=body.get("pro") is True)
            self.reply(200 if result["ok"] else 502, result)

    return Handler


class Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True

    def get_request(self):
        sock, addr = super().get_request()
        sock.settimeout(15)
        return sock, addr


def main():
    parser = argparse.ArgumentParser()
    config_dir = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    parser.add_argument("--config", type=Path, default=config_dir / "geminid/geminid.conf")
    args = parser.parse_args()
    if os.geteuid() == 0:
        parser.error("Run as a regular user")
    os.umask(0o077)
    state = DaemonState(args.config)
    path = Path(socket_path())
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.unlink(missing_ok=True)
    with Server(str(path), make_handler(state)) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
