"""Local OpenAI-compatible proxy: swegemma (in WSL) -> Google's Gemini API serving gemma-4-31b-it.

An API-PROXY test engine (no GPU). Not hosted-faithful: Google's serving (precision, tool parsing,
on/off thinking only, ~20-30 s/call) differs from the scorer's vLLM W4A16. Use it for mechanism checks
and volume, label results API-PROXY, and confirm anything important locally or on Kaggle.

The proxy:
- maps any requested model name to gemma-4-31b-it and drops vLLM-only request fields;
- moves "<thought>...</thought>" text from the reply into reasoning_content (where ADK expects thoughts);
- keeps under the per-minute request/token limits (RateLimiter) and retries 429/5xx with backoff;
- logs one JSON line per upstream call (tokens, latency, status) for pricing.

Usage: python api_proxy.py --host 172.27.176.1 --port 8002 --log <run dir>/api_calls.jsonl
Reads the key from GEMINI_API_KEY (process env, else the Windows user environment).
"""

import argparse
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UPSTREAMS = {
    # Google Gemini API, free tier (owner's AI Studio project): 30 RPM, 16K TPM, 14.4K RPD for gemma-4-31b-it.
    "gemini": {"url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
               "model": "gemma-4-31b-it", "key_env": "GEMINI_API_KEY", "extra": {}},
    # OpenRouter, PAID (owner's key, $10/day key limit): pinned to one host so a comparison never mixes hosts.
    # Parasail serves fp8 ($0.15/M in, $0.40/M out, tools, 2026-10-09). Crusoe (bf16, $0.14/$0.40) was the first
    # choice but its shared pool returned 429 "rate-limited upstream" twice. Thinking budget mirrors the scorer's 4096.
    "openrouter": {"url": "https://openrouter.ai/api/v1/chat/completions", "model": "google/gemma-4-31b-it",
                   "key_env": "OPENROUTER_API_KEY",
                   "extra": {"provider": {"order": ["Parasail"], "allow_fallbacks": False, "require_parameters": True},
                             "reasoning": {"enabled": True}, "usage": {"include": True}},
                   "keep_reasoning": True},
    # OpenRouter's free Gemma (served by Google AI Studio through OpenRouter's pool, separate from our own Gemini
    # key's limits). Free models: ~20 RPM and a daily request cap (higher for accounts that bought credits).
    "openrouter-free": {"url": "https://openrouter.ai/api/v1/chat/completions", "model": "google/gemma-4-31b-it:free",
                        "key_env": "OPENROUTER_API_KEY",
                        "extra": {"reasoning": {"enabled": True}, "usage": {"include": True}},
                        "keep_reasoning": True},
    # Kaggle Benchmarks model proxy (owner's $10/day AI allowance), only reachable inside a Benchmarks task notebook.
    # MODEL_PROXY_URL there is https://mp-staging.kaggle.net/models/openapi (OpenAI-compatible, + /chat/completions).
    # 2026-10-09 probe: tool calls OK, reasoning on by default, 2.1 s on a tiny prompt, $0.15/M in and $0.60/M out
    # (usage.cost in nanodollars); temperature is not supported for this model.
    "kaggle": {"url_env": "MODEL_PROXY_URL", "url_suffix": "/chat/completions", "model": "google/gemma-4-31b",
               "key_env": "MODEL_PROXY_API_KEY", "extra": {}, "drop": ("temperature", "top_p", "top_k"),
               "keep_reasoning": True},
}
# Thinking: these APIs only switch Gemma 4 thinking on/off ("reasoning": {"enabled": true}); a 4096-token budget
# ("max_tokens") was ignored by Parasail (0 reasoning tokens), unlike the scorer's vLLM thinking budget.
UPSTREAM = UPSTREAMS["gemini"]["url"]
MODEL = UPSTREAMS["gemini"]["model"]
EXTRA = {}
# Reasoning of earlier assistant turns: the official Gemma 4 template renders it for tool-call turns after the last user
# message, and ADK sends it as reasoning_content, so hosted vLLM (and local llama.cpp) show the model its own earlier
# thoughts. 2026-10-09 probe (dev/loop/probes/reasoning_passthrough_probe.py): OpenRouter/CoreWeave renders it too
# (107 -> 1002 prompt tokens). Before that this proxy stripped it, so earlier API-PROXY runs saw no prior reasoning.
KEEP_REASONING = False
KEEP = {"messages", "tools", "tool_choice", "temperature", "top_p", "max_tokens", "stop", "n", "reasoning_effort"}
THOUGHT = re.compile(r"<thought>(.*?)</thought>\s*", re.S)


class RateLimiter:
    """Stay under Google's per-minute limits (free tier, gemma-4-31b-it, 2026-10-09: 30 RPM, 16K TPM, 14.4K RPD).

    Sliding 60 s window of (time, tokens). A call is admitted only when the window has room for its estimated
    tokens (request chars / 3.2) and one more request; the estimate is replaced by the reported usage afterwards.
    A single call larger than the whole budget waits for an empty window.
    """

    def __init__(self, rpm, tpm):
        self.rpm, self.tpm = rpm, tpm
        self.events = []  # [time, tokens]
        self.cond = threading.Condition()

    def _prune(self, now):
        self.events = [e for e in self.events if now - e[0] < 60]

    def acquire(self, est):
        with self.cond:
            while True:
                now = time.time()
                self._prune(now)
                used = sum(e[1] for e in self.events)
                if len(self.events) < self.rpm and (used + est <= self.tpm or not self.events):
                    event = [now, est]
                    self.events.append(event)
                    return event
                wait = 60 - (now - self.events[0][0]) + 0.1 if self.events else 1
                self.cond.wait(timeout=max(0.5, min(wait, 10)))

    def settle(self, event, actual):
        with self.cond:
            if actual:
                event[1] = actual
            self.cond.notify_all()


def api_key(name):
    key = os.environ.get(name)
    if not key and os.name == "nt":
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as reg:
            key = winreg.QueryValueEx(reg, name)[0]
    if not key:
        raise SystemExit(f"{name} not set")
    return key


class SpendGuard:
    """Paid upstreams: refuse calls once today's reported cost reaches the cap (persists across runs)."""

    def __init__(self, path, cap):
        self.path, self.cap, self.lock = path, cap, threading.Lock()

    def _load(self):
        try:
            return json.load(open(self.path, encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def today(self):
        return time.strftime("%Y-%m-%d")

    def _file_lock(self):
        """Cross-process lock (several proxies may share one ledger): exclusive create of <ledger>.lock."""
        lock = self.path + ".lock"
        for _ in range(600):
            try:
                os.close(os.open(lock, os.O_CREAT | os.O_EXCL))
                return lock
            except FileExistsError:
                if time.time() - os.path.getmtime(lock) > 30:  # stale lock from a killed proxy
                    os.remove(lock)
                time.sleep(0.05)
        raise RuntimeError("spend ledger lock timeout")

    def allowed(self):
        with self.lock:
            return self._load().get(self.today(), 0.0) < self.cap

    def add(self, cost):
        with self.lock:
            lock = self._file_lock()
            try:
                data = self._load()
                data[self.today()] = round(data.get(self.today(), 0.0) + (cost or 0.0), 6)
                with open(self.path + ".tmp", "w", encoding="utf-8") as f:
                    json.dump(data, f, indent=1)
                os.replace(self.path + ".tmp", self.path)
                return data[self.today()]
            finally:
                os.remove(lock)


DROP = ()


def clean_request(body):
    out = {k: v for k, v in body.items() if k in KEEP and k not in DROP}
    if "max_completion_tokens" in body and "max_tokens" not in out:
        out["max_tokens"] = body["max_completion_tokens"]
    out["model"] = MODEL
    out.update(EXTRA)
    msgs = []
    for m in out.get("messages", []):
        drop = ("reasoning", "thinking_blocks") if KEEP_REASONING else ("reasoning_content", "reasoning", "thinking_blocks")
        m = {k: v for k, v in m.items() if k not in drop}
        msgs.append(m)
    out["messages"] = msgs
    return out


def split_thoughts(resp):
    for choice in resp.get("choices", []):
        msg = choice.get("message") or {}
        content = msg.get("content")
        if msg.get("reasoning") and not msg.get("reasoning_content"):  # OpenRouter's field name
            msg["reasoning_content"] = msg.pop("reasoning")
        if isinstance(content, str) and "<thought>" in content:
            thoughts = "\n".join(t.strip() for t in THOUGHT.findall(content))
            rest = THOUGHT.sub("", content)
            if "<thought>" in rest:  # unterminated thought block
                thoughts += rest.split("<thought>", 1)[1]
                rest = rest.split("<thought>", 1)[0]
            msg["content"] = rest.strip() or None
            msg["reasoning_content"] = thoughts
    return resp


class Handler(BaseHTTPRequestHandler):
    key = None
    log_path = None
    limiter = None
    spend = None
    count_requests = False
    lock = threading.Lock()

    def log_message(self, *args):  # keep stdout quiet
        pass

    def reply(self, code, payload):
        data = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path.rstrip("/").endswith("/models"):
            return self.reply(200, {"object": "list", "data": [{"id": MODEL, "object": "model"}]})
        return self.reply(200, {"status": "ok"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        request = clean_request(body)
        record = {"t": time.time(), "dropped": sorted(set(body) - KEEP - {"model", "max_completion_tokens"}),
                  "reasoning_msgs": sum(1 for m in request.get("messages", []) if m.get("reasoning_content"))}
        if self.spend and not self.spend.allowed():
            record.update(status=402, error="daily spend cap reached")
            self.write_log(record)
            return self.reply(402, {"error": {"message": "proxy daily spend cap reached", "code": 402}})
        delay, attempt = 5.0, 0
        while True:
            attempt += 1
            payload = json.dumps(request)
            waited = time.time()
            event = self.limiter.acquire(int(len(payload) / 3.2))
            record["throttle_wait"] = round(record.get("throttle_wait", 0) + time.time() - waited, 1)
            started = time.time()
            req = urllib.request.Request(UPSTREAM, data=payload.encode(),
                                         headers={"Content-Type": "application/json",
                                                  "Authorization": f"Bearer {self.key}"})
            try:
                resp = json.loads(urllib.request.urlopen(req, timeout=300).read())
                usage = resp.get("usage") or {}
                self.limiter.settle(event, usage.get("total_tokens") or usage.get("prompt_tokens"))
                cost = usage.get("cost")
                if isinstance(cost, dict):  # Kaggle proxy reports nanodollars per direction
                    cost = sum(v for k, v in cost.items() if k.endswith("_nanodollars")) / 1e9
                    usage["cost"] = cost
                if self.spend:
                    record["cost"] = cost
                    # paid: USD per day; free: requests per day
                    record["spent_today"] = self.spend.add(1 if self.count_requests else cost)
                record["provider"] = resp.get("provider")
                record.update(status=200, attempts=attempt, latency=round(time.time() - started, 2),
                              usage=resp.get("usage"))
                self.write_log(record)
                return self.reply(200, split_thoughts(resp))
            except urllib.error.HTTPError as exc:
                self.limiter.settle(event, None)
                detail = exc.read().decode(errors="replace")[:500]
                # 403 "has not been used in project ... before or it is disabled" is API enablement still
                # propagating for a new key's project (seen intermittently for minutes on 2026-10-09).
                propagating = exc.code == 403 and "has not been used in project" in detail
                if exc.code in (400, 422) and record["reasoning_msgs"]:
                    # Upstream rejects reasoning_content on input: strip it from now on (logged) and retry.
                    global KEEP_REASONING
                    KEEP_REASONING = False
                    request = clean_request(body)
                    record.update(reasoning_msgs=0, reasoning_stripped_after=detail[:200])
                    continue
                if (exc.code in (429, 500, 502, 503) or propagating) and attempt < 8:
                    time.sleep(delay)
                    delay = min(delay * 2, 120)
                    continue
                record.update(status=exc.code, attempts=attempt, error=detail)
                self.write_log(record)
                return self.reply(exc.code, {"error": {"message": detail, "code": exc.code}})
            except Exception as exc:  # network trouble: retry, then surface
                self.limiter.settle(event, None)
                if attempt < 8:
                    time.sleep(delay)
                    delay = min(delay * 2, 120)
                    continue
                record.update(status=599, attempts=attempt, error=repr(exc)[:300])
                self.write_log(record)
                return self.reply(502, {"error": {"message": repr(exc)[:300], "code": 502}})

    def write_log(self, record):
        if self.log_path:
            with self.lock, open(self.log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record) + "\n")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8002)
    parser.add_argument("--log")
    parser.add_argument("--upstream", choices=sorted(UPSTREAMS), default="gemini")
    parser.add_argument("--provider", help="openrouter: pin this host instead of the default (e.g. CoreWeave, fp4)")
    parser.add_argument("--rpm", type=int, help="requests/minute ceiling (default: gemini 25, openrouter 120)")
    parser.add_argument("--tpm", type=int, help="tokens/minute ceiling (default: gemini 14000, openrouter 5M)")
    parser.add_argument("--spend-cap", type=float, default=8.0,
                        help="openrouter: USD/day across runs; openrouter-free: requests/day")
    parser.add_argument("--spend-file", help="paid upstreams: daily spend ledger (JSON)")
    parser.add_argument("--strip-reasoning", action="store_true",
                        help="old behaviour: drop earlier turns' reasoning (API-PROXY runs before 2026-10-09 evening)")
    args = parser.parse_args()
    global UPSTREAM, MODEL, EXTRA, DROP, KEEP_REASONING
    up = UPSTREAMS[args.upstream]
    url = up.get("url") or os.environ[up["url_env"]].rstrip("/") + up["url_suffix"]
    UPSTREAM, MODEL, EXTRA, DROP = url, up["model"], json.loads(json.dumps(up["extra"])), up.get("drop", ())
    KEEP_REASONING = up.get("keep_reasoning", False) and not args.strip_reasoning
    if args.provider and "provider" in EXTRA:
        EXTRA["provider"]["order"] = [args.provider]
    paid = args.upstream in ("openrouter", "kaggle")
    defaults = {"gemini": (25, 14000), "openrouter": (120, 5_000_000), "openrouter-free": (18, 5_000_000),
                "kaggle": (60, 5_000_000)}
    rpm, tpm = defaults[args.upstream]
    Handler.limiter = RateLimiter(args.rpm or rpm, args.tpm or tpm)
    if args.upstream.startswith("openrouter") or args.upstream == "kaggle":
        if not args.spend_file:
            raise SystemExit("--spend-file is required for metered upstreams")
        # paid: --spend-cap USD/day; free: --spend-cap requests/day (OpenRouter's daily free-model cap)
        Handler.spend = SpendGuard(args.spend_file, args.spend_cap)
        Handler.count_requests = not paid
    Handler.key = api_key(up["key_env"])
    Handler.log_path = args.log
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
