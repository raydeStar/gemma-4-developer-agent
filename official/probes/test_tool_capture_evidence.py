import json

from tool_capture_evidence import analyze_tool_capture


def _write(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")


def test_qualifies_exact_declarations_and_emissions(tmp_path):
    _write(
        tmp_path / "0001-incoming.body",
        {"tools": [{"type": "function", "function": {"name": "edit_file"}}]},
    )
    _write(
        tmp_path / "0001-response.body",
        {"choices": [{"message": {"tool_calls": [{"function": {"name": "edit_file"}}]}}]},
    )
    rows = [{"sequence": 1, "generation_forwarded": True}]

    result = analyze_tool_capture(tmp_path, rows, {"edit_file"})

    assert result["qualified"] is True
    assert result["emitted_tool_counts"] == {"edit_file": 1}
    assert result["write_file_calls"] == 0


def test_rejects_write_file_declaration(tmp_path):
    _write(
        tmp_path / "0001-incoming.body",
        {"tools": [{"type": "function", "function": {"name": "write_file"}}]},
    )
    _write(tmp_path / "0001-response.body", {"choices": [{"message": {}}]})
    rows = [{"sequence": 1, "generation_forwarded": True}]

    result = analyze_tool_capture(tmp_path, rows, {"edit_file"})

    assert result["qualified"] is False
    assert result["write_file_declared"] is True

