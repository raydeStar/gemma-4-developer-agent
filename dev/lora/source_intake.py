"""Metadata-first admission for the existing stage-one trajectory files."""
import json
from pathlib import Path
from heldout_exclusions import is_heldout

ROOT = Path(__file__).resolve().parents[2]


def source_header(line):
    """Read only the three metadata fields preceding the trajectory body."""
    head, separator, _ = line.partition(b'"trajectory":')
    if not separator:
        raise ValueError('source row does not have the expected metadata-first layout')
    header = json.loads(head.rstrip().removesuffix(b',') + b'}')
    if set(header) != {'trajectory_id', 'instance_id', 'repo'}:
        raise ValueError('unexpected source header; do not inspect its body')
    if not all(isinstance(value, str) and value for value in header.values()):
        raise ValueError('source identity metadata must be nonempty strings')
    return header


def competition_exclusions():
    policy = json.loads((ROOT / 'experiments/process-v1/policy.json').read_text())
    split = json.loads((ROOT / 'official/competition/experiment-split-v1.json').read_text())['splits']
    banned = set(policy['excluded_task_ids'])
    for name in ('confirmation', 'singleton_sentinel'):
        banned.update(t if isinstance(t, str) else t['instance_id'] for t in split[name])
    return banned


def eligible_source_rows(path, reasons, banned=None):
    """Skip reserved rows from their header, before JSON-decoding any trajectory or patch."""
    banned = competition_exclusions() if banned is None else banned
    with Path(path).open('rb') as stream:
        for line in stream:
            if not line.strip():
                continue
            header = source_header(line)
            if header['instance_id'] in banned or is_heldout(header):
                reasons['reserved training metadata'] += 1
                continue
            yield json.loads(line)
