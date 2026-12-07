#!/usr/bin/env python3
"""
GeminiOS CLI Assistant (`gemini` / `ask`)
Supports direct Q&A, stdin piping, Agent Mode for manual review,
cloud/local backend selection, API key configuration, and Gemma setup.
"""

import argparse
import json
import getpass
import re
import sys
from pathlib import Path

sys.path.insert(0, "/usr/lib/geminid" if Path("/usr/lib/geminid/gemini_client.py").exists()
                else str(Path(__file__).resolve().parents[2] / "geminid"))
from gemini_client import request as api_request


def format_terminal_output(text: str) -> str:
    """
    Cleans markdown formatting for the terminal console:
    - Removes all bold/italic markdown asterisks (**word**, *word*)
    - Converts markdown bullet lists (* item, - item) to clean bullets (• item)
    - Formats headers cleanly without hashes (# Header -> Header)
    - Strips any remaining stray asterisks
    - Formats inline code and code blocks cleanly
    """
    if not text:
        return ""

    is_tty = sys.stdout.isatty()
    bold_code = "\033[1m" if is_tty else ""
    cyan_code = "\033[38;5;153m" if is_tty else ""
    blue_code = "\033[1;34m" if is_tty else ""
    reset_code = "\033[0m" if is_tty else ""

    lines = []
    in_code_block = False

    for line in text.splitlines():
        if line.strip().startswith("```"):
            in_code_block = not in_code_block
            continue

        if in_code_block:
            lines.append(f"    {line}")
            continue

        # Headers: # Header -> Header
        header_match = re.match(r"^(?:#{1,6}\s+)(.+)$", line)
        if header_match:
            title = header_match.group(1).strip()
            title = title.replace("**", "").replace("*", "").replace("#", "")
            lines.append(f"{blue_code}{title}{reset_code}")
            continue

        # Bullet points: * item or - item -> • item
        bullet_match = re.match(r"^(\s*)[\*\-]\s+(.+)$", line)
        if bullet_match:
            indent = bullet_match.group(1)
            item_text = bullet_match.group(2)
            item_text = re.sub(r"\*\*(.+?)\*\*", rf"{bold_code}\1{reset_code}", item_text)
            item_text = re.sub(r"(?<!\*)\*([^\*\n]+?)\*(?!\*)", r"\1", item_text)
            item_text = re.sub(r"`([^`\n]+?)`", rf"{cyan_code}\1{reset_code}", item_text)
            item_text = item_text.replace("**", "").replace("*", "").replace("#", "")
            lines.append(f"{indent}• {item_text}")
            continue

        # Regular lines: replace headers, bold, italic, code
        processed = re.sub(r"(?:^|\s)#{1,6}\s+", " ", line)
        processed = re.sub(r"\*\*(.+?)\*\*", rf"{bold_code}\1{reset_code}", processed)
        processed = re.sub(r"(?<!\*)\*([^\*\n]+?)\*(?!\*)", r"\1", processed)
        processed = re.sub(r"`([^`\n]+?)`", rf"{cyan_code}\1{reset_code}", processed)
        processed = processed.replace("**", "").replace("*", "")
        lines.append(processed)

    return "\n".join(lines).strip()


def run_agent(goal: str, prefer: str) -> int:
    print(f"[Gemini Agent] Planning task: {goal} ...")
    res = api_request("/v1/agent/plan", {"goal": goal, "prefer": prefer})
    if not res.get("ok"):
        print("[Gemini Agent] Error:", res.get("response", "Unknown error"), file=sys.stderr)
        return 1

    plan = res.get("plan", {})
    print(f"\nPlan ({res.get('backend')}): {plan.get('summary', '')}\n")
    steps = plan.get("steps", [])
    if not steps:
        print("No executable commands proposed.")
        return 0

    for idx, step in enumerate(steps, 1):
        cmd = step["cmd"]
        risk = step.get("risk", "safe").upper()
        reason = step.get("reason", "")
        print(f"  [{idx}/{len(steps)}] ({risk}) $ {cmd}")
        if reason:
            print(f"        Reason: {reason}")
    print("Review the plan before running any commands yourself.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="gemini", description="GeminiOS Native AI CLI")
    parser.add_argument("prompt", nargs="*", help="Question, task, or subcommand (`status`, `keys`, `use-key`, `set-key`, `enable-gemma`)")
    parser.add_argument("-a", "--agent", action="store_true", help="Run in System Agent Mode for manual review")
    parser.add_argument("--local", action="store_true", help="Force local Gemma fallback backend")
    parser.add_argument("--cloud", action="store_true", help="Force Google Gemini Cloud API")
    parser.add_argument("--pro", action="store_true", help="Use Gemini Pro model")
    parser.add_argument("-f", "--file", type=Path, default=None, help="Attach file contents as context")
    args = parser.parse_args()

    if args.prompt and args.prompt[0] == "status":
        status = api_request("/v1/status")
        print(json.dumps(status, indent=2))
        return int(status.get("ok") is False)

    if args.prompt and args.prompt[0] in ("keys", "use-key"):
        select = args.prompt[0] == "use-key"
        if len(args.prompt) != (2 if select else 1):
            parser.error("Usage: gemini keys or gemini use-key NAME")
        payload = {"action": "select", "name": args.prompt[1]} if select else None
        data = api_request("/v1/keys", payload)
        if not data.get("ok"):
            print("Cannot load or select key. Check the profile name and geminid.", file=sys.stderr)
            return 1
        for name in data["names"]:
            print(("* " if name == data["active"] else "  ") + name)
        if data["environment"]:
            print("* GEMINI_API_KEY")
        elif not data["active"]:
            print("No active key.")
        return 0

    if args.prompt and args.prompt[0] == "set-key":
        if len(args.prompt) > 1:
            parser.error("Run gemini set-key without arguments to keep secrets out of process listings")
        key = getpass.getpass("Enter Google Gemini API Key: ").strip()
        if not key:
            print("Cancelled. No changes.")
            return 1
        res = api_request("/v1/config", {"api_key": key})
        print("API key updated." if res.get("ok") else f"Failed: {res}")
        return 0 if res.get("ok") else 1

    if args.prompt and args.prompt[0] == "enable-gemma":
        hw = api_request("/v1/hwcheck")
        print(f"Hardware check: {hw.get('ram_gb')} GB RAM, GPU VRAM: {hw.get('gpu', {}).get('vram_gb')} GB")
        print(f"Recommendation: {hw.get('recommended_model')} ({hw.get('note')})")
        if not hw.get("capable"):
            return 1
        ans = input(f"Download and enable `{hw.get('recommended_model')}` via Ollama? [y/N]: ").strip().lower()
        if ans in ("y", "yes", "д", "да"):
            res = api_request("/v1/gemma/install", {"model": "auto"}, timeout=1800)
            print(json.dumps(res, indent=2))
            return 0 if res.get("ok") else 1
        return 0

    prefer = "local" if args.local else ("cloud" if args.cloud else "auto")
    prompt_text = " ".join(args.prompt).strip()

    if not sys.stdin.isatty():
        piped = sys.stdin.read().strip()
        if piped:
            prompt_text = f"{prompt_text}\n\n--- STDIN ---\n{piped[:16000]}"

    if args.file and args.file.exists():
        with args.file.open(encoding="utf-8", errors="replace") as fh:
            content = fh.read(16000)
        prompt_text = f"{prompt_text}\n\n--- FILE: {args.file.name} ---\n{content}"

    if not prompt_text:
        parser.print_help()
        return 0

    if args.agent:
        return run_agent(prompt_text, prefer)

    res = api_request("/v1/chat", {"prompt": prompt_text, "prefer": prefer, "pro": args.pro})
    if not res.get("ok"):
        print(f"[Gemini Error] {res.get('response')}", file=sys.stderr)
        return 1
    backend = res.get("backend", "gemini")
    formatted = format_terminal_output(res.get("response", ""))
    print(f"[{backend}]\n{formatted}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
