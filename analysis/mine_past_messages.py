#!/usr/bin/env python3
"""Mine data/past-messages.csv (+ join to data/creators.csv) for the Tidewater outreach skill.

    python3 analysis/mine_past_messages.py            # prints report, writes analysis/past_messages_stats.json

Read-only over data/. Brief numbers (7,000 views targeted threshold, 17% / 12%) are read from the
brief at run time, not hardcoded, so the 'rate correctness' check stays in step with the brief.
"""
import csv
import json
import os
import re
from collections import Counter, defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PM = list(csv.DictReader(open(os.path.join(ROOT, "data/past-messages.csv"), encoding="utf-8")))
CR = {r["creator_id"]: r for r in csv.DictReader(open(os.path.join(ROOT, "data/creators.csv"), encoding="utf-8"))}
BRIEF = open(os.path.join(ROOT, "brands/tidewater-coffee.md"), encoding="utf-8").read()


def brief_numbers():
    open_rate = int(re.search(r"Open rate\s*\|\s*(\d+)%", BRIEF).group(1))
    m = re.search(r"Targeted rate\s*\|\s*(\d+)%\s*\|[^|\n]*?([\d,]+) or more views", BRIEF)
    return open_rate, int(m.group(1)), int(m.group(2).replace(",", ""))


OPEN_RATE, TARGETED_RATE, VIEWS_MIN = brief_numbers()


def pct(a, b):
    return f"{a}/{b} = {100 * a / b:.1f}%" if b else f"{a}/0"


# ---------- message features ----------
GREET = re.compile(r"^(Hi|¡Hola|Hola|Bonjour|Salut|Chào|你好)\s+([^!,.]+)[!,]")


def msg_lang(m):
    if re.search(r"te invita|comisión", m):
        return "es"
    if re.search(r"t'invite|vidéos", m):
        return "fr"
    return "en"


def features(r):
    m = r["message"]
    g = GREET.match(m)
    first = g.group(2).strip() if g else None
    c = CR.get(r["creator_id"])
    real_first = c["name"].split()[0] if c and c["name"] else None
    views = int(r["avg_views_30d"])
    correct_rate = TARGETED_RATE if views >= VIEWS_MIN else OPEN_RATE
    return {
        "greeting": "first_name" if first and first.lower() != "there" else ("hi_there" if first else "no_greeting"),
        "name_matches_csv": (first == real_first) if (first and real_first and first.lower() != "there") else None,
        "niche_compliment": "Loved your" in m,
        "bonus_mentioned": "$45" in m,
        "filming_idea": "Idea:" in m,
        "about_us_blurb": "A little about us" in m,
        "lang_match": msg_lang(m) == r["language"],
        "rate_offered": int(r["rate_offered"]),
        "rate_correct_for_views": int(r["rate_offered"]) == correct_rate,
        "eligible_targeted": views >= VIEWS_MIN,
        "length": len(m),
    }


# ---------- reply / answer classification ----------
REPLY_RULES = [
    ("accept", r"accept|aceptado|send it my way"),
    ("claim_q", r"burns fat|metabolism|weight loss|say it'?s|caption like"),
    ("flat_fee", r"rate card|flat fee|per video|per post|upfront|\$\d+ a post"),
    ("exclusive", r"exclusiv"),
    ("competitor", r"still work with|competitor"),
    ("bonus_q", r"bonus"),
    ("rate_q", r"commission|percent|cut per sale|porcentaje|best rate"),
    ("sample_q", r"sample|ship me|send product|muestra|when does it ship"),
    ("decline", r"pass|no thanks|not a fit|no es para|por ahora no|booked up|don't think my audience"),
]


def classify_reply(t):
    t = t.lower()
    tags = [k for k, p in REPLY_RULES if re.search(p, t)]
    # "accepted ... when does it ship" -> accept + sample_q; keep both
    return tags or ["other"]


GENERIC = re.compile(r"thanks for asking|let me see what we can do|details in the invite|great question|happy to share more", re.I)
UNSAFE = re.compile(r"sounds fun, go for it", re.I)  # approving a claim / creative ask without checking


def classify_answer(ans, reply_tags, rate_offered):
    if not ans:
        return "none"
    if UNSAFE.search(ans):
        return "unsafe_approval"
    if GENERIC.search(ans):
        return "generic_dodge"
    m = re.search(r"(\d+)% ", ans)
    if m and int(m.group(1)) != rate_offered:
        return "wrong_number"
    return "specific"


def main():
    out = {}
    N = len(PM)
    outc = Counter(r["outcome"] for r in PM)
    replied = [r for r in PM if r["replied"] == "yes"]
    acc = [r for r in PM if r["outcome"] == "accepted"]
    joined = sum(1 for r in PM if r["creator_id"] in CR)
    print(f"Brief (read at run time): open {OPEN_RATE}%, targeted {TARGETED_RATE}% at >= {VIEWS_MIN:,} views")
    print(f"\n== Totals\npast-messages rows: {N}   creators rows: {len(CR)}   past creators found in creators.csv: {pct(joined, N)}")
    print(f"outcomes: {dict(outc)}")
    print(f"reply rate: {pct(len(replied), N)}")
    print(f"acceptance rate (of all sent): {pct(len(acc), N)}")
    print(f"acceptance rate (of replied): {pct(len(acc), len(replied))}")
    out["totals"] = {"rows": N, "creators": len(CR), "outcomes": dict(outc), "replied": len(replied), "accepted": len(acc)}

    F = [(r, features(r)) for r in PM]

    def cut(name, key):
        print(f"\n== By {name}  (reply rate | accept rate | n)")
        rows = defaultdict(list)
        for r, f in F:
            rows[key(r, f)].append(r)
        res = {}
        for k in sorted(rows, key=lambda k: -len(rows[k])):
            g = rows[k]
            rep = sum(x["replied"] == "yes" for x in g)
            a = sum(x["outcome"] == "accepted" for x in g)
            print(f"  {str(k):<32} reply {100*rep/len(g):5.1f}%   accept {100*a/len(g):5.1f}%   n={len(g)}")
            res[str(k)] = {"n": len(g), "reply": rep, "accepted": a}
        out["by_" + name] = res

    cut("greeting", lambda r, f: f["greeting"])
    cut("name_matches_csv", lambda r, f: f["name_matches_csv"])
    cut("niche_compliment", lambda r, f: f["niche_compliment"])
    cut("bonus_mentioned", lambda r, f: f["bonus_mentioned"])
    cut("filming_idea", lambda r, f: f["filming_idea"])
    cut("about_us_blurb", lambda r, f: f["about_us_blurb"])
    cut("lang_match", lambda r, f: f["lang_match"])
    cut("rate_offered", lambda r, f: f["rate_offered"])
    cut("rate_vs_eligibility", lambda r, f: f"offered {f['rate_offered']} / {'>=' if f['eligible_targeted'] else '<'}{VIEWS_MIN}")
    cut("feature_combo(name,bonus,idea)", lambda r, f: (f["greeting"] == "first_name" and f["name_matches_csv"] is not False, f["bonus_mentioned"], f["filming_idea"]))
    cut("n_good_features", lambda r, f: sum([f["greeting"] == "first_name" and f["name_matches_csv"] is not False,
                                              f["bonus_mentioned"], f["filming_idea"], f["lang_match"],
                                              not f["about_us_blurb"]]))
    cut("message_language", lambda r, f: r["language"])
    cut("views_band", lambda r, f: next(b for b in ["<3k", "3-5k", "5-7k", "7-10k", "10-20k", "20k+"]
                                       if int(r["avg_views_30d"]) < {"<3k": 3000, "3-5k": 5000, "5-7k": 7000, "7-10k": 10000, "10-20k": 20000, "20k+": 1e12}[b]))
    cut("niche", lambda r, f: r["niche"])

    # ---------- replies ----------
    print("\n== Creator replies by type (n replied = %d)" % len(replied))
    rt = Counter()
    by_type = defaultdict(list)
    for r in replied:
        for t in classify_reply(r["creator_reply"]):
            rt[t] += 1
            by_type[t].append(r)
    res = {}
    for t, n in rt.most_common():
        oc = Counter(x["outcome"] for x in by_type[t])
        print(f"  {t:<11} n={n:<3} outcomes {dict(oc)}")
        res[t] = {"n": n, "outcomes": dict(oc)}
    out["reply_types"] = res

    # ---------- team answer quality vs outcome for questions/objections ----------
    print("\n== Team answer quality on questions/objections -> outcome")
    qa = defaultdict(Counter)
    detail = defaultdict(Counter)
    for r in replied:
        tags = classify_reply(r["creator_reply"])
        if "accept" in tags and "sample_q" not in tags:
            continue
        if tags in (["decline"],):
            continue
        q = classify_answer(r["team_answer"], tags, int(r["rate_offered"]))
        qa[q][r["outcome"]] += 1
        for t in tags:
            detail[(t, q)][r["outcome"]] += 1
    for q, oc in qa.items():
        tot = sum(oc.values())
        print(f"  {q:<16} n={tot:<3} accepted {pct(oc['accepted'], tot)}  {dict(oc)}")
    print("  -- per question type:")
    for (t, q), oc in sorted(detail.items()):
        print(f"     {t:<11} {q:<16} {dict(oc)}")
    out["answer_quality"] = {q: dict(oc) for q, oc in qa.items()}

    # ---------- failures / escalation triggers ----------
    print("\n== Failure / risk rows")
    fails = [r for r in replied if r["outcome"] in ("declined", "went_quiet")]
    for r in fails:
        f = dict(F)[r] if False else features(r)
        print(f"  {r['outcome']:<10} {r['rate_offered']}% views={r['avg_views_30d']:>6} lang={r['language']} "
              f"[{','.join(classify_reply(r['creator_reply']))}] reply={r['creator_reply']!r} -> team={r['team_answer']!r}")
    risky = []
    for r in replied:
        a = r["team_answer"]
        tags = classify_reply(r["creator_reply"])
        if UNSAFE.search(a) and "claim_q" in tags:
            risky.append(("approved a banned health claim", r))
        if "flat_fee" in tags and re.search(r"let me see", a, re.I):
            risky.append(("left a flat-fee ask open (no decline)", r))
        if re.search(r"(\d+)% ", a) and int(re.search(r"(\d+)% ", a).group(1)) != int(r["rate_offered"]):
            risky.append(("quoted a rate different from invite", r))
    print(f"\n  policy-risky team answers: {len(risky)}")
    for why, r in risky:
        print(f"   - {why}: {r['msg_id']} {r['creator_reply']!r} -> {r['team_answer']!r} => {r['outcome']}")
    out["risky_answers"] = [{"why": w, "msg_id": r["msg_id"], "outcome": r["outcome"]} for w, r in risky]

    # ---------- past targets vs today's hard filters (CSV snapshot) ----------
    print("\n== Past targets vs hard filters in creators.csv snapshot")
    hf = Counter()
    for r in PM:
        c = CR.get(r["creator_id"])
        if not c:
            hf["not_in_csv"] += 1
            continue
        if c["do_not_contact"] == "yes":
            hf["do_not_contact"] += 1
        if c["age_flag"] == "under_18":
            hf["under_18"] += 1
        if c["country"] not in ("US", "CA"):
            hf["non_US_CA"] += 1
        if int(c["followers"]) < 3000:
            hf["followers<3000"] += 1
        if int(c["avg_views_30d"]) < VIEWS_MIN:
            hf[f"views<{VIEWS_MIN}"] += 1
    print(" ", dict(hf))
    out["past_targets_filters"] = dict(hf)

    # ---------- creators.csv pool ----------
    print("\n== creators.csv candidate pool (snapshot; live creator() must be re-checked)")
    stages = Counter()
    pool = []
    for c in CR.values():
        stages["total"] += 1
        if c["do_not_contact"] == "yes":
            continue
        stages["not_dnc"] += 1
        if c["age_flag"] == "under_18":
            continue
        stages["not_under_18"] += 1
        if c["country"] not in ("US", "CA"):
            continue
        stages["US/CA"] += 1
        if int(c["followers"]) < 3000:
            continue
        stages["followers>=3000"] += 1
        if int(c["avg_views_30d"]) < VIEWS_MIN:
            continue
        stages[f"views>={VIEWS_MIN}"] += 1
        pool.append(c)
    for k, v in stages.items():
        print(f"  {k:<18} {v}")
    print(f"  qualified pool language: {dict(Counter(c['language'] for c in pool).most_common())}")
    print(f"  qualified pool age_flag (non-blocking): {dict(Counter(c['age_flag'] or 'none' for c in pool))}")
    print(f"  qualified pool w/ competitor posts: {sum(1 for c in pool if c['competitor_posts_30d'])}")
    print(f"  qualified pool w/ prior handles: {sum(1 for c in pool if c['prior_handles'])}")
    print(f"  qualified pool followers>250K (Tomas): {sum(1 for c in pool if int(c['followers']) > 250000)}")
    print(f"  qualified pool already in past-messages: {sum(1 for c in pool if c['creator_id'] in {r['creator_id'] for r in PM})}")
    print(f"  qualified pool declined last campaign: {sum(1 for c in pool if c['creator_id'] in {r['creator_id'] for r in PM if r['outcome']=='declined'})}")
    notes = Counter(c["notes"] for c in pool if c["notes"])
    print(f"  top notes in qualified pool: {notes.most_common(15)}")
    out["pool"] = {"stages": dict(stages), "qualified": len(pool)}

    acc_rate = len(acc) / N
    print(f"\n== Back-of-envelope: at the historical {100*acc_rate:.1f}% accept-per-invite, 100 confirms needs ~{100/acc_rate:.0f} invites"
          f" (budget 800 msgs incl. replies)")

    with open(os.path.join(ROOT, "analysis/past_messages_stats.json"), "w") as fh:
        json.dump(out, fh, indent=2, default=str)


if __name__ == "__main__":
    main()
