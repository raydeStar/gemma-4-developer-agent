"""Dev-loop local runner: one llama-server on Windows, the official swegemma CLI in WSL.

Usage (from the workspace root):
    .venv-kaggle\\Scripts\\python.exe dev\\loop\\run_local.py --label smoke fastapi_14786
    .venv-kaggle\\Scripts\\python.exe dev\\loop\\run_local.py --bundle submissions/my-candidate --label try1 rich_4006 fastapi_14794

Budgets come from the bundle's eval_config.yaml unless overridden. Results land in
eval/dev-loop/<UTC stamp>-<label>/. See DEV_LOOP.md for which tasks are allowed.
"""

import argparse
import datetime
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
SERVER = ROOT / "official/gguf-standin/llama-b11146-cuda12/llama-server.exe"
# The hosted model's own chat template (what vLLM renders). The GGUF embeds a newer "canonical" Gemma 4
# template that, among other differences, forces "<|channel>thought" after every tool response; with this
# file llama.cpp renders prompts identical to the official template (checked 2026-10-09 via /apply-template;
# remaining difference: llama.cpp re-renders tool-call argument keys in sorted order).
OFFICIAL_TEMPLATE = ROOT / "official/model/weights-v2/chat_template.jinja"
MODEL = ROOT / "official/gguf-standin/gemma-4-31B_q4_0-it.gguf"
DRAFT = ROOT / "official/gguf-standin/qat-assistant-q4_0.gguf"
ALIAS = "gemma-4-31b-it-qat-w4a16-ct"
WSL_DISTRO = "Ubuntu-22.04"
# 0212 matched the hosted adk-submission 0.2.12 until 2026-10-08; 0211 is the older local env used before 2026-10-08.
# 0213 = adk-submission 0.2.13 + swegemma 0.2.10 (official wheelhouse v29, 2026-10-08; the Kaggle
# bench picked these up from bench run 8 on). swegemma 0.2.10 changed the task prompt's workspace tree.
WSL_PYTHON = {"0213live": "/home/raydestar/gemma4-recon/.venv-harness-0213live-20261011/bin/python",
              "0213": "/home/raydestar/gemma4-recon/.venv-harness-0213/bin/python",
              "0212": "/home/raydestar/gemma4-recon/.venv-harness-0212/bin/python",
              "0211": "/home/raydestar/gemma4-recon/.venv-harness/bin/python"}
# Fresh wheelhouse bytes, admitted by eval/harness-0213live-20261011/control-comparison.json.
DEFAULT_HARNESS = "0213live"
# The scorer's generation defaults (swegemma build_submission_limits) fill in this budget
# when a submission sets none, and 0.2.12 forwards it to vLLM.
SCORER_DEFAULT_THINKING_BUDGET = 4096
IMAGE = "swebench-sandbox:compat-v1"
HOST = "172.27.176.1"  # Windows side of the WSL adapter
PORT = 8001
API_PORTS = {"gemini": 8002, "openrouter": 8003, "openrouter-free": 8004}  # dev/loop/api_proxy.py, one port per engine
# FastAPI tasks need the curated wheel set; everything else uses the official one.
# swegemma looks for wheels next to the tasks file.
TASK_FILES = {"fastapi": ROOT / "official/local-compat-bundle/tasks.jsonl",
              "standard": ROOT / "official/competition/tasks.jsonl",
              "heldout": ROOT / "eval/heldout/tasks.jsonl"}
SNAPSHOTS = {"fastapi": ROOT / "official/competition/snapshots",
             "standard": ROOT / "official/competition/snapshots",
             "heldout": ROOT / "eval/heldout/snapshots"}
HELDOUT_ROUTES = ROOT / "eval/heldout/routing.json"
HELDOUT_RUNTIME_CHECK = ROOT / "eval/heldout/check_runtime.py"
BUDGET_KEYS = ("timeout_seconds", "max_tool_calls", "max_time_minutes", "max_turns")


def configure_heldout_source(name):
    """Select an explicit release; v1 stays on the tray unless v2 is requested."""
    if name not in {"heldout", "heldout-v2"}:
        raise ValueError(f"Unknown held-out release: {name}")
    directory = ROOT / "eval" / name
    global HELDOUT_ROUTES, HELDOUT_RUNTIME_CHECK
    TASK_FILES["heldout"] = directory / "tasks.jsonl"
    SNAPSHOTS["heldout"] = directory / "snapshots"
    HELDOUT_ROUTES = directory / "routing.json"
    HELDOUT_RUNTIME_CHECK = directory / "check_runtime.py"


def wsl_path(path):
    path = Path(path).resolve()
    return "/mnt/" + path.drive[0].lower() + path.as_posix()[2:]


def blocked_tasks():
    policy = json.loads((ROOT / "experiments/process-v1/policy.json").read_text(encoding="utf-8"))
    split = json.loads((ROOT / "official/competition/experiment-split-v1.json").read_text(encoding="utf-8"))
    reserved = {row["instance_id"] for key in ("confirmation", "singleton_sentinel")
                for row in split["splits"][key]}
    return set(policy["excluded_task_ids"]), reserved


def task_routes(task_ids, harness=DEFAULT_HARNESS, *, heldout_routes=None):
    """Group by task source and interpreter without starting any service."""
    if heldout_routes is None:
        heldout_routes = (json.loads(HELDOUT_ROUTES.read_text(encoding="utf-8"))
                          if HELDOUT_ROUTES.exists() else {})
    groups = {}
    for task in task_ids:
        if task in heldout_routes:
            if harness not in {"0213", "0213live"}:
                raise ValueError("Held-out tasks require the pinned 0.2.11 / ADK 0.2.13 environments")
            route = heldout_routes[task]
            prefix = task.split("_", 1)[0]
            group, key = "heldout", "heldout-" + route.get("environment", prefix)
            python, sandbox = route["python"], "subprocess"
        else:
            group = "fastapi" if task.startswith("fastapi_") else "standard"
            key, python, sandbox = group, WSL_PYTHON[harness], "docker"
        entry = groups.setdefault(key, {"group": group, "tasks": [], "python": python,
                                        "sandbox": sandbox, "snapshots": SNAPSHOTS[group]})
        if entry["python"] != python:
            raise ValueError(f"Conflicting interpreter route for {task}")
        entry["tasks"].append(task)
    return groups


def capture_runtime_identities(groups):
    """Read each real host once before launch; version labels alone wear disguises."""
    identities = {}
    for python in sorted({route["python"] for route in groups.values()}):
        result = subprocess.run(["wsl.exe", "-d", WSL_DISTRO, "--exec", python,
                                 wsl_path(ROOT / "dev/loop/runtime_identity.py")],
                                check=True, capture_output=True, text=True, timeout=120)
        identities[python] = json.loads(result.stdout)
    return identities


def read_budgets(bundle):
    text = (bundle / "eval_config.yaml").read_text(encoding="utf-8")
    budgets = {}
    for key in BUDGET_KEYS:
        match = re.search(rf"^\s*{key}:\s*([0-9.]+)\s*$", text, re.MULTILINE)
        if match:
            value = match.group(1)
            budgets[key] = float(value) if "." in value else int(value)
    return budgets


def read_thinking_budget(bundle):
    """Hosted 0.2.12 sends thinking_budget to vLLM; mirror it with llama-server's global flag."""
    text = (bundle / "agent.yaml").read_text(encoding="utf-8")
    match = re.search(r"^\s*thinking_budget:\s*(\d+)\s*$", text, re.MULTILINE)
    return int(match.group(1)) if match else SCORER_DEFAULT_THINKING_BUDGET


def gpu_used_mib():
    out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                         capture_output=True, text=True, check=True).stdout
    return int(out.split()[0])


def wait_for_server(base, key, proc, deadline_s):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    req = urllib.request.Request(base.rsplit("/v1", 1)[0] + "/health",
                                 headers={"Authorization": "Bearer " + key})
    start = time.monotonic()
    while time.monotonic() - start < deadline_s:
        if proc.poll() is not None:
            raise RuntimeError(f"llama-server exited early with code {proc.returncode}")
        try:
            with opener.open(req, timeout=5) as response:
                if json.load(response).get("status") == "ok":
                    return time.monotonic() - start
        except Exception:
            pass
        time.sleep(2)
    raise RuntimeError(f"llama-server not healthy after {deadline_s}s")


# Desktop apps that share the 4090 (their VRAM use stalls llama-server). Disabled 2026-10-08 at the owner's request;
# re-enable with ("UnrealEditor.exe", "UnrealEditor-Cmd.exe") if Unreal work resumes alongside runs.
GPU_APPS = ()


def gpu_app_running():
    out = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout
    return next((app for app in GPU_APPS if f'"{app}"' in out), None)


def docker_ids(stopped_only=False):
    cmd = ["docker", "ps", "-a", "--filter", f"ancestor={IMAGE}", "--format", "{{.ID}}"]
    if stopped_only:
        cmd[3:3] = ["--filter", "status=exited", "--filter", "status=created", "--filter", "status=dead"]
    out = subprocess.run(cmd, capture_output=True, text=True).stdout
    return set(out.split())


def require_docker():
    """Fail fast if the Docker engine is down (e.g. Docker Desktop not restarted after a reboot): otherwise every
    task fails in 0.01 s with 'Error while fetching server API version' and looks like an agent result."""
    probe = subprocess.run(["docker", "version", "--format", "{{.Server.Version}}"], capture_output=True, text=True)
    if probe.returncode != 0 or not probe.stdout.strip():
        raise SystemExit("Docker engine unreachable; start Docker Desktop and retry. " + probe.stderr.strip()[-200:])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("tasks", nargs="+")
    parser.add_argument("--label", required=True)
    parser.add_argument("--bundle", default="submissions/e0-neutral")
    parser.add_argument("--no-mtp", action="store_true", help="disable the MTP draft model")
    parser.add_argument("--engine", choices=("llama", "gemini", "openrouter", "openrouter-free"), default="llama",
                        help="llama = local llama-server on the GPU; gemini = API-PROXY via dev/loop/api_proxy.py "
                             "(Google Gemini API free tier, rate-limited, no GPU); openrouter = API-PROXY, PAID "
                             "(owner's key, pinned host, $8/day proxy cap): important runs only; openrouter-free = OpenRouter's free "
                             "Gemma (Google AI Studio backend), 18 RPM, 950 requests/day")
    parser.add_argument("--concurrency", type=int, default=1, help="tasks run at once by the swegemma CLI")
    parser.add_argument("--or-provider", help="openrouter: host to pin (default in api_proxy.py: Parasail fp8)")
    parser.add_argument("--api-port", type=int, help="proxy port override (to run two API runs of one engine at once)")
    parser.add_argument("--gguf-template", action="store_true",
                        help="use the GGUF's embedded chat template instead of the official one (pre-2026-10-09 runs)")
    parser.add_argument("--harness", choices=sorted(WSL_PYTHON), default=DEFAULT_HARNESS)
    parser.add_argument("--heldout-set", choices=("heldout", "heldout-v2"), default="heldout",
                        help="explicit held-out release; does not change competition-task routing")
    parser.add_argument("--no-compaction", action="store_true",
                        help="plain CLI context handling instead of the scorer's compaction/cache")
    parser.add_argument("--time-scale", type=float, default=1.0,
                        help="divide the bundle's max_time_minutes by this to mimic slower hosted "
                             "generation (3.5 ~ L4x4 vLLM vs local 4090+MTP; see hosted_time.py)")
    for key in BUDGET_KEYS:
        parser.add_argument("--" + key.replace("_", "-"), type=float, help="override the bundle value")
    args = parser.parse_args()
    configure_heldout_source(args.heldout_set)

    bundle = (ROOT / args.bundle).resolve()
    excluded, reserved = blocked_tasks()
    bad = [t for t in args.tasks if t in excluded or t in reserved]
    if bad:
        sys.exit(f"Not in the dev pool (excluded or reserved for validation): {bad}")
    known = {json.loads(line)["instance_id"]
             for line in TASK_FILES["standard"].read_text(encoding="utf-8").splitlines() if line.strip()}
    heldout_known = ({json.loads(line)["instance_id"]
                     for line in TASK_FILES["heldout"].read_text(encoding="utf-8").splitlines() if line.strip()}
                    if TASK_FILES["heldout"].exists() else set())
    known |= heldout_known
    unknown = [t for t in args.tasks if t not in known]
    if unknown:
        sys.exit(f"Unknown task ids: {unknown}")
    groups = task_routes(args.tasks, args.harness)
    if any(task in heldout_known and route["group"] != "heldout"
           for route in groups.values() for task in route["tasks"]):
        sys.exit(f"Held-out routing is incomplete; rebuild {HELDOUT_ROUTES} before running.")
    for python in sorted({r["python"] for r in groups.values() if r["group"] == "heldout"}):
        subprocess.run(["wsl.exe", "-d", WSL_DISTRO, "--exec", python,
                        wsl_path(HELDOUT_RUNTIME_CHECK)], check=True)
    runtime_identities = capture_runtime_identities(groups)

    budgets = read_budgets(bundle)
    for key in BUDGET_KEYS:
        override = getattr(args, key)
        if override is not None:
            budgets[key] = int(override) if override == int(override) else override
    missing = [k for k in BUDGET_KEYS if k not in budgets]
    if missing:
        sys.exit(f"Bundle eval_config.yaml lacks {missing}; pass them explicitly.")
    hosted_minutes = budgets["max_time_minutes"]
    if args.time_scale != 1.0:
        budgets["max_time_minutes"] = round(hosted_minutes / args.time_scale, 3)

    if args.engine == "llama":
        used = gpu_used_mib()
        if used > 4096:
            sys.exit(f"GPU already has {used} MiB in use; something else is running. Not starting.")
        if gpu_app_running():
            sys.exit(f"{gpu_app_running()} is running and shares the GPU. Not starting.")

    stamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d-%H%M")
    run_dir = ROOT / "eval/dev-loop" / f"{stamp}-{args.label}"
    run_dir.mkdir(parents=True, exist_ok=False)

    # Only the 0.2.12 harness forwards thinking_budget, so the 0.2.11 env runs unbudgeted, as it did on hosted.
    thinking_budget = read_thinking_budget(bundle) if args.harness != "0211" else -1
    key = secrets.token_hex(16)
    base = f"http://{HOST}:{PORT}/v1"
    server_cmd = [str(SERVER), "-m", str(MODEL), "--alias", f"local-gemma4-31b-q4_0,{ALIAS}",
                  "--host", HOST, "--port", str(PORT), "-ngl", "all", "--fit", "off",
                  "-c", "32768", "-np", "1", "-fa", "on", "-ctk", "f16", "-ctv", "f16",
                  "-b", "1024", "-ub", "256", "-t", "8", "-tb", "8",
                  "--jinja", "--no-webui", "--no-context-shift", "--perf",
                  "--reasoning-budget", str(thinking_budget)]
    if not args.gguf_template:
        server_cmd += ["--chat-template-file", str(OFFICIAL_TEMPLATE)]
    if not args.no_mtp:
        server_cmd += ["--model-draft", str(DRAFT), "--spec-type", "draft-mtp",
                       "--spec-draft-n-max", "3", "--spec-draft-ngl", "all"]
    if args.engine in API_PORTS:
        port = args.api_port or API_PORTS[args.engine]
        base = f"http://{HOST}:{port}/v1"
        server_cmd = [sys.executable, str(ROOT / "dev/loop/api_proxy.py"), "--host", HOST, "--port", str(port),
                      "--log", str(run_dir / "api_calls.jsonl"), "--upstream", args.engine]
        if args.engine == "openrouter":
            server_cmd += ["--spend-file", str(ROOT / "eval/dev-loop/openrouter_spend.json"), "--spend-cap", "8"]
            if args.or_provider:
                server_cmd += ["--provider", args.or_provider]
        if args.engine == "openrouter-free":
            server_cmd += ["--spend-file", str(ROOT / "eval/dev-loop/openrouter_free_requests.json"), "--spend-cap", "950"]

    record = {"label": args.label, "bundle": str(bundle.relative_to(ROOT)), "tasks": args.tasks,
              "budgets": budgets, "mtp": not args.no_mtp, "harness": args.harness,
              "compaction": not args.no_compaction, "time_scale": args.time_scale,
              "chat_template": "gguf" if args.gguf_template else "official",
              "engine": args.engine, "concurrency": args.concurrency, "or_provider": args.or_provider,
              "hosted_max_time_minutes": hosted_minutes,
              "thinking_budget": thinking_budget, "server_cmd": server_cmd,
              "started_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(), "groups": {},
              "runtime_identities": runtime_identities,
              "runtime_by_group": {key: route["python"] for key, route in groups.items()},
              "heldout_set": args.heldout_set if any(r["group"] == "heldout" for r in groups.values()) else None}
    uses_docker = any(route["sandbox"] == "docker" for route in groups.values())
    if uses_docker:
        require_docker()
    containers_before = docker_ids() if uses_docker else set()
    # Preserve the build identity even if a later process interruption prevents finalization.
    (run_dir / "run.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    server_log = (run_dir / "server.log").open("w", encoding="utf-8")
    server = subprocess.Popen(server_cmd, stdout=server_log, stderr=subprocess.STDOUT,
                              env={**os.environ, "LLAMA_API_KEY": key},
                              creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    try:
        record["server_startup_seconds"] = round(wait_for_server(base, key, server, 300), 1)
        print(f"Server healthy in {record['server_startup_seconds']}s. Results: {run_dir}", flush=True)
        for group, route in groups.items():
            if record.get("aborted"):
                break
            results = run_dir / group
            tasks = route["tasks"]
            cmd = ["wsl.exe", "-d", WSL_DISTRO, "--exec", "env",
                   f"TMPDIR=/tmp/gemma4-devloop-{args.engine}-{group}",
                   f"MODEL_PROXY_URL={base}", f"MODEL_PROXY_API_KEY={key}",
                   "OTEL_SDK_DISABLED=true", "LITELLM_LOCAL_MODEL_COST_MAP=true",
                   f"NO_PROXY={HOST}", f"no_proxy={HOST}",
                   f"DEVLOOP_NO_COMPACTION={int(args.no_compaction)}",
                   "sh", "-c", f'mkdir -p "$TMPDIR" && exec "$@"', "sh",
                   route["python"], wsl_path(ROOT / "dev/loop/swegemma_hosted.py"), "eval",
                   "--tasks", wsl_path(TASK_FILES[route["group"]]), "--snapshots-dir", wsl_path(route["snapshots"]),
                   "--submission-dir", wsl_path(bundle), "--results-dir", wsl_path(results),
                   "--image", IMAGE, "--sandbox", route["sandbox"], "--task-ids", *tasks,
                   "--concurrency", str(args.concurrency), "--display", "quiet"]
            for k in BUDGET_KEYS:
                cmd += ["--" + k.replace("_", "-"), str(budgets[k])]
            results.mkdir()
            started = time.monotonic()
            aborted = None
            with (results / "console.log").open("w", encoding="utf-8") as log:
                proc = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT)
                # Hang guard per task: 15 min, or the task's own time budget plus setup/grading when that is longer
                # (time-scaled API runs give each task 24+ min; the flat 15 min aborted them, 2026-10-10).
                per_task = max(900, budgets["max_time_minutes"] * 60 + 360)
                while proc.poll() is None:
                    app = gpu_app_running() if args.engine == "llama" else None
                    if app or time.monotonic() - started > per_task * len(tasks):
                        # A GPU app opened mid-run (results would be contaminated) or the run hung.
                        aborted = f"{app} started mid-run" if app else "group timeout"
                        proc.terminate()
                        # Only this run's harness: other engines' runs may be sharing WSL.
                        subprocess.run(["wsl.exe", "-d", WSL_DISTRO, "-e", "pkill", "-f", "swegemma_hosted[.]py eval.*" + re.escape(wsl_path(results))],
                                       capture_output=True)
                        proc.wait(timeout=30)
                        break
                    time.sleep(15)
            if aborted:
                record["aborted"] = aborted
                print(f"ABORTED: {aborted}", flush=True)
            record["groups"][group] = {"exit_code": proc.returncode,
                                       "wall_seconds": round(time.monotonic() - started, 1),
                                       "cmd": [c.replace(key, "<redacted>") for c in cmd]}
    finally:
        server.terminate()
        try:
            server.wait(timeout=30)
        except subprocess.TimeoutExpired:
            server.kill()
        server_log.close()
        # Only stopped containers: several runs (local + API engines) may share Docker, and a running container
        # created after this run started may belong to another run (2026-10-09 fix).
        leftovers = (docker_ids(stopped_only=True) - containers_before) if uses_docker else set()
        for cid in leftovers:
            subprocess.run(["docker", "rm", "-f", cid], capture_output=True)
        record["leftover_containers_removed"] = sorted(leftovers)

    rows = []
    for group in groups:
        path = run_dir / group / "task_results.jsonl"
        if path.exists():
            rows += [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    fields = ("instance_id", "resolved", "error", "duration_seconds", "tool_calls",
              "total_llm_calls", "agent_patch_size", "test_exit_code")
    record["results"] = [{f: row.get(f) for f in fields} for row in rows]
    record["finished_utc"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    (run_dir / "run.json").write_text(json.dumps(record, indent=2), encoding="utf-8")

    resolved = sum(1 for row in rows if row.get("resolved"))
    print(f"\n{resolved}/{len(args.tasks)} resolved ({len(rows)} graded rows). {run_dir}")
    for row in record["results"]:
        print("  ", json.dumps(row))
    missing_rows = set(args.tasks) - {row.get("instance_id") for row in rows}
    if missing_rows:
        print(f"   No result row for: {sorted(missing_rows)} (see console.log)")


if __name__ == "__main__":
    main()
