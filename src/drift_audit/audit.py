"""Parse Claude Code transcripts and aggregate per-day drift signals."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from statistics import median


@dataclass(frozen=True)
class Reply:
    day: str
    model: str
    requested_model: str | None
    effort: str | None
    output_tokens: int
    input_tokens: int
    cache_read: int
    cache_write: int
    stop_reason: str | None
    sidechain: bool
    advisor: str | None


def _reply_from(rec: dict) -> Reply | None:
    msg = rec.get("message") or {}
    model = msg.get("model")
    ts = rec.get("timestamp")
    if not model or model == "<synthetic>" or not ts:
        return None
    u = msg.get("usage") or {}
    return Reply(
        day=ts[:10],
        model=model,
        requested_model=rec.get("requestedModel"),
        effort=rec.get("effort"),
        output_tokens=int(u.get("output_tokens") or 0),
        input_tokens=int(u.get("input_tokens") or 0),
        cache_read=int(u.get("cache_read_input_tokens") or 0),
        cache_write=int(u.get("cache_creation_input_tokens") or 0),
        stop_reason=msg.get("stop_reason"),
        sidechain=bool(rec.get("isSidechain")),
        advisor=rec.get("advisorModel"),
    )


def iter_replies(root: Path) -> Iterator[Reply]:
    """Yield one Reply per assistant message id. Streamed chunks share an id; the last wins."""
    for path in sorted(Path(root).rglob("*.jsonl")):
        latest: dict[str, dict] = {}
        with path.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(rec, dict) or rec.get("type") != "assistant":
                    continue
                msg_id = (rec.get("message") or {}).get("id") or rec.get("uuid")
                if msg_id:
                    latest[msg_id] = rec
        for rec in latest.values():
            reply = _reply_from(rec)
            if reply:
                yield reply


@dataclass
class Day:
    replies: int = 0
    outputs: list[int] = field(default_factory=list)
    models: Counter = field(default_factory=Counter)
    efforts: Counter = field(default_factory=Counter)
    prompt_tokens: int = 0
    cache_read: int = 0
    switched: int = 0
    refusals: int = 0
    subagent: int = 0
    advisor_on: int = 0

    @property
    def median_output(self) -> float:
        return median(self.outputs) if self.outputs else 0

    @property
    def cache_read_share(self) -> float:
        return self.cache_read / self.prompt_tokens if self.prompt_tokens else 0.0


def _family(model: str | None) -> str:
    return (model or "").removeprefix("claude-")


def aggregate(replies: Iterable[Reply], since: str | None = None) -> dict[str, Day]:
    days: dict[str, Day] = {}
    for r in replies:
        if since and r.day < since:
            continue
        d = days.setdefault(r.day, Day())
        d.replies += 1
        d.outputs.append(r.output_tokens)
        d.models[r.model] += 1
        d.efforts[r.effort or "?"] += 1
        d.prompt_tokens += r.input_tokens + r.cache_read + r.cache_write
        d.cache_read += r.cache_read
        # Aliases like "opus" never match a full id, so only compare full ids.
        if r.requested_model and r.requested_model.startswith("claude-"):
            d.switched += _family(r.requested_model) != _family(r.model)
        d.refusals += r.stop_reason == "refusal"
        d.subagent += r.sidechain
        d.advisor_on += bool(r.advisor)
    return dict(sorted(days.items()))
