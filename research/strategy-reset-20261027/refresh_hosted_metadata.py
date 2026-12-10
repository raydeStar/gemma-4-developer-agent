"""Read-only Kaggle research receipt for 2026-10-27. No jobs, submissions, or task contents."""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi


def main():
    root = Path(__file__).resolve().parents[2]
    api = KaggleApi()
    api.authenticate()
    receipt = {"at_utc": datetime.now(timezone.utc).isoformat(), "read_only": True}
    receipt["submissions"] = [
        {name: str(getattr(row, name, "")) for name in (
            "ref", "date", "status", "public_score", "private_score",
            "error_description", "description"
        )}
        for row in api.competition_submissions("gemma-4-developer-agent") or []
    ]
    try:
        receipt["leaderboard_top"] = [
            {name: str(getattr(row, name, "")) for name in (
                "team_id", "team_name", "rank", "score", "submission_date"
            )}
            for row in api.competition_leaderboard_view("gemma-4-developer-agent", page_size=20) or []
        ]
    except Exception as exc:
        receipt["leaderboard_error"] = f"{type(exc).__name__}: {exc}"
    try:
        quota = api.quota_view()
        receipt["quota_refresh_time"] = str(quota.quota_refresh_time)
        receipt["quota"] = {}
        for name in ("gpu_quota", "tpu_quota"):
            value = getattr(quota, name, None)
            if value is not None:
                used = value.time_used.total_seconds() / 3600
                total = value.total_time_allowed.total_seconds() / 3600
                receipt["quota"][name] = {"used_hours": used, "total_hours": total, "remaining_hours": max(0, total - used)}
    except Exception as exc:
        receipt["quota_error"] = f"{type(exc).__name__}: {exc}"
    receipt["local_archive_sha256"] = {}
    for name in (
        "ext-budgetaware-v2-anchor-20261026",
        "v2-c32-20261024",
        "v2-c32-lean-20261024",
        "v2-c32-7m-20261026",
        "v2-k1024-20261026",
        "v2-c32-7m-k1024-20261026",
    ):
        relative = Path("eval/packages") / name / "submission.zip"
        if (root / relative).exists():
            receipt["local_archive_sha256"][relative.as_posix()] = hashlib.sha256((root / relative).read_bytes()).hexdigest()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    target = Path(__file__).with_name(f"hosted-metadata-{stamp}.json")
    with target.open("x", encoding="utf-8") as stream:
        json.dump(receipt, stream, indent=2)
        stream.write("\n")
    print(json.dumps({"receipt": str(target), **receipt}, indent=2))


if __name__ == "__main__":
    main()
