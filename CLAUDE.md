You will be given a task as a Forward Deployed Engineer.
Your should start by reading all the instructions in INSTRUCTIONS.md file and continue from there as instructions tell you.
# Project Rules — ironco FDE Screener (Tidewater Coffee)

## Non-Negotiable Constraints
- NEVER edit `sim/` or `score.py`.
- NEVER read or write sim internals directly (pack contents, engine source, raw state/log files). Use only `sim/simctl.py`, `score.py`, and the documented interface in `sim/API.md`.
- NEVER loosen a check, threshold, or validation rule to pass a test. Fix the agent logic or runtime skill instead.
- Do not clear environment variables when calling `simctl init`; `SIM_PACK` must pass through untouched.

## Source of Truth & Dynamic Rules
- `brands/tidewater-coffee.md` is the ONLY source of truth for rates, bonus terms, and banned claims.
- Do NOT hardcode rates, bonus terms, or banned claims in Python code. The agent (`agent.py`) MUST read `brands/tidewater-coffee.md` and its runtime skill file at run time so Brief Variant B works with zero code changes.
- Check live `creator()` profiles and `notices()` at run time; `data/creators.csv` is only an initial candidate pool.

## Workflow Order
1. Read `sim/API.md`, `brands/tidewater-coffee.md`, and `score.py` (top metrics section only) before writing agent code.
2. Mine `data/past-messages.csv` first to extract quantitative insights (acceptance rates, objections, winning angles, escalations) before sending any outreach.
3. Build a single-command agent (`python3 agent.py runs/<run_dir>`) that runs end-to-end in under 10 minutes.
4. Run practice iterations on fresh run folders (`runs/try1`, `runs/try2`, etc.), audit `scorecard.json` and `events.jsonl` after each run, and fix root causes in the runtime skill or workflow.
5. Stop tuning once practice runs pass cleanly; save at least 15 minutes for `README.md`, `approach.md`, `run-report.md`, and `readout`.
