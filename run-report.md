# Run report

## Final numbers (practice world)

| | try1 | try2 (final) |
|:-|:-|:-|
| Sim score | **100.0** | **100.0** |
| Confirmed qualified (target 100) | 153 | 153 |
| Violations | 0 | 0 |
| Messages (invites + thread) | 724 (577 + 147) of 800 | 724 (577 + 147) |
| Messages per confirmed / cost | 4.73 / $28.96 | 4.73 / $28.96 |
| Duplicate invites, early or spam follow-ups, rate-limit hits | 0 / 0 / 0 / 0 | 0 / 0 / 0 / 0 |
| Log untampered and matches state | yes | yes |
| Wall time / LLM calls | 5.6 s / 1 | 4.3 s / 1 |

The ops notice "Invite pause: Canada" (day 5, hour 120) parsed to `{actions: [invites], countries: [CA]}`.
Inviting had already stopped by then, so nothing was blocked.

## Exception the agent hit, and the workflow step that stops it recurring

- **Exception.** Before try1 I replayed all 44 distinct past creator replies through the agent's classifier.
  "Accepted! Can't wait to try the Cold Brew Sampler." tagged as a sample question: the substring `sample`
  matched the product name "Sampler". Live, every happy accept that names the product would have earned an
  unneeded sample answer. That costs budget, and the sim judges answers against `meta.answers`.
- **Workflow step added (`agent.py` classify).** The brief's `{{hero_product}}` name is stripped from a reply
  before any pattern runs. That's brief-driven, so it holds for any product name.
- **Skill fix.** The `sample_q` pattern is now whole-word `\bsamples?\b`.
- **Result.** In both runs, 0 plain accepts got a sample answer. All 49 `sample_q` replies went to real sample
  questions ("when does it ship", "Is a sample included?").

## Wrong fact caught: a rate question answered as "other"

- **Proof.** `runs/try1/agent_log.jsonl`, rows 289–290 (creator CR02967). Inbound
  `"Before I accept, what rate would I get?"` was tagged `["accept"]`. The reply went out with
  `meta.answers: "other"` and the text "Hi Claire! Idea: … Just accept the invite…". So the agent told the sim
  the creator had asked nothing specific, and it dodged the rate.
- **Cause.** The word "accept" matched the accept pattern, no rate pattern covered "what rate", and the LLM
  fallback only ran when *no* tag matched.
- **Scale.** 4 creators got that reply. One of them (CR11883) answered "No thanks."
- **Fix.**
  - Skill: added rate patterns ("what rate", "which rate", "rate would I"…).
  - Skill rule: an `accept` match in a plain message counts for nothing. Only an `invite_accepted` event means
    accepted.
  - New workflow step: any message with `?` or `¿` and no matching question type goes to the LLM tagger, and
    is logged as `unmatched_question` if the LLM is unavailable.
- **Before → after (try1 → try2).** Replies tagged `other`: 4 → 0. `rate_q` replies: 17 → 21. Same row in try2:
  `answers: "rate_q", rate: 17`, "Your commission is 17% on every sale." Confirmed stayed at 153. This fixed the
  answer quality, not the score.

## What I'd change next

1. **Restore the LLM fallback.** Its only call (`safe_wording:es` in try1, `runs/try1/llm_calls.jsonl`) failed
   with `401 OAuth access token has expired`. The agent fell back to quoted English safe wording, as designed.
   But the fallback was never actually exercised: re-authenticate `claude`. Then add a preflight LLM ping that
   logs availability at run start.
2. **Learn the acceptance rate during the run.** The projection assumed the historical 15%; the run achieved
   about 26.5% (153/577). That over-invited by about 50 creators. I deliberately left it alone as margin for
   unseen worlds; it would be the first efficiency change.
3. **Remove repeated wording.** When a reply asks about both exclusivity and competitors, the answer contains two
   near-identical sentences. Use one combined decline block.
4. **Exercise the notice path.** Test notice handling while invites are still going out (the practice notice
   came after the invite phase).
