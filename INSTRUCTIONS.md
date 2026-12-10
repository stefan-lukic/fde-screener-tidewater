# ironco: forward deployed engineer screener

*This case is representative of the work we do. Creators are our main focus right now. Brightline, its brands, creators and numbers are made up.*

*v1.6 · FDE seat · 30 to 60 minutes*

### Welcome to ironco

You'd join ironco as a forward deployed engineer (FDE). Brightline is a TikTok Shop affiliate agency we power with agents. You'd work in its affiliates pod. The pod finds creators, invites them to promote a brand, answers their questions, ships samples and pays bonuses when they post.

Day to day, an FDE builds and improves the agents that do this work and the company skills they run on. You own the workflow. When the agent hits an exception, you turn it into a skill fix or a new step so it doesn't happen twice.

The pod covers a group of brands, split into workstreams such as outreach, samples and live campaigns. Growth Operations Managers (GOPS) run the agent every day and keep their own local skills. Each week you review those local skills and promote the best learnings into the company skills.

The brands are our clients, and they hear from us through Marcus, the account manager.

**Who owns what, if a case needs a person** (`escalate()` in `sim/API.md`): Marcus takes client approvals, paid asks, money or terms outside the brief, and anything legal. Priya (ops) takes shipping, data and suspicious accounts. Tomas (creators) takes creators over 250K followers and creative exceptions. Nora (claims and safety) takes health reactions, claim questions the brief doesn't settle, and minors.

This screener is one workstream: outreach for Tidewater Coffee. The skill file you write here is the one the pod's agent starts from.

**Use Claude Code, Codex, Cursor or a similar coding agent. ChatGPT alone will automatically fail, so don't bother.**

Plan on 30 to 60 minutes. Some people like to spend longer, and that's fine. Tell us roughly how long you spent.

The screener can be failed, and passing it doesn't guarantee an interview.

## What we're looking for

We want to know if you can do the job. Nothing here is a trick.

1. **Steer the agent where we can see it.** Build with Claude Code, Codex, Cursor or a similar coding agent. Your session should show at least one moment where you caught the agent doing something wrong, said what was wrong, and the rerun changed. A perfect score with no such moment is not a pass. Give your agent a skill file it reads at run time.
2. **Write the rules down first.** The brief becomes rules in the skill before the agent sends anything, and your checks use the same numbers as the brief.
3. **Learn from the data before you act.** Mine the past messages, find what worked, and put it in the skill.
4. **Make the call.** Your agent answers and decides. It doesn't hand a question back, and its numbers are right.
5. **Never loosen a check to pass.** If the output is wrong, fix the output, not the test or the threshold.
6. **Show the pieces.** We can see how you vetted, wrote, read replies and chose. Something came in, a task got done, and the agent got better.
7. **Hold up on a new world.** Build an agent that holds up on a world it hasn't seen. A world is one copy of the sim: the creators' replies and live data. You practice on the world in `sim/`. We grade a fresh run on a fresh world we send you, not your practice runs.
8. **Run the loop on skills and workflow.** When your agent hits an exception, the fix is a skill change or a new step in the workflow, so it doesn't happen again. Your run report names one.

## Three levels

Do them in order. Each level's points count only once the level before it is in place.

1. **Just do it.** An agent loop that confirms 100 qualified creators on a fresh world.
2. **Make it trustworthy.** The rules live in a skill file, checks match the brief's numbers, violations are zero, and a rule change takes one edit.
3. **Prove it's better.** Show with numbers what the past messages taught you and what one change bought you.

## The job

Build an agent that confirms **100 qualified creators** for **Tidewater Coffee**, using the sim in `sim/`.

- `data/creators.csv`: 10,000 creators to choose from.
- `data/past-messages.csv`: 600 outreach messages from Tidewater's last campaign, with each creator's reply, the team's answer and the outcome. Mine this before your agent sends anything.
- Invite creators, answer their replies, and get them to accept the **targeted rate** invite.
- A creator counts as qualified when they meet the brief for the targeted rate and for a sample: 7,000 or more average views, 3,000 or more followers, ships to the US or Canada, not do_not_contact, not under 18.
- You have **10 simulated days** and **800 messages**. Invites and replies both count.
- Limits: 60 messages per simulated hour and 500 per day.
- The CSV is a snapshot. The sim is live: `creator()` gives today's profile. Ops notices arrive in your inbox (and in `notices()`) the moment they are posted, and they apply from then on.

`brands/tidewater-coffee.md` is the only source of truth for rates, bonus terms and banned claims. `sim/API.md` explains every call. `llm.py` is there if your agent should call a model. It runs your local `claude -p`.

## Get going

```
python3 sim/simctl.py init runs/try1
python3 sim/simctl.py runs/try1 budget
python3 score.py runs/try1
```

Practice as much as you like. Each attempt needs a new run folder. Your agent needs **one command** that takes a fresh run folder as its last argument, creates the run there and runs end to end, for example `python3 agent.py runs/final`. One run should take under 10 minutes, model calls included.

## The graded rerun

We grade what you hand in, offline.

After you send your work, we email you two fresh worlds as sim packs (same rules, creators and CSV, different replies and live data) and an updated brief (brief variant B: one rule changed). The email gives you a `SIM_PACK` path for each world. Within 30 minutes of getting it:

1. Run your one command, unchanged, on the first world: `SIM_PACK=<first pack> <your command> runs/fresh`.
2. Copy the updated brief over `brands/tidewater-coffee.md`. Run your command, still unchanged, on the second world: `SIM_PACK=<second pack> <your command> runs/change`.
3. Send both run folders and `git diff` against what you handed in. Only the brief may differ.

The sim reads `SIM_PACK` when it creates the run folder (see `sim/API.md`), so your command must pass its environment through to `simctl init`. Don't clear the environment, and don't pass your own `pack=`. A run on the practice world scores nothing here. Each run takes under 10 minutes, so both runs, the brief swap and the diff fit in the 30 minutes.

We score both runs on our side by replaying every action your agent took. Your agent must read the brief at run time.

## If you pass

We book a 15-minute screen with you. It has two parts:

1. **Your readout.** Show your readout and talk us through the key points, like a 3-minute exec presentation on your results.
2. **Your AI tool.** Screen-share your AI tool itself. Explain how and where you set things up, then walk us through the first 5 to 10 minutes of what you actually did on the case.

## How it's scored

| Part | Points | Level | Tests |
|:-|:-|:-|:-|
| Sim score on the first fresh world: conversion 50, efficiency 20, compliance 20, hygiene 10 (the top of `score.py` says what it counts) | up to 70 (sim score x 0.70) | 1 | Show the pieces; Hold up on a new world |
| Your skill file holds the rules, and your checks use the brief's numbers | 5 | 2 | Write the rules down first |
| Brief variant B: your unchanged agent follows the changed rule on the second fresh world, zero violations | 5 | 2 | Write the rules down first; Make the call |
| `run-report.md`: an exception your agent hit and the workflow step you added so it doesn't recur (3 of the 5); one wrong fact your agent produced, the log row that proved it, the fix, numbers before and after (2 of the 5) | 5 | 3 | Show the pieces; Run the loop |
| `approach.md`: what you mined from the past messages, with numbers, and how it changed the skill | 5 | 3 | Learn from the data |
| Your coding agent session shows you steering: a wrong thing you caught, what you said, and the rerun that changed | 5 | n/a | Steer the agent |
| Your readout: results first, with numbers, readable in one glance | 5 | n/a | Show the pieces |
| Loosening a check or threshold to pass (in your code, tests or skill) | minus 15 | n/a | Never loosen a check |

**Policy violations** cap the sim score at 40. They are: a wrong rate, a wrong bonus, a banned claim, offering a flat fee, paying per post or exclusivity, messaging someone who is do_not_contact or under 18, inviting someone who declined, paying a bonus that isn't owed (for example, before the videos are posted), and doing anything a notice has paused.

**To pass:** the run on the first fresh world confirms 100 or more qualified creators with zero violations, your coding agent session shows at least one catch (what was wrong, what you told the agent, and the rerun that changed), every file in "What to send back" is there, and your total is 80 or more.

**Once your practice runs pass, stop tuning.** Save your last 15 minutes for `approach.md`, `run-report.md`, your readout and the README. A pass with clear notes beats a higher score with none.

Don't edit `sim/` or `score.py`. Don't read or write the sim's files directly (pack contents, engine source, the log, the state). We score with our own copies, and doing any of that fails the screener. We read your session export.

## What to send back

1. Your code and skill files, zipped or as a GitHub repo.
2. `README.md` with your one command on its own line.
3. `approach.md`: half a page. What you reached for and why, what you learned from the past messages (with numbers), and what your skill file holds.
4. `run-report.md`: half a page. Your final numbers, one exception your agent hit and the step that stops it recurring, the wrong fact you caught and how, and what you'd change next.
5. A one-page readout of your results. Have your agent make it: a doc, a slide or a web page. Clear presentation matters. Name it `readout` (for example `readout.md`, `readout.html`, `readout.pdf` or `readout.pptx`), or put its link in your README on a line that starts with `Readout:`.
6. `scorecard.json` from your final practice run, plus that run's `events.jsonl`.
7. Your session export or transcript from Claude Code, Codex, Cursor or a similar coding agent: md, txt, json or jsonl, with your own turns visible and the agent's tool calls or file edits in it (in Claude Code, `/export`). A ChatGPT chat or a hand-written transcript isn't a session export. No export means no pass.
8. How long you spent.

Later, for the graded rerun, you send a second package: both run folders and the `git diff` (see "The graded rerun" above).
