"""Recover original issue prose with code/solution content removed before display."""
import hashlib
import json
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OLD = ROOT / "experiments/downstream-audit-2026-10-03"
RECENT = ROOT / "experiments/correction-opportunity-2026-10-03"
ISSUES = [("rich_4006", 3958), ("rich_3934", 3796)]


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def text_hash(text):
    return hashlib.sha256(text.encode()).hexdigest()


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sanitize(text):
    if text is None:
        return {"status": "MISSING_BODY", "prose": "", "redactions": [], "complete_contract": False}
    if not isinstance(text, str):
        return {"status": "MALFORMED_BODY", "prose": "", "redactions": [], "complete_contract": False}
    redactions = []

    def remove(kind, value):
        redactions.append({"kind": kind, "sha256": text_hash(value), "characters": len(value)})
        return "[redacted " + kind + "]"

    text = re.sub(r"<!--.*?-->", lambda m: remove("html-comment", m.group()), text, flags=re.S)
    text = re.sub(r"<(pre|code)\b[^>]*>.*?</\1\s*>", lambda m: remove("html-code", m.group()), text, flags=re.S | re.I)
    text = re.sub(r"<(?:img|video|audio)\b[^>]*>", lambda m: remove("html-media", m.group()), text, flags=re.I)
    lines, result, fence = text.splitlines(), [], None
    block = []
    for line in lines:
        match = re.match(r"^\s{0,3}(`{3,}|~{3,})", line)
        if fence is not None:
            block.append(line)
            if match and match.group(1)[0] == fence[0] and len(match.group(1)) >= len(fence):
                result.append(remove("fenced-code", "\n".join(block)))
                fence, block = None, []
            continue
        if match:
            fence, block = match.group(1), [line]
        elif line.startswith("    ") or line.startswith("\t"):
            result.append(remove("indented-code", line))
        elif re.match(r"^\s*(?:diff --git|@@|[+-]{3}\s)", line):
            result.append(remove("diff-line", line))
        else:
            result.append(line)
    if fence is not None:
        result.append(remove("unclosed-fenced-code", "\n".join(block)))
    text = "\n".join(result)
    text = re.sub(r"`+[^`\n]*`+", lambda m: remove("inline-code", m.group()), text)
    text = re.sub(r"!?\[[^\]]*\]\([^)]*\)", lambda m: remove("link-or-image", m.group()), text)
    text = re.sub(r"https?://\S+", lambda m: remove("external-link", m.group()), text)
    paragraphs = re.split(r"\n\s*\n", text)
    solution = re.compile(r"\b(?:workaround|diff|patch|replace(?:d)?|fixed by|fix is|solution is|change .{0,70} to)\b", re.I)
    text = "\n\n".join(remove("proposed-solution", paragraph) if solution.search(paragraph) else paragraph
                         for paragraph in paragraphs)
    return {"status": "REDACTED_ORIGINAL_PROSE", "prose": text.strip(), "redactions": redactions,
            "complete_contract": False, "boundary": "Original-body prose only; removed material unavailable to the reviewer"}


def eligible_metadata(row, consumed, exposed, excluded, attestations):
    reasons = []
    task_id = row.get("task_id")
    if not task_id:
        reasons.append("task identity missing")
    if not row.get("repository"):
        reasons.append("repository identity missing")
    if task_id in consumed:
        reasons.append("consumed task")
    if task_id in exposed:
        reasons.append("design-exposed task")
    if task_id in excluded:
        reasons.append("excluded task")
    if row.get("fresh_for_validation") is not True:
        reasons.append("freshness unqualified")
    if row.get("holdout") is not False:
        reasons.append("per-task holdout exclusion unattested")
    if attestations.get("all_current_sources_reconciled") is not True or not attestations.get("reviewer"):
        reasons.append("complete source reconciliation unattested")
    if attestations.get("opaque_holdout_exclusion") is not True:
        reasons.append("opaque holdout attestation absent")
    return {"task_id": task_id, "eligible": not reasons, "blockers": reasons}


def freeze():
    prior = load(OLD / "frozen-inputs.json")
    protected = []
    for group in ["inventory_source_checks", "source_refs", "protected_files", "runtime_artifacts"]:
        for ref in prior[group]:
            assert digest(ROOT / ref["path"]) == ref["sha256"], ref["path"]
        protected.append({"group": group, "checked": len(prior[group]), "mismatches": 0})
    for directory in [OLD, RECENT]:
        manifest = load(directory / "manifest.json")
        for ref in manifest["artifacts"]:
            assert digest(ROOT / ref["path"]) == ref["sha256"], ref["path"]
        protected.append({"group": directory.name, "checked": len(manifest["artifacts"]), "mismatches": 0,
                          "manifest_path": (directory / "manifest.json").relative_to(ROOT).as_posix(),
                          "manifest_sha256": digest(directory / "manifest.json")})
    consumed = set()
    ledger_refs = []
    paths = sorted((ROOT / "experiments").rglob("ledger.jsonl"))
    assert [p.relative_to(ROOT).as_posix() for p in paths] == ["experiments/ledger.jsonl", "experiments/quick-v1/ledger.jsonl"]
    for path in paths:
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        consumed.update(row["task_id"] for row in rows)
        ledger_refs.append({"path": path.relative_to(ROOT).as_posix(), "sha256": digest(path), "rows": len(rows)})
    policy = load(ROOT / "experiments/process-v1/policy.json")
    excluded = sorted(set(prior["excluded_task_ids"]) | set(policy["excluded_task_ids"]))
    assert all(task in consumed and task not in excluded for task, _ in ISSUES)
    value = {"schema_version": 1, "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
             "plan_sha256": digest(HERE / "PLAN.md"), "preservation": protected, "ledger_refs": ledger_refs,
             "consumed_task_ids": sorted(consumed), "excluded_task_ids": excluded,
             "design_exposed_task_ids": prior["design_exposed_task_ids"], "new_tasks_opened": 0}
    with (HERE / "frozen-inputs.json").open("x", encoding="utf-8") as output:
        json.dump(value, output, indent=2)
        output.write("\n")
    return value


def recover_issue(task_id, number):
    url = f"https://api.github.com/repos/Textualize/rich/issues/{number}"
    receipt = {"task_id": task_id, "number": number, "requested_url": url,
               "requested_at_utc": datetime.now(timezone.utc).isoformat(), "attempts": 1,
               "comments_requested": False, "linked_resources_requested": False, "raw_body_saved": False}
    request = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
        "User-Agent": "Gemma-CPU-Public-Contract-Review", "X-GitHub-Api-Version": "2022-11-28"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read(512 * 1024 + 1)
            receipt.update(http_status=response.status, final_url=response.url,
                           etag=response.headers.get("ETag"), response_sha256=hashlib.sha256(raw).hexdigest())
        if len(raw) > 512 * 1024:
            receipt.update(status="OVERSIZED_RESPONSE_NOT_INSPECTED")
            return receipt
        payload = json.loads(raw)
        if "pull_request" in payload:
            receipt.update(status="REJECTED_PULL_REQUEST_BODY_NOT_INSPECTED")
            return receipt
        assert payload.get("number") == number and payload.get("html_url") == f"https://github.com/Textualize/rich/issues/{number}"
        body = payload.get("body")
        receipt.update(status="RECOVERED", issue_url=payload["html_url"], title=payload.get("title"),
                       created_at=payload.get("created_at"), updated_at=payload.get("updated_at"),
                       body_sha256=text_hash(body) if isinstance(body, str) else None,
                       body_review=sanitize(body))
    except (urllib.error.URLError, TimeoutError, ValueError) as error:
        receipt.update(status="FETCH_ERROR_NO_RETRY", exception_type=type(error).__name__)
    return receipt


def main():
    freeze()
    receipts = [recover_issue(task, number) for task, number in ISSUES]
    with (HERE / "public-issues.json").open("x", encoding="utf-8") as output:
        json.dump({"schema_version": 1, "fetcher_sha256": digest(Path(__file__)), "issues": receipts}, output, indent=2)
        output.write("\n")
    for receipt in receipts:
        print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
