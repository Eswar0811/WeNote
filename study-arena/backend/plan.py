"""Per-phase scripts ("beats") that make each mode behave like its method.

A beat is either an agent beat (who speaks + a directive for Claude + an offline demo line)
or a learner beat (a task the learner must complete before the call moves on).
`who` is a list of role preferences, or a token: @experts (every researching expert, one beat each),
@rot (an expert chosen by phase, so the leader rotates), @for / @against (stance holders).
"""

EXPERT_ROLES = ("historian", "theorist", "empiricist", "policy", "frontier", "critic")


def A(who, dir, demo, **kw):
    return {"who": who, "dir": dir, "demo": demo, **kw}


def L(task, key="answer"):
    return {"learner": True, "task": task, "key": key}


BEATS = {
    # ---- productive failure
    "warmup_attempt": [
        A(["tutor"], "Pose ONE concrete, solvable problem on the topic that a learner with partial knowledge will struggle with. Do not teach or reveal the answer.",
          "Here is your problem on {topic}: imagine the key rule behind it changes tomorrow. Who gains, who loses, and why? Don't look anything up."),
        L("Attempt the problem. A messy first try is the whole point; hints only from the tutor.", "attempt"),
        A(["tutor"], "Give exactly ONE hint pointing at what the learner's attempt missed. Do not give the answer.",
          "One hint, no answer. You wrote: “{user_said}”. Ask who responds first, and what that changes."),
        L("Revise your attempt using the hint.", "revision"),
        A(["tutor"], "Name what is promising in the revised attempt and what is still missing. Do not teach yet.",
          "Better. You now see the mechanism, but the evidence is thin. Let's compare with the real picture."),
    ],
    "attempt": [
        A(["chair", "tutor"], "Pose ONE concrete problem on the topic. Everyone attempts separately before comparing.",
          "Here is the problem on {topic}: a rule changes overnight; predict the winners and losers. Everyone attempts it alone first."),
        L("Write your own attempt first, before you hear anyone else's.", "attempt"),
        A(["@experts"], "Present YOUR own attempt at the problem from your specialism. It may be incomplete or partly wrong; state your assumptions. Cite a source if you use one.",
          "My attempt, as the {title}: I assume the effect is mostly {lane}. Evidence: {take}. I may be missing the second-round effects."),
    ],
    "compare": [
        A(["chair", "tutor"], "Compare the attempts so far (the learner's and the agents'). Name two real differences and one thing every attempt missed.",
          "Comparing attempts: yours leaned on one mechanism, mine on another, and nobody covered second-round effects."),
        L("What is the biggest difference between your attempt and the others? One thing you would change.", "reflect"),
    ],
    "consolidate": [
        A(["tutor", "chair"], "Now teach the canonical concept, building on the learner's attempt. Cite a registered source.",
          "Now the concept, built on your attempt “{user_said}”: the core idea is in {site}. {take}"),
        L("Restate the concept in your own words, as if to a friend.", "restate"),
        A(["tutor", "chair"], "Give feedback on the restatement: one thing right, one fix.",
          "Good restatement. One fix: say why the mechanism works, not just that it does."),
    ],
    # ---- learning by teaching
    "prepare": [
        A(["chair", "coach", "novice"], "Present the shared pack: the 3 most important findings from the registered sources, citing them.",
          "Shared pack for {topic}: the key findings are in {site}. {take}"),
        A(["@experts"], "Present the single most important finding from your lane in under 100 words, citing a registered source.",
          "From {lane}: {take}"),
        L("Which finding surprised you most, and how will you explain it? Outline in 2-3 lines.", "outline"),
    ],
    "teach": [
        A(["novice"], "You are a confused beginner. Ask the learner to explain the topic from scratch; admit you know nothing.",
          "Hi, I know nothing about {topic}. Can you explain it as if I'm twelve?"),
        L("Teach {topic} to the novice from scratch (5-8 sentences, one example).", "teach1"),
        A(["novice"], "React as a novice to what you just heard; ask ONE naive-but-tricky question that exposes a gap.",
          "Hmm. You said “{user_said}”. But why would that be true? What if it wasn't?"),
        L("Answer the novice's question simply.", "teach2"),
        A(["novice"], "Ask a harder follow-up that needs evidence or an example.",
          "Okay, so how do we actually know that? Is there a real example or data?"),
        L("Answer with an example or evidence.", "teach3"),
    ],
    "probe": [
        A(["novice", "critic", "chair"], "Probe the learner's explanation with ONE sharp follow-up question about its weakest point.",
          "I'm stuck on one thing: you said “{user_said}”. What exactly would change that?"),
        L("Answer the question.", "probe1"),
        A(["novice", "critic", "chair"], "Probe a second weak point with a different question.",
          "And what would someone who disagrees say?"),
        L("Answer again, citing a source if you can.", "probe2"),
    ],
    "score_gaps": [
        A(["coach", "chair"], "As coach: name TWO specific gaps in the learner's explanations, give a score /10 for accuracy, completeness and evidence, and ONE fix. Cite a registered source for any correction.",
          "Coach's read: accuracy fine, completeness thin, evidence missing. Fix: back one claim with {site}. {take}"),
        L("Fix one gap: re-explain that part with the fix applied.", "fix"),
        A(["coach", "chair"], "Re-score after the fix, in two sentences.",
          "Better: up a point. Evidence now present; keep defining terms first."),
    ],
    "rotate_teach": [
        A(["@experts"], "Teach your sub-topic to the group in under 100 words, as the rotating teacher, citing a registered source, then ask the learner one check question.",
          "My sub-topic from {lane}: {take} Quick check for you: what is the one thing to remember?"),
        L("Answer the check question, or teach it back in one line.", "teachback"),
    ],
    # ---- structured academic controversy
    "warmup_position": [
        A(["chair"], "Frame the topic as ONE debatable proposition and ask the learner for their starting position before anyone else speaks.",
          "Let's frame {topic} as a proposition we can argue for or against. Before anyone speaks: where do you stand?"),
        L("State your position in 1-2 sentences, and your confidence (0-100%).", "position"),
        A(["chair"], "Acknowledge the position and explain how the debate will run.",
          "Noted: “{user_said}”. We will argue both sides, then switch."),
    ],
    "research": [
        A(["chair"], "Summarise the shared pack: where sources agree and disagree, citing them.",
          "From the shared pack on {topic}: sources agree on the basics and disagree on size and timing."),
        A(["@experts"], "Give your strongest piece of evidence for or against the proposition, citing a registered source, under 90 words.",
          "My strongest evidence from {lane}: {take}"),
    ],
    "argue_for": [
        A(["@for", "theorist", "historian"], "Present the strongest case FOR the proposition in under 110 words, citing sources.",
          "The case for: {take} That is why I support it."),
        L("You are on the FOR side: write your strongest case in 3-5 sentences.", "case_for"),
        A(["@against", "critic", "empiricist"], "Attack the learner's case: the single biggest weakness, with a counter-example or evidence.",
          "Your case: “{user_said}”. The weakness: {take} What is your reply?"),
        L("Reply to the attack.", "rebut_for"),
    ],
    "argue_against": [
        A(["@against", "critic", "empiricist"], "Present the strongest case AGAINST the proposition in under 110 words, citing sources.",
          "The case against: {take} That is why I oppose it."),
        L("You are now on the AGAINST side: write your strongest case in 3-5 sentences.", "case_against"),
        A(["@for", "theorist", "historian"], "Attack the learner's case: the single biggest weakness, with evidence.",
          "Your case: “{user_said}”. The weak spot: {take} How do you respond?"),
        L("Reply to the attack.", "rebut_against"),
    ],
    "switch_sides": [
        A(["chair"], "Announce the switch: everyone now argues the OPPOSITE of what they argued. Name what each side has conceded so far.",
          "Switch! Everyone now argues the opposite side of what they argued before."),
        L("Argue the side you did NOT start with, using your opponents' best evidence.", "switched"),
        A(["critic", "@against", "empiricist"], "Test the switched argument: say what it got right and what it ignored.",
          "You argued “{user_said}”. Fair, but it ignores: {take}"),
    ],
    "consensus": [
        A(["chair"], "Draft one consensus paragraph the whole group could sign, noting what remains disputed. Under 110 words.",
          "Draft consensus on {topic}: the evidence supports the core claim but the size depends on conditions; still disputed: timing and who bears the cost."),
        L("Write YOUR consensus paragraph (3-5 sentences) the whole group could sign.", "consensus"),
        A(["chair"], "Merge the learner's paragraph with the draft; list what is still open.",
          "Merged with yours: “{user_said}”. Open questions remain on timing and size."),
    ],
    # ---- reciprocal teaching (leader rotates by phase)
    "predict": [
        A(["@rot", "tutor"], "As leader, introduce section 1 of the topic in two sentences from a registered source, then STOP and ask the learner to predict what comes next.",
          "Section one, from {site}: {take} Before I read on: what do you predict comes next?"),
        L("PREDICT: what do you think the next part will say?", "predict"),
        A(["@rot", "tutor"], "Respond to the prediction: what was right, what was missed, then reveal the next part briefly, citing a source.",
          "Your prediction “{user_said}” is partly right. What the source says: {take}"),
    ],
    "question": [
        L("QUESTION: ask one real question about this section (a test-style question, not yes/no).", "question"),
        A(["@rot", "tutor"], "Answer the learner's question, citing a registered source, and say whether it was a good question and why.",
          "Good question: “{user_said}”. The source says: {take}"),
    ],
    "clarify": [
        A(["@rot", "tutor"], "Pick the hardest term or step in this section and ask the learner to clarify it.",
          "The trickiest idea here is the mechanism in {site}. Can you clarify it?"),
        L("CLARIFY: explain the hardest term or step in plain words.", "clarify"),
        A(["@rot", "tutor"], "Correct or confirm the clarification in two sentences.",
          "Clear, mostly. One correction: be precise about cause and effect."),
    ],
    "summarise": [
        L("SUMMARISE: sum up this section in 2-3 lines.", "summary"),
        A(["@rot", "tutor"], "Score the summary: what it kept, what it dropped. Then add one point another member would add.",
          "Your summary kept the core and dropped the evidence. Add: {take}"),
    ],
    # ---- team-based learning
    "read": [
        A(["chair", "coach"], "Present the pre-reading: the 4 key ideas from the registered sources, with citations.",
          "Pre-reading for {topic}: see the shared pack. Key idea: {take}"),
        A(["@experts"], "Add the one idea from your lane the learner must know for the quiz, citing a registered source.",
          "From {lane}: {take}"),
        L("Close the pack in your head: list the 3 ideas you will need for the quiz.", "notes"),
    ],
    "quiz": [
        A(["coach", "chair"], "Closed-book readiness quiz, question 1 of 3. Ask ONE specific question answerable from the sources. Do not give the answer.",
          "Quiz Q1 (closed book): in your own words, what is the core mechanism behind {topic}?"),
        L("Answer Q1 from memory.", "q1"),
        A(["coach", "chair"], "Grade Q1 (correct / partly / wrong) with the right answer and a citation, then ask question 2 of 3.",
          "Graded Q1: partly right. Source: {take} Quiz Q2: what evidence supports it?"),
        L("Answer Q2 from memory.", "q2"),
        A(["coach", "chair"], "Grade Q2 with the right answer and a citation, then ask question 3 of 3.",
          "Graded Q2. Source: {take} Quiz Q3: name one limit or exception."),
        L("Answer Q3 from memory.", "q3"),
        A(["coach", "chair"], "Grade Q3 and give the total score out of 3.",
          "Graded Q3. Total: see your answers against the sources."),
    ],
    "team_quiz": [
        A(["chair"], "Re-ask quiz question 1 for the team. Each member will answer and argue.",
          "Team round: Q1 again. Everyone commits to an answer, then we argue."),
        A(["@experts"], "Give your team answer to Q1 and defend it in one or two sentences, citing a source; disagree with at least one other if you can.",
          "My answer, from {lane}: {take}"),
        L("Argue which team answer is best, and why.", "team_argue"),
        A(["chair"], "Resolve the argument: the best answer, with the source that settles it.",
          "Settled by the evidence: {take}"),
    ],
    "apply": [
        A(["coach", "chair"], "Present a realistic CASE where the ideas apply (grounded in the sources). Ask the learner for a recommendation.",
          "Case: a decision-maker faces exactly the {topic} problem. {take} What do you recommend?"),
        L("Recommend a course of action and justify it with at least one source.", "apply"),
        A(["critic", "chair"], "Challenge the recommendation: its biggest risk or hidden assumption.",
          "Your recommendation: “{user_said}”. Risk: it assumes the effect holds everywhere."),
        L("Defend or adjust your recommendation.", "apply2"),
        A(["coach", "chair"], "Score the application out of 10 with one fix.",
          "Application: solid, 7/10. Fix: quantify the trade-off."),
    ],
    # ---- every mode ends here
    "recall": [
        A(["@all"], "Closing round: in under 60 words, say what you now believe about the topic and what you are still unsure of.",
          "What I now believe about {topic}: the evidence points one way, but I'm unsure about {lane} details."),
        A(["chair", "tutor", "coach"], "Offer to wrap up: tell the learner they can keep going or press End call for the closed-book recall. Never end the call yourself.",
          "We have covered what this mode asks of us. Keep going, or press End call when you want your closed-book recall."),
    ],
}


def roles_in(session):
    return [a for a in session["agents"]]


def beats_for(session):
    """Resolve the current phase's beats against the actual panel."""
    phase = session["phase"]
    agents = session["agents"]
    experts = [a for a in agents if a["role"] in EXPERT_ROLES]
    by_role = {}
    for a in agents:
        by_role.setdefault(a["role"], a)
    out = []

    def pick(who):
        for w in who:
            if w == "@rot" and experts:
                return experts[session["phase_idx"] % len(experts)]
            if w == "@for":
                m = [a for a in agents if a["stance"] == "for"]
                if m:
                    return m[0]
            elif w == "@against":
                m = [a for a in agents if a["stance"] == "against"]
                if m:
                    return m[0]
            elif w in by_role:
                return by_role[w]
        return agents[0] if agents else None

    for b in BEATS.get(phase, []):
        if b.get("learner"):
            out.append(b)
        elif b["who"] == ["@experts"]:
            for a in (experts or [pick(["coach", "chair", "tutor"])]):
                out.append({**b, "agent_id": a["id"]})
        elif b["who"] == ["@all"]:
            for a in agents:
                out.append({**b, "agent_id": a["id"]})
        else:
            a = pick(b["who"])
            out.append({**b, "agent_id": a["id"]})
    return out


TIPS = {   # what a good answer contains: shown under each learner task
    "attempt": ["State your assumptions", "Predict who gains and who loses", "Say why"],
    "teach1": ["Plain words, no jargon", "One concrete example", "Say why it matters"],
    "case_for": ["A clear claim", "A reason or mechanism", "A piece of evidence [S#]"],
    "case_against": ["A clear claim", "A reason or mechanism", "A piece of evidence [S#]"],
    "position": ["One sentence", "Your confidence 0-100%"],
    "consensus": ["What everyone can accept", "What is still disputed", "Evidence you rely on"],
    "predict": ["Commit to a guess", "Say why you expect it"],
    "question": ["Ask why or how, not yes/no"],
    "summary": ["2-3 lines", "Main idea + one supporting point"],
    "apply": ["A recommendation", "Because of idea X", "Cite a source", "Name one risk"],
    "q1": ["Closed book: answer from memory"], "q2": ["Closed book: answer from memory"], "q3": ["Closed book: answer from memory"],
}
DEFAULT_TIPS = ["A claim", "A reason", "An example or source"]
