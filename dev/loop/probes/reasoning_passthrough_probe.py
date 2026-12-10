"""Does an API engine render the model's earlier reasoning within a tool cycle (as the hosted vLLM template does)?

Sends one tiny two-turn tool conversation three times: prior assistant tool call with no reasoning, with `reasoning`,
and with `reasoning_content` (~600 tokens of filler). If prompt_tokens rise by roughly the filler's size, the provider
renders it and dev/loop/api_proxy.py should pass that field through instead of stripping it. Cost: well under a cent.
    python dev/loop/probes/reasoning_passthrough_probe.py [--provider CoreWeave]
"""
import argparse
import json
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from api_proxy import api_key  # noqa: E402

FILLER = " ".join(f"Step {i}: the parser must keep the trailing slash before routing." for i in range(60))
TOOLS = [{"type": "function", "function": {"name": "run_command", "description": "Run a shell command",
                                           "parameters": {"type": "object", "properties": {"command": {"type": "string"}},
                                                          "required": ["command"]}}}]


def ask(field, provider):
    call = {"id": "call_1", "type": "function", "function": {"name": "run_command", "arguments": json.dumps({"command": "ls"})}}
    prior = {"role": "assistant", "content": "", "tool_calls": [call]}
    if field:
        prior[field] = FILLER
    body = {"model": "google/gemma-4-31b-it", "max_tokens": 40, "tools": TOOLS,
            "provider": {"order": [provider], "allow_fallbacks": False}, "usage": {"include": True},
            "messages": [{"role": "system", "content": "You are a coding agent."},
                         {"role": "user", "content": "List the files, then say done."}, prior,
                         {"role": "tool", "tool_call_id": "call_1", "content": "README.md\nsetup.py"}]}
    req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Authorization": f"Bearer {api_key('OPENROUTER_API_KEY')}",
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as r:
        u = json.load(r).get("usage", {})
    return {"prompt_tokens": u.get("prompt_tokens"), "cost": u.get("cost")}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default="CoreWeave")
    a = ap.parse_args()
    for field in (None, "reasoning", "reasoning_content"):
        print(field or "none", ask(field, a.provider), flush=True)
