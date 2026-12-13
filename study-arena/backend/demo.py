"""Offline stand-in for the Claude calls so the whole app works without an API key.

Demo sources are links to the lanes' real search pages for the topic - clearly labelled
as search links, never invented papers.
"""
from urllib.parse import quote_plus

SEARCH_URL = {
    "nber.org": "https://www.nber.org/search?q={q}",
    "ideas.repec.org": "https://ideas.repec.org/cgi-bin/htsearch?q={q}",
    "ssrn.com": "https://papers.ssrn.com/sol3/results.cfm?txtKey_Words={q}",
    "cepr.org": "https://cepr.org/search?search_api_fulltext={q}",
    "aeaweb.org": "https://www.aeaweb.org/search?q={q}",
    "jstor.org": "https://www.jstor.org/action/doBasicSearch?Query={q}",
    "academic.oup.com": "https://academic.oup.com/search-results?q={q}",
    "rbi.org.in": "https://www.rbi.org.in/Scripts/SearchResults.aspx?q={q}",
    "mospi.gov.in": "https://mospi.gov.in/search?q={q}",
    "imf.org": "https://www.imf.org/en/Search#q={q}",
    "worldbank.org": "https://www.worldbank.org/en/search?q={q}",
    "fred.stlouisfed.org": "https://fred.stlouisfed.org/searchresults/?st={q}",
    "voxeu.org": "https://cepr.org/voxeu/search?search_api_fulltext={q}",
    "brookings.edu": "https://www.brookings.edu/search/?s={q}",
    "piie.com": "https://www.piie.com/search?search_api_fulltext={q}",
    "ideasforindia.in": "https://www.ideasforindia.in/search?q={q}",
    "reuters.com": "https://www.reuters.com/site-search/?query={q}",
    "thehindubusinessline.com": "https://www.thehindubusinessline.com/search/?q={q}",
    "ft.com": "https://www.ft.com/search?q={q}",
    "core-econ.org": "https://www.core-econ.org/search?q={q}",
    "ocw.mit.edu": "https://ocw.mit.edu/search/?q={q}",
    "econlib.org": "https://www.econlib.org/?s={q}",
    "archive.org": "https://archive.org/search?query={q}",
}


def sources_for(topic, lane_label, domains, agent_name):
    out = []
    for d in domains[:3]:
        tpl = SEARCH_URL.get(d, "https://" + d + "/?q={q}")
        out.append({
            "url": tpl.format(q=quote_plus(topic)),
            "title": f"{d}: search results for “{topic}”",
            "page_age": "",
            "takeaway": f"[Demo] Search page on {d} ({lane_label}). Set ANTHROPIC_API_KEY for real, read sources.",
            "quote": "",
        })
    return out


def brief(agent, topic, sub_question, sources):
    return {"brief": f"{agent['name']} ({agent['role']}) studies: {sub_question}. "
                     f"Sources are demo search links in the lane '{agent['lane_label']}'.",
            "position": f"The {agent['role'].lower()} view of '{topic}' needs evidence from {agent['lane_label']}."}


def sub_questions(topic, n):
    base = [f"What is the core mechanism behind {topic}?", f"What does the data say about {topic}?",
            f"How did the thinking on {topic} develop?", f"What do institutions and policy say about {topic}?",
            f"What is the latest research on {topic}?"]
    return base[:max(n, 1)]


def pretest(topic):
    return [f"In your own words, what is '{topic}' about?",
            f"What is one cause or mechanism you think drives '{topic}'?",
            f"What would be the strongest objection to the usual view of '{topic}'?"]


LINES = {
    "chair": ["Let's frame this: {topic}. {phase} Over to you, {user}: what's your first reaction?",
              "Good. Let's keep it tight. {phase} Who wants to respond?",
              "Pausing there. {phase} Does anyone disagree with that?"],
    "tutor": ["Here's a problem: suppose the main assumption about {topic} fails. What changes? Take a first stab; hints only from me.",
              "Hint: think about who bears the cost and who responds first.",
              "Now let's use your attempt. {phase}"],
    "novice": ["I'm confused. Why does {topic} matter at all? Can you explain without jargon?",
               "But what if that's wrong? How would anyone know?",
               "Can you give me a concrete example?"],
    "coach": ["Gap spotted: you asserted a mechanism but gave no evidence. Fix: cite one source.",
              "Good explanation of the idea. One fix: define your key term before you use it.",
              "Score so far: 6/10. Accuracy fine; completeness thin. {phase}"],
    "critic": ["I'll push back: that claim hides an assumption. Who says the effect is that large? {phase}",
               "Counter-example: it can fail when the conditions differ. What's your evidence?",
               "That still doesn't answer the objection. Be specific."],
    "default": ["From my lane ({lane}), here's what I found on {topic}: {take} {phase}",
                "Building on that, my sources in {lane} suggest a more careful reading. {take}",
                "I'd add one point from {lane}: the evidence is mixed. {take}"],
}

CHALLENGE_ROLES = {"critic", "novice", "coach"}


def turn_text(agent, topic, phase_hint, user_name, lane_label, take, idx, user_said=None):
    pool = LINES.get(agent["role_key"], LINES["default"])
    t = pool[idx % len(pool)]
    reply = ""
    if user_said:
        reply = f"You said “{user_said[:90]}”. "
    return reply + t.format(topic=topic, phase=phase_hint, user=user_name, lane=lane_label, take=take)
