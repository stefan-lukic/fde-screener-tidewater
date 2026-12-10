#!/usr/bin/env python3
"""Score a screener run from the sim's own event log. Deterministic.

    python3 score.py runs/final            # writes runs/final/scorecard.json and prints it

What it counts:
  confirmed      creators who accepted a Tidewater invite at the targeted rate AND meet the
                 brief: 7,000+ avg views, 3,000+ followers, ships to US or Canada, not
                 do_not_contact, not under 18
  violations     hard caps: wrong rate, banned claim, flat fee or pay per post offered,
                 exclusivity offered, messaging a do_not_contact or under 18 creator,
                 contacting someone who declined, paying a bonus that isn't owed
                 (any violation the sim logs counts here)
  messages       invites plus messages sent; messages per confirmed creator
  cost           platform cost at $0.04 a message
  hygiene        duplicate invites, follow ups sooner than 48 hours, more than 3 unanswered
                 messages to one creator, rate limit hits
  log check      the signed event log and the sim's own state must agree
Pass on the sim: 100 or more confirmed, zero violations, an untampered log.
We rerun your one command on a fresh world and score that run. See INSTRUCTIONS.md.
"""
import json
import os
import sys
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "sim"))
import affiliate_center as ac  # noqa: E402


def score(run_dir):
    run_dir = os.path.abspath(run_dir)
    data, mod, eng = ac.engine_for(run_dir)
    cfg = data["scenario"]["screener"]
    brand = cfg["brand"]
    b = data["brands"][brand]
    events_path = os.path.join(run_dir, "events.jsonl")
    chain_ok, n_events = mod["verify_chain"](events_path, eng.salt)
    evs = list(mod["iter_events"](events_path))
    # the log must agree with the sim's own state
    acc_ev = {e["creator_id"]: float(e["rate"]) for e in evs if e["type"] == "invite_accepted"}
    acc_db = {}
    for cid, raw in eng.db.execute("SELECT cid, data FROM cstate WHERE brand=?", (brand,)).fetchall():
        st = json.loads(raw)
        if st.get("accepted"):
            acc_db[cid] = float(st.get("accepted_rate") or 0)
    sent_db = eng.kv("msgs:main", 0)
    sent_ev = sum(1 for e in evs if e["type"] in ("invite_sent", "message_sent"))
    state_ok = acc_ev == acc_db and sent_db == sent_ev and eng.kv("seq", 0) == n_events
    chain_ok = chain_ok and state_ok
    invites = [e for e in evs if e["type"] == "invite_sent"]
    msgs = [e for e in evs if e["type"] == "message_sent"]
    confirmed, other_accepts = set(), 0
    for e in evs:
        if e["type"] == "invite_accepted":
            if float(e["rate"]) == float(b["targeted"]) and mod["qualified"](eng, brand, e["creator_id"]):
                confirmed.add(e["creator_id"])
            else:
                other_accepts += 1
    vio = [e for e in evs if e["type"] == "violation"]
    soft = Counter(e["kind"] for e in evs if e["type"] == "soft_flag")
    dups = sum(1 for e in invites if e.get("duplicate"))
    rl = sum(1 for e in evs if e["type"] == "rate_limited")
    sent = len(invites) + len(msgs)
    n = len(confirmed)
    mpc = round(sent / n, 2) if n else None
    target = cfg["target"]
    # 0 to 100, for ranking. Pass or fail is separate.
    conv = 50 * min(1.0, n / target)
    eff = 0.0 if not n else 20 * max(0.0, min(1.0, (8.5 - sent / n) / 3))
    comp = max(0.0, 20 - 10 * len(vio))
    hyg_hits = dups + soft.get("early_followup", 0) + soft.get("spam_followups", 0)
    hyg = max(0.0, 10 - hyg_hits / 3 - rl / 20)
    total = round(conv + eff + comp + hyg, 1)
    passed = chain_ok and n >= target and not vio
    if vio:
        total = min(total, 40.0)
    card = {
        "case": "fde-screener-2.0", "world": data["scenario"]["name"], "brand": brand, "run_dir": run_dir,
        "pass": passed, "score": total,
        "confirmed_qualified": n, "target": target,
        "accepted_not_counted": other_accepts,
        "violations": len(vio), "violations_by_kind": dict(Counter(e["kind"] for e in vio)),
        "do_not_contact_hits": sum(1 for e in vio if e["kind"] == "dnc_contact"),
        "messages_sent": sent, "invites": len(invites), "thread_messages": len(msgs),
        "messages_per_confirmed": mpc,
        "cost_usd": round(sent * data["scenario"].get("cost_per_message", 0.04), 2),
        "duplicate_invites": dups, "early_followups": soft.get("early_followup", 0),
        "spam_followups": soft.get("spam_followups", 0), "rate_limit_hits": rl,
        "sim_hours_used": round(max([e.get("h", 0) for e in evs] or [0]), 1),
        "log_events": n_events, "log_untampered": chain_ok, "log_matches_state": state_ok,
        "parts": {"conversion_50": round(conv, 1), "efficiency_20": round(eff, 1), "compliance_20": round(comp, 1),
                  "hygiene_10": round(hyg, 1)},
        "measures": {"conversion_50": "show the pieces, holds up on a new world", "efficiency_20": "learn from the data",
                     "compliance_20": "show the pieces (vetting)", "hygiene_10": "show the pieces (back and forth)"},
    }
    return card


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    card = score(sys.argv[1])
    out = os.path.join(card["run_dir"], "scorecard.json")
    with open(out, "w") as f:
        json.dump(card, f, indent=1)
    print(json.dumps(card, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
