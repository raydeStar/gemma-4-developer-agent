"""Run one official evaluation with the documented hosted ADK context settings."""

import argparse
import asyncio
import json
from pathlib import Path

from google.adk.agents.context_cache_config import ContextCacheConfig
from google.adk.apps._configs import EventsCompactionConfig
from swegemma.evaluate import EvalConfig, Evaluator
from swegemma.models import setup_gemma_model_registry


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tasks', required=True, type=Path)
    parser.add_argument('--snapshots-dir', required=True, type=Path)
    parser.add_argument('--results-dir', required=True, type=Path)
    parser.add_argument('--submission-dir', required=True, type=Path)
    parser.add_argument('--image', required=True)
    parser.add_argument('--task-id', required=True)
    parser.add_argument('--timeout-seconds', type=int, required=True)
    parser.add_argument('--max-tool-calls', type=int, required=True)
    parser.add_argument('--max-time-minutes', type=float, required=True)
    parser.add_argument('--max-turns', type=int, required=True)
    args = parser.parse_args()
    compaction = EventsCompactionConfig(compaction_interval=5, overlap_size=2,
        token_threshold=14336, event_retention_size=5)
    cache = ContextCacheConfig(min_tokens=2048, ttl_seconds=1800, cache_intervals=10)
    config = EvalConfig(tasks_path=args.tasks, snapshots_dir=args.snapshots_dir,
        results_dir=args.results_dir, submission_dir=args.submission_dir,
        models=setup_gemma_model_registry(), image=args.image, sandbox='docker',
        timeout_seconds=args.timeout_seconds, max_tool_calls=args.max_tool_calls,
        max_time_minutes=args.max_time_minutes, max_turns=args.max_turns,
        task_ids=[args.task_id], concurrency=1, display_mode='quiet',
        events_compaction_config=compaction, context_cache_config=cache)
    result = asyncio.run(Evaluator(config).run())
    print(json.dumps({'total': result.total, 'resolved': result.resolved,
        'resolution_rate': result.resolution_rate,
        'events_compaction_config': compaction.model_dump(exclude={'summarizer'}),
        'context_cache_config': cache.model_dump()}, indent=2), flush=True)


if __name__ == '__main__':
    main()
