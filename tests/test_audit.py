import json
from pathlib import Path

from drift_audit.audit import aggregate, iter_replies


def _reply(
    msg_id,
    ts,
    model="claude-opus-5-5",
    requested="claude-opus-5-5",
    effort="medium",
    out=100,
    cache_read=900,
    inp=100,
    stop="end_turn",
    sidechain=False,
    advisor=None,
):
    rec = {
        "type": "assistant",
        "timestamp": ts,
        "sessionId": "s1",
        "isSidechain": sidechain,
        "requestedModel": requested,
        "effort": effort,
        "message": {
            "id": msg_id,
            "model": model,
            "stop_reason": stop,
            "usage": {
                "input_tokens": inp,
                "output_tokens": out,
                "cache_read_input_tokens": cache_read,
                "cache_creation_input_tokens": 0,
            },
        },
    }
    if advisor:
        rec["advisorModel"] = advisor
    return rec


def _write(tmp_path: Path, records, name="proj/a.jsonl"):
    p = tmp_path / name
    p.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(r) if isinstance(r, dict) else r for r in records]
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return p


def test_dedupes_streamed_chunks_keeping_last(tmp_path):
    _write(
        tmp_path,
        [
            _reply("m1", "2026-11-28T10:00:00Z", out=5, stop=None),
            _reply("m1", "2026-11-28T10:00:01Z", out=120),
            {"type": "user", "message": {"content": "hi"}},
            "not json {",
        ],
    )
    replies = list(iter_replies(tmp_path))
    assert len(replies) == 1
    assert replies[0].output_tokens == 120


def test_aggregate_by_day(tmp_path):
    _write(
        tmp_path,
        [
            _reply("a", "2026-11-28T10:00:00Z", out=100, cache_read=900, inp=100),
            _reply("b", "2026-11-28T11:00:00Z", out=300, cache_read=0, inp=1000, effort="high"),
            _reply("c", "2026-11-29T09:00:00Z", model="claude-opus-4-8", out=50, stop="refusal"),
            _reply("d", "2026-11-29T09:05:00Z", sidechain=True, advisor="claude-opus-5-5"),
        ],
    )
    days = aggregate(iter_replies(tmp_path))
    d28, d29 = days["2026-11-28"], days["2026-11-29"]
    assert d28.replies == 2
    assert d28.median_output == 200
    assert d28.models == {"claude-opus-5-5": 2}
    assert d28.efforts == {"medium": 1, "high": 1}
    assert round(d28.cache_read_share, 3) == round(900 / 2000, 3)
    assert d28.switched == 0 and d28.refusals == 0
    assert d29.switched == 1
    assert d29.refusals == 1
    assert d29.subagent == 1
    assert d29.advisor_on == 1


def test_since_filter_and_synthetic_skipped(tmp_path):
    _write(
        tmp_path,
        [
            _reply("a", "2026-11-01T10:00:00Z"),
            _reply("b", "2026-11-28T10:00:00Z", model="<synthetic>"),
            _reply("c", "2026-11-28T10:00:00Z"),
        ],
    )
    days = aggregate(iter_replies(tmp_path), since="2026-11-20")
    assert list(days) == ["2026-11-28"]
    assert days["2026-11-28"].replies == 1


def test_cli_prints_table_and_csv(tmp_path, capsys):
    from drift_audit.cli import main

    _write(tmp_path, [_reply("a", "2026-11-28T10:00:00Z", model="claude-opus-4-8")])
    out_csv = tmp_path / "out.csv"
    assert main(["--root", str(tmp_path), "--csv", str(out_csv)]) == 0
    text = capsys.readouterr().out
    assert "2026-11-28" in text and "claude-opus-4-8" in text
    assert out_csv.read_text(encoding="utf-8").startswith("day,replies")
