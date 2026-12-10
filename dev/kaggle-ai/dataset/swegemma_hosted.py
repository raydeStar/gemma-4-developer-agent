"""Run the official `swegemma` CLI with the scorer's context management turned on.

The CLI leaves EvalConfig.events_compaction_config and context_cache_config unset, but
HARNESS_README section 7.2 documents that the scoring path (scripts/inference.py) uses
the values below. Run with the harness venv's python inside WSL, exactly like `swegemma`:

    .venv-harness-0212/bin/python swegemma_hosted.py eval --tasks ... --submission-dir ...

Set DEVLOOP_NO_COMPACTION=1 to get the plain CLI behaviour.
"""

import os
import sys
from pathlib import Path

import swegemma.config as swe_config
from google.adk.agents.context_cache_config import ContextCacheConfig
from google.adk.apps._configs import EventsCompactionConfig
from swegemma.cli import main

if os.environ.get("DEVLOOP_NO_COMPACTION") != "1":
    original_init = swe_config.EvalConfig.__init__

    # Local: the repo's official/competition. Kaggle notebooks: set DEVLOOP_COMPETITION_DIR to the competition input.
    competition = Path(os.environ.get("DEVLOOP_COMPETITION_DIR")
                       or Path(__file__).resolve().parents[2] / "official" / "competition")

    def init_with_scorer_context(self, *args, **kwargs):
        # The curated FastAPI tasks file has no graphs beside it; hosted has them for every task.
        kwargs.setdefault("graph_dir", str(competition / "graphs"))
        kwargs.setdefault("embeddings_dir", str(competition / "embeddings"))
        if os.environ.get("DEVLOOP_WHEELS_DIR"):  # Kaggle subprocess sandbox: the competition's test wheels
            kwargs.setdefault("wheels_dir", Path(os.environ["DEVLOOP_WHEELS_DIR"]))
        kwargs.setdefault("events_compaction_config", EventsCompactionConfig(
            compaction_interval=5, overlap_size=2, token_threshold=14336, event_retention_size=5))
        kwargs.setdefault("context_cache_config", ContextCacheConfig(
            min_tokens=2048, ttl_seconds=1800, cache_intervals=10))
        original_init(self, *args, **kwargs)

    swe_config.EvalConfig.__init__ = init_with_scorer_context
    print("swegemma_hosted: scorer compaction and context cache enabled", flush=True)

if __name__ == "__main__":
    sys.exit(main())
