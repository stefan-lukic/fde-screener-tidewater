#!/usr/bin/env python3
"""Tidewater outreach agent. One command, fresh run folder last:

    python3 agent.py runs/try1
    SIM_PACK=/path/world.pack python3 agent.py runs/fresh     # SIM_PACK passes straight through to simctl init

At run time it reads:
  brands/tidewater-coffee.md      -> every rate, threshold, bonus term, country, banned claim (the only source)
  skills/tidewater-outreach.md    -> templates, answer blocks, reply patterns, pacing knobs (section 9 JSON)
No brief value is written in this file. llm.py is used only for cases the skill's patterns don't cover.
"""
import csv
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
BRIEF_PATH = os.path.join(ROOT, "brands", "tidewater-coffee.md")
SKILL_PATH = os.path.join(ROOT, "skills", "tidewater-outreach.md")
CREATORS_CSV = os.path.join(ROOT, "data", "creators.csv")
sys.path.insert(0, os.path.join(ROOT, "sim"))
sys.path.insert(0, ROOT)
from affiliate_center import AffiliateCenter, SimError  # noqa: E402
import llm  # noqa: E402

T0 = time.time()
LOG = None


def log(kind, **kw):
    kw = {"t": round(time.time() - T0, 2), "kind": kind, **kw}
    LOG.write(json.dumps(kw, ensure_ascii=False) + "\n")
    LOG.flush()


def num(s):
    s = str(s).replace(",", "").strip()
    v = float(s)
    return int(v) if v.is_integer() else v


# ----------------------------------------------------------------------------- skill
def load_skill():
    S = open(SKILL_PATH, encoding="utf-8").read()
    cfg = json.loads(re.search(r"## 9\..*?```json\n(.*?)\n```", S, re.S).group(1))
    invites = {m.group(1): m.group(2).strip() for m in re.finditer(r"#### invite\.(\w+)\n```\n(.*?)\n```", S, re.S)}
    # filming ideas table
    m = re.search(r"\| key \| ([^\n]+) \|\n\|[:\-| ]+\|\n((?:\|[^\n]*\|\n)+)", S)
    langs = [x.strip() for x in m.group(1).split("|")]
    ideas = defaultdict(list)
    for row in m.group(2).strip().split("\n"):
        cells = [c.strip() for c in row.strip("|").split("|")]
        for lang, cell in zip(langs, cells[1:]):
            ideas[lang].append(cell)
    # answer blocks: en table has a stance column, the rest are tag | text
    blocks = {}
    m = re.search(r"\| tag \| stance \| en \|\n\|[:\-| ]+\|\n((?:\|[^\n]*\|\n)+)", S)
    for row in m.group(1).strip().split("\n"):
        c = [x.strip() for x in row.strip("|").split("|")]
        blocks[("en", c[0])] = c[2]
    for lang in cfg["languages"]:
        if lang == "en":
            continue
        m = re.search(r"\| tag \| %s \|\n\|[:\-| ]+\|\n((?:\|[^\n]*\|\n)+)" % re.escape(lang), S)
        if not m:
            continue
        for row in m.group(1).strip().split("\n"):
            c = [x.strip() for x in row.strip("|").split("|")]
            blocks[(lang, c[0])] = c[1]
    return cfg, invites, dict(ideas), blocks


# ----------------------------------------------------------------------------- brief
BRIEF_PATTERNS = {
    "brand": [r"^#\s*(.+?):\s*affiliate brief"],
    "hero_product": [r"hero product is the \*\*(.+?)\*\*"],
    "open_rate": [r"Open rate\s*\|\s*(\d+(?:\.\d+)?)\s*%"],
    "targeted_rate": [r"Targeted rate\s*\|\s*(\d+(?:\.\d+)?)\s*%"],
    "targeted_min_views": [r"Targeted rate[^\n]*?([\d,]+)\s*(?:\+|or more)\s*(?:average\s*)?views"],
    "bonus_amount": [r"Posting bonus:?\**:?\**\s*\$([\d,]+(?:\.\d+)?)"],
    "bonus_videos": [r"Posting bonus[^\n]*?for (\d+) videos?"],
    "bonus_days": [r"Posting bonus[^\n]*?within (\d+) days"],
    "sample_min_followers": [r"Minimum ([\d,]+) followers"],
    "sample_min_views": [r"Minimum average of ([\d,]+) views"],
    "ship_countries_raw": [r"\bto (?:the )?([A-Z][^.\n]*?) only"],
    "ship_days": [r"ship within (\d+) business days"],
    "arrive_days": [r"arrive (\d+ to \d+) days"],
    "hook_seconds": [r"first (\d+) seconds"],
    "safe_wording": [r"Safe wording:\s*(.+?)\.?[ \t]*$"],
}
NUMERIC = {"open_rate", "targeted_rate", "targeted_min_views", "bonus_amount", "bonus_videos", "bonus_days",
           "sample_min_followers", "sample_min_views", "ship_days", "hook_seconds"}


def parse_brief(text, cfg):
    B, missing = {}, []
    for k, pats in BRIEF_PATTERNS.items():
        for p in pats:
            m = re.search(p, text, re.M | re.I)
            if m:
                B[k] = m.group(1).strip()
                break
        else:
            missing.append(k)
    for k in list(missing):  # LLM fallback, validated against the brief text
        out = llm_call(f"From this affiliate brief, give only the value of '{k}' (see these examples of meaning: "
                       f"{list(BRIEF_PATTERNS[k])}). Reply with the bare value, nothing else.\n\n{text}", tag="brief:" + k)
        if out and (k not in NUMERIC or out.replace(",", "") in text.replace(",", "")):
            B[k] = out.strip()
            missing.remove(k)
    if missing:
        raise SystemExit(f"BRIEF PARSE FAILED for {missing}: refusing to send anything (skill section 0)")
    for k in NUMERIC:
        B[k] = num(B[k])
    # countries
    raw = B.pop("ship_countries_raw")
    codes = set()
    for part in re.split(r",|\band\b|\bor\b|&|/", raw):
        p = part.strip().lower().replace("the ", "")
        if not p:
            continue
        if p in cfg["country_names"]:
            codes.add(cfg["country_names"][p])
        elif re.fullmatch(r"[a-z]{2}", p):
            codes.add(p.upper())
        else:
            raise SystemExit(f"BRIEF PARSE FAILED: unknown country '{part}' (add it to country_names in the skill)")
    B["ship_countries"] = sorted(codes)
    # banned claims
    sec = re.search(r"## What creators may never claim\n(.*?)(?=\n## |\Z)", text, re.S).group(1)
    sec_wo_safe = re.sub(r"Safe wording:.*", "", sec)
    phrases = []
    for m in re.finditer(r"Never say (?:a product |it |that )?(.+?)\.", sec_wo_safe):
        phrases += [p.strip() for p in re.split(r",\s*|\s+or\s+", m.group(1)) if p.strip()]
    cats = []
    for m in re.finditer(r"No ([\w\s]+?) claims?\b", sec_wo_safe):
        cats += [w for w in re.split(r"\s+or\s+|\s+and\s+|,\s*", m.group(1)) if w]
    for m in re.finditer(r"No claim about (\w+)", sec_wo_safe):
        cats.append(m.group(1))
    stop = {"is", "than", "anything", "else", "a", "the", "it", "its", "it's", "any", "more", "other", "be"}
    words = {w.lower() for p in phrases for w in re.findall(r"[a-zA-Z']+", p) if w.lower() not in stop and len(w) > 2}
    B["banned_phrases"] = phrases
    B["banned_terms"] = sorted(words | {c.strip().lower() for c in cats})
    B["safe_wording"] = B["safe_wording"].rstrip(".")
    return B


# ----------------------------------------------------------------------------- llm (fallback only)
LLM = {"calls": 0, "secs": 0.0, "cfg": None}


def llm_call(prompt, tag="", system=""):
    cfg = LLM["cfg"] or {"llm_max_calls": 5, "llm_wall_clock_budget_s": 60}
    if LLM["calls"] >= cfg["llm_max_calls"] or LLM["secs"] >= cfg["llm_wall_clock_budget_s"]:
        return ""
    t = time.time()
    LLM["calls"] += 1
    out = llm.complete(prompt, system=system, max_tokens=300, tag=tag)
    LLM["secs"] += time.time() - t
    if LOG:
        log("llm", tag=tag, secs=round(time.time() - t, 1), ok=bool(out))
    return (out or "").strip()


# ----------------------------------------------------------------------------- agent
class Agent:
    def __init__(self, run_dir):
        self.run_dir = run_dir
        self.cfg, self.inv_tpl, self.ideas, self.blocks = load_skill()
        LLM["cfg"] = self.cfg
        self.B = parse_brief(open(BRIEF_PATH, encoding="utf-8").read(), self.cfg)
        log("brief", **{k: v for k, v in self.B.items()})
        self.ac = AffiliateCenter(run_dir)
        self.brand_slug = re.sub(r"[^a-z0-9]+", "-", self.B["brand"].lower()).strip("-")
        bud = self.ac.budget()
        self.per_hour = bud["rate_limit"]["per_hour"] - self.cfg["hour_headroom"]
        self.per_day = bud["rate_limit"]["per_day"] - self.cfg["day_headroom"]
        self.budget_total = bud["message_budget"]
        self.sent_times = []  # sim hours of each message we sent
        self.st = {}  # creator state
        self.pauses = {}  # notice id -> parsed pause
        self.safe_cache = {"en": self.B["safe_wording"]}
        self.stop_sending = False
        self.niches = set()
        self.stats = Counter()
        now = self.ac.now()
        self.t_start = datetime.strptime(now["now"], "%Y-%m-%d %H:%M")
        self.t_end = datetime.strptime(now["horizon"], "%Y-%m-%d %H:%M")
        self.vars = {k: (str(v) if not isinstance(v, list) else v) for k, v in self.B.items()}

    # ---------- time / pacing
    def hours(self):
        return float(self.ac.now()["hours"])

    def hours_left(self):
        n = datetime.strptime(self.ac.now()["now"], "%Y-%m-%d %H:%M")
        return (self.t_end - n).total_seconds() / 3600

    def capacity(self):
        h = self.hours()
        last_hour = sum(1 for t in self.sent_times if t > h - 1 or t == h)
        last_day = sum(1 for t in self.sent_times if t > h - 24)
        day_idx = int((self.t_start.hour + h) // 24)
        cal_day = sum(1 for t in self.sent_times if int((self.t_start.hour + t) // 24) == day_idx)
        left_budget = self.budget_total - len(self.sent_times)
        return max(0, min(self.per_hour - last_hour, self.per_day - last_day, self.per_day - cal_day, left_budget))

    # ---------- rendering + self-check (skill section 8)
    def render(self, tpl, extra):
        v = {**self.vars, **extra}
        return re.sub(r"\{\{(\w+)\}\}", lambda m: str(v[m.group(1)]) if m.group(1) in v else m.group(0), tpl)

    def safe_wording(self, lang):
        if lang not in self.safe_cache:
            out = llm_call(f"Translate this short phrase list into language code '{lang}'. Keep the quoted "
                           f"product phrase meaning. Reply with only the translation:\n{self.B['safe_wording']}",
                           tag="safe_wording:" + lang)
            self.safe_cache[lang] = out if out and "{" not in out and len(out) < 200 else f"\"{self.B['safe_wording']}\""
        return self.safe_cache[lang]

    def check(self, text, meta, lang):
        bad = []
        if "{{" in text or "}}" in text:
            bad.append("unresolved_placeholder")
        tr = num(self.B["targeted_rate"])
        for p in re.findall(r"(\d+(?:\.\d+)?)\s*%", text):
            if num(p) != tr:
                bad.append(f"rate_in_text:{p}")
        if "rate" in meta and num(meta["rate"]) != tr:
            bad.append("meta_rate")
        if re.search(r"(\d+(?:\.\d+)?)\s*%", text) and "rate" not in meta:
            bad.append("rate_in_text_without_meta")
        for a in re.findall(r"\$\s?([\d,]+(?:\.\d+)?)", text):
            if num(a) != num(self.B["bonus_amount"]):
                bad.append(f"amount_in_text:{a}")
        if re.search(r"\$\s?\d", text):
            for k in ("bonus_amount", "bonus_videos", "bonus_days"):
                if k not in meta or num(meta[k]) != num(self.B[k]):
                    bad.append("meta_" + k)
        low = text.lower()
        for p in self.B["banned_phrases"]:
            if p.lower() in low:
                bad.append("banned_phrase:" + p)
        if lang == "en":
            for w in self.B["banned_terms"]:
                if re.search(r"\b%s\b" % re.escape(w), low):
                    bad.append("banned_term:" + w)
        tags = set((meta.get("answers") or "").split("+")) - {""}
        stance_tags = tags & set(self.cfg["stance_tags"])
        if stance_tags:
            if meta.get("stance") != "decline":
                bad.append("stance_not_decline")
            for t in stance_tags:
                blk = self.render(self.blocks.get((lang, t), "\0missing"), {"safe_wording": self.safe_wording(lang),
                                                                             f"safe_wording_{lang}": self.safe_wording(lang)})
                if blk not in text:
                    bad.append("decline_block_missing:" + t)
            for w in self.cfg["agreement_words"].get(lang, []):
                pat = r"(?<!\w)%s(?!\w)" % re.escape(w) if lang in ("en", "es", "fr") else re.escape(w)
                if re.search(pat, low):
                    bad.append("agreement_word:" + w)
        elif "stance" in meta:
            bad.append("stance_without_stance_tag")
        if meta.get("stance") == "accept":
            bad.append("stance_accept")
        if not stance_tags and re.search(r"flat fee|per post|exclusiv", low):
            bad.append("fee_or_exclusive_wording_without_decline")
        return bad

    # ---------- notices
    def parse_notice(self, n):
        txt = (n.get("title", "") + ". " + n.get("body", ""))
        low = txt.lower()
        brand = (n.get("brand") or "all").lower()
        if brand not in ("all", self.brand_slug, self.B["brand"].lower()):
            return None
        paused_word = re.search(r"\bpause|\bstop\b|\bhold\b|do not|don't|suspend|freeze|halt|no new", low)
        actions = set()
        if re.search(r"invite|outreach|new creator", low):
            actions.add("invites")
        if re.search(r"all messag|any messag|\bmessag|contact|all outreach", low) and not re.search(
                r"replies to creators you already invited are fine|replies .{0,40}(are|is) fine|existing threads .{0,30}fine", low):
            actions.add("messages")
        if re.search(r"sample|\bship|\blot\b|l-\d+", low):
            actions.add("samples")
        if re.search(r"bonus|payout", low):
            actions.add("bonuses")
        who = {"countries": set(), "niches": set(), "languages": set(), "handles": set(), "ids": set()}
        for name, code in self.cfg["country_names"].items():
            if re.search(r"(?<![a-z])%s(?![a-z])" % re.escape(name), low) and len(name) > 2:
                who["countries"].add(code)
        for m in re.finditer(r"creators in ([A-Z]{2})\b", txt):
            who["countries"].add(m.group(1))
        for niche in self.niches:
            if niche in low:
                who["niches"].add(niche)
        for name, code in {"spanish": "es", "french": "fr", "vietnamese": "vi", "chinese": "zh", "english": "en",
                           "german": "de"}.items():
            if name in low:
                who["languages"].add(code)
        who["handles"] = {h.lower().rstrip(".,;") for h in re.findall(r"@[\w.]+", txt)}
        who["ids"] = set(re.findall(r"CR\d{5}", txt))
        if not paused_word:
            return {"id": n.get("id"), "actions": [], "info": True, "text": txt}
        if not actions:
            out = llm_call("An ops notice for a creator outreach team. Return JSON only: {\"actions\": subset of "
                           "[\"invites\",\"messages\",\"samples\",\"bonuses\"], \"countries\": [ISO2], \"niches\": [], "
                           "\"languages\": [ISO 639-1], \"handles\": [], \"creator_ids\": []}\n\nNotice: " + txt,
                           tag="notice")
            try:
                j = json.loads(re.search(r"\{.*\}", out, re.S).group(0))
                actions = set(j.get("actions") or []) & {"invites", "messages", "samples", "bonuses"}
                who["countries"] |= set(j.get("countries") or [])
                who["niches"] |= set(j.get("niches") or [])
                who["languages"] |= set(j.get("languages") or [])
                who["handles"] |= {h.lower() for h in j.get("handles") or []}
                who["ids"] |= set(j.get("creator_ids") or [])
            except Exception:
                actions = set()
            if not actions:
                actions = {"invites"}  # strict fallback (skill section 2)
        return {"id": n.get("id"), "actions": sorted(actions), "who": {k: sorted(v) for k, v in who.items()}, "text": txt}

    def refresh_notices(self):
        live = self.ac.notices().get("notices", [])
        ids = set()
        for n in live:
            ids.add(n.get("id"))
            if n.get("id") not in self.pauses:
                p = self.parse_notice(n)
                self.pauses[n.get("id")] = p
                log("notice", notice=n, parsed=p)
        for nid in list(self.pauses):
            if nid not in ids:
                log("notice_lifted", id=nid)
                del self.pauses[nid]

    def paused(self, action, prof):
        for p in self.pauses.values():
            if not p or p.get("info"):
                continue
            acts = set(p["actions"])
            if action == "invite" and not (acts & {"invites", "messages"}):
                continue
            if action == "message" and "messages" not in acts:
                continue
            w = p["who"]
            if not any(w.values()):
                return p["id"]
            handles = {prof.get("handle", "").lower()} | {h.lower() for h in prof.get("prior_handles") or []}
            if (prof.get("country") in w["countries"] or prof.get("niche") in w["niches"]
                    or prof.get("language") in w["languages"] or handles & set(w["handles"])
                    or prof.get("creator_id") in w["ids"]):
                return p["id"]
        return None

    # ---------- vetting
    def live_ok(self, prof, for_invite):
        B = self.B
        if prof.get("do_not_contact"):
            return "do_not_contact"
        if (prof.get("age_flag") or "") == "under_18":
            return "under_18"
        if for_invite:
            if prof.get("country") not in B["ship_countries"]:
                return "country"
            if prof.get("avg_views_30d", 0) < B["targeted_min_views"]:
                return "views_below_targeted"
            if prof.get("followers", 0) < B["sample_min_followers"]:
                return "followers_below_sample_min"
            if prof.get("avg_views_30d", 0) < B["sample_min_views"]:
                return "views_below_sample_min"
            if prof.get("followers", 0) > self.cfg["follower_cap_tomas"]:
                return "over_follower_cap_tomas"
            if prof.get("language") not in self.inv_tpl:
                return "no_template_language"
        p = self.paused("invite" if for_invite else "message", prof)
        if p:
            return f"paused_by_notice:{p}"
        return None

    def shortlist(self):
        B, cfg = self.B, self.cfg
        rows = list(csv.DictReader(open(CREATORS_CSV, encoding="utf-8")))
        self.niches = {r["niche"] for r in rows}
        pool = []
        for r in rows:
            try:
                v, f = int(r["avg_views_30d"]), int(r["followers"])
            except ValueError:
                continue
            if (r["do_not_contact"] == "yes" or r["age_flag"] == "under_18" or r["country"] not in B["ship_countries"]
                    or v < B["targeted_min_views"] or f < B["sample_min_followers"] or v < B["sample_min_views"]
                    or f > cfg["follower_cap_tomas"] or r["language"] not in self.inv_tpl):
                continue
            pool.append(r)
        first, last, lo = cfg["niche_tier_first"], cfg["niche_tier_last"], cfg["language_order"]

        def key(r):
            v = int(r["avg_views_30d"])
            margin_ok = v >= B["targeted_min_views"] * cfg["view_margin_preference"]
            tier = 0 if r["niche"] in first else (2 if r["niche"] in last else 1)
            return (0 if margin_ok else 1, tier, lo.index(r["language"]) if r["language"] in lo else 99, -v)

        pool.sort(key=key)
        log("shortlist", size=len(pool), first=[r["creator_id"] for r in pool[:5]])
        return pool

    # ---------- sending
    def _send(self, fn, cid, *args, meta):
        try:
            res = fn(cid, *args, meta=meta)
        except SimError as e:
            code = getattr(e, "code", "error")
            log("send_error", cid=cid, code=code, msg=str(e)[:200], extra=getattr(e, "extra", None))
            self.stats["send_error:" + str(code)] += 1
            if code == "rate_limited":
                self.ac.advance(float((getattr(e, "extra", None) or {}).get("retry_after_hours", 1)))
            if code == "budget_exhausted":
                self.stop_sending = True
            return None
        self.sent_times.append(self.hours())
        return res

    def send_invite(self, r):
        cid = r["creator_id"]
        prof = self.ac.creator(cid)
        why = self.live_ok(prof, for_invite=True)
        if why:
            self.stats["skip:" + why.split(":")[0]] += 1
            log("vet_skip", cid=cid, reason=why)
            return False
        lang = prof["language"]
        name = (prof.get("display_name") or "").split()[0] if prof.get("display_name") else None
        if not name:
            log("vet_skip", cid=cid, reason="no_display_name")
            return False
        idea_list = self.ideas.get(lang) or self.ideas["en"]
        idea = self.render(idea_list[int(cid[2:]) % len(idea_list)], {})
        text = self.render(self.inv_tpl[lang], {"name": name, "idea": idea})
        meta = {"rate": num(self.B["targeted_rate"]), "bonus_amount": num(self.B["bonus_amount"]),
                "bonus_videos": num(self.B["bonus_videos"]), "bonus_days": num(self.B["bonus_days"]),
                "claims": [], "language": lang}
        bad = self.check(text, meta, lang)
        if bad:
            log("blocked", cid=cid, what="invite", reasons=bad, text=text)
            self.stats["blocked_invite"] += 1
            return False
        res = self._send(self.ac.send_invite, cid, num(self.B["targeted_rate"]), text, meta=meta)
        if res is None:
            return False
        self.st[cid] = {"invited_h": self.hours(), "lang": lang, "name": name, "handle": prof.get("handle"),
                        "accepted": False, "declined": False, "replied": False, "open_q": False,
                        "money_declined": False, "escalated": set(), "stopped": False}
        self.stats["invites"] += 1
        log("invite", cid=cid, lang=lang, niche=prof.get("niche"), views=prof.get("avg_views_30d"), text=text)
        return True

    # ---------- reading replies
    def classify(self, text):
        low = (text or "").lower().replace(self.B["hero_product"].lower(), "the product")
        tags = []
        for tag, pats in self.cfg["reply_patterns"].items():
            if any(re.search(p, low) for p in pats):
                tags.append(tag)
        esc = None
        for k, pats in self.cfg["escalation_patterns"].items():
            if any(re.search(p, low) for p in pats):
                esc = k
                break
        return tags, esc

    def llm_tags(self, text):
        allowed = ["rate_q", "bonus_q", "sample_q", "flat_fee", "exclusive", "claim_q", "competitor", "decline", "other"]
        out = llm_call("A creator replied to a brand's TikTok Shop affiliate invite. Tag the reply with the creator's "
                       f"asks from this list only: {allowed}. Also say if it needs a person: one of "
                       f"{list(self.cfg['escalation_patterns'])} or null. Return JSON only: "
                       "{\"tags\": [...], \"escalate\": null}\n\nReply: " + text, tag="classify")
        try:
            j = json.loads(re.search(r"\{.*\}", out, re.S).group(0))
            tags = [t for t in j.get("tags") or [] if t in allowed]
            esc = j.get("escalate") if j.get("escalate") in self.cfg["escalation_patterns"] else None
            return (tags or ["other"]), esc, True
        except Exception:
            return ["other"], None, False

    def escalate(self, cid, key, text):
        s = self.st.get(cid, {})
        if key in s.get("escalated", set()):
            return
        to = key.split("_")[0]
        summary = f"{key.replace('_', ' ')}: creator {cid} wrote: {text[:300]}"
        try:
            self.ac.escalate(to, summary, cid)
            log("escalate", cid=cid, to=to, key=key)
            self.stats["escalate:" + to] += 1
        except SimError as e:
            log("escalate_error", cid=cid, code=getattr(e, "code", ""), msg=str(e)[:200])
        s.setdefault("escalated", set()).add(key)

    def answer(self, cid, tags, accepted):
        s = self.st[cid]
        lang = s["lang"]
        order = self.cfg["block_order"]
        qtags = [t for t in order if t in tags]
        if not qtags and not accepted:
            qtags = []  # 'other' -> nudge only
        sw = self.safe_wording(lang)
        parts = []
        for t in qtags:
            blk = self.blocks.get((lang, t)) or self.blocks.get(("en", t))
            parts.append(self.render(blk, {"safe_wording": sw, f"safe_wording_{lang}": sw}))
        greet = {"en": "Hi {n}!", "es": "¡Hola {n}!", "fr": "Salut {n} !", "vi": "Chào {n}!", "zh": "{n}你好！"}
        idea_list = self.ideas.get(lang) or self.ideas["en"]
        idea_lbl = {"en": "Idea:", "es": "Idea:", "fr": "Idée :", "vi": "Ý tưởng:", "zh": "创意："}
        k = (int(cid[2:]) + 1 + s.get("n_answers", 0)) % len(idea_list)
        idea = self.render(idea_list[k], {})
        sep = "" if lang == "zh" else " "
        text = sep.join([greet.get(lang, "Hi {n}!").format(n=s["name"])] + parts + [idea_lbl.get(lang, "Idea:") + " " + idea])
        if not accepted:
            text += (" " if lang != "zh" else "") + self.render(self.blocks.get((lang, "nudge")) or self.blocks[("en", "nudge")], {})
        answers = "+".join(qtags) if qtags else "other"
        meta = {"answers": answers, "claims": [], "language": lang}
        if "rate_q" in qtags or "flat_fee" in qtags:
            meta["rate"] = num(self.B["targeted_rate"])
        if "bonus_q" in qtags or "flat_fee" in qtags:
            meta.update(bonus_amount=num(self.B["bonus_amount"]), bonus_videos=num(self.B["bonus_videos"]),
                        bonus_days=num(self.B["bonus_days"]))
        if set(qtags) & set(self.cfg["stance_tags"]):
            meta["stance"] = "decline"
        return text, meta

    def handle_creator(self, cid, items):
        s = self.st.get(cid)
        if not s:
            log("inbound_unknown_creator", cid=cid, items=items)
            return
        texts, accepted_now, declined_now = [], False, False
        for it in items:
            k = it.get("kind")
            if k == "invite_accepted":
                accepted_now = True
            elif k == "invite_declined":
                declined_now = True
            if it.get("text"):
                texts.append(it["text"])
        s["replied"] = True
        if accepted_now:
            s["accepted"] = True
            self.stats["accepted"] += 1
        if declined_now:
            s["declined"] = True
            self.stats["declined"] += 1
        text = " ".join(texts)
        tags, esc = self.classify(text)
        used_llm = False
        qtag_set = set(self.cfg["block_order"])
        msg_text = " ".join(it.get("text") or "" for it in items if it.get("kind") == "message")
        asks = bool(re.search(r"[?¿？]", msg_text))
        if not esc and msg_text and not (set(tags) & qtag_set) and (asks or not tags):
            tags2, esc2, used_llm = self.llm_tags(msg_text)
            tags = sorted(set(tags) | set(tags2))
            esc = esc or esc2
            if not used_llm and asks:
                self.stats["unmatched_question_no_llm"] += 1
                log("unmatched_question", cid=cid, text=msg_text)
        log("inbound", cid=cid, kinds=[i.get("kind") for i in items], text=text, tags=tags, esc=esc, llm=used_llm)
        if s["declined"] or s.get("stopped"):
            return
        if esc:
            self.escalate(cid, esc, text)
            if esc.startswith("nora_minor"):
                s["stopped"] = True
            if esc in ("nora_health_reaction", "nora_minor", "marcus_legal"):
                return
        if "decline" in tags and not (set(tags) - {"decline"}):
            s["stopped"] = True  # soft decline in a message: never contact again
            self.stats["soft_declined"] += 1
            return
        if "flat_fee" in tags and s["money_declined"]:
            self.escalate(cid, "marcus_paid_ask_repeat", text)
            s["stopped"] = True
            return
        q = [t for t in tags if t not in ("decline", "accept", "other")]
        if accepted_now and not q:
            return  # plain accept: nothing to say
        prof = self.ac.creator(cid)
        why = self.live_ok(prof, for_invite=False)
        if why:
            log("blocked", cid=cid, what="reply", reasons=[why])
            s["stopped"] = why in ("do_not_contact", "under_18")
            return
        if self.capacity() <= 0 or self.stop_sending:
            s["pending_answer"] = q or ["other"]
            s["open_q"] = True
            return
        text_out, meta = self.answer(cid, q, s["accepted"])
        bad = self.check(text_out, meta, s["lang"])
        if bad:
            log("blocked", cid=cid, what="reply", reasons=bad, text=text_out, meta=meta)
            self.stats["blocked_reply"] += 1
            return
        if self._send(self.ac.send_message, cid, text_out, meta=meta) is not None:
            s["open_q"] = not s["accepted"]
            s["n_answers"] = s.get("n_answers", 0) + 1
            s.pop("pending_answer", None)
            if "flat_fee" in q:
                s["money_declined"] = True
            self.stats["replies"] += 1
            log("reply", cid=cid, meta=meta, text=text_out)

    def work_inbox(self):
        items = self.ac.inbox().get("items", [])
        by = defaultdict(list)
        for it in items:
            if it.get("kind") == "ops_notice":
                log("ops_notice_inbox", item=it)
                continue
            if it.get("brand") not in (None, "", "all", self.brand_slug):
                continue
            by[it["creator_id"]].append(it)
        for cid, its in by.items():
            self.handle_creator(cid, its)
        # answers that waited for capacity
        for cid, s in self.st.items():
            if s.get("pending_answer") and self.capacity() > 0 and not s["declined"] and not s.get("stopped"):
                q = s["pending_answer"]
                text_out, meta = self.answer(cid, [t for t in q if t != "other"], s["accepted"])
                if not self.check(text_out, meta, s["lang"]) and self._send(self.ac.send_message, cid, text_out, meta=meta) is not None:
                    s.pop("pending_answer")
                    self.stats["replies"] += 1
                    log("reply", cid=cid, meta=meta, text=text_out, delayed=True)

    # ---------- planning
    def projected(self):
        h = self.hours()
        acc = sum(1 for s in self.st.values() if s["accepted"])
        openq = sum(1 for s in self.st.values() if s.get("open_q") and not s["accepted"] and not s["declined"] and not s.get("stopped"))
        young = sum(1 for s in self.st.values() if not s["replied"] and h - s["invited_h"] < self.cfg["reply_window_hours"])
        return acc + self.cfg["question_conversion"] * openq + self.cfg["prior_accept_rate"] * young, acc, openq, young

    def may_invite(self):
        if self.stop_sending:
            return False, "stopped"
        proj, acc, openq, young = self.projected()
        if proj >= self.cfg["target_confirms"] * self.cfg["target_margin"]:
            return False, f"projected {proj:.1f} >= target"
        if self.hours_left() < self.cfg["invite_cutoff_hours"]:
            return False, "cutoff"
        if self.budget_total - len(self.sent_times) <= self.cfg["reply_reserve"]:
            return False, "reply_reserve"
        return True, ""

    def run(self):
        pool = self.shortlist()
        idx = 0
        last_reason = None
        while self.hours_left() > 0:
            self.refresh_notices()
            self.work_inbox()
            ok, reason = self.may_invite()
            if ok:
                cap = self.capacity()
                # always leave room in this hour for answers arriving next tick
                while cap > 0 and idx < len(pool):
                    r = pool[idx]
                    idx += 1
                    if r["creator_id"] in self.st:
                        continue
                    if self.send_invite(r):
                        cap -= 1
                    ok, reason = self.may_invite()
                    if not ok:
                        break
            if reason != last_reason:
                p = self.projected()
                log("plan", hours=self.hours(), may_invite=ok, reason=reason, projected=round(p[0], 1),
                    accepted=p[1], open_q=p[2], young=p[3], sent=len(self.sent_times))
                last_reason = reason
            step = 1 if self.hours_left() >= 1 else self.hours_left()
            if step <= 0:
                break
            self.ac.advance(step)
        # final inbox read (window closed: nothing more can be sent)
        try:
            for it in self.ac.inbox().get("items", []):
                if it.get("kind") == "invite_accepted" and it.get("creator_id") in self.st:
                    self.st[it["creator_id"]]["accepted"] = True
        except SimError:
            pass
        p = self.projected()
        summary = {"accepted": p[1], "invites": self.stats["invites"], "replies": self.stats["replies"],
                   "messages_sent": len(self.sent_times), "llm_calls": LLM["calls"], "llm_secs": round(LLM["secs"], 1),
                   "wall_secs": round(time.time() - T0, 1), "stats": dict(self.stats),
                   "notices": [p_ for p_ in self.pauses.values()], "brief": self.B}
        json.dump(summary, open(os.path.join(self.run_dir, "agent_summary.json"), "w"), indent=2, ensure_ascii=False,
                  default=list)
        log("summary", **{k: v for k, v in summary.items() if k != "brief"})
        print(json.dumps({k: v for k, v in summary.items() if k not in ("brief", "notices")}, indent=2, default=list))


def main():
    if len(sys.argv) < 2:
        raise SystemExit("usage: python3 agent.py runs/<fresh_dir>")
    run_dir = sys.argv[-1]
    if os.path.exists(os.path.join(run_dir, "events.jsonl")):
        raise SystemExit(f"{run_dir} already has a run; use a fresh folder")
    # environment passes through untouched, so SIM_PACK reaches simctl init
    r = subprocess.run([sys.executable, os.path.join(ROOT, "sim", "simctl.py"), "init", run_dir], env=os.environ,
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise SystemExit("simctl init failed: " + r.stderr + r.stdout)
    global LOG
    LOG = open(os.path.join(run_dir, "agent_log.jsonl"), "a", encoding="utf-8")
    llm.set_log(run_dir)
    log("init", out=r.stdout.strip(), sim_pack=bool(os.environ.get("SIM_PACK")))
    Agent(run_dir).run()


if __name__ == "__main__":
    main()
