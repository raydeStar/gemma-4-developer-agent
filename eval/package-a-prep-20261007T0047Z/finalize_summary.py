"""Append the final anomaly note; preserve the collector's original report."""
import datetime as dt
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REPORT = ROOT / "eval/overnight-summary-2026-10-07.md"
BATCH = ROOT / "eval/fast-tier/batch2-20261006-183131-c2d152"


def main():
    receipt = HERE / "finalization-receipt.json"
    if receipt.exists():
        raise RuntimeError("FINALIZATION_ALREADY_RECORDED: preserve the original ledger.")
    result = json.loads((BATCH / "batch-report.json").read_text(encoding="utf-8"))
    collector = json.loads((HERE / "operator-completion.json").read_text(encoding="utf-8"))
    cleanup = json.loads((HERE / "cleanup-verification.json").read_text(encoding="utf-8"))
    assert result["status"] == "STOPPED" and result["exact_blocker"] == "DISK_BUDGET_CAP_10_GiB_HOST_RESERVE"
    assert cleanup["cleanup_verified"] and result["frozen_files_unchanged"]
    rows = result["episodes"]
    assert len(rows) == 8 and all(r["configured_budgets"]["max_turns"] == 40 for r in rows)
    assert all(r["error"] == "Agent exceeded session timeout (1 min)" and r["turns"] == 0
               and r["tool_calls"] == 0 and r["patch_bytes"] == 0 for r in rows)
    before = REPORT.read_bytes()
    now = dt.datetime.now(dt.timezone.utc).isoformat()
    addendum = (
        f"\n**Final operator addendum — {now}.** Exact stop: `DISK_BUDGET_CAP_10_GiB_HOST_RESERVE`; "
        "C: had 9.33 GiB free after cleanup at 02:10:26 UTC, below the 10 GiB reserve. "
        "All 18 MTP-off throughput episodes and all eight baselines timed out at one minute with zero completed turns/tools and empty patches. "
        "The higher processing rate counts failures and does not establish useful solving throughput. "
        "The collector exited normally (0); batch exit 1 records the budget stop. "
        "Kaggle remained pending at 02:06:48 UTC, so its terminal calibration result is unavailable; monitoring ends here.\n\n"
        "**Tomorrow's first action:** Verify hosted time/tool limits and diagnose the zero-turn MTP-off timeout path before another frozen comparison, while restoring the required disk headroom.\n"
    )
    with REPORT.open("a", encoding="utf-8") as handle:
        handle.write(addendum)
    after = REPORT.read_bytes()
    assert after.startswith(before), "PRIOR_REPORT_CONTENT_CHANGED"
    with receipt.open("x", encoding="utf-8") as handle:
        json.dump({"at_utc": now, "report": str(REPORT), "prior_bytes_preserved": True,
            "sha256_before": hashlib.sha256(before).hexdigest(),
            "sha256_after": hashlib.sha256(after).hexdigest(), "exact_stop": result["exact_blocker"],
            "batch_exit_code": 1, "collector_exit_code": 0,
            "owned_cleanup_verified": True, "frozen_files_unchanged": True,
            "hosted_status_at_collector_stop": collector["hosted"],
            "automatic_retry_or_relaunch": False, "new_uploads": 0}, handle, indent=2)
        handle.write("\n")
    print("Final anomaly addendum appended; prior report bytes preserved.")


if __name__ == "__main__":
    main()
