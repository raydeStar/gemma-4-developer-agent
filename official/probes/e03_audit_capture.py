"""Audit captured chat JSON before the client's ADK conversion; no inference."""

import argparse
import hashlib
import json
from pathlib import Path


def inspect_response(response, request):
    rows = []
    schemas = {tool["function"]["name"]: tool["function"].get("parameters", {})
               for tool in request.get("tools", [])}
    for choice in response.get("choices", []):
        for call in choice.get("message", {}).get("tool_calls") or []:
            function = call["function"]
            name = function["name"]
            row = {"name": name, "finish_reason": choice.get("finish_reason"),
                   "declared_tool": name in schemas, "json_valid": False}
            try:
                # This is the exact failing conversion in ADK's LiteLLM adapter.
                arguments = json.loads(function.get("arguments") or "{}")
                row.update(json_valid=True, object_arguments=isinstance(arguments, dict))
                if isinstance(arguments, dict):
                    row["missing_required"] = sorted(set(schemas.get(name, {}).get("required", [])) - arguments.keys())
                    row["filepath_marker_leakage"] = [key for key, value in arguments.items()
                        if key in ("filepath", "path", "filename") and isinstance(value, str)
                        and any(marker in value for marker in ("<|", "<channel|>", "<tool_call|>"))]
            except (json.JSONDecodeError, TypeError) as error:
                row.update(error_type=type(error).__name__, error=str(error))
            rows.append(row)
    return rows


def audit(directory):
    rows = []
    for meta_path in sorted(directory.glob("*-meta.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        label = meta_path.name.split("-", 1)[0]
        request_bytes = (directory / f"{label}-request.body").read_bytes()
        response_bytes = (directory / f"{label}-response.body").read_bytes()
        if hashlib.sha256(request_bytes).hexdigest() != meta["request_sha256"] or (
            hashlib.sha256(response_bytes).hexdigest() != meta["response_sha256"]
        ):
            raise RuntimeError(f"Captured bytes changed: {label}")
        row = {"sequence": meta["sequence"], "path": meta["path"],
               "complete": meta["complete"], "status": meta.get("status")}
        if meta["path"] == "/v1/chat/completions":
            body = json.loads(request_bytes)
            if body.get("stream") or "event-stream" in meta.get("content_type", ""):
                raise RuntimeError("SSE requires a separately qualified delta-assembly audit; do not silently parse it as JSON")
            response = json.loads(response_bytes)
            row.update(request_keys=sorted(body), messages=len(body.get("messages", [])),
                       cap=body.get("max_completion_tokens", body.get("max_tokens")),
                       usage=response.get("usage"), calls=inspect_response(response, body),
                       finish_reasons=[choice.get("finish_reason") for choice in response.get("choices", [])])
        rows.append(row)
    calls = [call for row in rows for call in row.get("calls", [])]
    return {"requests": len(rows), "complete": sum(row["complete"] for row in rows),
            "tool_calls": len(calls), "invalid_json_calls": sum(not call["json_valid"] for call in calls),
            "rows": rows,
            "boundary": "Captured server response JSON before LiteLLM/ADK; no model replay or task score inference."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    result = audit(args.run / "http-capture")
    (args.run / "envelope-audit.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key != "rows"}, indent=2))
    for row in result["rows"]:
        if any(not call["json_valid"] for call in row.get("calls", [])):
            print(json.dumps(row, indent=2))


if __name__ == "__main__":
    main()
