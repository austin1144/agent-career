"""Collects a small record of each agent run, for the run log.

A record holds names, versions and token counts. It never holds prompt text,
claim text or anything else about the candidate.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any


@dataclass
class RunRecord:
    agent: str
    prompt_version: str
    model: str
    requests: int
    input_tokens: int
    output_tokens: int


_collector: ContextVar[list[RunRecord] | None] = ContextVar("run_collector", default=None)


@contextmanager
def collect_runs() -> Iterator[list[RunRecord]]:
    """Gather a record for every agent run made inside the `with` block."""
    records: list[RunRecord] = []
    token = _collector.set(records)
    try:
        yield records
    finally:
        _collector.reset(token)


def record_run(agent: str, prompt_version: str, result: Any) -> None:
    """Called by each agent after a run. Does nothing unless someone is collecting."""
    records = _collector.get()
    if records is None:
        return
    usage = result.usage
    records.append(
        RunRecord(
            agent=agent,
            prompt_version=prompt_version,
            model=str(result.response.model_name),
            requests=usage.requests,
            input_tokens=usage.input_tokens or 0,
            output_tokens=usage.output_tokens or 0,
        )
    )
