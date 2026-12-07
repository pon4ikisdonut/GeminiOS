#!/usr/bin/env python3
"""
GeminiOS System Agent Engine (`agent.py`)
Generates proposed commands for manual review. No shell execution.
"""

import json
import re
from typing import Dict

AGENT_SYSTEM_PROMPT = """You are the GeminiOS System Agent running on GeminiOS 2.2.1 (Linux, KDE Plasma 6, `gem` package manager with optional Arch/AUR bridge).
Given the user's goal, respond ONLY with valid JSON matching this schema:
{
  "summary": "1-sentence plan explanation",
  "steps": [
    {"cmd": "shell command to execute", "reason": "why this step is needed"}
  ]
}
Keep commands minimal, idiomatic for Linux/GeminiOS, and never include markdown code fences around the JSON."""

DESTRUCTIVE_PATTERNS = [
    r"\brm\s+-[a-zA-Z]*r[a-zA-Z]*f[a-zA-Z]*\s+/(\s|$|\*)",
    r"\brm\s+-[a-zA-Z]*f[a-zA-Z]*r[a-zA-Z]*\s+/(\s|$|\*)",
    r"\bmkfs\b",
    r"\bdd\s+if=",
    r":\(\)\s*\{\s*:\|:\s*&\s*\};:",
    r"\bshred\b",
    r">\s*/dev/sd[a-z]",
    r">\s*/dev/nvme",
]

ELEVATED_PATTERNS = [
    r"^\s*sudo\b",
    r"\bsystemctl\s+(start|stop|restart|enable|disable|mask)\b",
    r"\bgem\s+(install|remove|repo)\b",
    r"\bpacman\s+-[SRU]",
    r"\bchmod\b|\bchown\b|\busermod\b|\buseradd\b",
    r"\biptables\b|\bnft\b|\bufw\b",
]


def classify_risk(cmd: str) -> str:
    for pat in DESTRUCTIVE_PATTERNS:
        if re.search(pat, cmd):
            return "destructive"
    for pat in ELEVATED_PATTERNS:
        if re.search(pat, cmd):
            return "elevated"
    return "safe"


def extract_json_plan(raw_text: str) -> Dict:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if not match:
            return {"summary": "Could not parse structured plan", "steps": [], "raw": raw_text}
        try:
            data = json.loads(match.group(0))
        except json.JSONDecodeError:
            data = {}
    if not isinstance(data, dict) or not isinstance(data.get("steps"), list):
        return {"summary": "Invalid plan", "steps": []}

    steps = []
    for step in data.get("steps", []):
        if not isinstance(step, dict):
            continue
        cmd = str(step.get("cmd", "")).strip()
        if not cmd:
            continue
        steps.append({
            "cmd": cmd,
            "reason": str(step.get("reason", "")),
            "risk": classify_risk(cmd),
        })
    return {
        "summary": str(data.get("summary", "Agent execution plan")),
        "steps": steps,
    }
