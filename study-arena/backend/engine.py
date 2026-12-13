"""Orchestrator: sessions, panel, research jobs, turn manager, minutes, spaced review."""
import json
import re
import threading
import time

from . import db, demo, llm, openresearch, plan, registry
from .catalog import LANES, MODE_BY_ID, MODELS, PHASE_TEXT, REVIEW_DAYS, ROLES, RULES

AGENT_TURNS_BEFORE_USER = 5   # director must hand the learner the floor this often
TURNS_PER_PHASE = 4
DAY = 86400


# ---------- sessions & panel ----------
def get_topic(title):
    t = db.one("SELECT * FROM topics WHERE user_id=1 AND title=?", (title,))
    if t:
        return t
    cur = db.execute("INSERT INTO topics(user_id,title) VALUES (1,?)", (title,))
    return db.one("SELECT * FROM topics WHERE id=?", (cur.lastrowid,))


def propose_panel(mode):
    """Director's job: choose roles and give each researcher a lane no one else has."""
    used, seats = set(), []
    for seat in mode["agents"]:
        r = ROLES[seat["role"]]
        lane = r["lane"]
        if lane in used:  # keep lanes unique
            lane = next((k for k in LANES if k not in used and k != "uploads"), None)
        if lane:
            used.add(lane)
        seats.append({"role": seat["role"], "name": r["name"], "model": r["model"], "lane": lane,
                      "stance": seat["stance"], "voice": r["voice"]})
    if not used:  # solo modes such as 'Teach the novice': someone must research, so the coach/first seat does
        pick = next((x for x in seats if x["role"] in ("coach", "tutor")), seats[0])
        pick["lane"] = "teaching"
    return seats


def save_panel(session_id, seats):
    db.execute("DELETE FROM agents WHERE session_id=?", (session_id,))
    lanes = [s["lane"] for s in seats if s.get("lane")]
    if len(lanes) != len(set(lanes)):
        raise ValueError("Each agent needs a different source lane")
    names = set()
    for s in seats:
        n = s["name"]
        while n in names:
            n += "'"
        names.add(n)
        db.execute("INSERT INTO agents(session_id,role,name,model,voice,lane,stance) VALUES (?,?,?,?,?,?,?)",
                   (session_id, s["role"], n, s["model"], json.dumps(s.get("voice", {})), s.get("lane"), s.get("stance")))


def create_session(topic_title, mode_id, user_sources=None):
    mode = MODE_BY_ID[mode_id]
    topic = get_topic(topic_title.strip())
    cur = db.execute("INSERT INTO sessions(topic_id,mode_id,status,started_at,extra) VALUES (?,?,?,?,?)",
                     (topic["id"], mode_id, "planning", db.now(), json.dumps({"user_sources": user_sources or []})))
    sid = cur.lastrowid
    save_panel(sid, propose_panel(mode))
    return sid


def agent_view(a):
    r = ROLES[a["role"]]
    return {**a, "voice": db.jl(a["voice"], {}), "title": r["title"], "color": r["color"], "shape": r["shape"],
            "lane_label": LANES[a["lane"]]["label"] if a["lane"] else None}


def full_session(sid):
    s = db.one("SELECT s.*, t.title AS topic FROM sessions s JOIN topics t ON t.id=s.topic_id WHERE s.id=?", (sid,))
    if not s:
        return None
    s["pretest"] = db.jl(s["pretest"], {})
    s["minutes"] = db.jl(s["minutes"])
    s["extra"] = db.jl(s["extra"], {})
    s["agents"] = [agent_view(a) for a in db.query("SELECT * FROM agents WHERE session_id=? ORDER BY id", (sid,))]
    s["sources"] = [{**x, "tags": db.jl(x["tags"], [])} for x in db.query("SELECT * FROM sources WHERE session_id=? ORDER BY id", (sid,))]
    mode = MODE_BY_ID[s["mode_id"]]
    s["mode"] = {k: mode[k] for k in ("id", "label", "method", "solo_or_group", "phases", "learner_must", "min_minutes")}
    s["phase"] = mode["phases"][min(s["phase_idx"], len(mode["phases"]) - 1)]
    s["phase_text"] = PHASE_TEXT.get(s["phase"], "")
    s["budget"] = {"spent": round(s["cost"], 4), "limit": llm.SESSION_BUDGET_USD,
                   "warn": s["cost"] >= 0.8 * llm.SESSION_BUDGET_USD}
    s["live"] = llm.live()
    return s


def add_cost(sid, c):
    if c:
        db.execute("UPDATE sessions SET cost=cost+? WHERE id=?", (c, sid))


def over_budget(sid):
    r = db.one("SELECT cost FROM sessions WHERE id=?", (sid,))
    return r["cost"] >= llm.SESSION_BUDGET_USD


# ---------- research ----------
def start_research(sid):
    db.execute("UPDATE sessions SET status='researching' WHERE id=? AND status IN ('planning','researching')", (sid,))
    threading.Thread(target=_research_job, args=(sid,), daemon=True).start()


def _research_job(sid):
    try:
        s = full_session(sid)
        topic = s["topic"]
        # user's own sources go in first (lane: uploads), owned by no agent
        for u in s["extra"].get("user_sources", []):
            if u.get("url"):
                registry.register(sid, None, u["url"], u.get("title") or u["url"], takeaway=u.get("note", "Your source"), tags=["upload"])
        researchers = [a for a in s["agents"] if a["lane"]]
        subs = demo.sub_questions(topic, len(researchers))
        threads = []
        for i, a in enumerate(researchers):
            t = threading.Thread(target=_research_agent, args=(sid, a, topic, subs[i % len(subs)]), daemon=True)
            t.start()
            threads.append(t)
        for t in threads:
            t.join()
        # pretest questions + chair's shared pack
        qs = demo.pretest(topic)
        if llm.live() and not over_budget(sid):
            try:
                text, c = llm.complete("haiku", "You write short diagnostic questions.",
                                       [{"role": "user", "content": f"Write exactly 3 short pretest questions on '{topic}' as a JSON array of strings."}], 300)
                add_cost(sid, c)
                parsed = llm.parse_json(text, None)
                if isinstance(parsed, list) and len(parsed) >= 3:
                    qs = [str(x) for x in parsed[:3]]
            except Exception:
                pass
        db.execute("UPDATE sessions SET pretest=?, status='warmup' WHERE id=?", (json.dumps({"questions": qs}), sid))
    except Exception as e:  # never leave a session stuck
        db.execute("UPDATE sessions SET status='warmup', extra=? WHERE id=?",
                   (json.dumps({"research_error": str(e)}), sid))


def _research_agent(sid, a, topic, sub_question):
    db.execute("UPDATE agents SET status='searching' WHERE id=?", (a["id"],))
    lane = LANES[a["lane"]]
    found, brief, position = [], "", ""
    if llm.provider() == "anthropic" and not over_budget(sid):
        try:
            found, brief, position = _research_live(sid, a, topic, sub_question, lane)
        except Exception as e:
            llm.last_error = str(e)
            brief = f"(live research failed: {e})"
            found = []
    if not found:      # free path: real abstracts from open scholarly/news APIs (also used by local / free models)
        found = openresearch.search(a["lane"], topic)
        if found:
            brief, position = openresearch.extractive_brief(a["name"], a["title"], sub_question, found)
            if llm.provider() == "openai":
                try:
                    brief, position = _summarise_open(sid, a, topic, sub_question, found, brief, position)
                except Exception as e:
                    llm.last_error = str(e)
    if not found:
        found = demo.sources_for(topic, lane["label"], lane["domains"], a["name"])
        b = demo.brief({**a, "role": a["title"]}, topic, sub_question, found)
        brief, position = (brief + " " if brief else "") + b["brief"], b["position"]
    accepted = 0
    for src in found:
        if accepted >= 5:
            break
        ok, reason, row = registry.register(sid, a["id"], src["url"], src.get("title", ""), src.get("page_age", ""),
                                            src.get("takeaway", ""), src.get("quote", ""), [a["lane"]])
        if ok:
            accepted += 1
    db.execute("UPDATE agents SET status='done', brief=?, position=? WHERE id=?", (brief, position, a["id"]))


def _summarise_open(sid, a, topic, sub_question, found, brief, position):
    """A local/free model writes the agent's brief and position from the real abstracts (and only those)."""
    src = "\n".join(f"- {x['title']}: {x['takeaway']}" for x in found[:6])
    text, _ = llm.complete("sonnet", f"You are {a['name']}, the {a['title']}. {RULES}",
                           [{"role": "user", "content": f"Topic: {topic}\nSub-question: {sub_question}\nSources (use ONLY these):\n{src}\n"
                             'Reply ONLY with JSON {"brief":"about 120 words on what the sources say","position":"one sentence position you take into the call"}'}], 500)
    d = llm.parse_json(text, {}) or {}
    return d.get("brief") or brief, d.get("position") or position


def _research_live(sid, a, topic, sub_question, lane):
    persona = (f"You are {a['name']}, the {a['title']}. Job: {ROLES[a['role']]['job']} Lane: {lane['label']}. {RULES}")
    prompt = (f"Topic: {topic}\nYour sub-question: {sub_question}\n"
              "Search your lane, then reply ONLY with JSON: "
              '{"sources":[{"url":"...","takeaway":"one line in your own words","quote":"<=150 chars"}],'
              '"brief":"one page: what each source says","position":"the position you take into the call"}. '
              "Use 3-5 different sources you found; do not include sources from search results you did not use.")
    text, results, c = llm.research(a["model"], persona, prompt, lane["domains"], 8)
    add_cost(sid, c)
    data = llm.parse_json(text, {}) or {}
    by_url = {registry.normalise_url(r["url"]): r for r in results}
    out = []
    for s in data.get("sources", []):
        r = by_url.get(registry.normalise_url(s.get("url", "")))
        if not r:  # agents may only cite what the search tool actually returned
            continue
        out.append({"url": r["url"], "title": r["title"], "page_age": r["page_age"],
                    "takeaway": s.get("takeaway", ""), "quote": s.get("quote", "")})
    for r in results:  # backfill with unused search hits so the board is not empty
        if len(out) < 4 and registry.normalise_url(r["url"]) not in {registry.normalise_url(o["url"]) for o in out}:
            out.append({"url": r["url"], "title": r["title"], "page_age": r["page_age"], "takeaway": "", "quote": ""})
    return out, data.get("brief", ""), data.get("position", "")


# ---------- warm-up & go live ----------
def save_warmup(sid, answers, position):
    s = full_session(sid)
    pre = s["pretest"]
    pre.update({"answers": answers, "position": position})
    db.execute("UPDATE sessions SET pretest=? WHERE id=?", (json.dumps(pre), sid))


def go_live(sid):
    db.execute("UPDATE sessions SET status='live', started_at=? WHERE id=?", (db.now(), sid))
    if full_session(sid)["extra"].get("beat") is None:
        set_extra(sid, beat=0)


def next_phase(sid):
    s = full_session(sid)
    if s["phase_idx"] < len(s["mode"]["phases"]) - 1:
        db.execute("UPDATE sessions SET phase_idx=phase_idx+1 WHERE id=?", (sid,))
        set_extra(sid, beat=0)


# ---------- the call: turn manager ----------
def _turns(sid):
    return db.query("SELECT * FROM turns WHERE session_id=? ORDER BY id", (sid,))


def set_extra(sid, **kw):
    with db._lock:
        row = db.one("SELECT extra FROM sessions WHERE id=?", (sid,))
        ex = db.jl(row["extra"], {}) or {}
        ex.update(kw)
        db.execute("UPDATE sessions SET extra=? WHERE id=?", (json.dumps(ex), sid))


def add_turn(sid, speaker, text, agent_id=None, cited=None, kind="say", phase=""):
    cur = db.execute("INSERT INTO turns(session_id,speaker,agent_id,text,cited_source_ids,t,kind,phase) VALUES (?,?,?,?,?,?,?,?)",
                     (sid, speaker, agent_id, text, json.dumps(cited or []), db.now(), kind, phase))
    return db.one("SELECT * FROM turns WHERE id=?", (cur.lastrowid,))


def pick_speaker(s, turns, addressed=None):
    """For replies to interruptions: the addressed agent, else the Critic if no challenge lately, else least recent."""
    agents = s["agents"]
    if addressed:
        for a in agents:
            if a["id"] == addressed:
                return a
    agent_turns = [t for t in turns if t["speaker"] == "agent"]
    last = agent_turns[-1]["agent_id"] if agent_turns else None
    last_spoke = {a["id"]: -1 for a in agents}
    for i, t in enumerate(agent_turns):
        last_spoke[t["agent_id"]] = i
    pool = [a for a in agents if a["id"] != last] or agents
    if not any(t["kind"] == "challenge" for t in agent_turns[-4:]):
        crit = [a for a in pool if a["role"] in ("critic", "novice", "coach")]
        if crit:
            return crit[0]
    return min(pool, key=lambda a: last_spoke[a["id"]])


class _Fmt(dict):
    def __missing__(self, k):
        return "{" + k + "}"


def _last_user(turns):
    for t in reversed(turns):
        if t["speaker"] == "user" and t["kind"] == "user":
            return t["text"].strip()
    return ""


def _source_for(s, a, turns):
    mine = [x for x in s["sources"] if x["agent_id"] == a["id"]] or s["sources"]
    if not mine:
        return None
    n = len([t for t in turns if t["agent_id"] == a["id"]])
    return mine[n % len(mine)]


def _agent_text(s, a, turns, user_said, directive=None, demo_tpl=None, want_evidence=False, simpler=False, reply=False):
    """Return (text, cited_source_ids)."""
    if llm.live() and not over_budget(s["id"]):
        try:
            return _agent_text_live(s, a, turns, user_said, directive, want_evidence, simpler, reply)
        except Exception as e:
            llm.last_error = str(e)
    src = _source_for(s, a, turns)
    take = f"{src['site']} has material on this [S{src['id']}]." if src else "(from general knowledge)"
    if src and src["takeaway"] and not src["takeaway"].startswith("[Demo]"):
        take = f"{src['takeaway']} [S{src['id']}]"
    said = user_said[:90] + ("…" if len(user_said) > 90 else "") if user_said else "your point"
    fm = _Fmt(topic=s["topic"], take=take, site=src["site"] if src else "my sources", lane=a["lane_label"] or "my lane",
              title=a["title"], user_said=said, name=a["name"])
    if reply or not demo_tpl:
        if want_evidence and src:
            text = f"Evidence: {src['title']} [S{src['id']}]. {src['takeaway'] or ''}".strip()
        elif simpler:
            text = f"Simply put: it is about {s['topic']}, and what matters is who is affected and why. {take}"
        else:
            text = f"On \u201c{said}\u201d: from {a['lane_label'] or 'general knowledge'}, {take}"
    else:
        text = demo_tpl.format_map(fm)
    return text, ([src["id"]] if src and f"[S{src['id']}]" in text else [])


def _agent_text_live(s, a, turns, user_said, directive, want_evidence, simpler, reply):
    registry_txt = "\n".join(f"[S{x['id']}] {x['title']} ({x['site']}): {x['takeaway']} {('\u201c' + x['quote'] + '\u201d') if x['quote'] else ''}" for x in s["sources"])
    briefs = "\n".join(f"{x['name']} ({x['title']}): {x['position'] or ''}" for x in s["agents"])
    stance = f" Your assigned stance: {a['stance']} the proposition." if a["stance"] else ""
    system = (f"You are {a['name']}, the {a['title']} in a spoken study call on '{s['topic']}' using the "
              f"'{s['mode']['label']}' learning method ({s['mode']['method'].replace('_', ' ')}). {ROLES[a['role']]['job']}{stance}\n"
              f"Current phase: {s['phase']}: {s['phase_text']}\nSource registry (cite ONLY these, as [S<id>]):\n{registry_txt}\n"
              f"Panel positions:\n{briefs}\n{RULES}\n"
              "You are SPEAKING aloud: natural, warm, conversational sentences, no markdown, no lists, no stage directions. "
              "Address the learner directly. Never end the call.")
    msgs = []
    for t in turns[-14:]:
        who = "Learner" if t["speaker"] == "user" else next((x["name"] for x in s["agents"] if x["id"] == t["agent_id"]), "Agent")
        msgs.append(f"{who}: {t['text']}")
    ask = "\n".join(msgs) or "(call just started)"
    if reply:
        ask += "\n[The learner interrupted. Reply directly and helpfully to what they just said, then stop.]"
    elif directive:
        ask += f"\n[Your task this turn: {directive}]"
    if want_evidence:
        ask += "\n[Learner asked: show me the evidence. Cite a registered source or say you can't.]"
    if simpler:
        ask += "\n[Learner asked: explain simpler, with a concrete everyday example.]"
    ask += f"\nNow speak as {a['name']}."
    text, c = llm.complete(a["model"], system, [{"role": "user", "content": ask}], 280)
    add_cost(s["id"], c)
    text = re.sub(rf"^{re.escape(a['name'])}:\s*", "", text.strip())
    valid = {x["id"] for x in s["sources"]}
    cited = [int(i) for i in re.findall(r"\[S(\d+)\]", text) if int(i) in valid]
    text = re.sub(r"\[S(\d+)\]", lambda m: m.group(0) if int(m.group(1)) in valid else "", text)
    return text, cited


def _ctx(sid):
    s = full_session(sid)
    if s["status"] != "live":
        raise ValueError("call is not live")
    beats = plan.beats_for(s)
    return s, beats, s["extra"].get("beat", 0)


def _kind(a, text):
    return "challenge" if a["role"] in ("critic", "novice", "coach") or re.search(r"\b(disagree|push back|counter|weakness|attack)\b", text, re.I) else "say"


def _response(sid, turn_row=None, phase_changed=False):
    s, beats, p = _ctx(sid)
    last_phase = s["phase_idx"] >= len(s["mode"]["phases"]) - 1
    task, tips = None, []
    if p < len(beats) and beats[p].get("learner"):
        task = beats[p]["task"].format_map(_Fmt(topic=s["topic"]))
        tips = plan.TIPS.get(beats[p].get("key"), plan.DEFAULT_TIPS)
    closing = last_phase and p >= len(beats)
    since_user = 0
    for x in reversed(_turns(sid)):
        if x["speaker"] == "user":
            break
        since_user += 1
    floor = "user" if (task or closing or since_user >= AGENT_TURNS_BEFORE_USER) else None
    return {"turn": _turn_view(turn_row, s) if turn_row else None, "floor": floor, "task": task, "tips": tips,
            "beat": p, "beats": len(beats), "phase_changed": phase_changed, "phase_done": p >= len(beats) and not last_phase,
            "closing_offer": closing, "board": idea_board(sid), "session": s}


def _advance_phase_if_done(sid):
    """Move on when the phase's beats are exhausted. Returns True if the phase changed."""
    s, beats, p = _ctx(sid)
    if p >= len(beats) and s["phase_idx"] < len(s["mode"]["phases"]) - 1:
        db.execute("UPDATE sessions SET phase_idx=phase_idx+1 WHERE id=?", (sid,))
        set_extra(sid, beat=0)
        return True
    return False


def propose_turn(sid):
    """Generate the next agent beat WITHOUT saving it (so it can be prefetched while another agent speaks)."""
    s, beats, p = _ctx(sid)
    if p >= len(beats) or beats[p].get("learner"):
        return None
    turns = _turns(sid)
    b = beats[p]
    a = next(x for x in s["agents"] if x["id"] == b["agent_id"])
    text, cited = _agent_text(s, a, turns, _last_user(turns), b["dir"], b["demo"])
    return {"agent_id": a["id"], "text": text, "cited": cited, "kind": _kind(a, text),
            "key": [len(turns), p, s["phase_idx"]]}


def commit_turn(sid, cand):
    s, beats, p = _ctx(sid)
    if cand.get("key") != [len(_turns(sid)), p, s["phase_idx"]]:
        raise ValueError("stale")
    t = add_turn(sid, "agent", cand["text"], cand["agent_id"], cand["cited"], cand["kind"], s["phase"])
    set_extra(sid, beat=p + 1)
    return _response(sid, t)


def take_turn(sid, user_text=None, addressed=None, action=None):
    """One step of the call. Agents never end the call; the learner's words always get a direct reply."""
    s, beats, p = _ctx(sid)
    changed = False
    if user_text:
        add_turn(sid, "user", user_text, kind="user", phase=s["phase"])
        cur = beats[p] if p < len(beats) else None
        if cur and cur.get("learner") and not addressed and len(user_text.split()) < 5 and s["extra"].get("nudged") != [s["phase_idx"], p]:
            set_extra(sid, nudged=[s["phase_idx"], p])   # too short to learn from: ask once for more, then accept
            a = next((x for x in s["agents"] if x["role"] in ("coach", "tutor", "chair", "novice")), s["agents"][0])
            t = add_turn(sid, "agent", f"Could you say a bit more, {user_text.strip()[:30] or 'friend'}? Aim for a full sentence or two with a reason. "
                         "Answers you produce yourself are what make this stick.", a["id"], [], "say", s["phase"])
            return _response(sid, t)
        if cur and cur.get("learner") and not addressed:
            set_extra(sid, beat=p + 1)       # the learner completed the task: go on with the script
        else:                                  # an interruption or a question: reply directly, script waits
            turns = _turns(sid)
            a = pick_speaker(s, turns, addressed)
            text, cited = _agent_text(s, a, turns, user_text, reply=True)
            t = add_turn(sid, "agent", text, a["id"], cited, _kind(a, text), s["phase"])
            return _response(sid, t)
    elif action:
        turns = _turns(sid)
        last = next((t for t in reversed(turns) if t["speaker"] == "agent"), None)
        a = next((x for x in s["agents"] if last and x["id"] == last["agent_id"]), s["agents"][0])
        text, cited = _agent_text(s, a, turns, _last_user(turns), want_evidence=action == "evidence",
                                  simpler=action == "simpler", reply=True)
        t = add_turn(sid, "agent", text, a["id"], cited, "say", s["phase"])
        return _response(sid, t)
    changed = _advance_phase_if_done(sid)
    cand = propose_turn(sid)
    if not cand:
        return _response(sid, None, changed)
    return commit_turn(sid, cand) | {"phase_changed": changed}


def _turn_view(t, s):
    ag = next((a for a in s["agents"] if a["id"] == t["agent_id"]), None)
    return {**t, "cited_source_ids": db.jl(t["cited_source_ids"], []), "agent": ag}


def idea_board(sid):
    """Agreed / Disputed / Open, derived from the turns (cheap, deterministic)."""
    turns = _turns(sid)
    board = {"agreed": [], "disputed": [], "open": [], "pinned": []}
    for t in turns:
        if t["kind"] == "pin":
            board["pinned"].append(t["text"])
        elif t["kind"] == "challenge" and t["speaker"] == "agent":
            board["disputed"].append(t["text"][:110])
        elif t["speaker"] == "user" and "?" in t["text"]:
            board["open"].append(t["text"][:110])
    agent_say = [t for t in turns if t["speaker"] == "agent" and t["kind"] == "say" and db.jl(t["cited_source_ids"], [])]
    board["agreed"] = [t["text"][:110] for t in agent_say[-3:]]
    for k in ("disputed", "open", "pinned"):
        board[k] = board[k][-4:]
    return board


def pin(sid, text):
    add_turn(sid, "user", text, kind="pin", phase="")


# ---------- end of call: recall, minutes, cards ----------
def _words(txt):
    return {w for w in re.findall(r"[a-z]{4,}", (txt or "").lower())}


def end_call(sid, recall, verdict=""):
    s = full_session(sid)
    turns = _turns(sid)
    pre = s["pretest"]
    pre_text = " ".join(pre.get("answers", []) + [pre.get("position", "")])
    corpus = _words(" ".join(x["takeaway"] + " " + x["title"] for x in s["sources"]) + " " +
                    " ".join(t["text"] for t in turns if t["speaker"] == "agent"))
    def overlap(t):
        w = _words(t)
        return round(min(10, 10 * len(w & corpus) / max(6, len(w)) * 1.5), 1) if w else 0.0
    scores = {"pretest": overlap(pre_text), "recall": overlap(recall), "explanation": None, "fix": None}
    user_turns = [t for t in turns if t["speaker"] == "user" and t["kind"] == "user"]
    contrib = {"spoke": len(user_turns), "questions": sum("?" in t["text"] for t in user_turns),
               "cited_source": sum(bool(re.search(r"https?://|\[S\d+\]", t["text"])) for t in user_turns),
               "changed_mind": sum(bool(re.search(r"changed my mind|i was wrong|actually", t["text"], re.I)) for t in user_turns)}
    minutes = None
    if llm.live() and not over_budget(sid):
        try:
            minutes = _minutes_live(s, turns, recall, scores)
        except Exception:
            minutes = None
    if not minutes:
        minutes = _minutes_demo(s, turns, recall)
    if scores["explanation"] is None:
        scores["explanation"] = minutes.get("explanation_score") or min(10, 3 + len(user_turns))
        scores["fix"] = minutes.get("explanation_fix") or "Cite a registered source for each claim you make."
    if minutes.get("recall_score") is not None:
        scores["recall"] = minutes["recall_score"]
    if minutes.get("pretest_score") is not None:
        scores["pretest"] = minutes["pretest_score"]
    full = {**minutes, "scores": scores, "contribution": contrib, "verdict": verdict,
            "gain": round(scores["recall"] - scores["pretest"], 1),
            "sources_by_agent": _sources_by_agent(s), "next_mode": _suggest_next_mode(s)}
    cards = full.pop("cards")
    for c in cards[:10]:
        db.execute("INSERT INTO cards(user_id,topic_id,session_id,question,answer,box,due_at) VALUES (1,?,?,?,?,1,?)",
                   (s["topic_id"], sid, c["q"], c["a"], db.now() + REVIEW_DAYS[1] * DAY))
    full["cards_created"] = len(cards[:10])
    db.execute("UPDATE sessions SET status='ended', ended_at=?, recall=?, verdict=?, minutes=? WHERE id=?",
               (db.now(), recall, verdict, json.dumps(full), sid))
    return full


def _sources_by_agent(s):
    out = {}
    for x in s["sources"]:
        name = next((a["name"] for a in s["agents"] if a["id"] == x["agent_id"]), "You")
        out.setdefault(name, []).append({k: x[k] for k in ("id", "title", "url", "site", "takeaway")})
    return out


def _suggest_next_mode(s):
    cur = MODE_BY_ID[s["mode_id"]]
    order = ["teaching" , "controversy", "struggle", "reciprocal", "tbl"]
    for m in MODE_BY_ID.values():
        if m["method"] != cur["method"] and m["solo_or_group"] == cur["solo_or_group"]:
            used = db.one("SELECT 1 FROM sessions s WHERE s.topic_id=? AND s.mode_id=?", (s["topic_id"], m["id"]))
            if not used:
                return {"id": m["id"], "label": m["label"]}
    return None


def _minutes_demo(s, turns, recall):
    agent_turns = [t for t in turns if t["speaker"] == "agent"]
    user_turns = [t for t in turns if t["speaker"] == "user" and t["kind"] == "user"]
    disputed = [t["text"][:140] for t in agent_turns if t["kind"] == "challenge"][:3]
    agreed = [t["text"][:140] for t in agent_turns if t["kind"] == "say"][:3]
    summary = [f"Topic: {s['topic']} in the '{s['mode']['label']}' mode.",
               f"{len(agent_turns)} agent turns and {len(user_turns)} contributions from you.",
               f"{len(s['sources'])} sources were registered across {len({x['agent_id'] for x in s['sources']})} owners.",
               "Phases covered: " + ", ".join(s["mode"]["phases"][: s["phase_idx"] + 1]) + ".",
               "Demo minutes: set ANTHROPIC_API_KEY for graded, written minutes."]
    cards = [{"q": f"What is the main idea behind '{s['topic']}'?", "a": (recall or "Write your own answer from the call.")[:300]}]
    for x in s["sources"][:6]:
        if x["takeaway"] and not x["takeaway"].startswith("[Demo]"):
            cards.append({"q": f"What does {x['site']} say about {s['topic']}?", "a": x["takeaway"]})
    cards.append({"q": f"Name one objection to the usual view of '{s['topic']}'.", "a": disputed[0] if disputed else "See the minutes."})
    cards.append({"q": f"Which evidence best supports your view on '{s['topic']}'?", "a": "Your answer, with a registered source."})
    cards.append({"q": f"Explain '{s['topic']}' to a novice in two sentences.", "a": (recall or "")[:300]})
    return {"summary": summary, "agreed": agreed, "disputed": disputed,
            "contributions": [t["text"][:140] for t in user_turns[:4]], "cards": cards}


def _minutes_live(s, turns, recall, scores):
    transcript = "\n".join(f"{'Learner' if t['speaker']=='user' else next((a['name'] for a in s['agents'] if a['id']==t['agent_id']),'?')}: {t['text']}" for t in turns[-80:])
    pre = s["pretest"]
    prompt = (f"Topic: {s['topic']}\nMode: {s['mode']['label']}\nPretest Q&A: {json.dumps(pre)}\nTranscript:\n{transcript}\n"
              f"Learner's closed-book recall:\n{recall}\n\n"
              "As grader and minute-taker reply ONLY with JSON: {\"summary\":[5 lines],\"agreed\":[..],\"disputed\":[..],"
              "\"contributions\":[learner contributions each with one correction],\"pretest_score\":0-10,\"recall_score\":0-10,"
              "\"explanation_score\":1-10,\"explanation_fix\":\"one specific fix\","
              "\"unsourced_claims\":[claims made without a registered source],"
              "\"cards\":[{\"q\":..,\"a\":..} 6 to 10 review cards]}")
    text, c = llm.complete("opus", "You are an accurate grader and minute-taker.", [{"role": "user", "content": prompt}], 2200)
    add_cost(s["id"], c)
    d = llm.parse_json(text, None)
    if not isinstance(d, dict) or not d.get("cards"):
        return None
    return d


# ---------- spaced review ----------
def due_cards(limit=20):
    return db.query("SELECT c.*, t.title AS topic FROM cards c JOIN topics t ON t.id=c.topic_id "
                    "WHERE c.due_at<=? ORDER BY c.due_at LIMIT ?", (db.now(), limit))


def answer_card(card_id, correct, confidence=None, typed=""):
    c = db.one("SELECT * FROM cards WHERE id=?", (card_id,))
    if not c:
        raise KeyError(card_id)
    box = min(5, c["box"] + 1) if correct else 1
    hist = db.jl(c["history"], [])
    hist.append({"t": db.now(), "ok": bool(correct), "conf": confidence, "typed": (typed or "")[:300]})
    db.execute("UPDATE cards SET box=?, due_at=?, history=? WHERE id=?",
               (box, db.now() + REVIEW_DAYS[box] * DAY, json.dumps(hist), card_id))
    _update_mastery(c["topic_id"])
    return db.one("SELECT * FROM cards WHERE id=?", (card_id,))


def _update_mastery(topic_id):
    """Mastery rises only with review accuracy, weighted toward recent answers - not time spent."""
    ans = []
    for c in db.query("SELECT history FROM cards WHERE topic_id=?", (topic_id,)):
        ans += db.jl(c["history"], [])
    ans.sort(key=lambda x: x["t"])
    recent = ans[-30:]
    if len(recent) < 3:
        return
    m = 100 * sum(x["ok"] for x in recent) / len(recent) * min(1, len(recent) / 10)
    db.execute("UPDATE topics SET mastery=? WHERE id=?", (round(m, 1), topic_id))


def streak():
    days = set()
    for c in db.query("SELECT history FROM cards"):
        for h in db.jl(c["history"], []):
            days.add(int(h["t"] // DAY))
    d, n = int(db.now() // DAY), 0
    if d not in days:
        d -= 1
    while d in days:
        n += 1
        d -= 1
    return n


def progress():
    topics = db.query("SELECT * FROM topics ORDER BY id DESC")
    modes_used = {}
    for r in db.query("SELECT s.topic_id, s.mode_id FROM sessions s WHERE s.status='ended'"):
        modes_used.setdefault(r["topic_id"], set()).add(r["mode_id"])
    acc = []
    for c in db.query("SELECT history FROM cards"):
        acc += db.jl(c["history"], [])
    acc.sort(key=lambda x: x["t"])
    series = [round(100 * sum(x["ok"] for x in acc[max(0, i - 9): i + 1]) / len(acc[max(0, i - 9): i + 1]))
              for i in range(len(acc))]
    calib = {k: {"n": 0, "ok": 0} for k in ("guess", "think", "sure")}
    for x in acc:
        if x.get("conf") in calib:
            calib[x["conf"]]["n"] += 1
            calib[x["conf"]]["ok"] += int(x["ok"])
    return {"calibration": calib, "weak": weak_spots(), "path": learning_path(),
            "topics": [{**t, "passport": sorted(modes_used.get(t["id"], []))} for t in topics],
            "accuracy_series": series, "streak": streak(),
            "sessions_done": db.one("SELECT COUNT(*) n FROM sessions WHERE status='ended'")["n"]}


PATH = ["struggle_solo", "teach_solo", "controversy_solo", "reciprocal_solo", "tbl_solo", "rival_group", "jigsaw_group", "controversy_group", "reciprocal_group", "tbl_group"]


def learning_path():
    """For each topic: the next mode in an interleaved order (try first, then teach, argue, ...) that has not been used yet."""
    out = []
    for t in db.query("SELECT * FROM topics ORDER BY id DESC LIMIT 8"):
        used = {r["mode_id"] for r in db.query("SELECT mode_id FROM sessions WHERE topic_id=? AND status='ended'", (t["id"],))}
        nxt = next((m for m in PATH if m not in used), None)
        out.append({"topic": t["title"], "mastery": t["mastery"], "done": len(used),
                    "next": {"id": nxt, "label": MODE_BY_ID[nxt]["label"], "tagline": MODE_BY_ID[nxt]["tagline"]} if nxt else None})
    return out


def weak_spots(limit=6):
    """Cards the learner missed, with the confident misses first (hypercorrection: the most valuable errors)."""
    rows = []
    for c in db.query("SELECT c.*, t.title AS topic FROM cards c JOIN topics t ON t.id=c.topic_id"):
        h = db.jl(c["history"], [])
        if h and not h[-1]["ok"]:
            rows.append({"topic": c["topic"], "question": c["question"], "answer": c["answer"],
                         "confident": h[-1].get("conf") == "sure"})
    rows.sort(key=lambda r: not r["confident"])
    return rows[:limit]


def export_markdown(sid):
    s = full_session(sid)
    m = s["minutes"] or {}
    L = [f"# {s['topic']}: {s['mode']['label']}", "", "## Summary"] + [f"{i + 1}. {x}" for i, x in enumerate(m.get("summary", []))]
    L += ["", "## Agreed"] + [f"- {x}" for x in m.get("agreed", [])] + ["", "## Disputed"] + [f"- {x}" for x in m.get("disputed", [])]
    L += ["", "## Your verdict", m.get("verdict") or "_not written_", "", "## Sources"]
    for name, xs in (m.get("sources_by_agent") or {}).items():
        L.append(f"### {name}")
        L += [f"- [{x['title']}]({x['url']}) ({x['site']})" for x in xs]
    L += ["", "## Review cards"] + [f"- **Q:** {c['question']}  \n  **A:** {c['answer']}" for c in db.query("SELECT question,answer FROM cards WHERE session_id=?", (sid,))]
    return "\n".join(L)


def export_cards_tsv(sid=None):
    rows = db.query("SELECT question,answer FROM cards" + (" WHERE session_id=?" if sid else ""), (sid,) if sid else ())
    clean = lambda x: (x or "").replace("\t", " ").replace("\n", " ")
    return "\n".join(f"{clean(r['question'])}\t{clean(r['answer'])}" for r in rows)
