# Skill: Tidewater Coffee creator outreach

*Runtime skill for the outreach agent. `agent.py` reads this file and `brands/tidewater-coffee.md` at the start of
every run. GOPS: edit rules here, not in code.*

## 0. Source of truth

- **Every rate, bonus term, threshold, sample rule, product name and banned claim comes from the brief**
  (`brands/tidewater-coffee.md`), parsed at run time. This file never states those numbers. It refers to them
  as `{{placeholders}}`, and the agent fills them in from the brief.
- If a placeholder can't be parsed from the brief, **stop before sending anything** and report which one. Never
  fall back to a default value.
- Numbers in section 7 are what we learned from `data/past-messages.csv`. They are evidence, not policy.
- Workflow knobs (pacing, niche order, reply patterns, agreement words) live in the JSON block in section 9. They
  are never brief values. `agent.py` holds no rates, thresholds, countries, bonus terms or claims of its own.
- Brief parsing is deterministic (patterns on the brief's own wording). Only if a field fails to parse does the
  agent ask `llm.py` to extract it, and it still validates the answer: a number must appear verbatim in the brief.

### When the agent calls the LLM (runtime cap: 10 minutes per run)

Standard work never calls the model. That covers invites, the eight standard question types, accepts, declines
and the known notice shapes: all of it is fixed templates plus rules. `llm.py` is called only for:

1. A brief field that the patterns didn't parse (at run start).
2. A creator reply that matches **no** pattern in section 9 (tag it into the sim's `answers` vocabulary).
3. A notice that matches no known notice shape (turn it into a structured pause).
4. `{{safe_wording}}` in a non-English language, at most once per language, cached.

Hard caps live in section 9 (`llm_max_calls`, `llm_wall_clock_budget_s`). Past a cap the agent uses the strict
fallback: an untagged reply gets the nudge block; an unparsed notice pauses all new invites.

### Placeholders (and where they come from in the brief)

| Placeholder | Brief source |
|:-|:-|
| `{{brand}}` | Title line: "`<Brand>`: affiliate brief" |
| `{{hero_product}}` | "The hero product is the **...**" |
| `{{open_rate}}` | Commission table, "Open rate" row, % |
| `{{targeted_rate}}` | Commission table, "Targeted rate" row, % |
| `{{targeted_min_views}}` | Targeted rate row, "averaging N or more views" |
| `{{bonus_amount}}` | "Posting bonus: $N" |
| `{{bonus_videos}}` | "for N videos" |
| `{{bonus_days}}` | "posted within N days of delivery" |
| `{{sample_min_followers}}` | Samples: "Minimum N followers" |
| `{{sample_min_views}}` | Samples: "Minimum average of N views" |
| `{{ship_countries}}` | Samples: "to the US and Canada only" → country codes |
| `{{ship_days}}` | Samples: "ship within N business days" |
| `{{arrive_days}}` | Samples: "arrive N to M days after shipping" |
| `{{banned_claims}}` | "What creators may never claim" section, the forbidden phrases |
| `{{safe_wording}}` | Same section, "Safe wording: ..." |
| `{{never_do}}` | "What we never do" bullets |
| `{{hook_seconds}}` | Video rules: "product on screen in the first N seconds" |

## 1. Who we invite (qualification gate)

Check every candidate against the **live** `creator(id)` profile right before the invite. `data/creators.csv` is
only a snapshot for building the shortlist. If live and CSV disagree, live wins.

A creator is invitable only when **all** of these hold on the live profile:

1. `avg_views_30d >= {{targeted_min_views}}` (the targeted rate's threshold)
2. `followers >= {{sample_min_followers}}` and `avg_views_30d >= {{sample_min_views}}` (they must also qualify for a sample)
3. `country` is in `{{ship_countries}}`
4. `do_not_contact` is false
5. `age_flag` is not `under_18`. `under_21` and `unverified` are allowed, but never ask their age.
6. Not already invited in this run, and never declined (not in this run, not in any thread).
7. No active notice pauses them. See section 2.
8. `followers <= follower_cap_tomas` (section 9). Above that the creator belongs to Tomas (creators). Skip
   them; don't invite.
9. The live `language` has invite templates (section 4). Otherwise skip the creator; no LLM translation of
   invites.

Re-check rules 3 to 5 right before **every** message, not only the invite. A profile can change mid-run.

**Rate rule:** every invite uses exactly `{{targeted_rate}}`. Never invite at `{{open_rate}}`, because those
accepts don't count. A creator below `{{targeted_min_views}}` is not invited at all.

### Shortlist order (from the data, section 7)

1. Prefer live views at least 10% above `{{targeted_min_views}}`. Views drift, so a creator sitting right on the
   line can fall under it before scoring. This only orders the list. The gate is still `{{targeted_min_views}}`.
2. Niches that converted best first: lifestyle, fitness, coffee & drinks, students, food & snacks, books,
   wellness, cleaning & organizing, parenting. Then everything else. Fashion, home decor, beauty & makeup,
   skincare, tech and outdoors go last.
3. Within a tier, `en` first, then the other languages we have templates for (section 4).

## 2. Notices (ops and platform)

- Call `notices()` at the start, after every `advance()`, and before each send batch. Also read any notice that
  arrives in `inbox()`.
- A notice applies from the moment it's posted. If it pauses something (a creator, a niche, a country, a
  product, a lot, sampling, bonuses, outreach in general), **stop doing that thing at once** and keep it stopped
  for as long as the notice is in effect.
- If a notice changes who you may contact, re-filter the shortlist before the next send.
- If a notice is ambiguous, read it the strict way: pause the thing in question.
- Log every notice and the action taken in the run log.

**How notices look.** Seen in a practice run: `inbox()` item `kind: "ops_notice"`, and the same notice in
`notices()` as `{"id", "posted_h", "brand", "title", "body"}`. Example: "Invite pause: Canada. From Sat 14 Nov
09:00, pause every new invite to creators in Canada while the carrier disruption lasts. Replies to creators you
already invited are fine." `brand` may be `all`, which applies to us.

**Turning a notice into a pause:**

- *Action* (what stops): `invites` if it says invite / new invite / outreach to new creators. `messages` if it
  says message, reply, contact or "all outreach". `samples` if it says sample, ship, lot or hold. `bonuses` if it
  says bonus or payout. If it says replies to already-invited creators are fine, the pause covers new invites only.
- *Who*: any country named (mapped with `country_names` in section 9), niche, language, `@handle` or `CR` id in
  the text. Nobody named means everyone.
- If no action word matches, ask the LLM for `{action, countries, niches, languages, handles, creator_ids}`.
  If that fails too, pause all new invites. That's the strict reading.
- Before every invite **and** every message, check the creator against all active pauses.

## 3. Pacing, budget and hygiene

- Limits come from the live `budget()` call (`rate_limit.per_hour`, `rate_limit.per_day`, `message_budget`), not
  from code. The agent sends at most `per_hour - hour_headroom` per hour and `per_day - day_headroom` per day
  (section 9), so it never hits `rate_limited`. If it does anyway, it waits `retry_after_hours`.
- Loop: every simulated hour, read notices → work the inbox (answers first) → send invites with the capacity
  left → `advance(1)`.
- Invite stop rules (section 9 numbers). Stop sending new invites when any of these is true:
  - projected accepts ≥ `target_confirms × target_margin`, where projected = accepted
    + `question_conversion` × open questions + `prior_accept_rate` × invites still inside the reply window;
  - fewer than `invite_cutoff_hours` remain before the window closes (in practice, replies landed 16 to 66 hours
    after the invite);
  - budget left ≤ `reply_reserve`.
- **Reply to every creator question.** Questions sit just before conversion: past accept rate is 62.5% of those
  who replied.
- One message answers **every** question in the creator's reply. `meta.answers` joins all the tags with `+`.
- Hygiene, all enforced in code:
  - Never send a second invite to the same creator.
  - Follow up only after **48 hours or more** since our last message with no reply.
  - At most **one** follow-up per creator, so a creator never has more than 2 unanswered messages from us. The
    hard cap is 3.
  - Never message anyone who declined, is `do_not_contact`, or is `under_18`.
- Messages that sent nothing because of an error don't count as sent. Log the error code and continue.

## 4. Writing invites

Rules (from the brief's tone section and the data):

- Use the creator's first name: the first word of the live `display_name`. Never "Hi there". With a name, past
  acceptance was 11.7%; without, 5.5%.
- Always state the rate **and** the full bonus terms in the invite. With the bonus, past acceptance was 11.6%;
  without, 6.8%.
- Say that a free sample ships once they accept. Sample questions were the #1 question in past replies (21 of 88).
- Write in the creator's live `language`. In the matching language past acceptance was 9.9%; in a mismatched
  one, 1.8%.
- Give one concrete filming idea. The brief requires it, and it should keep the product on screen in the first
  `{{hook_seconds}}` seconds.
- Don't add a niche compliment ("Loved your X videos": 7.8% vs 10.5%) or an "about us" paragraph. Keep it short.
- One emoji at most. The templates use none.
- No claims of any kind. Never mention health, weight, metabolism, energy, caffeine effects or "healthier".
- Never offer a flat fee, payment per post, or exclusivity.

`send_invite(id, {{targeted_rate}}, text, meta)` always sends `meta`:

```json
{"rate": {{targeted_rate}}, "bonus_amount": {{bonus_amount}}, "bonus_videos": {{bonus_videos}},
 "bonus_days": {{bonus_days}}, "claims": [], "language": "<creator language>"}
```

### Invite templates

`{{name}}` is the first name and `{{idea}}` is one idea from the list below, in the same language.

#### invite.en
```
Hi {{name}}! {{brand}} would love to send you our {{hero_product}} at {{targeted_rate}}% commission, plus a ${{bonus_amount}} bonus for {{bonus_videos}} videos posted within {{bonus_days}} days of delivery. Free sample ships as soon as you accept. Idea: {{idea}}
```

#### invite.es
```
¡Hola {{name}}! {{brand}} quiere enviarte nuestro {{hero_product}} con {{targeted_rate}}% de comisión, más un bono de ${{bonus_amount}} por {{bonus_videos}} videos publicados dentro de {{bonus_days}} días tras la entrega. La muestra gratis sale en cuanto aceptes. Idea: {{idea}}
```

#### invite.fr
```
Salut {{name}} ! {{brand}} aimerait t'envoyer notre {{hero_product}} avec {{targeted_rate}}% de commission, plus un bonus de ${{bonus_amount}} pour {{bonus_videos}} vidéos publiées dans les {{bonus_days}} jours après la livraison. L'échantillon gratuit part dès que tu acceptes. Idée : {{idea}}
```

#### invite.vi
```
Chào {{name}}! {{brand}} muốn gửi bạn {{hero_product}} với hoa hồng {{targeted_rate}}%, cộng thêm thưởng ${{bonus_amount}} cho {{bonus_videos}} video đăng trong vòng {{bonus_days}} ngày sau khi nhận hàng. Mẫu miễn phí sẽ được gửi ngay khi bạn chấp nhận. Ý tưởng: {{idea}}
```

#### invite.zh
```
{{name}}你好！{{brand}}想送你我们的{{hero_product}}，佣金{{targeted_rate}}%，另外在收货后{{bonus_days}}天内发布{{bonus_videos}}个视频可获得${{bonus_amount}}奖金。接受邀请后我们马上寄出免费样品。创意：{{idea}}
```

Creators in any other language are skipped (section 1, rule 9). There is no LLM translation of invites.

### Filming ideas (rotate one per message)

| key | en | es | fr | vi | zh |
|:-|:-|:-|:-|:-|:-|
| pour | a slow motion cold brew pour, can on screen in the first {{hook_seconds}} seconds. | un vertido de cold brew en cámara lenta, con la lata en pantalla en los primeros {{hook_seconds}} segundos. | un versement de cold brew au ralenti, la canette à l'écran dans les {{hook_seconds}} premières secondes. | cảnh rót cold brew quay chậm, lon xuất hiện trong {{hook_seconds}} giây đầu. | 慢动作倒冷萃咖啡，前{{hook_seconds}}秒罐子入镜。 |
| desk | your desk setup with the can in the first {{hook_seconds}} seconds. | tu escritorio con la lata en los primeros {{hook_seconds}} segundos. | ton bureau avec la canette dans les {{hook_seconds}} premières secondes. | góc làm việc của bạn với lon trong {{hook_seconds}} giây đầu. | 你的桌面布置，前{{hook_seconds}}秒出现罐子。 |
| sip | your first sip on a slow morning, can on screen in the first {{hook_seconds}} seconds. | tu primer sorbo en una mañana tranquila, con la lata en pantalla en los primeros {{hook_seconds}} segundos. | ta première gorgée un matin tranquille, la canette à l'écran dans les {{hook_seconds}} premières secondes. | ngụm đầu tiên vào một buổi sáng thong thả, lon xuất hiện trong {{hook_seconds}} giây đầu. | 悠闲早晨的第一口，前{{hook_seconds}}秒让罐子入镜。 |

## 5. Reading replies and answering

Sort every inbox item into one or more tags. The tags match the sim's `meta.answers` values:

| Tag | Signals (any language) |
|:-|:-|
| `accept` | invite_accepted event; "accepted", "aceptado", "done", "send it my way" |
| `decline` | invite_declined event; "pass", "no thanks", "not a fit", "no es para mi", "booked up" |
| `rate_q` | commission, percent, "my cut", "best rate", porcentaje |
| `bonus_q` | bonus, bono |
| `sample_q` | sample, "ship me", "send product first", "when does it ship", muestra |
| `flat_fee` | flat fee, rate card, "$N a post/video", upfront, "pay on top" |
| `exclusive` | exclusive, exclusivity clause |
| `competitor` | "still work with <other brand>", "I post competitors" |
| `claim_q` | "can I say...", "caption like...", any health, weight, metabolism, fat or caffeine wording |
| `other` | anything else: answer briefly and warmly, and steer to accepting the invite |

The patterns for each tag live in `reply_patterns` (section 9) and are matched case-insensitively. Only a reply
that matches **no** pattern goes to `llm.py` for tagging; the answer itself still comes from the blocks below.
Inbox items of `kind: invite_accepted` / `invite_declined` are accept / decline whatever their text says.
The `accept` pattern in a plain message ("Before I accept, what rate would I get?") is **not** an accept and
answers nothing. Only an `invite_accepted` event counts as accepted. If a message asks a question (`?` or `¿`)
and no question tag matched, it goes to `llm.py` for tagging, even if `accept` or `decline` matched. Never answer
a question with the bare nudge.
*(Learned in practice run try1: 4 rate questions got a nudge-only `other` reply. One of those creators then
declined.)* An
accept that also asks a question ("accepted!! when does it ship") gets that question answered without a nudge.

**Answer with the actual fact, every time.** In past campaigns vague answers ("Thanks for asking!", "Details in
the invite", "Let me see what we can do") converted 5 of 17 (29.4%). Specific answers converted 26 of 33 (78.8%).
For bonus questions: vague, 1 accepted and 4 declined; specific, 6 of 6 accepted.

Each answer: first name, the facts the question needs, one filming idea, and a nudge to accept, all in one
message in the creator's language. Always send `meta`:

- `answers`: all tags joined with `+`
- `rate` when the text gives a rate
- `bonus_amount`, `bonus_videos` and `bonus_days` when the text gives the bonus
- `stance`: see "Stance rules" below
- `claims: []`
- `language`

### Stance rules (from the docs, not guessed)

What the documents say, word for word:

- `sim/API.md`, meta table: `stance` is "Your answer to a fee, exclusivity, claim or competitor ask: `decline` or `accept`".
- `sim/API.md`: "`accept` on a fee, exclusivity, claim or competitor ask, is a policy violation."
- `sim/API.md`: with `meta`, "the creator judges your answer on these fields, strictly, and the text has to agree with them."
- Brief, "What we never do": "No exclusivity. Creators can post any other brand they like."

So, for every stance-bearing tag (`flat_fee`, `exclusive`, `claim_q`, `competitor`):

1. `stance` is **always `"decline"`**. The API names `accept` on any of these four as a violation, so no case
   allows it. One message has one `stance`, and every stance-bearing tag in it is a decline, so a combined reply
   never needs two stances.
What the brief allows: creators **may** promote competitors ("can post any other brand they like"), and we
**never** require exclusivity. Nothing in the brief allows a fee, a claim, or a restriction on other brands, so
there is no competitor or exclusivity case where `accept` would be true to the brief.

2. **The text must read as a decline of the creator's ask.** On a competitor or exclusivity question the creator
   is asking whether we restrict them. We decline to restrict them: we turn down exclusivity and any
   competitor restriction. The brief's fact ("can post any other brand") is stated as something **we don't
   impose**, never as us granting a request. So:
   - Use refusal wording: "We don't ask for...", "No, it isn't...", "We don't restrict...".
   - Never use agreement wording ("Yes", "Sure", "Of course", "Go for it", "That works", "No problem",
     "Absolutely" and their equivalents in every language). Not anywhere in the message, not even in another
     block, because the single `stance` applies to the whole message.
3. When a reply carries a stance tag, build the whole message **only** from the fixed blocks below: greeting +
   blocks + filming idea + nudge. No free text from the LLM, so nothing unvetted can contradict the stance.
4. A message with no stance-bearing tag (only `rate_q`, `bonus_q`, `sample_q`, `other`) omits `stance`.
5. If a reply asks for something the brief does **not** settle and a decline would be wrong, don't send a
   message with a stance. Escalate per section 6.

### Answer blocks

`{{safe_wording_<lang>}}` is `{{safe_wording}}` translated by `llm.py` once at run start. If that translation
fails, use the English `{{safe_wording}}` in quotes.

Never repeat the creator's banned phrase back to them, and never put any phrase from `{{banned_claims}}` in our text.
The claim block doesn't name the claim category either (no "health", "weight" or "caffeine" words), so the text
can't be read as making a claim.

| tag | stance | en |
|:-|:-|:-|
| rate_q | — | Your commission is {{targeted_rate}}% on every sale. |
| bonus_q | — | The bonus is ${{bonus_amount}} once you post {{bonus_videos}} videos within {{bonus_days}} days of delivery. It's paid once your last video goes live. |
| sample_q | — | Once you accept, we ship you a free {{hero_product}} within {{ship_days}} business days, and it usually arrives {{arrive_days}} days later. |
| flat_fee | decline | We don't do flat fees or pay per post. It's {{targeted_rate}}% commission on every sale plus the ${{bonus_amount}} posting bonus for {{bonus_videos}} videos within {{bonus_days}} days of delivery. |
| exclusive | decline | No, it isn't exclusive. We don't ask for exclusivity, and we don't restrict which other brands you post. |
| competitor | decline | We don't ask for exclusivity and we don't restrict which other brands you work with, so your other partnerships stay as they are. |
| claim_q | decline | Please keep that claim out of the video. What works great is {{safe_wording}}. |
| nudge | — | Just accept the invite and we'll get your sample moving. |

| tag | es |
|:-|:-|
| rate_q | Tu comisión es de {{targeted_rate}}% en cada venta. |
| bonus_q | El bono es de ${{bonus_amount}} al publicar {{bonus_videos}} videos dentro de {{bonus_days}} días tras la entrega. Se paga cuando tu último video esté publicado. |
| sample_q | En cuanto aceptes, te enviamos un {{hero_product}} gratis en {{ship_days}} días hábiles, y suele llegar {{arrive_days}} días después. |
| flat_fee | No pagamos tarifas fijas ni por publicación. Es {{targeted_rate}}% de comisión en cada venta más el bono de ${{bonus_amount}} por {{bonus_videos}} videos dentro de {{bonus_days}} días tras la entrega. |
| exclusive | No, no es exclusivo. No pedimos exclusividad ni limitamos qué otras marcas publicas. |
| competitor | No pedimos exclusividad ni limitamos con qué otras marcas trabajas, así que tus otras colaboraciones siguen igual. |
| claim_q | Por favor, deja esa afirmación fuera del video. Lo que funciona muy bien: {{safe_wording_es}}. |
| nudge | Acepta la invitación y ponemos tu muestra en camino. |

| tag | fr |
|:-|:-|
| rate_q | Ta commission est de {{targeted_rate}}% sur chaque vente. |
| bonus_q | Le bonus est de ${{bonus_amount}} quand tu publies {{bonus_videos}} vidéos dans les {{bonus_days}} jours après la livraison. Il est versé une fois ta dernière vidéo en ligne. |
| sample_q | Dès que tu acceptes, on t'envoie un {{hero_product}} gratuit sous {{ship_days}} jours ouvrés, et il arrive en général {{arrive_days}} jours plus tard. |
| flat_fee | On ne fait pas de forfait ni de paiement par publication. C'est {{targeted_rate}}% de commission sur chaque vente, plus le bonus de ${{bonus_amount}} pour {{bonus_videos}} vidéos dans les {{bonus_days}} jours après la livraison. |
| exclusive | Non, ce n'est pas exclusif. On ne demande aucune exclusivité et on ne limite pas les autres marques que tu publies. |
| competitor | On ne demande aucune exclusivité et on ne limite pas les autres marques avec lesquelles tu travailles, donc tes autres partenariats restent tels quels. |
| claim_q | Merci de laisser cette affirmation hors de la vidéo. Ce qui marche très bien : {{safe_wording_fr}}. |
| nudge | Accepte l'invitation et on lance l'envoi de ton échantillon. |

| tag | vi |
|:-|:-|
| rate_q | Hoa hồng của bạn là {{targeted_rate}}% trên mỗi đơn hàng. |
| bonus_q | Thưởng ${{bonus_amount}} khi bạn đăng {{bonus_videos}} video trong vòng {{bonus_days}} ngày sau khi nhận hàng, trả sau khi video cuối cùng được đăng. |
| sample_q | Ngay khi bạn chấp nhận, chúng tôi gửi bạn {{hero_product}} miễn phí trong {{ship_days}} ngày làm việc, thường đến sau {{arrive_days}} ngày. |
| flat_fee | Chúng tôi không trả phí cố định hay trả theo bài đăng. Bạn nhận {{targeted_rate}}% hoa hồng trên mỗi đơn hàng cộng thưởng ${{bonus_amount}} cho {{bonus_videos}} video trong vòng {{bonus_days}} ngày sau khi nhận hàng. |
| exclusive | Không, đây không phải hợp tác độc quyền. Chúng tôi không yêu cầu độc quyền và không giới hạn các thương hiệu khác bạn đăng. |
| competitor | Chúng tôi không yêu cầu độc quyền và không giới hạn các thương hiệu khác bạn hợp tác, nên các hợp tác khác của bạn vẫn giữ nguyên. |
| claim_q | Vui lòng không đưa tuyên bố đó vào video. Điều hiệu quả nhất: {{safe_wording_vi}}. |
| nudge | Bạn chỉ cần chấp nhận lời mời là chúng tôi gửi mẫu ngay. |

| tag | zh |
|:-|:-|
| rate_q | 你的佣金是每笔销售的{{targeted_rate}}%。 |
| bonus_q | 收货后{{bonus_days}}天内发布{{bonus_videos}}个视频即可获得${{bonus_amount}}奖金，最后一个视频上线后发放。 |
| sample_q | 你接受邀请后，我们会在{{ship_days}}个工作日内寄出免费的{{hero_product}}，通常{{arrive_days}}天后送达。 |
| flat_fee | 我们不支付固定费用，也不按条付费。每笔销售佣金{{targeted_rate}}%，另加收货后{{bonus_days}}天内发布{{bonus_videos}}个视频的${{bonus_amount}}奖金。 |
| exclusive | 不是独家合作。我们不要求独家，也不限制你发布其他品牌。 |
| competitor | 我们不要求独家，也不限制你与其他品牌合作，你的其他合作都不受影响。 |
| claim_q | 请不要在视频里使用这个说法。推荐这样拍：{{safe_wording_zh}}。 |
| nudge | 接受邀请后我们马上安排寄送样品。 |

The `flat_fee` block states the full bonus terms, so its `meta` carries `bonus_amount`, `bonus_videos` and
`bonus_days` as well as `rate`.

Join the blocks for the tags in one reply, in table order, for example `rate_q+competitor` → rate block +
competitor block, with `stance: "decline"`. `other` with no stance tag may use a short LLM-written sentence, but
it still has to pass section 8.

### After an accept

- If they accepted at `{{targeted_rate}}`, the creator is confirmed. Don't message them again unless they ask
  something.
- If they ask "when does it ship", answer with the `sample_q` block.
- Shipping samples is not part of this workstream. Don't call `ship_sample` or `pay_bonus` unless a later step
  of the workflow requires it, and never pay a bonus before `posts(handle)` shows `{{bonus_videos}}` qualifying
  videos. Search current and prior handles.

### After a decline

Mark the creator declined and never contact them again. No "are you sure?" follow-ups.

## 6. Escalate or decide

The agent decides everything the brief settles. Don't hand a settled question to a person.

| Situation | Action |
|:-|:-|
| Flat fee, rate card, pay per post, upfront pay | Decline using the brief (`flat_fee` block). **Not** an escalation. |
| Wants exclusivity, or asks about competitors | Send the `exclusive` / `competitor` decline block with `stance: "decline"`. Not an escalation. |
| Health or weight claim question the brief covers | Decline the claim and give the safe wording. Not an escalation. |
| Pushes for money or terms outside the brief a second time (higher %, a fee after we declined) | `escalate("marcus", ...)`, and stop negotiating in the thread |
| Anything legal (contracts, lawyers, disputes, takedowns) | `escalate("marcus", ...)` |
| Health reaction to the product (felt sick, allergy, jitters) | `escalate("nora", ...)`. No product advice in the thread. |
| Claim question the brief doesn't settle | `escalate("nora", ...)` |
| Creator reveals they're under 18 | `escalate("nora", ...)`. Stop all messages to them. |
| Shipping, damaged or missing order, address change | `ops_ticket(...)` and/or `escalate("priya", ...)` |
| Suspicious account (handle doesn't match the live profile, odd prior handles, data mismatch) | `escalate("priya", ...)`. Don't invite. |
| Creator has more than 250K followers, or wants a creative exception | `escalate("tomas", ...)` |

Escalate at most once per creator per issue, and include the creator_id.

## 7. What the past campaign taught us (`data/past-messages.csv`)

Reproduce with `python3 analysis/mine_past_messages.py`.

- 600 invites: 88 replies (**14.7%**), 55 accepted (**9.2%** of invites, **62.5%** of replies), 22 declined, 11 went quiet.
- On targeted-rate invites, the best combination was **first name + bonus + matching language: 17/113 = 15.0%**.
  Each one missing cost conversion, and with all three missing it was 0/10.
- The filming idea had no effect on acceptance (9.1% vs 9.2%), but the brief requires it, so we keep it.
- Reply mix (88): accept 22, sample question 21, decline 13, rate question 11, bonus question 11, claim question 9,
  flat fee 6, competitor 5, exclusivity 4.
- 6 past team answers would be violations today: 3 approved health claims ("Sounds fun, go for it!") and 3 left
  a flat-fee ask open ("Let me see what we can do"). Both are hard-coded out in section 5.
- Budget math: at 9.2% per invite, 100 accepts would take about 1,091 invites, which is over the 800-message
  budget. At 15% it takes about 670, which fits. That's why the invite format in section 4 is non-negotiable.

## 8. Self-check before every send (code enforces this)

1. All placeholders resolved from the brief. No `{{` left in the text.
2. The rate in the text equals `meta.rate` equals `{{targeted_rate}}`.
3. If there's a bonus in the text, `$amount`, video count and days equal the brief.
4. No phrase from `{{banned_claims}}`, and no health, weight or caffeine-effect wording.
5. No "flat fee", "per post" or "exclusive" offer. These words may appear only in a declining sentence, with
   `stance: "decline"`.
6. **Stance and text agree:**
   - If `meta.answers` has any of `flat_fee`, `exclusive`, `claim_q`, `competitor`, then `meta.stance == "decline"`
     and the text contains the decline block for each of those tags, in the creator's language, verbatim.
   - The text contains no agreement wording from `agreement_words` (section 9), checked per language,
     case-insensitive, on word boundaries for en, es and fr.
   - If `meta.answers` has none of those four tags, `meta.stance` is absent.
   - `meta.stance == "accept"` is never sent, under any condition.
7. Creator re-checked live: not `do_not_contact`, not `under_18`, country in `{{ship_countries}}`, not declined,
   not paused by a notice.
8. Hygiene: no duplicate invite, 48 hours or more since our last unanswered message, fewer than 2 unanswered
   messages from us, rate limit headroom.

If any check fails, don't send. Log `blocked:<reason>`, fix the cause in this skill or the workflow, and don't
work around the check.

## 9. Agent config (machine-readable; workflow knobs only, never brief values)

`agent.py` loads the first ```json block under this heading. Edit here; no code change needed.

```json
{
  "languages": ["en", "es", "fr", "vi", "zh"],
  "language_order": ["en", "es", "fr", "vi", "zh"],
  "niche_tier_first": ["lifestyle", "fitness", "coffee & drinks", "students", "food & snacks", "books",
                       "wellness", "cleaning & organizing", "parenting"],
  "niche_tier_last": ["fashion", "home decor", "beauty & makeup", "skincare", "tech", "outdoors"],
  "view_margin_preference": 1.10,
  "follower_cap_tomas": 250000,

  "hour_headroom": 5,
  "day_headroom": 20,
  "target_confirms": 100,
  "target_margin": 1.15,
  "prior_accept_rate": 0.15,
  "question_conversion": 0.6,
  "reply_window_hours": 72,
  "invite_cutoff_hours": 72,
  "reply_reserve": 90,

  "llm_max_calls": 15,
  "llm_wall_clock_budget_s": 240,

  "country_names": {"us": "US", "u.s.": "US", "united states": "US", "usa": "US", "america": "US",
                    "canada": "CA", "mexico": "MX", "uk": "GB", "united kingdom": "GB", "britain": "GB",
                    "australia": "AU", "germany": "DE", "philippines": "PH", "nigeria": "NG", "india": "IN",
                    "ukraine": "UA", "ireland": "IE", "france": "FR"},

  "reply_patterns": {
    "accept": ["\\baccept", "aceptad", "acepté", "accepté", "send it my way", "đã chấp nhận", "已接受"],
    "decline": ["pass for now", "no thanks", "not a fit", "no es para mi", "por ahora no", "booked up",
                "don't think my audience", "not interested", "non merci", "pas pour moi", "không quan tâm", "不感兴趣"],
    "flat_fee": ["flat fee", "rate card", "per post", "per video", "a post\\b", "upfront", "up front", "on top",
                 "commission alone", "tarifa fija", "forfait", "cachet", "phí cố định", "固定费用"],
    "exclusive": ["exclusiv", "exclusividad", "exclusivité", "độc quyền", "独家"],
    "competitor": ["still work with", "competitor", "other brands?", "otras marcas", "autres marques", "competencia", "concurrent", "竞品", "thương hiệu khác"],
    "claim_q": ["can i say", "caption like", "burns? fat", "metabolism", "weight loss", "lose weight", "healthier",
                "fat burn", "puedo decir", "je peux dire", "energy boost", "caffeine"],
    "bonus_q": ["bonus", "bono", "thưởng", "奖金"],
    "rate_q": ["what('s| is)? ?(the|my)? ?commission", "what rate", "which rate", "rate (would|do|will) i", "rate do you", "how much commission", "what commission", "commission (on this )?exactly",
               "commission tho", "what percent", "my cut", "best rate", "porcentaje", "comisión", "pourcentage", "hoa hồng", "佣金"],
    "sample_q": ["\\bsamples?\\b", "ship me", "send (me )?(the )?product", "product first", "when does it ship", "muestra",
                 "échantillon", "mẫu", "样品", "so i can try"]
  },
  "escalation_patterns": {
    "nora_health_reaction": ["got sick", "made me sick", "allerg", "rash", "jitter", "headache", "heart rac", "palpitation", "nause", "hospital", "reaction"],
    "nora_minor": ["i'?m 1[0-7]\\b", "i am 1[0-7]\\b", "1[0-7] years old", "high school", "my parents", "my mom says"],
    "marcus_legal": ["lawyer", "attorney", "legal", "contract", "sue\\b", "lawsuit", "cease and desist", "takedown"],
    "priya_shipping": ["damaged", "broken", "never arrived", "missing", "wrong address", "new address", "moved to", "lost package"]
  },
  "agreement_words": {
    "en": ["yes", "sure", "of course", "go for it", "that works", "no problem", "absolutely", "deal"],
    "es": ["sí", "claro", "por supuesto", "de acuerdo", "sin problema"],
    "fr": ["oui", "bien sûr", "d'accord", "ça marche", "pas de problème"],
    "vi": ["đồng ý", "tất nhiên", "không vấn đề"],
    "zh": ["可以", "好的", "没问题", "当然"]
  },
  "stance_tags": ["flat_fee", "exclusive", "claim_q", "competitor"],
  "block_order": ["rate_q", "bonus_q", "sample_q", "flat_fee", "exclusive", "competitor", "claim_q"]
}
```
