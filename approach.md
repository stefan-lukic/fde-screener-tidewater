# Approach

**What I reached for and why.** A deterministic agent loop (`agent.py`) driven by a runtime skill file
(`skills/tidewater-outreach.md`) and the brief (`brands/tidewater-coffee.md`). Both are read when the agent
runs.

- **Brief values.** Every value comes from the brief and is substituted into the skill's `{{placeholders}}`:
  rates, the 7,000-view targeted threshold, the 3,000-follower sample minimum, ship countries, bonus terms,
  banned claims and the hook seconds. If any of them fails to parse, the agent sends nothing. So Brief Variant B
  needs zero code changes.
- **No model calls for standard work.** Templates and pattern rules handle invites and the eight standard
  question types. `llm.py` is only a capped fallback for the rare reply or notice no rule covers. Result: a full
  run takes about 5 seconds, and the same input gives the same output.
- **The safety net.** A self-check before every send re-checks rate, bonus, banned claims, stance/text agreement
  and hygiene. If it fails, the message is not sent; the agent logs `blocked:<reason>`.

**What the past messages taught us** (600 rows, `analysis/mine_past_messages.py`):

- **Baseline.** Reply rate 14.7% (88/600); acceptance 9.2% of invites, 62.5% of replies.
- **What converts.**
  - First name vs "Hi there": 11.7% vs 5.5%.
  - Bonus terms stated in the invite: 11.6% vs 6.8%.
  - Creator's own language: 9.9% vs 1.8%.
  - All three together on 17% invites: **15.0%** (17/113). With none of them: 0/10.
- **What doesn't.** A niche compliment slightly hurt (7.8% vs 10.5%). A filming idea had no effect (9.1% vs
  9.2%), but the brief requires one.
- **What creators ask.** Sample 21, decline 13, rate 11, bonus 11, claim 9, flat fee 6, competitor 5, exclusivity
  4 (of 88 replies).
- **Answer quality.** Vague answers ("Thanks for asking!") converted 29.4% (5/17). Specific answers converted
  78.8% (26/33). On bonus questions: vague 1/5, specific 6/6.
- **Six past team answers would be violations today.** 3 approved health claims ("Sounds fun, go for it!") and 3
  left flat-fee asks open.
- **Budget math.** At 9.2%, 100 accepts would need about 1,091 invites, which is over the 800-message budget. The
  message format had to change.

**How that changed the skill.**

- **Every invite** uses the live first name, the targeted rate, the full bonus terms, "free sample ships when you
  accept" (pre-empting the #1 question), and one filming idea. It's written in the creator's language (5
  templates). There is no compliment and no "about us" paragraph.
- **Every question** gets the actual fact from a fixed answer block, never a vague reply.
- **Stance rules** are quoted from `sim/API.md`. Fee, exclusivity, claim and competitor asks always get
  `stance: "decline"`. The text uses refusal wording: the brief allows creators to post competitors, and we
  decline to restrict them. It never uses agreement words, which a check enforces.
- **Shortlist order** puts best-converting niches first (lifestyle, fitness, coffee & drinks, students), then
  creators with a 10% view margin over the threshold.

**What the skill file holds.**

1. Placeholder map to the brief
2. Live qualification gate
3. Notice parsing into pauses (format learned from a probe run)
4. Pacing and invite stop rules
5. Invite templates and filming ideas
6. Reply tags, stance rules and answer blocks
7. Escalate-or-decide table (Marcus, Priya, Tomas, Nora)
8. Mined evidence
9. Pre-send self-check
10. A JSON config block (pacing knobs, niche tiers, reply patterns, agreement words) that GOPS can edit without
    code changes
