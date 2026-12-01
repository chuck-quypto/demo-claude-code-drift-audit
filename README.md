# drift-audit: did they nerf it, or did my settings change?

`drift-audit` reads your local Claude Code transcripts and prints one row per day: which model actually answered, at what effort, the median output tokens per step, the cache-read share, how many replies came from subagents, how many had an advisor model set, how many replies a different model answered than the one requested, and how many replies ended in a refusal.

Why it matters: after the late-November 2026 "did they nerf Opus 5.5?" thread ([DHH on X](https://x.com/dhh/status/2127133986421981644)), most of the documented causes turned out to be things you can check yourself: a silent fallback to another model, a lower default effort, advisor calls that skip the prompt cache, and refusals that your harness hides. This tool lets you plot those numbers over time instead of guessing.

## Run it

```sh
uv run drift-audit                      # all days, reads ~/.claude/projects
uv run drift-audit --since 2026-11-20 --csv drift.csv
uv run drift-audit --root /path/to/transcripts
```

Example output (from a real machine, trimmed):

```
day         replies  top_model        other_models          switched  effort                       median_out  cache_read%  subagent%  advisor%  refusals
2026-11-27  3138     claude-opus-5-5  -                     0         high:2761,medium:377         336         99           69         100       0
2026-11-29  470      claude-opus-5-5  claude-haiku-5-5:13   0         medium:470                   184         90           3          100       0
```

In that example the output per step fell on the 29th, but so did the effort, from mostly `high` to all `medium`. That is a settings change, not proof of a nerf.

## What you need

- Python 3.11+ and [uv](https://docs.astral.sh/uv/). No dependencies, no API key, no network. It only reads local files.

## Reading the columns

| column | meaning | what to do if it looks wrong |
|---|---|---|
| `switched` | replies whose `message.model` family differs from `requestedModel` | a safeguards flag or fallback moved the session; run `/model`, check `/status` and `/cost` |
| `effort` | `effort` recorded on each reply | Opus 5.5 defaults to `medium`; set `/effort` explicitly for hard work |
| `median_out` | median `output_tokens` per assistant step | compare only days with the same effort and model |
| `cache_read%` | cache reads / all prompt tokens | a drop means more uncached input, which burns usage faster |
| `subagent%` | replies from subagents (`isSidechain`) | heavy fan-out drains a plan's limits |
| `advisor%` | replies with `advisorModel` set | issue [#112874](https://github.com/anthropics/claude-code/issues/112874) measures advisor calls with zero cache reads |
| `refusals` | `stop_reason == "refusal"` | in your own agent code, fail loudly on this instead of treating it as done |

## Test

```sh
uv run pytest
uv run ruff check .
```

## Caveats

- The transcript format is not a documented public API. The field names (`requestedModel`, `effort`, `advisorModel`, `isSidechain`, `message.usage`) come from inspecting Claude Code 2.1.x transcripts and may change.
- Days are UTC dates taken from each reply's timestamp.
- Streamed chunks share a message id; the last chunk wins. Replies with model `<synthetic>` are skipped.
- `advisor%` shows the advisor was configured on a reply, not how many separate advisor calls ran.
- Cut for size: the fixed daily 10-task eval suggested in the original write-up. It needs a Claude plan or API key and would make this a benchmark, not an audit.
- If your numbers still drop with model and effort fixed, file `/feedback` in Claude Code with session ids and the CSV.

## Sources

- Thread: https://x.com/dhh/status/2127133986421981644
- Claude Code changelog: https://code.claude.com/docs/en/changelog
- Issues with transcript data: https://github.com/anthropics/claude-code/issues/112874, https://github.com/anthropics/claude-code/issues/112987
- Upstream tool: [Claude Code](https://github.com/anthropics/claude-code)

## License

MIT
