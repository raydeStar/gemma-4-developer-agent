"""Independent final verification in one fresh, caller-admitted CPU container.

No CLI, image pull, model call, reference-patch input or automatic retry exists.
The caller still owns eligibility, episode admission and one-attempt scheduling.
"""
import io
import json
from pathlib import Path
import shlex
import tarfile
import uuid

from collection_patch_paths import patch_sections, safe_path
from recovery_container_capsule import encode, write_new, engine_identity, image_identity
from recovery_initial_image import create_options, require_isolation, preserve_journal
from recovery_prepared_runtime import PreparedContainerManager, RuntimeStateLost, digest
from recovery_verification_v2 import classify

ROOT = Path(__file__).resolve().parent
VERIFIER = ROOT / "recovery_verification_v2.py"
STATE = "INDEPENDENT_FINAL_VERIFICATION_BOUND_NOT_EXECUTED"

PROVENANCE = r'''
import importlib.util,json,sys
spec=importlib.util.spec_from_file_location("independent_verifier",sys.argv[1])
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
collector=module.EventCollector("provenance-only-no-tests")
print(json.dumps({"runtime":collector.report["runtime"],"report_types":collector.report["report_types"]}))
'''


def evaluator_payload(value):
    """Accept only verification inputs; reference solutions have no entry here."""
    if (not isinstance(value, dict) or set(value) != {"f2p_ids", "p2p_ids", "test_patch", "test_script"}
            or not isinstance(value["test_patch"], str) or not isinstance(value["test_script"], str)):
        raise ValueError("Expected only explicit verifier inputs, without a reference patch")
    for key in ("f2p_ids", "p2p_ids"):
        ids = value[key]
        if (not isinstance(ids, list) or not ids
                or any(not isinstance(node, str) or not node or node.startswith("-") for node in ids)
                or len(ids) != len(set(ids))):
            raise ValueError("Explicit nonempty unique F2P and P2P IDs required")
        for node in ids:
            safe_path(node.split("::", 1)[0])
    if set(value["f2p_ids"]) & set(value["p2p_ids"]):
        raise ValueError("F2P/P2P identities overlap")
    if len(encode(value)) > 32*1024*1024:
        raise ValueError("Verifier input exceeds byte cap")
    return value


def candidate_paths(patch, evaluation):
    from swegemma.harness.verification import _is_protected_test_or_config_path
    if not isinstance(patch, bytes) or len(patch) > 16*1024*1024:
        raise ValueError("Bound UTF-8 candidate patch bytes required")
    text = patch.decode("utf-8")
    paths = {path for pair, _ in patch_sections(text) for path in pair}
    protected = {safe_path(node.split("::", 1)[0])
                 for node in evaluation["f2p_ids"] + evaluation["p2p_ids"]}
    protected.add("test_fail_to_pass.py")
    protected.update(path for pair, _ in patch_sections(evaluation["test_patch"]) for path in pair)
    if any(path in protected or _is_protected_test_or_config_path(path) for path in paths):
        raise ValueError("Candidate patch touches protected test or runner paths")
    return paths


def upload(container, target, data):
    """Upload one explicit file; directory creation is a separate checked phase."""
    if not isinstance(data, bytes) or len(data) > 32*1024*1024:
        raise ValueError("Unsupported verifier upload")
    target = Path(target)
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        member = tarfile.TarInfo(target.name)
        member.size, member.mode = len(data), 0o600
        archive.addfile(member, io.BytesIO(data))
    if container.put_archive(str(target.parent), buffer.getvalue()) is not True:
        raise RuntimeStateLost("Verifier upload outcome not confirmed")


def download(container, path):
    chunks, _ = container.get_archive(path)
    data = bytearray()
    for chunk in chunks:
        data.extend(chunk)
        if len(data) > 32*1024*1024:
            raise ValueError("Verifier report archive exceeds cap")
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        members = archive.getmembers()
        if (len(members) != 1 or not members[0].isfile()
                or Path(members[0].name).name != Path(path).name):
            raise ValueError("Expected the one regular verifier report")
        return archive.extractfile(members[0]).read()


def validate_bindings(plan, *, patch, evaluation, prepared_receipt, prepared_image, terminal_receipt):
    if plan.get("state") != STATE or plan.get("verification_timeout_seconds") != 300:
        raise ValueError("One fixed 300-second independent verifier plan is required")
    for name, body in (("patch", patch), ("evaluator_inputs", encode(evaluation)),
                       ("prepared_receipt", prepared_receipt),
                       ("prepared_image_identity", prepared_image),
                       ("terminal_receipt", terminal_receipt)):
        if digest(body) != plan[name + "_sha256"]:
            raise ValueError("Independent verification input changed: " + name)
    prepared = json.loads(prepared_receipt)
    if (prepared["state"] != "INITIAL_IMAGE_PREPARED_NOT_EPISODE_STARTED"
            or prepared.get("cleanup_state") != "OWNED_BUILDER_REMOVED"
            or prepared.get("evaluator_inputs_opened") != 0 or prepared.get("tests_run") != 0
            or prepared.get("files_uploaded") != 0
            or prepared["task_id"] != plan["task_id"]
            or prepared["base_commit"] != plan["base_commit"] or prepared["root"] != plan["root"]
            or prepared["prepared_image_id"] != plan["prepared_image_id"]
            or prepared["prepared_config_sha256"] != plan["prepared_config_sha256"]
            or prepared["prepared_image_identity"]["sha256"] != digest(prepared_image)):
        raise ValueError("Expected the initial prepared image, never a recovery checkpoint")
    for name, expected in plan["source_hashes"].items():
        if digest((ROOT / name).read_bytes()) != expected:
            raise ValueError("Bound verifier code changed")
    required = {Path(__file__).name, "recovery_verification_v2.py", "collection_patch_paths.py",
                "recovery_prepared_runtime.py", "recovery_initial_image.py", "recovery_container_capsule.py"}
    if not required <= set(plan["source_hashes"]):
        raise ValueError("Verifier source binding is incomplete")
    from swegemma.harness import verification
    if digest(Path(verification.__file__).read_bytes()) != plan["installed_protection_sha256"]:
        raise ValueError("Installed protected-path rules changed")
    return prepared


def verify_final_patch(client, plan, destination, opaque_destination, *, patch, evaluation,
                       prepared_receipt, prepared_image, terminal_receipt):
    """Test precisely this patch once, separate from every agent/recovery state."""
    evaluator_payload(evaluation)
    prepared = validate_bindings(plan, patch=patch, evaluation=evaluation,
        prepared_receipt=prepared_receipt, prepared_image=prepared_image, terminal_receipt=terminal_receipt)
    destination, opaque_destination = Path(destination), Path(opaque_destination)
    public, opaque = destination.resolve(), opaque_destination.resolve()
    if public == opaque or public in opaque.parents or opaque in public.parents:
        raise ValueError("Opaque artifacts and public receipts must be separate trees")
    if ROOT.parents[1] == opaque or ROOT.parents[1] in opaque.parents:
        raise ValueError("Opaque evaluator artifacts must stay outside the workspace")
    destination.mkdir(parents=True, exist_ok=False)
    opaque_destination.mkdir(parents=True, mode=0o700, exist_ok=False)
    write_new(destination / "start.json", encode({
        "state": "INDEPENDENT_FINAL_VERIFICATION_STARTED_NO_RETRY", "task_id": plan["task_id"],
        "plan_sha256": digest(encode(plan)), "patch_sha256": digest(patch),
        "terminal_receipt_sha256": digest(terminal_receipt)}))
    write_new(opaque_destination / "plan.json", encode(plan))
    write_new(opaque_destination / "candidate.patch", patch)
    write_new(opaque_destination / "evaluator-inputs.json", encode(evaluation))
    write_new(opaque_destination / "terminal-receipt.json", terminal_receipt)
    container = manager = None
    result = {"state": "VERIFICATION_STARTED", "task_id": plan["task_id"],
        "patch_sha256": digest(patch), "prepared_image_id": plan["prepared_image_id"],
        "test_invocations": 0, "final_repair_verified": False, "training_admission": False,
        "verification_timeout_seconds": 300, "model_calls": 0, "gpu_devices": 0,
        "fresh_evaluator_container": False, "container_removed": False}
    phase = "candidate-preflight"
    try:
        paths = candidate_paths(patch, evaluation)
        result["candidate_paths_count"] = len(paths)
        if not paths:
            result.update(state="NOT_VERIFIED", reason="EMPTY_CANDIDATE_PATCH")
            return result
        phase = "fresh-image"
        if client.containers.list(all=True, filters={"label": "gemma.recovery.owner=" + plan["owner"]}):
            raise ValueError("An earlier owned verifier still exists; no duplicate execution")
        if engine_identity(client) != prepared["engine_identity"]:
            raise ValueError("Prepared image engine identity changed")
        image = client.images.get(plan["prepared_image_id"])  # No image-pull path.
        if image_identity(image) != json.loads(prepared_image):
            raise ValueError("Initial prepared image identity changed")
        options = create_options(plan, plan["owner"])
        options["labels"]["gemma.recovery.role"] = "independent-final-verification"
        container = client.containers.create(image.id, **options)
        result["container_id"] = container.id
        if container.id in plan.get("agent_container_ids", []):
            raise ValueError("Final verifier reused an agent container")
        container.start()
        require_isolation(container, plan, plan["owner"])
        manager = PreparedContainerManager(container, owner=plan["owner"], task_id=plan["task_id"],
            image_id=plan["prepared_image_id"], root=plan["root"], base_commit=plan["base_commit"],
            expected_config_sha256=plan["prepared_config_sha256"], timeout_seconds=300)
        manager.start()
        result["fresh_evaluator_container"] = True
        def run(label, command, *, timeout=30, require_success=True):
            nonlocal phase
            phase = label
            response = manager.exec(container.id, command, timeout=timeout)
            manager.events[-1].update(origin="independent-final-verification", phase=label)
            if require_success and response.exit_code != 0:
                raise RuntimeStateLost("Independent verification phase failed: " + label)
            return response
        remote = "/tmp/gemma-final-" + uuid.uuid4().hex
        run("evaluator-directory", "mkdir -m 700 -- " + shlex.quote(remote))
        upload(container, remote + "/verifier.py", VERIFIER.read_bytes())
        upload(container, remote + "/provenance.py", PROVENANCE.encode())
        # Read installed report-class/runtime identity before any candidate edit.
        probe = run("baseline-verifier-provenance", "python " + shlex.quote(remote+"/provenance.py") +
                    " " + shlex.quote(remote+"/verifier.py"))
        baseline = json.loads(probe.stdout)
        write_new(opaque_destination / "baseline-provenance.json", encode(baseline))
        upload(container, remote + "/candidate.patch", patch)
        run("candidate-apply", "git apply --check " + shlex.quote(remote+"/candidate.patch") +
            " && git apply " + shlex.quote(remote+"/candidate.patch"), timeout=60)
        result["candidate_applied"] = True
        if evaluation["test_patch"]:
            upload(container, remote + "/tests.patch", evaluation["test_patch"].encode())
            run("test-apply", "git apply --check " + shlex.quote(remote+"/tests.patch") +
                " && git apply " + shlex.quote(remote+"/tests.patch"), timeout=60)
        if evaluation["test_script"]:
            upload(container, plan["root"] + "/test_fail_to_pass.py", evaluation["test_script"].encode())
        nonce = uuid.uuid4().hex
        ids = evaluation["f2p_ids"] + evaluation["p2p_ids"]
        upload(container, remote + "/config.json", encode({"expected_ids": ids, "nonce": nonce}))
        result["test_invocations"] = 1
        response = run("final-pytest", "python " + shlex.quote(remote+"/verifier.py") + " " +
                       shlex.quote(remote+"/config.json") + " " + shlex.quote(remote+"/report.json"),
                       timeout=300, require_success=False)
        result["process_exit_code"] = response.exit_code
        report = None
        try:
            raw = download(container, remote + "/report.json")
            write_new(opaque_destination / "report.json", raw)
            result["report_sha256"] = digest(raw)
            report = json.loads(raw)
        except Exception as exc:
            result["report_exception_type"] = type(exc).__name__
        verdict = classify(report, expected_ids=ids, nonce=nonce, process_exit_code=response.exit_code)
        if response.exit_code == 124:
            verdict.update(state="TIMEOUT", reason="FIXED_300_SECOND_VERIFICATION_TIMEOUT")
        elif (report and (report.get("runtime") != baseline.get("runtime")
                          or report.get("report_types") != baseline.get("report_types"))):
            verdict.update(state="ERROR", reason="VERIFIER_RUNTIME_OR_REPORT_PROVENANCE_CHANGED")
        write_new(opaque_destination / "verdict.json", encode(verdict))
        result.update(state="INDEPENDENT_VERIFICATION_FINISHED",
            verdict_state=verdict["state"], reason=verdict["reason"],
            expected=verdict["expected"], passed=verdict["passed"], failed=verdict["failed"],
            subtest_reports=verdict["subtest_reports"], subtest_counts=verdict["subtest_counts"],
            final_repair_verified=verdict["state"] == "PASS",
            f2p_passed=sum(verdict["outcomes"].get(x) == "passed" for x in evaluation["f2p_ids"]),
            p2p_passed=sum(verdict["outcomes"].get(x) == "passed" for x in evaluation["p2p_ids"]))
    except BaseException as exc:
        result.update(state="INDEPENDENT_VERIFICATION_STOPPED_NO_RETRY", phase=phase,
                      exception_type=type(exc).__name__, final_repair_verified=False)
        write_new(opaque_destination / "exception.json",
                  encode({"type": type(exc).__name__, "message": str(exc)}))
    finally:
        if manager is not None:
            try:
                preserve_journal(opaque_destination, manager.events)
            except BaseException as exc:
                result.update(state="VERIFICATION_EVIDENCE_FAILED", final_repair_verified=False,
                              journal_exception_type=type(exc).__name__)
        if container is not None:
            try:
                # A failed start may already have confirmed removal. Do not
                # interrogate a departed container; even butlers respect exits.
                if not (manager and manager.closed):
                    container.reload()
                    labels = container.attrs["Config"].get("Labels") or {}
                    if (labels.get("gemma.recovery.owner") != plan["owner"]
                            or labels.get("gemma.recovery.task") != plan["task_id"]):
                        raise ValueError("Verifier cleanup ownership changed")
                    container.remove(force=True, v=True)
                    if manager:
                        manager.closed = True
                result["container_removed"] = True
            except BaseException as exc:
                result.update(state="VERIFICATION_CLEANUP_UNCONFIRMED", final_repair_verified=False,
                              cleanup_exception_type=type(exc).__name__)
        write_new(destination / "result.json", encode(result))
    return result
