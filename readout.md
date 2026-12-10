# Tidewater Coffee outreach: results readout

## Result: 153 qualified creators confirmed, 0 violations, score 100/100

| Metric | Result | Target / limit |
|:-|:-|:-|
| **Confirmed qualified creators** | **153** | 100 |
| **Policy violations** | **0** | 0 |
| **Sim score** | **100.0** (conversion 50, efficiency 20, compliance 20, hygiene 10) | pass |
| Messages used | 724 (577 invites + 147 replies) | 800 budget |
| Messages per confirmed | 4.73 ($0.19 each) | — |
| Hygiene: duplicates, early follow-ups, rate-limit hits | 0 / 0 / 0 | 0 |
| Runtime (10 simulated days) | ~5 seconds, 1 LLM call | < 10 minutes |

*Final practice run `runs/try2`. try1 gave the same score and counts.*

## Why it worked: three lessons from 600 past messages

| Lesson | Past data | What the agent does |
|:-|:-|:-|
| Personalize, include the bonus, match the language | 15.0% accept with all three vs 0% with none (old average 9.2%) | Every invite: first name, rate, full bonus terms, free sample, one filming idea, in the creator's language |
| Answer with the fact, not a pleasantry | 78.8% vs 29.4% accept | Fixed answer blocks for 8 question types, built from brief values |
| Old answers broke today's rules | 6 of 88 (health claims approved, flat fees left open) | Fees, claims, exclusivity and competitor asks always declined; checked before every send |

**Effect:** acceptance went from 9.2% of invites (past campaign) to **26.5%** (153/577).

## Built to hold up on a new world and a new brief

- **Brief values.** Every rate, threshold, country, bonus term and banned claim is read from the brief at run
  time. Brief Variant B needs zero code changes.
- **Live checks.** Every creator's live profile and every ops notice are checked before each send. Example: the
  Canada invite pause was parsed to "new invites, Canada".
- **Escalation.** The agent decides whatever the brief settles. Legal and paid asks go to Marcus, shipping to
  Priya, creators over 250K followers to Tomas, health reactions and minors to Nora.

## Caught and fixed

A rate question ("Before I accept, what rate would I get?") got a vague nudge in try1, for 4 creators. After
the skill and workflow fix, try2 answered all 4 with "17% on every sale".

## Next

1. Re-authenticate the `claude` CLI so the LLM fallback works (its token expired).
2. Learn the acceptance rate during the run, to trim about 50 surplus invites.
