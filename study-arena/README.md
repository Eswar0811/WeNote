# Study Arena

Study any topic with a team of AI agents in one of 10 research-backed learning modes (see the blueprint).
This is the Phase 1 + front-end build: text roundtable with deduplicated, lane-restricted web sources,
a call room with turn manager, minutes, and spaced review. Voice uses the browser's speech APIs (prototype path from the blueprint).

## Run
```bash
pip install -r requirements.txt
export ANTHROPIC_API_KEY=sk-ant-...   # optional; or paste it in the app (top-right pill). Without it: demo mode
uvicorn backend.main:app --port 8000
```
Open http://localhost:8000. Tests: `python -m pytest tests`.

Env vars: `ARENA_SESSION_BUDGET` (USD, default 4), `ARENA_DB` (sqlite path), `ARENA_FORCE_DEMO=1`.

## No paid API? (free and local options)
Click the pill at the top right, **Connect an AI**, and choose a provider:
- **Ollama** (local, free, offline): install Ollama, `ollama pull llama3.1`, choose the Ollama preset. No key.
- **Groq / OpenRouter / Gemini** free tiers: paste the free key. Limits and model names change often; check the provider's page.
- **Anthropic Claude**: best quality, paid, includes native domain-restricted web search.

Research without Anthropic uses free open sources per lane (Wikipedia, arXiv, Crossref, World Bank documents, GDELT news,
OpenAlex with a free key) and summarises only their own abstracts. The AI just talks, grades and writes minutes.
Those adapters were unit-tested against mocked responses; they have not been run against the live services from the build sandbox.
With no AI at all the app still runs in scripted demo mode (and still pulls real abstracts when the network allows).

## Learning features
Interleaved learning path per topic, typed-recall reviews with confidence ratings (calibration and "confident misses"),
task tips and a nudge for too-short answers, Anki and Markdown export.

## Voices
One distinct neural voice per agent (Microsoft Edge online voices through the `edge-tts` package, including Indian-English
voices). If that service is unreachable the app falls back to the best voices installed in your browser, assigned uniquely
per agent; you can change each one in the call's Voices tab.

## Scripted modes
`backend/plan.py` gives every phase of all 10 modes a script of agent beats and learner tasks, so each method actually runs
(for example: novice questions in *Teach the novice*, side-switching in *Both sides*, graded Q1-Q3 in *Read, test, apply*).
The call only moves on once the learner has done each task; interruptions get a direct reply and the script waits.

## Demo vs live
- **Live** (key set): each agent calls the Messages API with the web search tool restricted to its lane's `allowed_domains`;
  agents may only register URLs the search tool returned; turns, minutes and cards come from Claude (Sonnet 5.5 / Opus 5.5 / Haiku 5.5).
  Live paths have not been exercised against the real API in this build.
- **Demo**: no network calls; sources are links to the lanes' own search pages (labelled as such), turns/minutes are templated.

## Layout
`backend/` catalog (modes/roles/lanes as data), registry (URL/DOI normalisation + dedupe), engine (research, turn manager, minutes, Leitner cards), `frontend/` single-page UI.
Not built yet: LiveKit voice, Redis queue, Postgres/pgvector, real classmates.
