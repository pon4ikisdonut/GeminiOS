"""Account-scoped Gemini credentials. Only the installer and geminid write this file."""
import json
import os
from pathlib import Path
import re
import tempfile
import tomllib


def profiles(config):
    gemini = config["gemini"]
    keys = dict(gemini.get("api_keys", {}))
    active = gemini.get("active_key", "")
    # Profiles from 2.0–2.2.1 are usable before the first edit.
    if gemini.get("api_key") and not keys:
        active = "Основной"
        keys[active] = gemini["api_key"]
    return keys, active


def selected(config):
    keys, active = profiles(config)
    return keys.get(active, "") or os.environ.get("GEMINI_API_KEY", "")


def summary(config):
    keys, active = profiles(config)
    return {"names": list(keys), "active": active,
            "environment": not active and bool(os.environ.get("GEMINI_API_KEY"))}


def change(text, action, name, api_key=None):
    keys, active = profiles(tomllib.loads(text))
    if (not isinstance(name, str) or not re.fullmatch(r"[\w .-]{1,32}", name)
            or not name.strip() or name.strip() != name or name.startswith("AIza")):
        raise ValueError("Invalid profile name")
    if action in ("add", "replace"):
        if (name in keys) != (action == "replace"):
            raise ValueError("Profile changed")
        if not isinstance(api_key, str) or not re.fullmatch(r"[\w.-]{1,512}", api_key, re.ASCII):
            raise ValueError("Invalid API key")
        if len(keys) >= 32 and name not in keys:
            raise ValueError("Too many keys")
        keys[name] = api_key
        active = name
    elif action == "select" and name in keys:
        active = name
    elif action == "delete" and name in keys:
        del keys[name]
        if active == name:
            active = ""
    else:
        raise ValueError("Unknown operation or key")

    # Keep old versions from using an out-of-date copy of the credential.
    values = ", ".join(json.dumps(k, ensure_ascii=False) + " = " + json.dumps(v)
                       for k, v in keys.items())
    lines, inside, found = [], False, False
    for line in text.splitlines():
        if line.strip().startswith("["):
            inside = line.partition("#")[0].strip() == "[gemini]"
            if inside:
                found = True
                lines.extend([line, 'api_key = ""', 'active_key = ' + json.dumps(active, ensure_ascii=False),
                              'api_keys = {' + values + '}'])
                continue
        if not inside or line.partition("=")[0].strip() not in ("api_key", "api_keys", "active_key"):
            lines.append(line)
    result = "\n".join(lines) + "\n"
    if not found or profiles(tomllib.loads(result)) != (keys, active):
        raise ValueError("Unsupported Gemini configuration")
    return result


def save(path: Path, text, owner=None):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if path.parent.is_symlink():
        raise ValueError("Invalid configuration directory")
    if owner is not None:
        os.chown(path.parent, *owner)
        path.parent.chmod(0o700)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as tmp:
        try:
            tmp.write(text)
            tmp.flush()
            if owner is not None:
                os.fchown(tmp.fileno(), *owner)
            os.fsync(tmp.fileno())
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
