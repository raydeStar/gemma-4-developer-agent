"""Capture one bounded CPU verification pass, including expected gate refusals."""
import io
import json
from datetime import datetime, timezone
from pathlib import Path
import sys
import unittest

sys.dont_write_bytecode = True
import test_audit
import test_readiness
from no_go_preflight import HERE, ROOT, digest, preflight


def main():
    stream = io.StringIO()
    suite = unittest.TestSuite([unittest.defaultTestLoader.loadTestsFromModule(module)
                               for module in [test_audit, test_readiness]])
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    receipt = {"schema_version": 1, "checked_at_utc": datetime.now(timezone.utc).isoformat(),
               "tests_run": result.testsRun, "failures": len(result.failures), "errors": len(result.errors),
               "successful": result.wasSuccessful(), "output": stream.getvalue(),
               "promotion_gate_schema": 1, "gate_controls": test_readiness.GATE_RESULTS,
               "sources": [{"path": path.relative_to(ROOT).as_posix(), "sha256": digest(path)} for path in [
                   Path(__file__), HERE / "audit.py", HERE / "test_audit.py", HERE / "test_readiness.py",
                   HERE / "no_go_preflight.py", ROOT / "official/probes/promotion_gate.py",
                   ROOT / "official/probes/test_promotion_gate.py", ROOT / "experiments/process-v1/policy.json"]],
               "inference_calls": 0, "docker_tasks": 0, "real_tasks_consumed": 0, "uploads": 0}
    for name, value in [("synthetic-test-receipt.json", receipt), ("no-go-preflight.json", preflight())]:
        with (HERE / name).open("x", encoding="utf-8") as output:
            json.dump(value, output, indent=2)
            output.write("\n")
    print(stream.getvalue())
    print("Preflight: BLOCKED_NO_GO. The gate has manners, and keeps the door shut.")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
