"""Modes, roles, lanes and models, all defined as data."""

MODELS = {
    "opus": {"id": "claude-opus-5-5", "label": "Claude Opus 5.5", "in": 4.0, "out": 20.0},
    "sonnet": {"id": "claude-sonnet-5-5", "label": "Claude Sonnet 5.5", "in": 2.0, "out": 10.0},
    "haiku": {"id": "claude-haiku-5-5", "label": "Claude Haiku 5.5", "in": 0.10, "out": 0.50},
}

LANES = {
    "working_papers": {"label": "Working papers", "domains": ["nber.org", "ideas.repec.org", "ssrn.com", "cepr.org"]},
    "journals": {"label": "Journals and reviews", "domains": ["aeaweb.org", "jstor.org", "academic.oup.com"]},
    "official_data": {"label": "Official data and central banks",
                      "domains": ["rbi.org.in", "mospi.gov.in", "imf.org", "worldbank.org", "fred.stlouisfed.org"]},
    "policy": {"label": "Policy and commentary",
               "domains": ["voxeu.org", "brookings.edu", "piie.com", "ideasforindia.in"]},
    "news": {"label": "News and current events",
             "domains": ["reuters.com", "thehindubusinessline.com", "ft.com"]},
    "teaching": {"label": "Teaching and history",
                 "domains": ["core-econ.org", "ocw.mit.edu", "econlib.org", "archive.org"]},
    "uploads": {"label": "Your uploads", "domains": []},
}

# Role library. `lane` is the default lane; roles with lane None do not research.
ROLES = {
    "chair": {"title": "Chair", "name": "Maya", "color": "#f2b84b", "shape": "circle", "model": "sonnet", "lane": None,
              "voice": {"pitch": 1.05, "rate": 1.0, "gender": "f"},
              "job": "Run the call, frame questions, hand the floor to the learner, keep time."},
    "historian": {"title": "Historian", "name": "Arjun", "color": "#e07a5f", "shape": "square", "model": "sonnet",
                  "lane": "teaching", "voice": {"pitch": 0.8, "rate": 0.95, "gender": "m"},
                  "job": "Trace the idea from its origins to the classical statement of it."},
    "theorist": {"title": "Theorist", "name": "Ira", "color": "#81b29a", "shape": "triangle", "model": "sonnet",
                 "lane": "journals", "voice": {"pitch": 1.15, "rate": 1.0, "gender": "f"},
                 "job": "Explain the models and mechanisms."},
    "empiricist": {"title": "Empiricist", "name": "Dev", "color": "#6fa8dc", "shape": "diamond", "model": "sonnet",
                   "lane": "official_data", "voice": {"pitch": 0.9, "rate": 1.05, "gender": "m"},
                   "job": "Bring data and natural experiments."},
    "policy": {"title": "Policy analyst", "name": "Noor", "color": "#b48ead", "shape": "hexagon", "model": "sonnet",
               "lane": "policy", "voice": {"pitch": 1.0, "rate": 1.0, "gender": "f"},
               "job": "Connect the topic to governments and institutions."},
    "frontier": {"title": "Frontier scout", "name": "Kabir", "color": "#5ec8c8", "shape": "star", "model": "opus",
                 "lane": "working_papers", "voice": {"pitch": 0.95, "rate": 1.1, "gender": "m"},
                 "job": "Report what papers from the last 24 months say."},
    "critic": {"title": "Critic", "name": "Zara", "color": "#e5707e", "shape": "cross", "model": "sonnet",
               "lane": "news", "voice": {"pitch": 1.2, "rate": 1.05, "gender": "f"},
               "job": "Look for flaws, hidden assumptions and counter-examples."},
    "novice": {"title": "Novice", "name": "Pip", "color": "#d4c26a", "shape": "circle", "model": "sonnet", "lane": None,
               "voice": {"pitch": 1.3, "rate": 1.1, "gender": "f"},
               "job": "Ask naive but tricky questions; do not pretend to understand."},
    "coach": {"title": "Coach", "name": "Sam", "color": "#9ccc65", "shape": "square", "model": "sonnet", "lane": None,
              "voice": {"pitch": 0.85, "rate": 1.0, "gender": "m"},
              "job": "Score gaps in the learner's explanations and suggest one fix."},
    "tutor": {"title": "Tutor", "name": "Leela", "color": "#f2b84b", "shape": "circle", "model": "sonnet", "lane": "teaching",
              "voice": {"pitch": 1.0, "rate": 0.98, "gender": "f"},
              "job": "Set problems, give hints only, then teach using the learner's attempt."},
}

RULES = ("Cite every factual claim with its source tag like [S3]; only cite sources in the registry. "
         "Say 'I don't know' rather than guess. Claims without a registered source must be labelled 'from general knowledge'. "
         "Stay inside your lane unless asked. At most 120 words.")


def _m(id, method, solo, agents, phases, must, minutes, label, tagline, evidence, link=None):
    return {"id": id, "method": method, "solo_or_group": solo, "agents": agents, "phases": phases,
            "learner_must": must, "min_minutes": minutes, "label": label, "tagline": tagline,
            "evidence": evidence, "evidence_link": link}


A = lambda role, stance=None: {"role": role, "stance": stance}

PHASE_TEXT = {
    "warmup_attempt": "The learner attempts the problem with hints only; the tutor never gives the answer.",
    "attempt": "Each member presents their own (possibly wrong) attempt at the problem.",
    "compare": "Compare the attempts: where do they differ and what is each missing?",
    "consolidate": "Teach the canonical concept, building on the attempts that were made.",
    "prepare": "Each member explains what they studied from their own sources.",
    "teach": "The learner teaches; the audience asks naive and tricky questions.",
    "probe": "Probe the explanation for gaps with follow-up questions.",
    "score_gaps": "The coach names the gaps and one fix for each.",
    "rotate_teach": "One member at a time teaches their sub-topic to the others.",
    "warmup_position": "State your starting position before hearing anyone else.",
    "argue_for": "Present the strongest case FOR the proposition and take attacks.",
    "argue_against": "Present the strongest case AGAINST the proposition and take attacks.",
    "switch_sides": "Everyone switches sides and argues the opposite case.",
    "consensus": "Work toward one consensus paragraph the whole group can sign.",
    "predict": "Predict what the next section will say.",
    "question": "Ask a question about the section.",
    "clarify": "Clarify the hardest term or step.",
    "summarise": "Summarise the section in a few lines.",
    "read": "Pre-reading from the shared pack.",
    "quiz": "Closed-book readiness quiz, one question at a time.",
    "team_quiz": "The team retakes the quiz together and argues each answer.",
    "apply": "Apply the ideas to a real case.",
    "recall": "Closed-book recall.",
    "research": "Agents research their lanes.",
}

MODES = [
    _m("struggle_solo", "productive_failure", "solo", [A("tutor")],
       ["warmup_attempt", "compare", "consolidate", "recall"], ["attempt_problem", "explain_gap"], 20,
       "Struggle first", "Attempt a real problem before being taught.",
       "Problem-first beat instruction-first (meta-analysis of 53 studies; needs some prior knowledge).",
       "https://www.weforum.org/stories/2021/09/students-who-productively-fail-learn-more/"),
    _m("rival_group", "productive_failure", "group", [A("chair"), A("theorist"), A("empiricist"), A("tutor")],
       ["attempt", "compare", "consolidate", "recall"], ["attempt_problem", "compare_attempts"], 25,
       "Rival attempts", "Everyone attempts separately; compare failed solutions; a teacher consolidates.",
       "Productive failure meta-analysis (Sinha & Kapur 2021).",
       "https://www.weforum.org/stories/2021/09/students-who-productively-fail-learn-more/"),
    _m("teach_solo", "learning_by_teaching", "solo", [A("novice"), A("coach")],
       ["prepare", "teach", "probe", "score_gaps", "recall"], ["explain_topic", "answer_questions"], 20,
       "Teach the novice", "Explain to a confused student; a coach scores your gaps.",
       "Expecting to teach beat expecting a test, d≈0.55–0.59 (Fiorella & Mayer).",
       "https://alexandria.ucsb.edu/lib/ark:/48907/f3ms3qvb"),
    _m("jigsaw_group", "learning_by_teaching", "group", [A("chair"), A("historian"), A("theorist"), A("empiricist")],
       ["prepare", "rotate_teach", "probe", "recall"], ["teach_subtopic", "ask_questions"], 30,
       "Rotating teacher", "Jigsaw: everyone studies one sub-topic and teaches it.",
       "Expecting to teach beat expecting a test, d≈0.55–0.59 (Fiorella & Mayer).",
       "https://alexandria.ucsb.edu/lib/ark:/48907/f3ms3qvb"),
    _m("controversy_solo", "structured_academic_controversy", "solo", [A("critic", "against"), A("coach")],
       ["warmup_position", "argue_for", "argue_against", "switch_sides", "consensus", "recall"],
       ["state_position", "argue_assigned_side", "write_verdict"], 25,
       "Both sides", "Write the case for, get attacked, switch sides, write a verdict.",
       "Higher achievement and reasoning than debate or concurrence-seeking (Johnson & Johnson).",
       "https://learner.org/?p=9678"),
    _m("controversy_group", "structured_academic_controversy", "group",
       [A("chair"), A("theorist", "for"), A("empiricist", "against"), A("critic", "against")],
       ["warmup_position", "research", "argue_for", "argue_against", "switch_sides", "consensus", "recall"],
       ["state_position", "argue_assigned_side", "write_consensus"], 25,
       "Two pairs", "You and an agent defend one side against two agents; sides swap; one consensus paragraph.",
       "Higher achievement and reasoning than debate or concurrence-seeking (Johnson & Johnson).",
       "https://learner.org/?p=9678"),
    _m("reciprocal_solo", "reciprocal_teaching", "solo", [A("tutor")],
       ["predict", "question", "clarify", "summarise", "recall"], ["predict", "question", "clarify", "summarise"], 20,
       "Four moves", "Predict, question, clarify, summarise each section; a tutor responds.",
       "Median effect 0.32 on standardised tests, 0.88 on researcher tests (Rosenshine & Meister 1994).",
       "https://synapsesocial.com/papers/W2138255374"),
    _m("reciprocal_group", "reciprocal_teaching", "group", [A("chair"), A("historian"), A("theorist"), A("policy")],
       ["predict", "question", "clarify", "summarise", "recall"], ["lead_one_section", "four_moves"], 30,
       "Rotating leader", "Each member leads a section with the four moves.",
       "Median effect 0.32 on standardised tests, 0.88 on researcher tests (Rosenshine & Meister 1994).",
       "https://synapsesocial.com/papers/W2138255374"),
    _m("tbl_solo", "team_based_learning", "solo", [A("coach"), A("empiricist")],
       ["read", "quiz", "apply", "recall"], ["pass_quiz", "solve_case"], 25,
       "Read, test, apply", "Pre-reading, closed-book quiz, then a real case with a coach.",
       "Preparation, readiness tests, application (BMC Med Educ); retention evidence mixed.",
       "https://link.springer.com/doi/10.1186/s12909-025-07175-x"),
    _m("tbl_group", "team_based_learning", "group", [A("chair"), A("theorist"), A("policy"), A("critic"), A("coach")],
       ["read", "quiz", "team_quiz", "apply", "recall"], ["pass_quiz", "argue_answers", "solve_case"], 35,
       "Team quiz and case", "Quiz alone, retake as a team arguing each answer, then solve a case.",
       "Preparation, readiness tests, application (BMC Med Educ); retention evidence mixed.",
       "https://link.springer.com/doi/10.1186/s12909-025-07175-x"),
]
MODE_BY_ID = {m["id"]: m for m in MODES}

REVIEW_DAYS = {1: 1, 2: 3, 3: 7, 4: 14, 5: 30}

# Neural voices (Microsoft Edge online voices via the edge-tts package): one distinct, natural voice per role.
TTS = {'chair': ('en-IN-NeerjaNeural', '+0%', '+0Hz'), 'historian': ('en-GB-RyanNeural', '-4%', '+0Hz'), 'theorist': ('en-US-JennyNeural', '+0%', '+0Hz'), 'empiricist': ('en-IN-PrabhatNeural', '+0%', '+0Hz'), 'policy': ('en-GB-SoniaNeural', '+0%', '+0Hz'), 'frontier': ('en-US-GuyNeural', '+4%', '+0Hz'), 'critic': ('en-US-AriaNeural', '+3%', '+0Hz'), 'novice': ('en-US-AnaNeural', '+3%', '+4Hz'), 'coach': ('en-US-ChristopherNeural', '-2%', '+0Hz'), 'tutor': ('en-AU-NatashaNeural', '-2%', '+0Hz')}
