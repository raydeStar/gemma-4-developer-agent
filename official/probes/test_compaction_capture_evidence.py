import json

from compaction_capture_evidence import analyze_compaction_capture


def _write(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


def test_qualifies_byte_exact_summary_link_and_prompt_drop(tmp_path):
    summary = "Investigated the issue and found the schema path."
    _write(
        tmp_path / "0002-incoming.body",
        {"messages": [{"role": "user", "content": "The following is a conversation history between a user and an AI agent. Please summarize the conversation, focusing on key information and decisions made, as well as any unresolved questions or tasks."}]},
    )
    _write(
        tmp_path / "0002-response.body",
        {"choices": [{"message": {"content": summary}}]},
    )
    _write(
        tmp_path / "0003-incoming.body",
        {"messages": [{"role": "user", "content": [{"text": "[model] said: " + summary}]}]},
    )
    rows = [
        {"sequence": 1, "generation_forwarded": True, "expected_prompt_tokens": 15000},
        {"sequence": 2, "generation_forwarded": True, "request_kind": "compaction-summary", "expected_prompt_tokens": 3000},
        {"sequence": 3, "generation_forwarded": True, "expected_prompt_tokens": 5000},
    ]

    result = analyze_compaction_capture(tmp_path, rows)

    assert result["qualified"] is True
    assert result["cycles"][0]["checks"]["byte_exact_summary_in_next_request"] is True


def test_rejects_missing_summary_link(tmp_path):
    _write(
        tmp_path / "0002-incoming.body",
        {"messages": [{"role": "user", "content": "The following is a conversation history between a user and an AI agent. Please summarize the conversation, focusing on key information and decisions made, as well as any unresolved questions or tasks."}]},
    )
    _write(
        tmp_path / "0002-response.body",
        {"choices": [{"message": {"content": "real summary"}}]},
    )
    _write(
        tmp_path / "0003-incoming.body",
        {"messages": [{"role": "user", "content": "different text"}]},
    )
    rows = [
        {"sequence": 1, "generation_forwarded": True, "expected_prompt_tokens": 15000},
        {"sequence": 2, "generation_forwarded": True, "request_kind": "compaction-summary", "expected_prompt_tokens": 3000},
        {"sequence": 3, "generation_forwarded": True, "expected_prompt_tokens": 5000},
    ]

    result = analyze_compaction_capture(tmp_path, rows)

    assert result["qualified"] is False
    assert result["cycles"][0]["checks"]["byte_exact_summary_in_next_request"] is False
