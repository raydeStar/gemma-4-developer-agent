"""Follow up the preserved callback-rejection failure with active-field controls."""
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import compiler_controls as fixture
from adk_submission import CallbackRegistry


def main():
    registry = fixture.ModelRegistry()
    registry.register(fixture.MODEL, fixture.NeverInfer(model=fixture.MODEL))
    context = fixture.SwegemmaContext(task_id="synthetic_callback", repo="synthetic/toy")
    limits, constraints = fixture.build_submission_limits()
    config = {"agent_class": "LlmAgent", "name": "synthetic_callback", "model": fixture.MODEL,
              "instruction": "Return the synthetic marker.", "tools": ["get_status"],
              "before_tool_callbacks": ["synthetic_unregistered"]}
    cases = []
    with tempfile.TemporaryDirectory(prefix="gemma-cpu-callback-") as dirname:
        path = Path(dirname) / "agent.yaml"
        path.write_text(fixture.yaml.safe_dump(config), encoding="utf-8")
        kwargs = {"tool_registry": context.create_tools(), "model_registry": registry,
                  "limits": limits, "generation_constraints": constraints}
        agent = fixture.compile_submission(Path(dirname), **kwargs)
        active = agent.before_tool_callback
        cases.append({"id": "no_registry_silently_ignores_names", "status": "PASS" if active is None else "FAIL",
                      "before_tool_callback": active, "boundary": "Same absence of callback registry as public general harness"})
        try:
            fixture.compile_submission(Path(dirname), callback_registry=CallbackRegistry(), **kwargs)
            cases.append({"id": "empty_registry_rejects_unknown_name", "status": "FAIL"})
        except Exception as exc:
            message = f"{type(exc).__name__}: {exc}"
            cases.append({"id": "empty_registry_rejects_unknown_name",
                          "status": "PASS" if "not found" in message.lower() else "ERROR", "exception": message})
    result = {"created_at_utc": datetime.now(timezone.utc).isoformat(), "cases": cases,
              "source_sha256": fixture.fingerprint(Path(__file__)),
              "compiler_fixture_sha256": fixture.fingerprint(Path(fixture.__file__)),
              "prior_control_receipt_sha256": fixture.fingerprint(fixture.HERE / "compiler-controls.json"),
              "interpretation": "Prior FAIL retained. A syntactically admitted callback name does not supply an active callable. No organizer callbacks were registered or changed.",
              "inference_calls": 0, "blocked_operations": fixture.blocked, "candidate_compiled": False}
    with (fixture.HERE / "callback-controls.json").open("x", encoding="utf-8") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
