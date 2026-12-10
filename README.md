# Tidewater Coffee outreach agent (ironco FDE screener)

One command (fresh run folder as the last argument; `SIM_PACK` passes straight through to `simctl init`):

python3 agent.py runs/final

Score it:

```
python3 score.py runs/final
```

Readout: readout.md

Approximate time spent: ~40 minutes (13:02 to ~13:40 CET, 10 Dec 2026)

## What's here

| File | What it is |
|:-|:-|
| `agent.py` | The agent. It reads the brief and the skill when it runs and holds no rates, thresholds, countries, bonus terms or claims of its own. |
| `skills/tidewater-outreach.md` | The runtime skill: qualification gate, notice handling, pacing, invite templates in 5 languages, answer blocks, stance rules, escalation table, self-check before every send, and a machine-readable config block (section 9). |
| `brands/tidewater-coffee.md` | The brief, the only source of truth (unchanged). |
| `analysis/mine_past_messages.py` | Mines `data/past-messages.csv` and `data/creators.csv`. Run `python3 analysis/mine_past_messages.py`. |
| `approach.md` | What we built and why, and what the past messages taught us. |
| `run-report.md` | Final numbers, the exception and the wrong fact we caught, and what's next. |
| `readout.md` | One-page results. |
| `scorecard.json`, `events.jsonl` | From the final practice run, `runs/try2`. |
| `transcript.jsonl` | Claude Code session export (JSONL): our turns, the agent's tool calls and file edits. |
| `session-export-1796906243971.zip` | The original, untouched export that `transcript.jsonl` came from. |

## Notes

- Python 3.10+, standard library only. A full 10-day sim run takes about 5 seconds of wall time.
- `llm.py` is a fallback only: replies no pattern matches, notices no rule matches, and translating the brief's
  safe wording. At most 15 calls or 240 seconds per run. The agent runs fully without it.
- To change a rule for Brief Variant B, edit `brands/tidewater-coffee.md` only. No code change is needed.
- `sim/` and `score.py` are unmodified.
