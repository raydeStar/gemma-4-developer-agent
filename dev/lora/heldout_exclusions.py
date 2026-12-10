"""Keep reserved transfer tasks out of every LoRA selection path."""
import json
import re
from functools import lru_cache
from pathlib import Path

EXCLUSIONS = Path(__file__).resolve().parents[2] / "eval/heldout/training-exclusions.json"
V2_EXCLUSIONS = Path(__file__).resolve().parents[2] / "eval/heldout-v2/training-exclusions.json"


@lru_cache(maxsize=1)
def excluded_ids():
    # Fail closed if the reservation file disappears; a missing ledger is no pardon.
    ids = set()
    for path in (EXCLUSIONS, V2_EXCLUSIONS):
        data = json.loads(path.read_text(encoding="utf-8"))
        ids.update(data["instance_ids"])
        ids.update(data["source_instance_ids"])
    return frozenset(ids)


@lru_cache(maxsize=1)
def excluded_repositories():
    data = json.loads(V2_EXCLUSIONS.read_text(encoding="utf-8"))
    repos = {repo.lower() for repo in data.get("selected_repositories", [])}
    for path in sorted((V2_EXCLUSIONS.parent / 'source').glob('expansion-*/training-exclusions.json')):
        repos.update(repo.lower() for repo in json.loads(path.read_text())['selected_repositories'])
    alias_path = V2_EXCLUSIONS.parent / 'source/repository-alias-exclusions-20261012.json'
    if alias_path.exists():
        repos.update(repo.lower() for repo in json.loads(alias_path.read_text())['repositories'])
    return frozenset(repos)


def is_heldout(example):
    ids = excluded_ids()
    values = [str(example.get(key, "")) for key in ("task", "instance_id", "source_instance_id")]
    if any(value in ids for value in values):
        return True
    repositories = excluded_repositories()
    if str(example.get("repo", example.get("repository", ""))).lower() in repositories:
        return True
    # Future examples from a reserved v2 repository would spoil repository-level transfer.
    for value in values:
        match = re.fullmatch(r"([\w.-]+)__([\w.-]+)-\d+", value)
        if match and (match[1]+"/"+match[2]).lower() in repositories:
            return True
        match = re.fullmatch(r"([A-Za-z0-9.-]+)_([\w.-]+)_pr\d+", value)
        if match and (match[1]+"/"+match[2]).lower() in repositories:
            return True
    return False
