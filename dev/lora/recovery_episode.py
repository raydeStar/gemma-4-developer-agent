"""One prepared-image episode, with optional recovery and deferred verification.

This is an execution primitive, not admission or a launch CLI. The campaign
caller must establish eligibility, authorization, storage and live fidelity,
use one canonical ledger, and release paid inference before final verification.
No evaluator input is accepted by collect_episode.
"""
import asyncio
from dataclasses import asdict, is_dataclass
import importlib
import json
from pathlib import Path
import traceback

import httpx

from recovery_attempts import CampaignLedger, require_sha
from recovery_container_capsule import (
    CheckpointManager, digest, encode, engine_identity, file_binding, image_identity,
    restore, write_new,
)
from recovery_correction import continuation_payload, execute_correction, strict_json
from recovery_continuation import ContinuationProvider
from recovery_final_verification import STATE as VERIFICATION_STATE, verify_final_patch
from recovery_graph_runtime import (
    GraphPreparedRuntime, capture_with_graph_state, continue_with_graph_state,
    restored_graph_context,
)
from recovery_graph_state import GraphState, source_identities
from recovery_initial_image import create_options, preserve_journal, require_isolation
from recovery_prepared_runtime import RuntimeStateLost
from recovery_provider import RecoveryProvider
from recovery_runner_v2 import collect_agent
from recovery_teacher import load_teacher_tokenizer, prepare_teacher_request, request_one_action
from render_sft import load_tokenizer

ROOT = Path(__file__).resolve().parent
MODEL = "openai/gemma-4-31b-it-qat-w4a16-ct"
SOURCES = (
    "recovery_episode.py", "recovery_attempts.py", "recovery_teacher.py",
    "recovery_provider.py", "recovery_wire.py", "recovery_runner_v2.py",
    "recovery_boundary.py", "recovery_runner.py", "recovery_prepared_runtime.py",
    "recovery_container_capsule.py", "recovery_initial_image.py",
    "recovery_graph_runtime.py", "recovery_graph_state.py",
    "recovery_correction.py", "recovery_continuation.py",
    "recovery_final_verification.py", "recovery_verification_v2.py",
    "collection_patch_paths.py", "render_sft.py",
)
RUNTIME_MODULES = (
    "swegemma.harness.agent_runner", "swegemma.context", "swegemma.tools.workspace",
    "swegemma.tools.execution", "swegemma.tools.base", "swegemma.harness.verification",
)


class EpisodeManager(CheckpointManager):
    """A cleanup uncertainty must not silently become a second removal attempt."""
    cleanup_attempted = False

    def stop(self, container_id):
        if self.cleanup_attempted:
            raise RuntimeStateLost("Earlier container removal is unconfirmed")
        self.cleanup_attempted = True
        return super().stop(container_id)


def source_hashes():
    return {name: digest((ROOT / name).read_bytes()) for name in SOURCES}


def runtime_hashes():
    return {name: digest(Path(importlib.import_module(name).__file__).read_bytes())
            for name in RUNTIME_MODULES}


def plain(value):
    if is_dataclass(value):
        return plain(asdict(value))
    if isinstance(value, dict):
        return {key: plain(item) for key, item in value.items()}
    if isinstance(value, (set, frozenset)):
        return sorted(plain(item) for item in value)
    if isinstance(value, (list, tuple)):
        return [plain(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    return plain(value.model_dump(mode="json"))


def configuration(config):
    if (config.concurrency != 1 or config.skip_agent_patch
            or config.context_cache_config is not None or config.events_compaction_config is not None
            or config.adapter_manifest is not None
            or (config.budget.turns, config.budget.tool_calls, config.budget.time_minutes) != (80, 36, 8)
            or config.harness.command_timeout_seconds != 240):
        raise ValueError("Expected the frozen base learner, budget and uncompressed context")
    members = {}
    for path in sorted(config.submission_dir.rglob("*")):
        if "__pycache__" in path.parts:
            continue
        if path.is_symlink():
            raise ValueError("Submission symlinks require separate admission")
        if path.is_file():
            members[path.relative_to(config.submission_dir).as_posix()] = digest(path.read_bytes())
    return {"budget": asdict(config.budget), "harness": asdict(config.harness),
            "generation_constraints": plain(config.generation_constraints),
            "limits": plain(config.limits), "submission": members,
            "graph_dir": str(config.graph_dir), "embeddings_dir": str(config.embeddings_dir),
            "enable_sandbox_testing": config.enable_sandbox_testing}


def checked_agent_input(body, prepared):
    value = strict_json(body)
    if (set(value) != {"instance_id", "repo", "base_commit", "workdir", "problem_statement"}
            or any(not isinstance(x, str) or not x for x in value.values())
            or value["instance_id"] != prepared["task_id"]
            or value["base_commit"] != prepared["base_commit"] or value["workdir"] != prepared["root"]):
        raise ValueError("Only the bound five-field agent input is accepted")
    from swegemma.models import Task
    return Task(**{key: value[key] for key in
                   ("instance_id", "repo", "base_commit", "problem_statement")})


def checked_prepared(client, receipt, identity):
    prepared = strict_json(receipt)
    if (prepared.get("state") != "INITIAL_IMAGE_PREPARED_NOT_EPISODE_STARTED"
            or prepared.get("cleanup_state") != "OWNED_BUILDER_REMOVED"
            or any(prepared.get(key) != 0 for key in ("evaluator_inputs_opened", "tests_run", "files_uploaded"))
            or prepared["prepared_image_identity"]["sha256"] != digest(identity)
            or engine_identity(client) != prepared["engine_identity"]):
        raise ValueError("The original clean prepared image and engine are required")
    image = client.images.get(prepared["prepared_image_id"])  # Deliberately no pull.
    if image_identity(image) != strict_json(identity):
        raise ValueError("Prepared image identity changed")
    return prepared, image


def episode_binding(client, config, *, agent_input, prepared_receipt, prepared_image,
                    endpoint, evaluator_inputs_sha256,
                    maximum_capsule_bytes=8*1024**3, minimum_free_bytes=32*1024**3):
    """Describe concrete inputs before a task claim; this does not grant admission."""
    prepared, _ = checked_prepared(client, prepared_receipt, prepared_image)
    task = checked_agent_input(agent_input, prepared)
    url = httpx.URL(endpoint)
    if (url.scheme not in ("http", "https") or not url.host or url.userinfo or url.query
            or url.fragment or not url.path.endswith("/chat/completions")):
        raise ValueError("Explicit credential-free target endpoint required")
    if (type(maximum_capsule_bytes) is not int or maximum_capsule_bytes <= 0
            or type(minimum_free_bytes) is not int or minimum_free_bytes < 0):
        raise ValueError("Explicit storage bounds required")
    graph = GraphState(repo=task.repo, base_commit=task.base_commit, graph_dir=str(config.graph_dir),
                       embeddings_dir=str(config.embeddings_dir), expected_sources=source_identities())
    binding = {
        "state": "EPISODE_INPUTS_BOUND_NOT_ADMITTED", "task_id": task.instance_id,
        "repo": task.repo, "root": prepared["root"], "base_commit": task.base_commit,
        "agent_input_sha256": digest(agent_input), "prepared_receipt_sha256": digest(prepared_receipt),
        "evaluator_inputs_sha256": require_sha(evaluator_inputs_sha256),
        "prepared_image_identity_sha256": digest(prepared_image),
        "prepared_image_id": prepared["prepared_image_id"],
        "prepared_config_sha256": prepared["prepared_config_sha256"],
        "endpoint": endpoint, "model": MODEL, "configuration": configuration(config),
        "sources": source_hashes(), "runtime_sources": runtime_hashes(),
        "graph_sources": source_identities(),
        "graph_assets": {path: None if data is None else digest(data) for path, data in graph.assets.items()},
        "maximum_capsule_bytes": maximum_capsule_bytes, "minimum_free_bytes": minimum_free_bytes,
        "teacher_actions": 1, "continue_after_accepted_correction": True,
        "final_verification_deferred": True, "training_admission": False,
    }
    return binding, task, graph


def save_base(directory, result):
    directory.mkdir(exist_ok=False)
    trace = result.get("trace")
    if trace is not None:
        write_new(directory / "trace.json", encode(trace.to_dict(format="legacy")))
    preserve_journal(directory, result.get("execution_events", []))
    write_new(directory / "agent.patch", (result.get("agent_patch") or "").encode())
    write_new(directory / "result.json", encode({
        key: value for key, value in result.items()
        if key not in ("trace", "execution_events", "agent_patch")
    }))


def cleanup(container, manager, owner):
    if manager is not None:
        if manager.closed:
            return True
        if manager.cleanup_attempted:
            return False
        manager.stop(container.id)
        return manager.closed
    if container is not None:
        container.reload()
        if (container.attrs["Config"].get("Labels") or {}).get("gemma.recovery.owner") != owner:
            return False
        container.remove(force=True, v=True)
    return True


async def collect_episode(client, config, ledger, destination, *, agent_input,
                          prepared_receipt, prepared_image, binding,
                          expected_binding_sha256, target_api_key, teacher_api_key,
                          fixture_transports=None):
    """Collect exactly one claimed learner episode; never open evaluator inputs.

    The returned patch is pending independent verification. COMPLETED in the
    ledger describes collection, never repair success or training admission.
    Fixture transports must be three MockTransports (base, teacher, continuation).
    """
    if not isinstance(ledger, CampaignLedger):
        raise ValueError("One canonical campaign ledger is required")
    if fixture_transports is not None and (
            len(fixture_transports) != 3 or any(not isinstance(x, httpx.MockTransport) for x in fixture_transports)):
        raise ValueError("Fixture overrides must all be MockTransports")
    actual, task, graph = episode_binding(client, config, agent_input=agent_input,
        prepared_receipt=prepared_receipt, prepared_image=prepared_image, endpoint=binding["endpoint"],
        evaluator_inputs_sha256=binding["evaluator_inputs_sha256"],
        maximum_capsule_bytes=binding["maximum_capsule_bytes"], minimum_free_bytes=binding["minimum_free_bytes"])
    if binding != actual or digest(encode(actual)) != expected_binding_sha256:
        raise ValueError("Episode inputs changed before its task claim")
    destination = Path(destination).absolute()
    if destination.exists() or any(path.is_symlink() for path in (destination, *destination.parents)):
        raise ValueError("An unused evidence directory without symlinks is required")
    attempt = ledger.claim_task(task.instance_id, episode_binding_sha256=expected_binding_sha256)
    owner = "recovery-episode-" + attempt
    # A directory failure after the durable claim leaves the attempt pending.
    destination.mkdir(parents=True, exist_ok=False)
    write_new(destination / "binding.json", encode(binding))
    write_new(destination / "agent-input.json", agent_input)
    write_new(destination / "prepared-receipt.json", prepared_receipt)
    write_new(destination / "prepared-image.json", prepared_image)
    result = {
        "state": "EPISODE_STARTED", "task_id": task.instance_id, "attempt": attempt,
        "ledger_manifest_sha256": ledger.expected, "episode_binding_sha256": expected_binding_sha256,
        "route": None, "agent_container_ids": [], "teacher_dispatches": 0,
        "final_repair_verified": False, "training_admission": False, "pending_verification": False,
        "fixture_transports": fixture_transports is not None,
    }
    write_new(destination / "start.json", encode(result))
    containers = []
    managers = []
    phase, interruption, patch_bytes, ctx, budget = "initial-image", None, b"", None, None
    def transport(index):
        return fixture_transports[index] if fixture_transports else httpx.AsyncHTTPTransport(retries=0)
    try:
        prepared, image = checked_prepared(client, prepared_receipt, prepared_image)
        if client.containers.list(all=True, filters={"label": "gemma.recovery.owner=" + owner}):
            raise ValueError("An earlier owned container exists")
        options = create_options(binding, owner)
        options["labels"]["gemma.recovery.role"] = "initial-learner"
        container = client.containers.create(image.id, **options)
        containers.append((container, owner))
        result["agent_container_ids"].append(container.id)
        container.start()
        require_isolation(container, binding, owner)
        manager = EpisodeManager(container, owner=owner, task_id=task.instance_id,
            image_id=image.id, root=binding["root"], base_commit=task.base_commit,
            expected_config_sha256=binding["prepared_config_sha256"], timeout_seconds=240)
        managers.append(manager)
        runner_sources = {name: binding["runtime_sources"][name] for name in RUNTIME_MODULES[:5]}
        runtime = GraphPreparedRuntime(manager, expected_sources=runner_sources, graph_state=graph)
        runner_sha = binding["runtime_sources"]["swegemma.harness.agent_runner"]
        capsule = destination / "capsule"
        async def capture(ctx, record):
            return capture_with_graph_state(ctx, client, capsule,
                graph_destination=destination / "boundary-graph", record=record,
                bindings={"episode_binding_sha256": expected_binding_sha256, "attempt": attempt},
                max_image_bytes=binding["maximum_capsule_bytes"], minimum_free_bytes=binding["minimum_free_bytes"])
        phase = "initial-learner"
        async with RecoveryProvider(endpoint=binding["endpoint"], model=MODEL, api_key=target_api_key,
                destination=destination / "base-wire", timeout_seconds=240, inner_transport=transport(0)) as provider:
            base = await collect_agent(manager, config, task, destination / "never-extracted.tar",
                on_boundary=capture, expected_runner_sha256=runner_sha, provider=provider, prepared_runtime=runtime)
        save_base(destination / "base", base)
        result.update(base_state=base["state"], model_calls=base["provider_requests_sent"],
                      tool_calls=base["tool_calls_used"])
        if not manager.closed:
            raise RuntimeStateLost("Initial learner cleanup is unconfirmed")
        if base["state"] == "BASE_RUN_ENDED_WITHOUT_CAPTURE":
            result.update(route="ordinary", agent_error=base["agent_error"])
            graph.export(destination / "terminal-graph")
            patch_bytes = (base["agent_patch"] or "").encode()
            result.update(state="EPISODE_COLLECTED", pending_verification=base["agent_error"] is None)
        elif (base["state"] == "BOUNDARY_STOPPED" and base.get("stop_reason") == "WIRE_BOUNDARY_CAPTURED_NOT_SENT"
                and base.get("capture_receipt")):
            result["route"] = "recovery"
            phase = "restore"
            capsule_sha = base["capture_receipt"]["manifest_sha256"]
            result["capsule_manifest_sha256"] = capsule_sha
            graph_sha = digest((destination / "boundary-graph/manifest.json").read_bytes())
            resumed_graph = GraphState.restore(destination / "boundary-graph", expected_manifest_sha256=graph_sha)
            resumed_owner = owner + "-resumed"
            resumed, _ = restore(client, capsule, destination / "restored",
                expected_manifest_sha256=capsule_sha, owner=resumed_owner, manager_type=EpisodeManager)
            containers.append((resumed.container, resumed_owner))
            managers.append(resumed)
            result["agent_container_ids"].append(resumed.container.id)
            resumed_runtime = GraphPreparedRuntime(resumed, expected_sources=runner_sources,
                                                    graph_state=resumed_graph)
            ctx, tools, budget = restored_graph_context(resumed_runtime, config, task,
                capsule=capsule, manifest_sha256=capsule_sha)
            phase = "teacher"
            target_tokenizer, teacher_tokenizer = load_tokenizer(), load_teacher_tokenizer()
            request = prepare_teacher_request((capsule / "evidence-request.bin").read_bytes(),
                boundary_sha256=capsule_sha, target_tokenizer=target_tokenizer, teacher_tokenizer=teacher_tokenizer)
            teacher = await request_one_action(request, ledger=ledger, task=task.instance_id, attempt=attempt,
                destination=destination / "teacher", api_key=teacher_api_key, target_tokenizer=target_tokenizer,
                teacher_tokenizer=teacher_tokenizer, tools=tools,
                fixture_transport=fixture_transports[1] if fixture_transports else None)
            result["teacher_state"] = teacher["receipt"]["state"]
            if teacher["action"] is None:
                result["state"] = "TEACHER_REJECTED_NO_CONTINUATION"
            else:
                phase = "correction"
                correction = await execute_correction(ctx, tools, budget, teacher["action"], destination / "correction",
                    rendered=teacher["rendered"], raw_teacher_response=teacher["raw_response"],
                    capsule_manifest_sha256=capsule_sha)
                result["correction_state"] = correction["state"]
                result["local_action_verified"] = correction.get("verification", {}).get("effect_verified", False)
                if (correction["state"] != "CORRECTION_EXECUTED"
                        or not correction["verification"]["tool_accepted"]):
                    result["state"] = "CORRECTION_REJECTED_NO_CONTINUATION"
                else:
                    phase = "continuation"
                    first = continuation_payload(ctx.recovery_boundary["payload"], teacher["action"], correction)
                    async with ContinuationProvider(endpoint=binding["endpoint"], model=MODEL, api_key=target_api_key,
                            destination=destination / "continued-wire", timeout_seconds=240,
                            inner_transport=transport(2), ctx=ctx, budget=budget, first_payload=first) as following:
                        continued = await continue_with_graph_state(ctx, config, task, budget, correction,
                            runtime=resumed_runtime, provider=following, destination=destination / "continued",
                            expected_runner_sha256=runner_sha)
                    result.update(continuation_state=continued["state"], agent_error=continued.get("agent_error"),
                                  model_calls=continued["total_model_requests"], tool_calls=ctx.tool_calls_used)
                    if (destination / "continued/agent.patch").exists():
                        patch_bytes = (destination / "continued/agent.patch").read_bytes()
                    if continued["state"] == "CONTINUATION_ENDED" and continued["agent_error"] is None:
                        result.update(state="EPISODE_COLLECTED", pending_verification=True)
                    else:
                        result["state"] = "CONTINUATION_FAILED_NO_RETRY"
            resumed_graph.export(destination / "terminal-graph")
        else:
            result["state"] = "BASE_STOPPED_WITHOUT_RECOVERABLE_BOUNDARY"
    except BaseException as exc:
        result.update(state="EPISODE_ERROR_NO_RETRY", phase=phase, exception_type=type(exc).__name__,
                      pending_verification=False)
        result["exception_frames"] = [{"file": Path(frame.filename).name, "function": frame.name,
                                       "line": frame.lineno}
                                      for frame in traceback.extract_tb(exc.__traceback__)]
        if isinstance(exc, (asyncio.CancelledError, KeyboardInterrupt, SystemExit)):
            interruption = exc
    finally:
        closed = True
        for container, container_owner in reversed(containers):
            manager = next((item for item in managers if item.container is container), None)
            try:
                closed = cleanup(container, manager, container_owner) and closed
            except BaseException as exc:
                closed = False
                result["cleanup_exception_type"] = type(exc).__name__
        result["all_agent_containers_closed"] = closed
        if not closed:
            result.update(state="EPISODE_CLEANUP_UNCONFIRMED", pending_verification=False)
        if budget is not None:
            result.update(model_calls=budget.calls_used, tool_calls=ctx.tool_calls_used,
                          remaining_budget=budget.snapshot())
        with ledger.transaction() as db:
            result["teacher_dispatches"] = db.execute(
                "SELECT count(*) FROM teacher_dispatches WHERE task=?", (task.instance_id,)).fetchone()[0]
        for index, manager in enumerate(managers):
            journal = destination / ("manager-" + str(index))
            journal.mkdir(exist_ok=False)
            preserve_journal(journal, manager.events)
        write_new(destination / "agent.patch", patch_bytes)
        result["patch_sha256"], result["patch_bytes"] = digest(patch_bytes), len(patch_bytes)
        result["artifact_bindings"] = {
            path.relative_to(destination).as_posix(): file_binding(path)
            for path in sorted(destination.rglob("*")) if path.is_file()
        }
        terminal = encode(result)
        write_new(destination / "terminal.json", terminal)
        state = ("INTERRUPTED" if interruption else "COMPLETED" if result["state"] == "EPISODE_COLLECTED"
                 else "ERROR" if "ERROR" in result["state"] or not closed else "FAILED")
        # A pending teacher receipt or evidence failure leaves this task blocked,
        # preventing the next task. A busy ledger is not an invitation to retry.
        ledger.finish_task(task.instance_id, attempt, state=state, receipt_sha256=digest(terminal))
    if interruption:
        raise interruption
    return result


def verify_collected_episode(client, ledger, episode, destination, opaque_destination, *,
                             expected_terminal_sha256, evaluation):
    """Consume one terminal collection receipt after inference has been released.

    GPU deletion is the campaign driver's responsibility, not a caller-supplied
    boolean masquerading as evidence. This function never starts a provider.
    """
    episode = Path(episode)
    terminal = (episode / "terminal.json").read_bytes()
    result = strict_json(terminal)
    if (digest(terminal) != expected_terminal_sha256 or result["state"] != "EPISODE_COLLECTED"
            or not result["pending_verification"] or not result["all_agent_containers_closed"]
            or result["ledger_manifest_sha256"] != ledger.expected):
        raise ValueError("Expected the exact completed collection receipt")
    with ledger.transaction() as db:
        row = db.execute("SELECT state,receipt FROM task_results WHERE task=?", (result["task_id"],)).fetchone()
        attempt = db.execute("SELECT attempt FROM attempts WHERE task=?", (result["task_id"],)).fetchone()
        if row != ("COMPLETED", expected_terminal_sha256) or attempt != (result["attempt"],):
            raise ValueError("Collection receipt differs from the canonical ledger")
    for name, expected in result["artifact_bindings"].items():
        path = episode / name
        if (Path(name).is_absolute() or ".." in Path(name).parts or path.is_symlink()
                or file_binding(path) != expected):
            raise ValueError("Collected artifact changed")
    binding = strict_json((episode / "binding.json").read_bytes())
    if digest(encode(binding)) != result["episode_binding_sha256"] or binding["sources"] != source_hashes():
        raise ValueError("Episode binding or source code changed")
    if digest(encode(evaluation)) != binding["evaluator_inputs_sha256"]:
        raise ValueError("Evaluator inputs differ from their pre-episode binding")
    from swegemma.harness import verification
    plan = {
        "state": VERIFICATION_STATE, "task_id": binding["task_id"], "root": binding["root"],
        "base_commit": binding["base_commit"], "owner": "final-" + result["attempt"],
        "prepared_image_id": binding["prepared_image_id"],
        "prepared_config_sha256": binding["prepared_config_sha256"],
        "verification_timeout_seconds": 300, "patch_sha256": result["patch_sha256"],
        "evaluator_inputs_sha256": digest(encode(evaluation)),
        "prepared_receipt_sha256": binding["prepared_receipt_sha256"],
        "prepared_image_identity_sha256": binding["prepared_image_identity_sha256"],
        "terminal_receipt_sha256": expected_terminal_sha256,
        "agent_container_ids": result["agent_container_ids"],
        "source_hashes": binding["sources"],
        "installed_protection_sha256": binding["runtime_sources"][verification.__name__],
    }
    # Extend this SAME ledger: another output folder cannot buy a second test.
    with ledger.transaction() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS verification_attempts (
            task TEXT PRIMARY KEY REFERENCES task_results(task), terminal TEXT NOT NULL,
            plan TEXT NOT NULL, at_utc TEXT NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS verification_results (
            task TEXT PRIMARY KEY REFERENCES verification_attempts(task),
            receipt TEXT NOT NULL, at_utc TEXT NOT NULL)""")
        for table in ("verification_attempts", "verification_results"):
            for operation in ("UPDATE", "DELETE"):
                db.execute(f"""CREATE TRIGGER IF NOT EXISTS immutable_{table}_{operation}
                    BEFORE {operation} ON {table}
                    BEGIN SELECT RAISE(ABORT, 'append-only verification ledger'); END""")
        db.execute("INSERT INTO verification_attempts VALUES (?,?,?,?)",
            (result["task_id"], expected_terminal_sha256, digest(encode(plan)), ledger.now()))
    verified = verify_final_patch(client, plan, destination, opaque_destination,
        patch=(episode / "agent.patch").read_bytes(), evaluation=evaluation,
        prepared_receipt=(episode / "prepared-receipt.json").read_bytes(),
        prepared_image=(episode / "prepared-image.json").read_bytes(), terminal_receipt=terminal)
    with ledger.transaction() as db:
        db.execute("INSERT INTO verification_results VALUES (?,?,?)",
            (result["task_id"], digest((Path(destination) / "result.json").read_bytes()), ledger.now()))
    return verified
