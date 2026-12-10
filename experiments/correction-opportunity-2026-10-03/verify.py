"""One bounded synthetic verification receipt for the targeted static review."""
import io
import json
from datetime import datetime, timezone
import unittest

from freeze import HERE, digest
import test_review
import review


def main():
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromModule(test_review))
    receipt = {"schema_version": 1, "checked_at_utc": datetime.now(timezone.utc).isoformat(),
               "successful": result.wasSuccessful(), "tests_run": result.testsRun,
               "failures": len(result.failures), "errors": len(result.errors), "output": stream.getvalue(),
               "test_source_sha256": digest(HERE / "test_review.py"),
               "review_source_sha256": digest(HERE / "review.py"), "inference_calls": 0,
               "historical_programs_executed": 0, "fresh_tasks_consumed": 0}
    with (HERE / "synthetic-test-receipt.json").open("x", encoding="utf-8") as output:
        json.dump(receipt, output, indent=2)
        output.write("\n")
    print(stream.getvalue())
    if not result.wasSuccessful():
        return 1
    review.main()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
