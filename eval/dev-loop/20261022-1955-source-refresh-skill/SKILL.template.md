---
name: g4-source-refresh
description: Re-read exact current source ranges or named Python functions from files already located, especially after context compaction or a rejected exact edit. Read-only and bounded.
---
After this load_skill call, use run_skill_script with skill_name="g4-source-refresh" and file_path="scripts/install.py", plain strings and no args. Install once per task.

Then use one run_command call, for example:
python3 /tmp/g4_source_refresh.py 'src/module.py::Class.method' 'src/other.py:40:65'

Supply paths and symbols you already located; this helper does not search the repository. It returns exact current source with line ranges and hashes, including decorators for Python symbols. Qualified nested symbols use outer.inner. Each call reads fresh source; gaps between ranges remain unknown. Use the returned text directly for a precise edit. An omitted entry contains no usable source; request a smaller explicit range if necessary.

Use this when the original source is no longer visible after compaction or an exact edit fails because its old text is stale. Do not repeatedly refresh source that is already visible and unchanged. Proceed to the edit after a successful refresh.

The output cap is 4,800 characters, including metadata, within the 8,000-character design allowance and the normal 5,000-character command limit. At most eight selectors per call. Loading, installation and retrieval all count toward your 28-call working plan. The helper only reads repository files; installation writes only its script outside the repository.
