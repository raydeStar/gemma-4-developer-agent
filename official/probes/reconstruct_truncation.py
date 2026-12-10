"""CPU-only reconstruction of the saved rich_3894 tool-output truncation."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import tarfile
import tempfile


ROOT = Path(__file__).resolve().parents[2]
SOURCE_RUN = ROOT / "runs/gguf-smoke-20260925T182020781393Z"
OUTPUT = ROOT / "diagnostics/truncated-tool-output"
SNAPSHOT = ROOT / "official/competition/snapshots/rich_3894.tgz"
IMAGE_ID = "sha256:ecac3978d9fd8c888af4ce067cbc038da2b8dccbc5cce70abc7ea6039f2a9cd6"


def write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    import docker

    trace = json.loads((SOURCE_RUN / "smoke/traces/trace_rich_3894.json").read_text(encoding="utf-8"))
    steps = {step["step_id"]: step for step in trace["steps"]}
    write_call = steps[3]["tool_calls"][0]
    edit_call = steps[9]["tool_calls"][0]
    run_call = steps[10]["tool_calls"][0]
    observation = json.loads(steps[10]["observation"]["content"])
    script = write_call["arguments"]["content"]
    edit = edit_call["arguments"]
    if (run_call["arguments"] != {"command": "python3 reproduce_issue.py"} or
            len(observation["stdout"]) != 5000 or observation["exit_code"] != 0 or
            script.count('print("Success")') != 1):
        raise RuntimeError("Saved trace no longer matches the frozen replay input.")
    if not SNAPSHOT.is_file() or not SOURCE_RUN.is_dir():
        raise RuntimeError("Exact saved task snapshot or trace is unavailable.")
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "visible-output.txt").write_text(observation["stdout"], encoding="utf-8")
    (OUTPUT / "runaway-response.txt").write_text(steps[11]["message"], encoding="utf-8")
    prompt = SOURCE_RUN / "rendered-prompts/000000063611.txt"
    shutil.copyfile(prompt, OUTPUT / "pre-loop-rendered-prompt.txt")
    with SNAPSHOT.open("rb") as stream:
        snapshot_sha = hashlib.file_digest(stream, "sha256").hexdigest()
    write_json(OUTPUT / "input.json", {"task_id": "rich_3894", "command":
        run_call["arguments"]["command"], "script": script, "edit": edit,
        "visible_stdout_chars": len(observation["stdout"]), "exit_code": observation["exit_code"],
        "snapshot_sha256": snapshot_sha,
        "sandbox_image_id": IMAGE_ID,
        "source_trace": str((SOURCE_RUN / "smoke/traces/trace_rich_3894.json").relative_to(ROOT)),
        "rendered_pre_loop_prompt": str((OUTPUT / "pre-loop-rendered-prompt.txt").relative_to(ROOT)),
        "source_agent_sha256": "2f3fb04473e6601adb5e7ee55ff5f1bab7452c40d2628a92e239220035cf9765",
        "model_profile": "google-qat-q4_0-llamacpp-b11146-cuda12-32k-f16kv-host-sampling-qat-mtp3",
        "max_output_tokens": 16384, "temperature": 0.2, "top_p": 0.95, "top_k": 64,
        "thinking_enabled": True, "backend_min_p": 0.05})
    client = docker.from_env()
    if client.images.get("swebench-sandbox:recon").id != IMAGE_ID:
        raise RuntimeError("Sandbox image identity changed.")
    with tempfile.TemporaryDirectory(prefix="gemma-rich-replay-") as temp_name:
        worktree = Path(temp_name)
        with tarfile.open(SNAPSHOT, "r:gz") as archive:
            for member in archive:
                if member.name == "./.git" or member.name.startswith("./.git/"):
                    continue
                if member.isdir() or member.isfile():
                    archive.extract(member, path=worktree, filter="data")
        target = worktree / "rich/_inspect.py"
        content = target.read_text(encoding="utf-8")
        old = edit["old_string"]
        if content.count(old) != 1:
            raise RuntimeError("Agent edit does not match exactly once in the saved task snapshot.")
        target.write_text(content.replace(old, edit["new_string"], 1), encoding="utf-8")
        (worktree / "reproduce_issue.py").write_text(script, encoding="utf-8")
        container = None
        try:
            container = client.containers.run(IMAGE_ID, ["python3", "reproduce_issue.py"],
                entrypoint="", working_dir="/workspace", detach=True, network_disabled=True,
                volumes={str(worktree): {"bind": "/workspace", "mode": "ro"}},
                environment={"PYTHONPATH": "/workspace"}, mem_limit="2g", nano_cpus=2_000_000_000,
                pids_limit=128)
            result = container.wait(timeout=60)
            stdout = container.logs(stdout=True, stderr=False).decode("utf-8", errors="replace")
            stderr = container.logs(stdout=False, stderr=True).decode("utf-8", errors="replace")
        finally:
            if container is not None:
                container.remove(force=True)
            client.close()
    (OUTPUT / "reconstructed-full-output.txt").write_text(stdout, encoding="utf-8")
    exact_prefix = stdout[:5000] == observation["stdout"]
    normalize = lambda value: re.sub(r"0x[0-9a-fA-F]+", "0xADDR", value)
    normalized_prefix = normalize(stdout[:5000]) == normalize(observation["stdout"])
    hidden = stdout[5000:] if normalized_prefix else None
    if hidden is not None:
        (OUTPUT / "reconstructed-hidden-tail.txt").write_text(hidden, encoding="utf-8")
    receipt = {"reconstructed_at_utc": datetime.now(timezone.utc).isoformat(),
               "sandbox_exit_code": result.get("StatusCode"), "stderr": stderr,
               "full_stdout_chars": len(stdout), "visible_prefix_exact_match": exact_prefix,
               "visible_prefix_match_after_pointer_normalization": normalized_prefix,
               "visible_dynamic_pointer_addresses": len(re.findall(r"0x[0-9a-fA-F]+", observation["stdout"])),
               "success_marker_in_full_output": "Success" in stdout,
               "success_marker_in_visible_output": "Success" in observation["stdout"],
               "hidden_chars": len(hidden) if hidden is not None else None,
               "reconstructed_hidden_tail_saved": hidden is not None,
               "exact_original_hidden_bytes_available": False,
               "limits": "CPU output reconstruction matched the visible prefix after normalizing process addresses. The original hidden bytes were never retained by the harness. No model continuation was rerun."}
    write_json(OUTPUT / "reconstruction-receipt.json", receipt)
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
