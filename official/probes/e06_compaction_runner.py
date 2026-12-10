"""E06: test B00 without write_file using qualified compaction."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request

from gguf_speed_trial import gpu_state, save
from bench_ledger import validate_slice
from e03_live_key_proxy import apply_live_grammar
from e05_compaction_proxy import CompactionProxy
from compaction_capture_evidence import analyze_compaction_capture
from tool_capture_evidence import analyze_tool_capture
from e03j_forward_decoder import ForwardDecoder
from e03_schema_render_probe import CAPTURE
from e03_route_grammar_screen import digest_json

RUNTIME = Path(__file__).resolve().parents[2] / 'official/local-compat-bundle/e03i-live-key-runtime'
TRANSPORT = Path(__file__).resolve().parents[2] / 'runs/e03h-chat-adk-20260926T041949873127Z'


ROOT = Path(__file__).resolve().parents[2]
QUALIFIED = ROOT / "runs/gguf-speed-20260925T173948298433Z"
AGENT_HASHES = {
    "e06-no-write-file": "8ba3c8b908bb220685451ac71db5c995aa3a41833f8aa2605533c7e1660c1428",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--submission", choices=tuple(AGENT_HASHES), default="e06-no-write-file")
    parser.add_argument("--task-id", default="fastapi_14482")
    parser.add_argument("--experiment-id", default='E06-no-write-file')
    parser.add_argument("--arm", choices=("no-write-file",), default="no-write-file")
    parser.add_argument("--trial", type=int)
    parser.add_argument("--run-name")
    args = parser.parse_args()
    benchmark_run = args.task_id != "rich_3894"
    if benchmark_run:
        validate_slice()
        dev = json.loads((ROOT / "benchmarks/dev-v2.json").read_text(encoding="utf-8"))
        task_meta = next((item for item in dev["tasks"] if item["task_id"] == args.task_id), None)
        if task_meta is None:
            raise ValueError("Only frozen dev-v2 tasks are allowed in benchmark runs.")
        if (args.experiment_id, args.arm, args.submission) != (
                "E06-no-write-file", "no-write-file", "e06-no-write-file") or args.trial not in (2, 3):
            raise ValueError("Benchmark experiment, arm, submission, and trial must match the frozen plan.")
        if args.task_id != 'fastapi_14482':
            raise ValueError('Only the frozen E06 candidate task is admitted')
        if not args.run_name or not re.fullmatch(r"gguf-bench-[a-z0-9_-]+", args.run_name):
            raise ValueError("Benchmark run name must be an explicit safe gguf-bench identifier.")
    else:
        raise ValueError("This runner is reserved for the qualified dev-v2 campaign; historical calibration is archived.")
    agent_path = ROOT / "submissions" / args.submission / "agent.yaml"
    agent_hash = hashlib.sha256(agent_path.read_bytes()).hexdigest()
    if agent_hash != AGENT_HASHES[args.submission]:
        raise RuntimeError(f"Frozen agent configuration changed: {args.submission}")
    route = subprocess.run(["wsl.exe", "-d", "Ubuntu-22.04", "--exec", "ip", "-j", "route", "show", "default"],
                           capture_output=True, text=True, check=True, timeout=10)
    routes = json.loads(route.stdout)
    if len(routes) != 1:
        raise RuntimeError("Ambiguous WSL route; no server launched.")
    host = routes[0]["gateway"]
    with socket.socket() as guard:
        guard.bind((host, 8001))  # Fails if this is not an owned local adapter, or port is occupied.
    with socket.socket() as guard:
        guard.bind((host, 8002))
    before = gpu_state()
    if before["total_mib"] - before["used_mib"] < 21500:
        raise RuntimeError(f"Not enough free GPU memory; preserving other jobs: {before}")
    old_manifest = json.loads((QUALIFIED / "manifest.json").read_text())
    command = old_manifest["command"].copy()
    command[command.index("--host") + 1] = host
    command[command.index("--alias") + 1] += ",gemma-4-31b-it-qat-w4a16-ct"
    e03h = json.loads((TRANSPORT / 'receipt.json').read_bytes())
    if e03h['disposition'] != 'transport-qualified-diagnostic-only' or not e03h['candidate_exact_repeat_matches']:
        raise RuntimeError('E03h gate not qualified')
    print("Verifying the frozen main/draft model identities before GPU launch.", flush=True)
    expected_hashes = {
        command[command.index("-m") + 1]: old_manifest["provenance"]["assets"][0]["sha256"],
        command[command.index("--model-draft") + 1]: old_manifest["assistant_gguf_sha256"],
        command[0]: old_manifest["server_exe_sha256"],
    }
    for name, expected in expected_hashes.items():
        with Path(name).open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise RuntimeError(f"Qualified artifact changed: {Path(name).name}")
    transport_manifest = json.loads((TRANSPORT / 'manifest.json').read_bytes())
    for name, digest in transport_manifest['artifact_sha256'].items():
        original_file = Path(name)
        if original_file.parent.name != 'e03h-chat-hook-runtime':
            continue
        isolated_file = RUNTIME / original_file.name
        actual = hashlib.file_digest(isolated_file.open('rb'), 'sha256').hexdigest()
        if original_file.name != 'llama-server-impl.dll' and actual != digest:
            raise RuntimeError('Non-hook runtime binary changed')
        if original_file.name == 'llama-server-impl.dll' and actual != '64dacf4aa57ae009cba347a4c03ecd9c17d4dc677bec279b507c849a8b351c9e':
            raise RuntimeError('Qualified E03i implementation DLL changed')
        expected_hashes[str(isolated_file)] = actual
    command[0] = str(RUNTIME / Path(command[0]).name)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    prefix = "gguf-e06-no-write-file"
    output = ROOT / "runs" / (args.run_name or f"{prefix}-{stamp}")
    output.mkdir()
    command.extend(["--log-prompts-dir", str(output / "rendered-prompts")])
    save(output / "manifest.json", {"profile": old_manifest["profile"], "qualified_speed_run": str(QUALIFIED),
        "actual_model_repo": "google/gemma-4-31B-it-qat-q4_0-gguf", "command": command,
        "artifact_sha256": expected_hashes, "gpu_before": before,
        "explicit_alias_mapping": {"gemma-4-31b-it-qat-w4a16-ct": "local-gemma4-31b-qat-q4_0-standin"},
        "network": {"bind": host, "port": 8001, "scope": "private WSL adapter only",
                    "auth": "random per-run bearer token in process environment, not persisted"},
        "budgets": {"startup_seconds": 120, "agent_minutes": 4, "tool_calls": 60, "turns": 40,
                    "command_timeout_seconds": 60, "harness_watchdog_seconds": 450, "server_watchdog_seconds": 900},
        "task": args.task_id, "agent": f"submissions/{args.submission}", "agent_sha256": agent_hash,
        "sandbox_profile": task_meta["sandbox_profile"],
        "verifier_control_receipt": task_meta["verifier_control_receipt"],
        "experiment_id": args.experiment_id, "arm": args.arm, "trial": args.trial,
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "speed_tuning": False,
        "plan_sha256": hashlib.sha256((ROOT / 'E06-no-write-file.md').read_bytes()).hexdigest(),
        "instrumentation_sha256": {name: hashlib.sha256((ROOT / 'official/probes' / name).read_bytes()).hexdigest()
            for name in ('e06_compaction_runner.py', 'e06_compaction_wsl.py', 'compaction_capture_evidence.py',
                         'tool_capture_evidence.py', 'verify_e06_candidate.py',
                         'e05_compaction_eval.py',
                         'e05_compaction_proxy.py', 'e03j_live_key_proxy.py',
                         'e03j_forward_decoder.py', 'e03j_owned_process.py', 'e03i_offline_gate_audit.py',
                         'e03_grammar_mask_canaries.py', 'e03_live_key_proxy.py',
                         'e03_declared_key_grammar.py', 'http_capture_proxy.py')},
        "context_management": {"events_compaction": {"compaction_interval": 5,
            "overlap_size": 2, "token_threshold": 14336, "event_retention_size": 5},
            "context_cache": {"min_tokens": 2048, "ttl_seconds": 1800, "cache_intervals": 10}},
        "boundary": "E06 no-write-file candidate only; bound E05 neutral control is not rerun and no improvement claim is made."})
    for script in [Path(__file__), ROOT / "official/probes/e06_compaction_wsl.py",
                   ROOT / "official/probes/e05_compaction_eval.py",
                   ROOT / "official/probes/e05_compaction_proxy.py", agent_path,
                   agent_path.with_name("eval_config.yaml"), ROOT / 'E06-no-write-file.md',
                   ROOT / 'official/probes/compaction_capture_evidence.py',
                   ROOT / 'official/probes/tool_capture_evidence.py',
                   ROOT / 'official/probes/verify_e06_candidate.py',
                   ROOT / 'official/probes/e03j_live_key_proxy.py', ROOT / 'official/probes/e03j_owned_process.py',
                   ROOT / 'official/probes/e03j_forward_decoder.py']:
        (output / script.name).write_bytes(script.read_bytes())
    token = secrets.token_hex(32)
    env = os.environ.copy()
    env["LLAMA_API_KEY"] = token
    base = f"http://{host}:8001"
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    process = None
    helper = None
    watchdog = None
    monitor = None
    capture = None
    decoder = None
    stop = threading.Event()
    receipt = {"outcome": "incomplete"}
    started = time.monotonic()

    def telemetry():
        with (output / "gpu.jsonl").open("w", encoding="utf-8") as stream:
            while not stop.is_set():
                try:
                    stream.write(json.dumps({"elapsed_seconds": time.monotonic() - started, **gpu_state()}) + "\n")
                    stream.flush()
                except Exception as error:
                    stream.write(json.dumps({"error": str(error)}) + "\n")
                stop.wait(2)

    print(f"Smoke receipts: {output}", flush=True)
    try:
        decoder = ForwardDecoder(Path(command[command.index('-m') + 1]), RUNTIME)
        with (output / "server.log").open("w", encoding="utf-8") as log:
            process = subprocess.Popen(command, cwd=Path(command[0]).parent, env=env, stdout=log,
                stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
            save(output / "windows-process.json", {"pid": process.pid})
            watchdog = threading.Timer(900, lambda: process.kill() if process.poll() is None else None)
            watchdog.daemon = True
            watchdog.start()
            monitor = threading.Thread(target=telemetry, daemon=True)
            monitor.start()
            while True:
                if process.poll() is not None:
                    raise RuntimeError(f"Server exited at startup: {process.returncode}")
                if time.monotonic() - started > 120:
                    raise TimeoutError("Startup cap reached")
                try:
                    req = urllib.request.Request(base + "/health", headers={"Authorization": "Bearer " + token})
                    with opener.open(req, timeout=3) as response:
                        if json.load(response).get("status") == "ok":
                            break
                except (urllib.error.URLError, TimeoutError):
                    pass
                time.sleep(2)
            log_text = (output / "server.log").read_text(errors="replace")
            if "offloaded 61/61 layers to GPU" not in log_text or "offloaded 5/5 layers to GPU" not in log_text:
                raise RuntimeError("Qualified main/draft GPU placement not observed")
            receipt["startup_seconds"] = time.monotonic() - started
            specimen = json.loads((CAPTURE / 'http-capture/0018-request.body').read_bytes())
            def post(route, body):
                req = urllib.request.Request(base + route, data=json.dumps(body).encode(),
                    headers={'Authorization': 'Bearer ' + token, 'Content-Type': 'application/json'})
                with opener.open(req, timeout=30) as response:
                    return json.load(response)
            render = post('/apply-template', {**specimen, 'e03_return_params': True})
            params = render['e03_native_params']
            prior = json.loads((TRANSPORT / 'control-1-chat-seed17-response.json').read_bytes())['__verbose']
            frozen_grammars = json.loads((TRANSPORT / 'grammars.json').read_bytes())
            rendered_tokens = post('/tokenize', {'content': render['prompt'], 'add_special': True, 'parse_special': True})['tokens']
            _, candidate_grammar = apply_live_grammar(specimen, params, True)
            gate = {'original_grammar_matches': params['grammar'] == frozen_grammars['original'],
                'candidate_grammar_matches': candidate_grammar == frozen_grammars['declared-keys'],
                'prompt_ids_match': rendered_tokens == json.loads((TRANSPORT / 'prompt-tokens.json').read_bytes()),
                'tokens': len(rendered_tokens)}
            save(output / 'template-hook-gate.json', gate)
            if not all(gate[key] for key in ('original_grammar_matches', 'candidate_grammar_matches', 'prompt_ids_match')):
                raise RuntimeError('Template-only hook qualification failed; no task admitted')
            capture = CompactionProxy(host, 8002, host, 8001, token, output / 'http-capture',
                enabled=False, decoder=decoder, stop_path=output / 'fatal-contract.json')
            capture.start()
            linux_script = "/mnt/c/" + (ROOT / "official/probes/e06_compaction_wsl.py").as_posix()[3:]
            cache_tmpdir = ("/tmp/gemma4-compat-v1-20260925" if task_meta["sandbox_profile"] == "fastapi-curated-v1"
                            else "/tmp/gemma4-standard-v1-20260925")
            helper_command = ["wsl.exe", "-d", "Ubuntu-22.04", "--exec", "env",
                f"TMPDIR={cache_tmpdir}",
                "/home/raydestar/gemma4-recon/.venv-harness/bin/python", linux_script]
            save(output / "wsl-command.json", helper_command)
            settings = {"run_name": output.name, "host": host, "base_url": f'http://{host}:8002/v1',
                        "e03h_gate_passed": True,
                        "api_key": token, "submission": args.submission, "agent_sha256": agent_hash,
                        "task_id": args.task_id, "sandbox_profile": task_meta["sandbox_profile"],
                        "verifier_control_receipt": task_meta["verifier_control_receipt"]}
            with (output / "wsl-supervisor.log").open("w", encoding="utf-8") as helper_log:
                helper = subprocess.Popen(helper_command, stdin=subprocess.PIPE, stdout=helper_log,
                    stderr=subprocess.STDOUT, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
                helper.communicate(json.dumps(settings), timeout=680)
            receipt["wsl_exit_code"] = helper.returncode
            receipt["wsl"] = json.loads((output / "wsl-receipt.json").read_text())
            receipt["outcome"] = receipt["wsl"]["outcome"]
            if capture.fatal.is_set():
                receipt['outcome'] = 'infrastructure-or-contract-failure'
    except Exception as error:
        receipt.update(outcome="infrastructure-or-contract-failure", error=f"{type(error).__name__}: {error}")
    finally:
        if helper and helper.poll() is None:
            save(output / 'fatal-contract.json', {'phase': 'owner-cleanup', 'error_type': 'OwnerStopped'})
            try:
                helper.wait(timeout=45)
            except subprocess.TimeoutExpired:
                receipt['cleanup_error'] = 'Owned WSL helper did not exit after stop signal'
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        if watchdog:
            watchdog.cancel()
        if capture:
            capture.close()
            rows = capture.records
            generated = [row for row in rows if row.get('generation_forwarded')]
            summary_calls = [row for row in generated if row.get('request_kind') == 'compaction-summary']
            agent_calls = [row for row in generated if row.get('request_kind') != 'compaction-summary']
            receipt['http_capture'] = {'requests': capture.sequence, 'records': len(rows),
                'complete': sum(row['complete'] for row in rows),
                'contract_errors': [row for row in rows if row.get('contract_error')],
                'http_errors': [row for row in rows if row.get('status') != 200],
                'argument_errors': [row for row in rows if not row.get('arguments', {'clean': True})['clean']],
                'model_calls': len(generated), 'agent_model_calls': len(agent_calls),
                'summary_model_calls': len(summary_calls),
                'max_prompt_tokens': max((row.get('expected_prompt_tokens', 0) for row in generated), default=0),
                'blocked_after_fatal': capture.blocked_requests, 'fatal_record': capture.fatal_record}
            raw_compaction = analyze_compaction_capture(output / 'http-capture', rows)
            tool_evidence = analyze_tool_capture(output / 'http-capture', rows,
                {'run_command', 'read_file', 'edit_file', 'get_status', 'submit_patch'})
            trace_path = output / f'smoke/traces/trace_{args.task_id}.json'
            trace_compactions = []
            if trace_path.is_file():
                trace = json.loads(trace_path.read_text(encoding='utf-8'))
                trace_compactions = [step for step in trace.get('steps', [])
                    if step.get('extra', {}).get('event_type') == 'compaction']
            receipt['context_evidence'] = {
                'trace': str(trace_path) if trace_path.is_file() else None,
                'trace_compaction_events': len(trace_compactions),
                'raw_capture': raw_compaction,
                'tool_capture': tool_evidence,
                'summary_model_calls': len(summary_calls),
                'max_prompt_tokens': receipt['http_capture']['max_prompt_tokens'],
            }
            if (receipt.get('outcome') == 'one-task-completed' and
                    (not raw_compaction['qualified'] or
                     not tool_evidence['qualified'] or
                     receipt['http_capture']['contract_errors'] or
                     receipt['http_capture']['http_errors'])):
                receipt['outcome'] = 'infrastructure-or-contract-failure'
                receipt['error'] = 'Qualified compaction, tool declaration or transport gate failed'
        if decoder:
            decoder.close()
        stop.set()
        if monitor:
            monitor.join(timeout=12)
        receipt["elapsed_seconds"] = time.monotonic() - started
        receipt["server_exit"] = process.poll() if process else None
        receipt["gpu_after"] = gpu_state()
        with socket.socket() as check:
            check.settimeout(2)
            receipt["listener_remains"] = check.connect_ex((host, 8001)) == 0
        with socket.socket() as check:
            receipt['proxy_listener_remains'] = check.connect_ex((host, 8002)) == 0
        receipt["wsl_helper_still_running"] = helper is not None and helper.poll() is None
        save(output / "receipt.json", receipt)
        print(json.dumps(receipt, indent=2), flush=True)
        print("Smoke server stopped. The verdict, not the fan noise, gets the last word.", flush=True)
    if receipt["outcome"] != "one-task-completed":
        raise SystemExit(1)


if __name__ == "__main__":
    main()




