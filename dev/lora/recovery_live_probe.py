"""One synthetic Docker lifecycle probe; all model responses are scripted.

Preparation writes a proposal only. Execution requires its exact hash and owner
authorization outside this program. This is never a data-collection entrypoint.
"""
import os
os.environ.update(CUDA_VISIBLE_DEVICES="", OMP_NUM_THREADS="1",
                  OTEL_SDK_DISABLED="true", LITELLM_LOCAL_MODEL_COST_MAP="true")
import argparse
import asyncio
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import shlex
import signal
import socket
import time
import traceback
from types import SimpleNamespace
from unittest.mock import patch

import httpx
import networkx as nx
import numpy as np

from collection_image_identity import verify_image_identity
from recovery_attempts import CampaignLedger
from recovery_campaign_preflight import observe_shared_host
from recovery_container_capsule import digest, encode, engine_identity, file_binding, image_identity, write_new
import recovery_episode_v2 as episode
from recovery_initial_image import create_options, preserve_journal, require_isolation
from recovery_learner import make_config
from recovery_prepared_runtime import PreparedContainerManager
from recovery_teacher import load_teacher_tokenizer, MODEL as TEACHER_MODEL

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT/"eval/lora/recovery-review-20261012"
PROPOSAL = BASE/"live-cpu-probe-20261013"
DESTINATION = BASE/"live-cpu-probe-run-20261013"
OPAQUE = Path("/home/raydestar/gemma4-recon/synthetic-recovery-probe-20261013")
TASK = "synthetic_lifecycle_probe"
TOY_ROOT = "/workspace/gemma-recovery-probe"
REPO = "synthetic/gemma-recovery-probe"
GIB = 1024**3
SOURCE_PLAN = BASE/"prospective-roster/initial-image-plans-20261012/frictionlessdata_frictionless-py_pr1047.json"

TOY_SETUP = r'''
import os,pathlib,subprocess
root=pathlib.Path.cwd()
if any(root.iterdir()):raise ValueError("Synthetic root must start empty")
(root/"source.py").write_text("initial = True\n")
(root/".gitignore").write_text("__pycache__/\n.pytest_cache/\n")
env=dict(os.environ,GIT_AUTHOR_DATE="2000-01-01T00:00:00+00:00",
         GIT_COMMITTER_DATE="2000-01-01T00:00:00+00:00")
def git(*args):
    return subprocess.run(["git",*args],env=env,check=True,capture_output=True).stdout
git("-c","init.templateDir=","init","-q","-b","synthetic")
git("config","user.name","Synthetic lifecycle probe")
git("config","user.email","synthetic@example.invalid")
git("config","core.autocrlf","false")
git("add",".")
git("commit","-qm","Synthetic initial state")
print(git("rev-parse","HEAD").decode().strip())
'''
EVALUATION = {
    "f2p_ids": ["test_fail_to_pass.py::test_repaired"],
    "p2p_ids": ["test_fail_to_pass.py::test_kept"],
    "test_patch": "",
    "test_script": (
        "import runpy\n"
        "def test_repaired():\n"
        "    assert runpy.run_path('source.py').get('corrected') is True, 'SYNTHETIC_EVALUATOR_ONLY'\n"
        "def test_kept():\n"
        "    assert runpy.run_path('source.py')['__name__'] == '<run_path>'\n"
    ),
}


def sources():
    return {**episode.source_hashes(),
            Path(__file__).name: digest(Path(__file__).read_bytes())}


@contextmanager
def unix_connections_only():
    """Docker's local Unix socket is allowed; internet/model sockets are not."""
    original = socket.socket.connect
    def connect(sock, address):
        if sock.family != socket.AF_UNIX:
            raise RuntimeError("Live probe forbids network connections")
        return original(sock, address)
    with patch.object(socket.socket, "connect", connect), \
         patch.object(socket, "getaddrinfo", side_effect=RuntimeError("Live probe forbids DNS")):
        yield


class OwnedContainer:
    def __init__(self, value, task):
        self.value, self.task = value, task
        self.owner = value.attrs["Config"]["Labels"]["gemma.recovery.owner"]
        self.removal_attempted = self.removed = False

    def __getattr__(self, name):
        return getattr(self.value, name)

    def remove(self, **kwargs):
        if self.removal_attempted:
            raise RuntimeError("Container removal was already attempted; no retry")
        self.value.reload()
        labels = self.value.attrs["Config"].get("Labels", {})
        if labels.get("gemma.recovery.task") != self.task or labels.get("gemma.recovery.owner") != self.owner:
            raise RuntimeError("Owned container identity changed")
        self.removal_attempted = True
        self.value.remove(**kwargs)
        self.removed = True


class OwnedClient:
    """Track only containers created by this invocation; never prune the host."""
    def __init__(self, client, plan, checkpoint):
        self.client, self.plan, self.checkpoint = client, plan, checkpoint
        self.created = []
        self.images, self.api = client.images, client.api
        self.containers = SimpleNamespace(create=self.create, list=client.containers.list)

    def info(self):
        return self.client.info()

    def create(self, image, **kwargs):
        if len(self.created) >= 4 or kwargs["labels"].get("gemma.recovery.task") != TASK:
            raise ValueError("The probe permits exactly one toy lifecycle")
        if any(not item.removed for item in self.created):
            raise ValueError("Prior container cleanup must be confirmed before another starts")
        if kwargs.get("working_dir") != TOY_ROOT:
            raise ValueError("Only the separate synthetic repository may run")
        self.checkpoint("before-container-" + str(len(self.created)))
        value = OwnedContainer(self.client.containers.create(image, **kwargs), TASK)
        self.created.append(value)
        return value

    def close_remaining(self):
        for container in reversed(self.created):
            if not container.removal_attempted:
                try:
                    container.remove(force=True, v=True)
                except BaseException:
                    # Keep uncertainty visible. The broom gets one sweep.
                    pass
        return all(container.removed for container in self.created)


def prepare_toy(client, plan, destination):
    destination.mkdir(exist_ok=False)
    result = dict(state="SYNTHETIC_PREPARATION_STARTED", task_id=TASK, root=TOY_ROOT,
                  synthetic_only=True, evaluator_inputs_opened=0, files_uploaded=0,
                  tests_run=0, model_calls=0, training_admission=False)
    container = manager = None
    try:
        source = client.images.get(plan["source_image"])
        manifest_bytes = plan["manifest_text"].encode("utf-8")
        if plan["manifest_original_sha256"] != digest(manifest_bytes):
            raise ValueError("Original manifest binding differs")
        identity = verify_image_identity(source.attrs, image_reference=plan["source_image"],
            manifest_bytes=manifest_bytes, config_metadata=plan["config_metadata"],
            expected_workdir=plan["source_root"], maximum_reported_bytes=plan["maximum_capsule_bytes"])
        options = create_options({"root": TOY_ROOT, "task_id": TASK}, "synthetic-cpu-probe-builder")
        container = client.containers.create(plan["source_image"], **options)
        require_isolation(container, {"root": TOY_ROOT, "task_id": TASK}, "synthetic-cpu-probe-builder")
        if container.attrs["Image"] != identity["docker_image_id"]:
            raise ValueError("Source image changed")
        container.start()
        manager = PreparedContainerManager(container, owner="synthetic-cpu-probe-builder", task_id=TASK,
            image_id=identity["docker_image_id"], root=TOY_ROOT, base_commit="0"*40,
            expected_config_sha256=PreparedContainerManager.config_sha256(container.attrs))
        manager.started = True  # Builder only; the newly constructed commit is checked below.
        setup = manager.exec(container.id, "python -B -I -S -c " + shlex.quote(TOY_SETUP), timeout=60)
        commit = setup.stdout.strip()
        if setup.exit_code or not re.fullmatch("[0-9a-f]{40}", commit):
            raise ValueError("Synthetic Git construction failed")
        for command, expected in (("git rev-parse --show-toplevel", TOY_ROOT),
                                  ("git status --porcelain=v1 --untracked-files=all", "")):
            response = manager.exec(container.id, command, timeout=30)
            if response.exit_code or response.stdout.strip() != expected:
                raise ValueError("Synthetic initial state is not clean")
        config_sha = manager.config_sha256(container.attrs)
        write_new(destination/"builder-config.json", encode(container.attrs["Config"]))
        result["builder_config_sha256"] = config_sha
        container.pause()
        container.reload()
        if not container.attrs["State"].get("Paused"):
            raise ValueError("Builder did not pause")
        image = container.commit(pause=False)
        result["created_image_id"] = image.id
        prepared = image_identity(image)
        write_new(destination/"committed-image.json", encode(prepared))
        parents = source.attrs["RootFS"]["Layers"]
        if (prepared["RootFS"]["Layers"][:len(parents)] != parents
                or manager.config_sha256({"Config": prepared["Config"]}) != config_sha):
            raise ValueError("Synthetic commit changed inherited state or config")
        write_new(destination/"prepared-image.json", encode(prepared))
        result.update(state="INITIAL_IMAGE_PREPARED_NOT_EPISODE_STARTED", base_commit=commit,
            source_image_id=source.id, prepared_image_id=image.id, prepared_config_sha256=config_sha,
            prepared_image_identity=file_binding(destination/"prepared-image.json"),
            engine_identity=engine_identity(client), reported_image_bytes=image.attrs.get("Size"))
    except BaseException as exc:
        result.update(state="SYNTHETIC_PREPARATION_FAILED_NO_RETRY", exception_type=type(exc).__name__,
            traceback=[{"file": Path(row.filename).name, "function": row.name, "line": row.lineno}
                       for row in traceback.extract_tb(exc.__traceback__)])
    finally:
        if manager:
            preserve_journal(destination, manager.events)
        if container:
            try:
                container.remove(force=True, v=True)
                result["cleanup_state"] = "OWNED_BUILDER_REMOVED"
            except BaseException as exc:
                result.update(state="SYNTHETIC_PREPARATION_CLEANUP_UNCONFIRMED",
                              cleanup_exception_type=type(exc).__name__)
        write_new(destination/"result.json", encode(result))
    return result


def graph_assets(directory, commit):
    graph_dir, embeddings = directory/"graphs", directory/"embeddings"
    graph_dir.mkdir()
    embeddings.mkdir()
    graph = nx.MultiDiGraph()
    graph.add_node("pkg.alpha", text="def alpha(): return beta()")
    graph.add_node("pkg.beta", text="def beta(): return 2")
    graph.add_edge("pkg.alpha", "pkg.beta", type="calls")
    basename = REPO.split("/")[-1] + "_" + commit
    write_new(graph_dir/(basename+".json"), encode(nx.node_link_data(graph, edges="edges")))
    np.savez(embeddings/(basename+".npz"), **{"pkg.alpha": np.array([1, 0], dtype=np.float32),
                                           "pkg.beta": np.array([0.9, 0.1], dtype=np.float32)})
    return str(graph_dir), str(embeddings)


def completion(call_id=None, name=None, arguments=None):
    message = {"role": "assistant", "content": "Synthetic probe finished."}
    if call_id:
        message.update(content=None, tool_calls=[{"id": call_id, "type": "function",
            "function": {"name": name, "arguments": json.dumps(arguments or {})}}])
    return {"id": "synthetic-response", "object": "chat.completion", "created": 0,
        "model": "synthetic-only", "prompt_token_ids": [1, 2, 3],
        "usage": {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5},
        "choices": [{"index": 0, "finish_reason": "tool_calls" if call_id else "stop",
                     "token_ids": [4, 5], "message": message}]}


class ScriptedModels:
    def __init__(self):
        self.calls = [0, 0, 0]
        self.tokenizer = load_teacher_tokenizer()
        self.responses = [
            [completion("base-graph", "get_code_neighbors", {"node": "pkg.alpha"}),
             completion("base-edit", "edit_file", {"filepath": "source.py", "old_string": "absent",
                                                    "new_string": "corrected = True"})],
            [],
            [completion("resume-graph", "get_code_neighbors", {"node": "pkg.alpha"}),
             completion("resume-submit", "submit_patch"), completion()]]

    def handler(self, route):
        async def respond(request):
            if b"SYNTHETIC_EVALUATOR_ONLY" in request.content:
                raise AssertionError("Evaluator entered model-visible context")
            self.calls[route] += 1
            if route == 1:
                if self.calls[route] != 1:
                    raise AssertionError("Second teacher request forbidden")
                body = json.loads(request.content)
                rendered = self.tokenizer.apply_chat_template(body["messages"], tools=body["tools"],
                    tokenize=False, add_generation_prompt=True)
                count = len(self.tokenizer(rendered, add_special_tokens=False)["input_ids"])
                response = completion("teacher-edit", "edit_file", {"filepath": "source.py",
                    "old_string": "initial = True", "new_string": "corrected = True"})
                response.update(id="synthetic-teacher", model=TEACHER_MODEL, provider="DeepInfra",
                    usage={"prompt_tokens": count, "completion_tokens": 40, "cost": 0.001})
            else:
                response = self.responses[route][self.calls[route]-1]
            return httpx.Response(200, json=response)
        return respond

    def transports(self):
        return tuple(httpx.MockTransport(self.handler(route)) for route in range(3))


def execute(client, plan, destination, opaque, *, observe):
    """Exactly one synthetic recovery episode, followed by independent pytest."""
    if plan["sources"] != sources() or plan["task_id"] != TASK or plan["root"] != TOY_ROOT:
        raise ValueError("Frozen probe source or synthetic scope changed")
    if plan["maximum_capsule_bytes"] != 8*GIB or plan["minimum_free_bytes"] != 32*GIB:
        raise ValueError("Frozen storage envelope changed")
    if engine_identity(client) != plan["engine_identity"]:
        raise ValueError("Reviewed Docker engine identity changed")
    destination, opaque = Path(destination), Path(opaque)
    if destination.exists() or opaque.exists():
        raise ValueError("Probe output already exists; no retry")
    first = observe()
    if first["free_bytes"] < plan["minimum_free_bytes"] + plan["working_allowance_bytes"]:
        raise ValueError("Shared host lacks the probe allowance")
    destination.mkdir(parents=True)
    opaque.mkdir(parents=True, mode=0o700)
    write_new(destination/"start.json", encode({"plan_sha256": digest(encode(plan)),
        "state": "SYNTHETIC_PROBE_STARTED_NO_RETRY", "observation": first}))
    measurements = []
    def checkpoint(phase):
        observation = observe()
        measurements.append({"phase": phase, "at_utc": datetime.now(timezone.utc).isoformat(), **observation})
        if observation["free_bytes"] < plan["minimum_free_bytes"] + plan["maximum_capsule_bytes"]:
            raise ValueError("Shared-host reserve would be exceeded")
    owned = OwnedClient(client, plan, checkpoint)
    started = time.monotonic()
    result = {"state": "SYNTHETIC_PROBE_STARTED", "synthetic_only": True, "training_admission": False,
        "real_model_calls": 0, "paid_calls": 0, "gpu_devices": 0, "real_tasks_consumed": 0,
        "source_image": plan["source_image"], "images_deleted": 0, "automatic_retry": False}
    try:
        prepared = prepare_toy(owned, plan, opaque/"initial")
        if prepared["state"] != "INITIAL_IMAGE_PREPARED_NOT_EPISODE_STARTED":
            raise ValueError("Synthetic initial image preparation failed")
        result["prepared_image_id"] = prepared["prepared_image_id"]
        initial_receipt = (opaque/"initial/result.json").read_bytes()
        initial_image = (opaque/"initial/prepared-image.json").read_bytes()
        graphs, embeddings = graph_assets(destination, prepared["base_commit"])
        config = make_config(destination/"config", graph_dir=graphs, embeddings_dir=embeddings)
        agent_input = encode({"instance_id": TASK, "repo": REPO, "base_commit": prepared["base_commit"],
            "workdir": TOY_ROOT, "problem_statement": "Synthetic probe: replace initial = True with corrected = True in source.py."})
        binding, _, _ = episode.episode_binding(owned, config, agent_input=agent_input,
            prepared_receipt=initial_receipt, prepared_image=initial_image,
            endpoint="http://synthetic.invalid/v1/chat/completions",
            evaluator_inputs_sha256=digest(encode(EVALUATION)),
            maximum_capsule_bytes=plan["maximum_capsule_bytes"], minimum_free_bytes=plan["minimum_free_bytes"])
        ledger = CampaignLedger.create(destination/"ledger", {"schema": 1,
            "campaign": "synthetic-cpu-lifecycle", "plan_sha256": digest(encode(plan)),
            "admission_sha256": digest(encode(plan)), "tasks": [TASK],
            "teacher_max_calls": 1, "teacher_cap_usd": "1"})
        scripted = ScriptedModels()
        outcome = asyncio.run(episode.collect_episode(owned, config, ledger, destination/"episode",
            agent_input=agent_input, prepared_receipt=initial_receipt, prepared_image=initial_image,
            binding=binding, expected_binding_sha256=digest(encode(binding)),
            target_api_key="synthetic-unused-key", teacher_api_key="synthetic-unused-key",
            fixture_transports=scripted.transports()))
        result.update(episode_state=outcome["state"], scripted_dispatches=scripted.calls)
        if outcome["state"] != "EPISODE_COLLECTED" or outcome["route"] != "recovery" or scripted.calls != [2, 1, 3]:
            raise ValueError("Scripted recovery did not complete exactly once")
        checkpoint("before-verification")
        verified = episode.verify_collected_episode(owned, ledger, destination/"episode",
            destination/"verification", opaque/"verification",
            expected_terminal_sha256=digest((destination/"episode/terminal.json").read_bytes()),
            evaluation=EVALUATION)
        result.update(verification_state=verified["state"], synthetic_repair_verified=verified["final_repair_verified"],
            f2p_passed=verified.get("f2p_passed"), p2p_passed=verified.get("p2p_passed"))
        if not verified["final_repair_verified"]:
            raise ValueError("Independent synthetic verification failed")
        result["state"] = "SYNTHETIC_DOCKER_RECOVERY_AND_VERIFICATION_PASSED"
    except BaseException as exc:
        result.update(state="SYNTHETIC_PROBE_FAILED_NO_RETRY", exception_type=type(exc).__name__,
            traceback=[{"file": Path(row.filename).name, "function": row.name, "line": row.lineno}
                       for row in traceback.extract_tb(exc.__traceback__)])
    finally:
        result["owned_containers_removed"] = owned.close_remaining()
        if not result["owned_containers_removed"]:
            result["state"] = "SYNTHETIC_PROBE_CLEANUP_UNCONFIRMED_NO_RETRY"
        result["container_receipts"] = [{"id": item.id, "owner": item.owner,
            "removal_attempted": item.removal_attempted, "removed": item.removed} for item in owned.created]
        result["elapsed_seconds"] = round(time.monotonic()-started, 3)
        result["host_observations"] = measurements
        try:
            result["final_host_observation"] = observe()
        except BaseException as exc:
            result["final_host_observation_error"] = type(exc).__name__
            result["state"] = "SYNTHETIC_PROBE_MEASUREMENT_INCOMPLETE_NO_RETRY"
        result["artifact_bytes"] = sum(path.stat().st_size for root in (destination, opaque)
                                      for path in root.rglob("*") if path.is_file())
        result["export_files"] = [{"path": path.relative_to(destination).as_posix(), **file_binding(path)}
                                 for path in destination.rglob("image.tar")]
        result["physical_delta_includes_unrelated_host_activity"] = True
        result["working_allowance_is_not_a_hard_docker_quota"] = True
        write_new(destination/"result.json", encode(result))
    return result


def prepare_proposal():
    source = json.loads(SOURCE_PLAN.read_bytes())
    manifest_bytes = (ROOT/source["manifest_path"]).read_bytes()
    metadata_bytes = (ROOT/source["config_metadata_path"]).read_bytes()
    if digest(manifest_bytes) != source["manifest_sha256"] or digest(metadata_bytes) != source["config_metadata_sha256"]:
        raise ValueError("Frozen source metadata changed")
    mapping = json.loads((BASE/"storage-audit-20261013/host.json").read_bytes())
    import docker
    with unix_connections_only():
        client = docker.DockerClient(base_url="unix:///var/run/docker.sock", timeout=60)
        try:
            engine = engine_identity(client)
            identity = verify_image_identity(client.images.get(source["source_image"]).attrs,
                image_reference=source["source_image"], manifest_bytes=manifest_bytes,
                config_metadata=json.loads(metadata_bytes), expected_workdir=source["root"],
                maximum_reported_bytes=8*GIB)
        finally:
            client.close()
    observation = observe_shared_host(mapping)
    plan = {"state": "SYNTHETIC_CPU_PROBE_PROPOSED_NOT_AUTHORIZED", "task_id": TASK, "root": TOY_ROOT,
        "source_image": source["source_image"], "source_root": source["root"],
        "manifest_text": manifest_bytes.decode("utf-8"), "manifest_original_sha256": digest(manifest_bytes),
        "config_metadata": json.loads(metadata_bytes), "sources": sources(),
        "engine_identity": engine, "source_identity": identity, "preparation_observation": observation,
        "host_mapping": mapping, "maximum_capsule_bytes": 8*GIB, "minimum_free_bytes": 32*GIB,
        "working_allowance_bytes": 24*GIB, "deadline_seconds": 1200,
        "cpu_cores": 1, "memory_bytes": 4*GIB, "maximum_created_containers": 4,
        "model_calls": 0, "paid_calls": 0, "gpu_devices": 0, "image_pulls": 0,
        "real_task_tests": 0, "automatic_retry": False, "image_deletion": False,
        "destination": str(DESTINATION), "opaque_destination": str(OPAQUE),
        "limits": ["Export has an 8 GiB byte cap; Docker layers have no hard write quota.",
                   "32 GiB reserve is checked before each container and verification.",
                   "24 GiB working allowance includes the one retained export.",
                   "20-minute interrupt requests shutdown; cleanup/API time can extend elapsed time.",
                   "Scripted token IDs do not validate live engine tokens or thinking."]}
    PROPOSAL.mkdir(exist_ok=False)
    write_new(PROPOSAL/"plan.json", encode(plan))
    print(json.dumps({"state": plan["state"], "plan_sha256": digest(encode(plan))}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", action="store_true")
    parser.add_argument("--execute-reviewed-plan-sha256")
    args = parser.parse_args()
    if args.prepare and not args.execute_reviewed_plan_sha256:
        prepare_proposal()
        return
    if not args.execute_reviewed_plan_sha256 or args.prepare:
        parser.error("Prepare a proposal, or execute one explicitly reviewed hash")
    body = (PROPOSAL/"plan.json").read_bytes()
    if digest(body) != args.execute_reviewed_plan_sha256:
        raise ValueError("Reviewed plan hash differs")
    plan = json.loads(body)
    if (plan["destination"] != str(DESTINATION) or plan["opaque_destination"] != str(OPAQUE)
            or plan["deadline_seconds"] != 1200 or plan["working_allowance_bytes"] != 24*GIB):
        raise ValueError("Frozen probe destinations or limits changed")
    def observe():
        observed = observe_shared_host(plan["host_mapping"])
        return {"free_bytes": observed["free_bytes"], "host_mapping_sha256": observed["host_mapping_sha256"]}
    def deadline(signum, frame):
        raise TimeoutError("Synthetic probe deadline; no retry")
    previous = signal.signal(signal.SIGALRM, deadline)
    signal.alarm(plan["deadline_seconds"])
    try:
        import docker
        # Explicit local socket: never inherit a remote DOCKER_HOST.
        with unix_connections_only():
            client = docker.DockerClient(base_url="unix:///var/run/docker.sock", timeout=60)
            try:
                result = execute(client, plan, DESTINATION, OPAQUE, observe=observe)
            finally:
                client.close()
        print(json.dumps({key: result[key] for key in
            ("state", "owned_containers_removed", "elapsed_seconds", "artifact_bytes")}))
        if result["state"] != "SYNTHETIC_DOCKER_RECOVERY_AND_VERIFICATION_PASSED":
            raise SystemExit(1)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, previous)


if __name__ == "__main__":
    main()
