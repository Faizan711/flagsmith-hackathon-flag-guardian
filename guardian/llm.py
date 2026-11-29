"""The agent's brain, swappable: Claude Code headless mode, Ollama, or none.

The LLM only explains and writes. It never decides whether a change is
allowed: thresholds and approval gates live in plain code. If the LLM is
missing or fails, `ask()` returns the fallback and the agent keeps working.
"""
import json
import subprocess
import urllib.request

from .config import config

SYSTEM = (
    "You are Flag Guardian, a release-safety agent for feature flags in Flagsmith. "
    "Be concise and concrete: 2-5 short sentences or bullets, no preamble."
)


def _result(stdout):
    data = json.loads(stdout)
    if data.get("is_error"):
        raise RuntimeError(data.get("result") or "claude returned an error")
    return data["result"].strip()


def _claude(prompt, timeout=180):
    proc = subprocess.run(
        ["claude", "-p", f"{SYSTEM}\n\n{prompt}", "--output-format", "json"],
        capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL,
    )
    if proc.returncode != 0 and not proc.stdout.strip():
        raise RuntimeError(proc.stderr.strip())
    return _result(proc.stdout)


def _ollama(prompt, timeout=180):
    body = json.dumps({"model": config.ollama_model, "system": SYSTEM,
                       "prompt": prompt, "stream": False}).encode()
    req = urllib.request.Request("http://localhost:11434/api/generate", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)["response"].strip()


def ask(prompt, fallback="(LLM unavailable — see the raw data above.)"):
    try:
        if config.llm == "claude":
            return _claude(prompt)
        if config.llm == "ollama":
            return _ollama(prompt)
    except Exception as e:  # noqa: BLE001 — the agent must survive LLM failure
        return f"{fallback} [{config.llm} error: {str(e)[:120]}]"
    return fallback


def edit_code(instruction, cwd):
    """Let Claude Code edit files in `cwd` (used only for the cleanup PR).

    Limited to reading and editing files: no shell, no git. Git and the PR
    are handled by our own code, after a human has seen the diff.
    """
    if config.llm != "claude":
        raise RuntimeError("Automatic code cleanup needs LLM=claude.")
    proc = subprocess.run(
        ["claude", "-p", instruction, "--output-format", "json",
         "--allowedTools", "Read,Edit", "--permission-mode", "acceptEdits"],
        capture_output=True, text=True, cwd=cwd, timeout=600, stdin=subprocess.DEVNULL,
    )
    if proc.returncode != 0 and not proc.stdout.strip():
        raise RuntimeError(proc.stderr.strip())
    return _result(proc.stdout)
