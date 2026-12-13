"use strict";
const $app = document.getElementById("app");
const S = { cfg: null, poll: null, tick: null, muted: new Set(), call: null };
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const sleep = ms => new Promise(r => setTimeout(r, ms));
const api = async (path, method = "GET", body) => {
  const r = await fetch("/api" + path, { method, headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });
  if (!r.ok) { let m = r.statusText; try { m = (await r.json()).detail || m; } catch (e) {} const e = new Error(m); e.status = r.status; throw e; }
  return r.json();
};
const METHOD = {
  productive_failure: { ic: "🧗", c: "#ff8a5d", n: "Productive failure" },
  learning_by_teaching: { ic: "🎓", c: "#37e0c1", n: "Learning by teaching" },
  structured_academic_controversy: { ic: "⚖️", c: "#ff6fb5", n: "Structured controversy" },
  reciprocal_teaching: { ic: "🔁", c: "#8b7bff", n: "Reciprocal teaching" },
  team_based_learning: { ic: "🧩", c: "#ffc857", n: "Team-based learning" } };
const STEPS = ["Topic", "Mode", "Panel", "Research", "Warm-up", "Call", "Minutes"];
const stepper = n => `<div class="steps" aria-label="Progress">${STEPS.map((s, i) => `<span class="${i < n ? "done" : i === n ? "on" : ""}">${i < n ? "✓ " : ""}${s}</span>`).join("")}</div>`;

// ---------- avatars: illustrated faces, one colour + one shape per agent ----------
const SKIN = ["#f1c9a5", "#d9a47c", "#a8714c", "#e8b896", "#7d4e33", "#f4d4b8"];
const HAIR = ["#1d1a24", "#3b2a20", "#6b4226", "#2b2f4a", "#8a8a96", "#b5651d"];
function avatar(a, size = 72, extra = "") {
  const h = (a.role.length * 7 + a.name.charCodeAt(0)) | 0, skin = SKIN[h % 6], hair = HAIR[(h >> 1) % 6], style = h % 3, long = ["chair", "theorist", "policy", "critic", "novice", "tutor"].includes(a.role);
  const hairBack = long ? `<path d="M22 58 Q18 18 50 16 Q82 18 78 58 L78 78 L22 78Z" fill="${hair}"/>` : "";
  const hairTop = style === 0 ? `<path d="M26 44 Q28 18 50 18 Q72 18 74 44 Q62 30 50 32 Q38 30 26 44Z" fill="${hair}"/>`
    : style === 1 ? `<path d="M25 46 Q24 16 52 17 Q78 18 75 46 Q70 28 46 30 Q34 32 25 46Z" fill="${hair}"/><circle cx="50" cy="14" r="7" fill="${hair}"/>`
    : `<path d="M25 48 Q22 14 50 15 Q78 14 75 48 Q72 34 50 34 Q28 34 25 48Z" fill="${hair}"/>`;
  const glasses = ["theorist", "empiricist", "critic", "coach"].includes(a.role) ? `<g fill="none" stroke="#222" stroke-width="2"><circle cx="40" cy="50" r="7"/><circle cx="60" cy="50" r="7"/><path d="M47 50h6"/></g>` : "";
  return `<div class="av ${extra}" style="--c:${a.color};--s:${size}px" aria-hidden="true"><svg viewBox="0 0 100 100">${hairBack}
    <path d="M12 100 Q14 74 50 72 Q86 74 88 100Z" fill="${a.color}" stroke="rgba(0,0,0,.25)" stroke-width="1"/><rect x="43" y="62" width="14" height="14" rx="5" fill="${skin}"/>
    <ellipse cx="50" cy="48" rx="23" ry="26" fill="${skin}"/>${hairTop}
    <g class="eyes"><circle cx="40" cy="50" r="3" fill="#1a1a1a"/><circle cx="60" cy="50" r="3" fill="#1a1a1a"/></g>${glasses}
    <path d="M36 43 Q40 41 44 43M56 43 Q60 41 64 43" stroke="${hair}" stroke-width="2" fill="none" stroke-linecap="round"/>
    <ellipse class="mouth" cx="50" cy="63" rx="7" ry="4.5" fill="#7a2e3a"/><ellipse cx="35" cy="58" rx="4" ry="2.5" fill="#ff8aa0" opacity=".35"/><ellipse cx="65" cy="58" rx="4" ry="2.5" fill="#ff8aa0" opacity=".35"/></svg>
    <span class="badge" title="${esc(a.title)}"><i class="shape-${a.shape}"></i></span></div>`;
}
const favicon = d => `https://www.google.com/s2/favicons?sz=32&domain=${encodeURIComponent(d)}`;

// ---------- voice engine: neural voices from the server when reachable, best browser voices otherwise ----------
const Voice = {
  on: localStorage.getItem("arena.voice") !== "off", rate: +(localStorage.getItem("arena.rate") || 1), neural: null, token: 0, audio: null,
  pref: JSON.parse(localStorage.getItem("arena.voices") || "{}"), browserVoices: [],
  async init() {
    try { this.neural = (await api("/tts/status")).neural; } catch (e) { this.neural = false; }
    const load = () => { this.browserVoices = (speechSynthesis?.getVoices?.() || []).filter(v => /^en/i.test(v.lang)); };
    load(); if (window.speechSynthesis) speechSynthesis.onvoiceschanged = load;
  },
  score(v) {
    let s = 0; const n = v.name;
    if (/natural|neural|online/i.test(n)) s += 12; if (/premium|enhanced|siri/i.test(n)) s += 9; if (/google/i.test(n)) s += 5;
    if (/samantha|karen|moira|serena|tessa|aria|jenny|sonia|libby|ryan|guy|daniel|neerja|prabhat|ava|allison|oliver|zira(?!x)/i.test(n)) s += 4;
    if (/en-IN/i.test(v.lang)) s += 3; if (/en-(GB|US|AU)/i.test(v.lang)) s += 2;
    if (/espeak|compact|fred|albert|bad news|bells|boing|cellos|trinoids|whisper|zarvox|organ/i.test(n)) s -= 20;
    if (/microsoft (david|mark|zira|james|richard)\b/i.test(n) && !/online|natural/i.test(n)) s -= 4;
    return s;
  },
  gender(v) { return /female|samantha|karen|moira|tessa|serena|fiona|victoria|allison|ava|susan|zira|jenny|aria|sonia|libby|natasha|neerja|heera|priya|hazel|catherine|emma|michelle|joanna|salli|kimberly|ivy|amy|ana/i.test(v.name) ? "f"
    : /male|daniel|alex|oliver|thomas|arthur|david|mark|guy|ryan|christopher|eric|prabhat|ravi|george|james|richard|matthew|brian|russell/i.test(v.name) ? "m" : "?"; },
  assign(agents) {   // unique browser voice per agent: best matching gender first, no repeats where possible
    const ranked = [...this.browserVoices].sort((a, b) => this.score(b) - this.score(a)), used = new Set(), out = {};
    for (const a of agents) {
      const want = a.voice?.gender, saved = this.pref[a.role];
      let v = saved && ranked.find(x => x.voiceURI === saved);
      if (!v) v = ranked.find(x => !used.has(x.voiceURI) && this.gender(x) === want) || ranked.find(x => !used.has(x.voiceURI) && this.gender(x) === "?") || ranked.find(x => !used.has(x.voiceURI)) || ranked[0];
      if (v) { used.add(v.voiceURI); out[a.id] = v; }
    }
    return out;
  },
  cancel() { this.token++; try { speechSynthesis?.cancel?.(); } catch (e) {} if (this.audio) { this.audio.pause(); this.audio = null; } },
  sentences(t) { return (t.replace(/\[S\d+\]/g, "").match(/[^.!?]+[.!?]*\s*/g) || [t]).map(x => x.trim()).filter(Boolean).reduce((o, x) => { (o.length && o[o.length - 1].length < 40) ? o[o.length - 1] += " " + x : o.push(x); return o; }, []); },
  async fetchAudio(text, voice) { const r = await fetch(`/api/tts?text=${encodeURIComponent(text)}&voice=${encodeURIComponent(voice)}`); if (!r.ok) throw new Error("tts"); return URL.createObjectURL(await r.blob()); },
  async say(agent, text, voices) {
    const tok = ++this.token; if (!this.on || S.muted.has(agent.id)) return sleep(Math.min(5000, 1200 + text.length * 22));
    const parts = this.sentences(text);
    if (this.neural) {
      try {
        let next = this.fetchAudio(parts[0], S.cfg.roles[agent.role].tts);
        for (let i = 0; i < parts.length; i++) {
          const url = await next; if (tok !== this.token) return;
          if (i + 1 < parts.length) next = this.fetchAudio(parts[i + 1], S.cfg.roles[agent.role].tts);   // prefetch next sentence
          await new Promise(res => { const a = this.audio = new Audio(url); a.playbackRate = this.rate; a.onended = res; a.onerror = res; a.onpause = res; a.play().catch(res); });
          if (tok !== this.token) return;
        }
        return;
      } catch (e) { this.neural = false; }   // fall through to browser voices
    }
    if (!window.speechSynthesis) return sleep(2000);
    const v = voices?.[agent.id];
    for (const p of parts) {
      if (tok !== this.token) return;
      await new Promise(res => { const u = new SpeechSynthesisUtterance(p); if (v) { u.voice = v; u.lang = v.lang; }
        u.rate = Math.max(.7, Math.min(1.3, (agent.voice?.rate || 1) * .96 * this.rate)); u.pitch = v && /natural|neural|online/i.test(v.name) ? 1 : agent.voice?.pitch || 1; u.onend = res; u.onerror = res; speechSynthesis.speak(u); });
    }
  }
};

// ---------- shell ----------
function stop() { clearInterval(S.poll); clearInterval(S.tick); if (S.call) { S.call.playing = false; S.call.gen++; } Voice.cancel(); }
async function init() {
  S.cfg = await api("/config"); setFlag();
  document.getElementById("liveFlag").onclick = settings;
  Voice.init(); window.addEventListener("hashchange", route); route();
}
function setFlag() {
  const f = document.getElementById("liveFlag"), pv = S.cfg.provider;
  f.textContent = pv === "none" ? "Demo mode · connect an AI" : S.cfg.llm_error ? "⚠ AI error · settings" : pv === "anthropic" ? "● Claude + web search" : "● Free/local AI · open research";
  f.className = "flag" + (pv !== "none" && !S.cfg.llm_error ? " live" : ""); f.title = S.cfg.llm_error || "Click to connect an AI provider";
}
async function settings() {
  const cur = await api("/settings"), P = cur.presets;
  const d = document.createElement("dialog"); d.style.cssText = "border:1px solid var(--line);border-radius:20px;background:#12152a;color:var(--text);width:min(620px,94vw);padding:26px";
  const sel = cur.provider === "anthropic" ? "anthropic" : cur.provider === "openai" ? (Object.keys(P).find(k => P[k].base_url === cur.base_url) || "custom") : "ollama";
  d.innerHTML = `<h2>Connect an AI</h2><p class="muted">No paid API is required. Research always uses free open sources (Wikipedia, Crossref, arXiv, World Bank, GDELT news). The AI only does the talking, grading and minutes. Keys are saved in a local <code>.env</code> file on the machine running the app.</p>
   <label for="pv">Provider</label><select id="pv"><option value="anthropic">Anthropic Claude (paid; native web search)</option>${Object.entries(P).map(([k, v]) => `<option value="${k}">${esc(v.label)}</option>`).join("")}</select>
   <div id="oa"><label for="bu">Base URL</label><input id="bu"><label for="md">Model name <span class="muted">(provider model names change: check their docs)</span></label><input id="md"></div>
   <label for="k">API key <span class="muted" id="kh"></span></label><input id="k" type="password" autocomplete="off" placeholder="${cur.has_key ? "saved: leave blank to keep" : "paste key"}">
   <label for="ox">OpenAlex key <span class="muted">(optional, free, adds more papers)</span></label><input id="ox" type="password" autocomplete="off" placeholder="${cur.has_openalex ? "saved" : "optional"}">
   <p id="m" class="muted">${cur.error ? "Last error: " + esc(cur.error) : ""}</p>
   <div class="row"><button id="sv">Save</button><button class="ghost" id="ts">Test connection</button><button class="ghost" id="rm">Disconnect (demo mode)</button><button class="ghost" id="cl">Close</button></div>`;
  document.body.appendChild(d); d.showModal();
  const q = x => d.querySelector(x), fill = () => { const v = q("#pv").value, p = P[v]; q("#oa").style.display = v === "anthropic" ? "none" : ""; if (p) { q("#bu").value = p.base_url; q("#md").value = p.model; }
    if (v !== "anthropic" && v === sel && cur.base_url) { q("#bu").value = cur.base_url; q("#md").value = cur.model; }
    q("#kh").textContent = v === "ollama" ? "(not needed for local Ollama)" : v === "anthropic" ? "(sk-ant-…)" : ""; };
  q("#pv").value = sel; fill(); q("#pv").onchange = () => { q("#bu").value = ""; fill(); };
  const refresh = async () => { S.cfg = await api("/config"); setFlag(); };
  q("#cl").onclick = () => { d.close(); d.remove(); };
  q("#sv").onclick = async () => { try { await api("/settings", "POST", { provider: q("#pv").value, base_url: q("#bu").value, model: q("#md").value, key: q("#k").value, openalex: q("#ox").value }); await refresh(); q("#m").textContent = "Saved. Press Test connection."; } catch (e) { q("#m").textContent = e.message; } };
  q("#ts").onclick = async () => { q("#m").textContent = "Testing…"; const r = await api("/settings/test", "POST"); await refresh(); q("#m").innerHTML = r.ok ? `✅ Connected. Model replied: “${esc(r.reply)}”` : `<span style="color:var(--danger)">❌ ${esc(r.error)}</span>`; };
  q("#rm").onclick = async () => { await api("/settings", "POST", { provider: "none" }); await refresh(); d.close(); d.remove(); };
}
async function route() {
  stop(); document.body.classList.remove("call");
  const [page, id] = location.hash.slice(1).split("/");
  document.querySelectorAll("nav a").forEach(a => a.classList.toggle("on", a.getAttribute("href") === "#" + (page || "home")));
  api("/home").then(h => document.getElementById("dueBadge").textContent = h.due || "").catch(() => {});
  try {
    const R = { pick: pickScreen, panel: panelScreen, research: researchScreen, warmup: warmupScreen, call: callScreen, minutes: minutesScreen, reviews: reviewScreen, progress: progressScreen };
    await (R[page] || homeScreen)(+id);
  } catch (e) { $app.innerHTML = `<div class="card">Something went wrong: ${esc(e.message)} <p><a href="#home">Back home</a></p></div>`; }
}

// ---------- Home ----------
async function homeScreen() {
  const h = await api("/home"); h.path = (await api("/progress")).path;
  $app.innerHTML = `<section class="hero"><p class="chip">10 research-backed learning modes · a panel of AI agents · live sources</p>
   <h1>Learn anything by <span class="grad">arguing, teaching and testing</span> it with a team.</h1>
   <p class="muted" style="max-width:640px;font-size:17px">Pick a topic and a method. Agents research in separate source lanes, then meet you in a call where you predict, explain, argue or get quizzed, until <i>you</i> decide you understand it.</p>
   <p class="row"><a href="#pick"><button style="padding:14px 28px;font-size:17px">Start a session →</button></a><a href="#reviews"><button class="ghost">Review ${h.due} due card${h.due === 1 ? "" : "s"}</button></a><span class="chip">🔥 ${h.streak}-day streak</span></p></section>
   <h2>The five methods</h2><div class="grid g3">${Object.values(METHOD).map(m => `<div class="card hover" style="border-top:4px solid ${m.c}"><div style="font-size:28px">${m.ic}</div><b>${m.n}</b><div class="muted">solo or group</div></div>`).join("")}</div>
   ${h.path.length ? `<h2 style="margin-top:28px">Your learning path</h2><p class="muted">Each topic is best learned by switching methods: try, teach, argue, then test. Here is your next step.</p><div class="grid g2">${h.path.map(t => `<div class="card hover"><b>${esc(t.topic)}</b> <span class="chip">${t.done} of 10 modes done</span><div class="bar" style="margin:8px 0"><i style="width:${t.mastery}%"></i></div>
     ${t.next ? `<div class="muted">Next: <b>${esc(t.next.label)}</b>. ${esc(t.next.tagline)}</div><p><button data-path="${esc(t.topic)}|${t.next.id}">Continue →</button></p>` : '<div class="muted">All modes complete 🎓</div>'}</div>`).join("")}</div>` : ""}
   <h2 style="margin-top:28px">Recent sessions</h2>
   ${h.recent.length ? h.recent.map(r => `<a href="#${r.status === "ended" ? "minutes" : { planning: "panel", researching: "research", warmup: "warmup", live: "call" }[r.status]}/${r.id}" style="text-decoration:none;color:inherit"><div class="card hover" style="margin-bottom:8px"><b>${esc(r.title)}</b> <span class="chip">${esc(r.mode_id.replace(/_/g, " "))}</span><span class="chip">${esc(r.status)}</span></div></a>`).join("") : '<p class="muted">Nothing yet. Your first session is two clicks away.</p>'}`;
  $app.querySelectorAll("[data-path]").forEach(b => b.onclick = async () => { const [t, m] = b.dataset.path.split("|"); location.hash = "#panel/" + (await api("/sessions", "POST", { topic: t, mode_id: m })).id; });
}

// ---------- Topic and mode picker ----------
const IDEAS = ["Who really pays for tariffs?", "Why does inflation happen?", "Is comparative advantage still true?", "What causes recessions?", "Do minimum wages cost jobs?"];
let pick = { topic: "", mode: "controversy_group", solo: "group", sources: "" };
function pickScreen() {
  const modes = S.cfg.modes.filter(m => m.solo_or_group === pick.solo);
  $app.innerHTML = `${stepper(1)}<h1>What do you want to <span class="grad">understand</span>?</h1>
  <input id="topic" style="font-size:19px;padding:16px" placeholder="Type a question or topic…" value="${esc(pick.topic)}" aria-label="Topic">
  <div class="chips" style="margin:10px 0">${IDEAS.map(i => `<button data-idea="${esc(i)}">${esc(i)}</button>`).join("")}</div>
  <details><summary class="muted" style="cursor:pointer">Add your own sources (optional)</summary><textarea id="srcs" placeholder="One link per line, https://…">${esc(pick.sources)}</textarea></details>
  <div class="row" style="margin:22px 0 12px"><h2 style="margin:0">Pick a mode</h2><div class="seg" role="tablist"><button data-solo="solo" class="${pick.solo === "solo" ? "on" : ""}">Solo</button><button data-solo="group" class="${pick.solo === "group" ? "on" : ""}">Group</button></div></div>
  <div class="grid g2">${modes.map(m => { const me = METHOD[m.method]; return `<div class="card mode hover ${pick.mode === m.id ? "sel" : ""}" style="--mc:${me.c}" tabindex="0" role="radio" aria-checked="${pick.mode === m.id}" data-mode="${m.id}">
    <div class="ic">${me.ic}</div><h3>${esc(m.label)}</h3><div class="muted">${me.n} · ~${m.min_minutes} min · ${m.agents.length + 0} agent${m.agents.length > 1 ? "s" : ""}</div>
    <p>${esc(m.tagline)}</p><div class="must"><b>You will:</b> ${m.learner_must.map(x => esc(x.replace(/_/g, " "))).join(" · ")}</div>
    <p class="muted" style="margin-bottom:0">${esc(m.evidence)} ${m.evidence_link ? `<a href="${esc(m.evidence_link)}" target="_blank" rel="noopener">evidence ↗</a>` : ""}</p></div>`; }).join("")}</div>
  <p style="margin-top:22px"><button id="go" style="padding:14px 28px">Meet the panel →</button> <span id="err" style="color:var(--danger)"></span></p>`;
  const sync = () => { pick.topic = $app.querySelector("#topic").value; pick.sources = $app.querySelector("#srcs")?.value || ""; };
  $app.querySelectorAll("[data-idea]").forEach(b => b.onclick = () => { pick.topic = b.dataset.idea; pickScreen(); });
  $app.querySelectorAll("[data-solo]").forEach(b => b.onclick = () => { sync(); pick.solo = b.dataset.solo; pick.mode = S.cfg.modes.find(m => m.solo_or_group === pick.solo).id; pickScreen(); });
  $app.querySelectorAll("[data-mode]").forEach(c => { const f = () => { sync(); pick.mode = c.dataset.mode; pickScreen(); }; c.onclick = f; c.onkeydown = e => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), f()); });
  $app.querySelector("#go").onclick = async () => {
    sync(); if (!pick.topic.trim()) { $app.querySelector("#err").textContent = "Enter a topic first."; return; }
    const sources = pick.sources.split("\n").map(x => x.trim()).filter(x => /^https?:\/\//.test(x)).map(url => ({ url }));
    location.hash = "#panel/" + (await api("/sessions", "POST", { topic: pick.topic, mode_id: pick.mode, sources })).id;
  };
}

// ---------- Panel builder ----------
async function panelScreen(id) {
  const s = await api("/sessions/" + id), lanes = S.cfg.lanes, me = METHOD[s.mode.method];
  $app.innerHTML = `${stepper(2)}<h1>Meet your panel</h1><p class="muted"><b>${esc(s.topic)}</b> · ${me.ic} ${esc(s.mode.label)}. Every researching agent gets a source lane no one else has. Swap anything you like.</p>
  <div class="grid g3">${s.agents.map((a, i) => `<div class="card agent" style="--c:${a.color}" data-i="${i}">${avatar(a, 84)}<h3 style="margin:.1em 0">${esc(a.name)}</h3><div class="muted">${esc(a.title)}${a.stance ? ` · <b>${esc(a.stance)}</b>` : ""}</div>
    <p class="muted" style="min-height:42px">${esc(S.cfg.roles[a.role].job)}</p>
    <label>Model</label><select data-f="model">${Object.entries(S.cfg.models).map(([k, m]) => `<option value="${k}" ${a.model === k ? "selected" : ""}>${esc(m.label)}</option>`).join("")}</select>
    <label>Source lane</label><select data-f="lane"><option value="">(does not research)</option>${Object.entries(lanes).filter(([k]) => k !== "uploads").map(([k, l]) => `<option value="${k}" ${a.lane === k ? "selected" : ""}>${esc(l.label)}</option>`).join("")}</select>
    ${a.role !== "chair" && s.agents.length > 1 ? `<p><button class="ghost" data-rm="${i}">Remove</button></p>` : ""}</div>`).join("")}</div>
  <p class="row" style="margin-top:20px"><select id="add" style="width:auto"><option value="">＋ Add an agent…</option>${Object.entries(S.cfg.roles).filter(([k]) => k !== "chair" && !s.agents.some(a => a.role === k)).map(([k, r]) => `<option value="${k}">${esc(r.title)}</option>`).join("")}</select>
  <button id="start" style="padding:14px 28px">Start research →</button> <span id="err" style="color:var(--danger)"></span></p>`;
  const cur = () => s.agents.map((a, i) => { const el = $app.querySelector(`[data-i="${i}"]`); return { role: a.role, name: a.name, stance: a.stance, model: el.querySelector("[data-f=model]").value, lane: el.querySelector("[data-f=lane]").value || null }; });
  const save = async agents => { try { await api(`/sessions/${id}/panel`, "PUT", { agents }); return true; } catch (e) { $app.querySelector("#err").textContent = e.message; return false; } };
  $app.querySelectorAll("[data-rm]").forEach(b => b.onclick = async () => { const a = cur(); a.splice(+b.dataset.rm, 1); if (await save(a)) panelScreen(id); });
  $app.querySelector("#add").onchange = async e => { if (!e.target.value) return; const a = cur(); a.push({ role: e.target.value, model: S.cfg.roles[e.target.value].model, lane: null }); if (await save(a)) panelScreen(id); };
  $app.querySelectorAll("select[data-f]").forEach(el => el.onchange = () => save(cur()));
  $app.querySelector("#start").onclick = async () => { if (await save(cur())) { await api(`/sessions/${id}/research`, "POST"); location.hash = "#research/" + id; } };
}

// ---------- Research board ----------
const linkCard = x => `<div class="link"><div class="t"><img src="${favicon(x.site)}" alt="" onerror="this.style.display='none'"><div><a href="${esc(x.url)}" target="_blank" rel="noopener noreferrer">${esc(x.title)}</a>
  <div class="muted">${esc(x.site)}${x.published ? " · " + esc(x.published) : ""}</div></div></div>${x.takeaway ? `<div style="font-size:14px;margin-top:4px">${esc(x.takeaway)}</div>` : ""}${x.quote ? `<div class="muted">“${esc(x.quote)}”</div>` : ""}</div>`;
async function researchScreen(id) {
  const draw = async () => {
    const s = await api("/sessions/" + id);
    if (s.status === "warmup") { stop(); location.hash = "#warmup/" + id; return; }
    const rs = s.agents.filter(a => a.lane), total = s.sources.length;
    $app.innerHTML = `${stepper(3)}<h1>Research in progress</h1><p class="muted">${s.live ? "Each agent is searching the live web inside its own lane." : "Demo mode: agents attach each lane's real search pages. Add an API key for real reading."} Duplicates are removed on arrival. <b>${total}</b> source${total === 1 ? "" : "s"} registered.</p>
    <div class="board">${rs.map(a => `<div class="col" style="--c:${a.color}"><div class="hd">${avatar(a, 44)}<div><b>${esc(a.name)}</b> <span class="muted">${esc(a.title)}</span><br><span class="chip">${esc(a.lane_label)}</span></div></div>
     ${s.sources.filter(x => x.agent_id === a.id).map(linkCard).join("")}${a.status !== "done" ? '<div class="shimmer"></div><div class="shimmer"></div>' : '<div class="muted" style="margin-top:8px">✓ done</div>'}</div>`).join("")}
     ${s.sources.some(x => !x.agent_id) ? `<div class="col" style="--c:#999"><b>Your uploads</b>${s.sources.filter(x => !x.agent_id).map(linkCard).join("")}</div>` : ""}</div>`;
  };
  await draw(); S.poll = setInterval(() => draw().catch(() => {}), 1200);
}

// ---------- Warm-up ----------
async function warmupScreen(id) {
  const s = await api("/sessions/" + id);
  if (s.status === "researching" || s.status === "planning") { location.hash = "#research/" + id; return; }
  const own = s.mode.method === "structured_academic_controversy";
  $app.innerHTML = `${stepper(4)}<h1>Your warm-up</h1><p class="muted">Guess first, no looking things up. It makes the discussion stick and gives you a baseline to beat.</p>
  ${s.pretest.questions.map((q, i) => `<label for="q${i}">${i + 1}. ${esc(q)}</label><textarea id="q${i}"></textarea>`).join("")}
  <label for="pos">${own ? "Your position on the question (one sentence)" : "Your first attempt or current position"}</label><textarea id="pos"></textarea>
  <details class="card" style="margin-top:16px"><summary style="cursor:pointer"><b>Shared pack</b>: what the agents found (read before the call)</summary>
   ${s.agents.filter(a => a.brief).map(a => `<p><b>${esc(a.name)}</b> (${esc(a.title)}): ${esc(a.brief)}<br><i class="muted">Position: ${esc(a.position)}</i></p>`).join("")}
   ${s.sources.map(x => linkCard(x)).join("")}</details>
  <p><button id="go" style="padding:14px 28px">Join the call →</button></p>`;
  $app.querySelector("#go").onclick = async () => {
    await api(`/sessions/${id}/warmup`, "POST", { answers: s.pretest.questions.map((_, i) => $app.querySelector("#q" + i).value), position: $app.querySelector("#pos").value });
    await api(`/sessions/${id}/live`, "POST"); location.hash = "#call/" + id;
  };
}

// ---------- Call room ----------
async function callScreen(id) {
  document.body.classList.add("call");
  let s = await api("/sessions/" + id);
  if (s.status === "ended") { location.hash = "#minutes/" + id; return; }
  const C = S.call = { id, playing: true, cand: null, candP: null, busy: false, gen: 0, task: null, closing: false, phaseDone: false, speaker: null, tab: "sources", board: {}, rec: null, started: s.started_at, voices: {}, addressed: null, partyDone: false };
  const tr = await api(`/sessions/${id}/transcript`);
  $app.innerHTML = `<div class="call-wrap">
   <div class="topbar"><div class="phases" id="phases" aria-label="Phase bar"></div><span class="meter" id="meter"></span></div>
   <div class="mid"><div class="stage">
     <div class="hero-speaker" id="hero"><div id="heroAv"></div><div><div class="nm" id="heroName">Joining…</div><div class="muted" id="heroRole"></div><div class="wave" id="wave">${"<i></i>".repeat(14)}</div><div class="caption" id="cap" aria-live="polite">Everyone is joining the call…</div></div></div>
     <div class="strip" id="strip"></div></div>
    <aside class="side"><div class="tabs" role="tablist"><button data-tab="sources">Sources</button><button data-tab="board">Idea board</button><button data-tab="log">Transcript</button><button data-tab="voices">Voices</button></div><div class="pane" id="pane"></div></aside></div>
   <div class="dock"><div id="task"></div>
     <div class="composer"><textarea id="msg" rows="1" aria-label="Your message" placeholder="Type to interrupt, ask a question, or answer…"></textarea><button id="mic" class="ghost mic" title="Speak (voice input)">🎤</button><button id="send">Send</button></div>
     <div class="ctl" id="ctl"></div></div></div>`;
  const $ = q => $app.querySelector(q), col = a => a ? a.color : "#8b7bff", ag = i => s.agents.find(a => a.id === i);
  const logHTML = []; let lastCited = null;
  Voice.voices = C.voices = Voice.assign(s.agents);

  function drawStrip() {
    $("#strip").innerHTML = s.agents.map(a => `<div class="tile ${C.speaker === a.id ? "speaking" : ""} ${S.muted.has(a.id) ? "muted" : ""}" style="--c:${a.color}" data-ask="${a.id}" tabindex="0" role="button" aria-label="Ask ${esc(a.name)}" title="Click to direct your next message to ${esc(a.name)}">${avatar(a, 40)}<div><b>${esc(a.name)}</b><small>${esc(a.title)}</small></div></div>`).join("")
      + `<div class="tile me"><div class="av" style="--s:40px"><svg viewBox="0 0 100 100"><circle cx="50" cy="50" r="50" fill="#fff"/><text x="50" y="62" text-anchor="middle" font-size="34" font-weight="700" fill="#222">You</text></svg></div><div><b>You</b><small>Learner</small></div></div>`;
    $app.querySelectorAll("[data-ask]").forEach(b => { b.onclick = () => { C.addressed = +b.dataset.ask; $("#msg").placeholder = `Ask ${ag(C.addressed).name}…`; $("#msg").focus(); }; b.oncontextmenu = e => { e.preventDefault(); const k = +b.dataset.ask; S.muted.has(k) ? S.muted.delete(k) : S.muted.add(k); drawStrip(); }; });
  }
  function drawTop() {
    const phases = s.mode.phases, i = phases.indexOf(s.phase);
    $("#phases").innerHTML = phases.map((p, k) => `<span class="${k < i ? "past" : k === i ? "on" : ""}">${k < i ? "✓ " : ""}${esc(p.replace(/_/g, " "))}</span>`).join("");
    const m = Math.max(0, Math.round((Date.now() / 1000 - C.started) / 60));
    $("#meter").innerHTML = `${m} min · min ${s.mode.min_minutes} · $${s.budget.spent.toFixed(2)}/${s.budget.limit.toFixed(0)}${s.budget.warn ? ' <b style="color:var(--amber)">80%!</b>' : ""}`;
  }
  function drawDock() {
    $("#task").innerHTML = C.task ? `<div class="task"><span style="font-size:22px">✍️</span><div><b>Your turn:</b> ${esc(C.task)}<div class="muted" style="margin-top:2px">A strong answer has: ${(C.tips || []).map(t => `<span class="chip">${esc(t)}</span>`).join("")}</div></div></div>`
      : C.closing ? '<div class="task"><span style="font-size:22px">🎉</span><div><b>This mode’s work is done.</b> Keep talking, or press <b>End call</b> for your closed-book recall.</div></div>'
      : C.phaseDone ? '<div class="task"><span>⏭</span><div>Phase complete. Moving on…</div></div>' : "";
    $("#msg").placeholder = C.addressed ? `Ask ${ag(C.addressed).name}…` : C.task ? "Type your answer here…" : "Type to interrupt, ask a question, or answer…";
    $("#send").textContent = C.task ? "Submit answer" : "Send";
    $("#ctl").innerHTML = `<button id="go" class="${C.playing ? "on" : ""}">${C.playing ? "⏸ Pause" : "▶ Continue"}</button><button id="hand">✋ Raise hand</button><button id="ev">🔎 Show me the evidence</button><button id="simple">💡 Explain simpler</button><button id="pin">📌 Pin</button><button id="skip">⏭ Next phase</button><button id="vo" class="${Voice.on ? "on" : ""}">${Voice.on ? "🔊 Voice on" : "🔇 Voice off"}</button><button id="end" class="danger">End call</button>`;
    $("#go").onclick = () => { C.playing = !C.playing; if (!C.playing) { C.gen++; Voice.cancel(); } else if (!C.busy) nextTurn(); drawDock(); };
    $("#hand").onclick = () => { C.playing = false; C.gen++; Voice.cancel(); drawDock(); $("#msg").focus(); };
    $("#ev").onclick = () => interject({ action: "evidence" });
    $("#simple").onclick = () => interject({ action: "simpler" });
    $("#pin").onclick = async () => { const t = [...$app.querySelectorAll(".log p")].pop(); if (t) { C.board = await api(`/sessions/${id}/pin`, "POST", { user_text: t.textContent }); drawPane(); } };
    $("#skip").onclick = async () => { C.gen++; Voice.cancel(); C.cand = null; s = await api(`/sessions/${id}/phase/next`, "POST"); C.task = null; drawTop(); drawDock(); if (C.playing) nextTurn(); };
    $("#vo").onclick = () => { Voice.on = !Voice.on; localStorage.setItem("arena.voice", Voice.on ? "on" : "off"); if (!Voice.on) Voice.cancel(); drawDock(); };
    $("#end").onclick = endFlow;
  }
  function drawPane() {
    $app.querySelectorAll(".tabs button").forEach(b => { b.classList.toggle("on", b.dataset.tab === C.tab); b.onclick = () => { C.tab = b.dataset.tab; drawPane(); }; });
    const p = $("#pane");
    if (C.tab === "sources") {
      const used = s.sources.filter(x => x.id === lastCited);
      p.innerHTML = (used.length ? `<p class="muted">Being cited now:</p>${used.map(x => `<div class="link" style="border-left:4px solid ${col(ag(x.agent_id))}">${linkCard(x).replace(/^<div class="link">/, "").replace(/<\/div>$/, "")}${x.quote ? `<div><span class="hl">“${esc(x.quote)}”</span></div>` : ""}</div>`).join("")}` : '<p class="muted">The source an agent cites slides in here as they speak.</p>')
        + `<p class="muted" style="margin-top:14px">All sources (${s.sources.length})</p>` + s.sources.map(linkCard).join("");
    } else if (C.tab === "board") {
      const b = C.board || {}, n = (k, c) => (b[k] || []).map(t => `<div class="note ${c}">${esc(t)}</div>`).join("");
      p.innerHTML = `<h4 class="muted">Agreed</h4>${n("agreed", "") || '<span class="muted">…</span>'}<h4 class="muted">Disputed</h4>${n("disputed", "d") || '<span class="muted">…</span>'}<h4 class="muted">Open questions</h4>${n("open", "o") || '<span class="muted">…</span>'}<h4 class="muted">Pinned</h4>${n("pinned", "p") || '<span class="muted">Use 📌 to pin the last line.</span>'}`;
    } else if (C.tab === "log") {
      p.innerHTML = `<div class="log">${logHTML.join("")}</div>`; p.scrollTop = 1e9;
    } else {
      p.innerHTML = `<p class="muted">${Voice.neural ? "✨ Neural voices are active: one distinct natural voice per agent." : "Using your browser's voices (the neural voice service was not reachable). For the sweetest sound use Chrome/Edge and pick a “Natural” voice, or on a Mac add a Premium voice."}</p>
       <label>Speed <input type="range" id="rate" min="0.8" max="1.3" step="0.05" value="${Voice.rate}"></label>
       ${s.agents.map(a => `<div class="vrow" style="--c:${a.color}">${avatar(a, 34)}<div><b>${esc(a.name)}</b>${Voice.neural ? `<div class="muted">${esc(S.cfg.roles[a.role].tts.replace("Neural", ""))}</div>` : `<select data-v="${a.id}">${Voice.browserVoices.map(v => `<option value="${esc(v.voiceURI)}" ${C.voices[a.id]?.voiceURI === v.voiceURI ? "selected" : ""}>${esc(v.name)}</option>`).join("")}</select>`}</div><button class="ghost" data-pv="${a.id}">▶ Preview</button></div>`).join("")}`;
      $("#rate").oninput = e => { Voice.rate = +e.target.value; localStorage.setItem("arena.rate", Voice.rate); };
      p.querySelectorAll("[data-v]").forEach(sel => sel.onchange = () => { const a = ag(+sel.dataset.v), v = Voice.browserVoices.find(x => x.voiceURI === sel.value); C.voices[a.id] = v; Voice.pref[a.role] = v.voiceURI; localStorage.setItem("arena.voices", JSON.stringify(Voice.pref)); });
      p.querySelectorAll("[data-pv]").forEach(b => b.onclick = () => { const a = ag(+b.dataset.pv); Voice.cancel(); Voice.say(a, `Hi, I'm ${a.name}, your ${a.title.toLowerCase()}. Let's dig into ${s.topic}.`, C.voices); });
    }
  }
  function logTurn(t) {
    const who = t.speaker === "user" ? "You" : t.agent?.name || "?", c = t.speaker === "user" ? "#fff" : col(t.agent);
    logHTML.push(`<p style="--c:${c}"><b>${esc(who)}</b>: ${esc(t.text)}</p>`);
  }
  function showHero(t) {
    const a = t.agent; $("#hero").style.setProperty("--c", a.color); $("#hero").style.setProperty("--c", a.color);
    $("#heroAv").innerHTML = avatar(a, 150); $("#heroName").textContent = a.name;
    $("#heroRole").innerHTML = `${esc(a.title)} ${a.lane_label ? `· <span class="chip">${esc(a.lane_label)}</span>` : ""}`;
    $("#cap").innerHTML = esc(t.text).replace(/\[S(\d+)\]/g, '<sup>[S$1]</sup>');
    $("#wave").style.setProperty("--c", a.color);
    lastCited = (t.cited_source_ids || [])[0] || null; if (lastCited) C.tab = "sources";
  }
  function setSpeaking(on, a) { $("#hero").classList.toggle("speaking", on); C.speaker = on ? a?.id : null; drawStrip(); }

  async function nextTurn() {
    if (C.busy) return; C.busy = true; const gen = C.gen;
    try {
      let r = null;
      if (C.cand) { const cand = C.cand; C.cand = null; try { r = await api(`/sessions/${id}/turn/commit`, "POST", { cand }); } catch (e) { r = null; } }
      if (gen !== C.gen) return;
      if (!r) r = await api(`/sessions/${id}/turn`, "POST", {});
      await handle(r, gen);
    } catch (e) { $("#cap").textContent = "Something went wrong: " + e.message; C.playing = false; drawDock(); }
    finally { C.busy = false; }
  }
  async function handle(r, gen) {
    s = r.session; C.board = r.board; C.task = r.task; C.tips = r.tips || []; C.closing = r.closing_offer; C.phaseDone = r.phase_done;
    if (r.phase_changed) confettiSmall();
    drawTop(); drawDock();
    if (r.turn) {
      const t = r.turn; logTurn(t); showHero(t); setSpeaking(true, t.agent); drawPane();
      // prefetch the next agent turn while this one is being spoken (hides model latency)
      if (!r.task && !r.closing_offer && !r.phase_done) C.candP = api(`/sessions/${id}/turn/prefetch`, "POST").then(x => { if (gen === C.gen) C.cand = x.cand; }).catch(() => {});
      await Voice.say(t.agent, t.text, C.voices); if (gen !== C.gen) return;
      setSpeaking(false);
      await C.candP;
    } else drawPane();
    if (r.closing_offer && !C.partyDone) { C.partyDone = true; confettiSmall(60); }
    if (gen !== C.gen) return;
    if (r.task || (r.closing_offer && !r.turn)) { C.playing = false; $("#msg").focus(); drawDock(); return; }
    if (r.floor === "user" && !r.turn) { C.playing = false; drawDock(); return; }
    if (C.playing) setTimeout(() => { if (gen === C.gen) nextTurn(); }, 250);
  }
  async function interject(body) {            // anything the learner says or asks: stop the speaker, reply directly, then carry on
    C.gen++; const gen = C.gen; Voice.cancel(); setSpeaking(false); C.cand = null; C.playing = true;
    for (let i = 0; i < 40 && C.busy; i++) await sleep(50);
    C.busy = true;
    try {
      if (body.user_text) { logTurn({ speaker: "user", text: body.user_text }); drawPane(); }
      const r = await api(`/sessions/${id}/turn`, "POST", body); C.addressed = null;
      await handle(r, gen);
    } catch (e) { $("#cap").textContent = "Something went wrong: " + e.message; }
    finally { C.busy = false; }
  }
  async function send() {
    const el = $("#msg"), v = el.value.trim(); if (!v) return; el.value = ""; el.style.height = "auto";
    await interject({ user_text: v, addressed: C.addressed });
  }
  $("#send").onclick = send;
  $("#msg").onkeydown = e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } };
  $("#msg").oninput = e => { e.target.style.height = "auto"; e.target.style.height = Math.min(140, e.target.scrollHeight) + "px"; };
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (SR) $("#mic").onclick = () => {
    if (C.rec) { C.rec.stop(); return; }
    Voice.cancel(); const r = C.rec = new SR(); r.lang = "en-IN"; r.interimResults = true; $("#mic").classList.add("rec");
    r.onresult = e => { $("#msg").value = [...e.results].map(x => x[0].transcript).join(" "); };
    r.onend = () => { $("#mic").classList.remove("rec"); C.rec = null; if ($("#msg").value.trim()) send(); };
    r.start();
  }; else $("#mic").style.display = "none";

  function endFlow() {
    C.playing = false; C.gen++; Voice.cancel(); document.body.classList.remove("call");
    $app.innerHTML = `<div class="paper"><h1>Closed-book recall</h1><p>No peeking. In about 60 seconds, write or speak everything you now understand about <b>${esc(s.topic)}</b>.</p>
      <textarea id="recall" style="min-height:170px;background:#fff;color:#111;border-color:#e0d6bd" autofocus></textarea><p class="muted" id="timer">60s</p>
      <label for="verdict">Your verdict: one paragraph in your own words</label><textarea id="verdict" style="background:#fff;color:#111;border-color:#e0d6bd"></textarea>
      <p><button id="fin">Finish and write the minutes</button> <button class="ghost" id="back">Back to the call</button></p></div>`;
    let t = 60; S.tick = setInterval(() => { t--; const el = document.getElementById("timer"); if (el) el.textContent = t > 0 ? t + "s" : "time is up: finish when ready"; if (t <= 0) clearInterval(S.tick); }, 1000);
    $app.querySelector("#back").onclick = () => { clearInterval(S.tick); callScreen(id); };
    $app.querySelector("#fin").onclick = async e => { e.target.disabled = true; e.target.textContent = "Writing the minutes…"; clearInterval(S.tick);
      await api(`/sessions/${id}/end`, "POST", { recall: $app.querySelector("#recall").value, verdict: $app.querySelector("#verdict").value }); location.hash = "#minutes/" + id; };
  }
  function confettiSmall(n = 24) {
    if (matchMedia("(prefers-reduced-motion:reduce)").matches) return;
    const cv = document.createElement("canvas"); cv.className = "confetti"; cv.width = innerWidth; cv.height = innerHeight; document.body.appendChild(cv);
    const g = cv.getContext("2d"), ps = Array.from({ length: n }, () => ({ x: Math.random() * cv.width, y: -10, v: 2 + Math.random() * 4, c: ["#8b7bff", "#37e0c1", "#ff6fb5", "#ffc857"][Math.random() * 4 | 0], r: 3 + Math.random() * 4 }));
    let f = 0; (function a() { g.clearRect(0, 0, cv.width, cv.height); ps.forEach(p => { p.y += p.v; g.fillStyle = p.c; g.fillRect(p.x, p.y, p.r, p.r * 1.6); }); if (++f < 90) requestAnimationFrame(a); else cv.remove(); })();
  }

  tr.forEach(logTurn);
  const lastA = [...tr].reverse().find(t => t.speaker === "agent"); if (lastA) { showHero(lastA); }
  drawStrip(); drawTop(); drawDock(); drawPane(); S.tick = setInterval(drawTop, 30000);
  C.playing = true; nextTurn();
}

// ---------- Minutes ----------
async function minutesScreen(id) {
  const s = await api("/sessions/" + id), m = s.minutes;
  if (!m) { $app.innerHTML = '<div class="card">Minutes are not ready.</div>'; return; }
  const sc = m.scores, list = a => (a || []).map(x => `<li>${esc(x)}</li>`).join("") || '<li class="muted">None recorded.</li>', gain = m.gain;
  $app.innerHTML = `${stepper(6)}<div class="paper"><h1>Minutes: ${esc(s.topic)}</h1><p class="muted">${esc(s.mode.label)} · ${esc(s.mode.method.replace(/_/g, " "))}</p>
  <h2>Summary</h2><ol>${list(m.summary)}</ol>
  <div class="grid g2"><div class="card"><h3>Agreed</h3><ul>${list(m.agreed)}</ul></div><div class="card"><h3>Still disputed</h3><ul>${list(m.disputed)}</ul></div></div>
  <h2>Your scores</h2><div class="grid g3">
   <div class="card"><div class="muted">Pretest → recall</div><div style="font-size:30px;font-weight:700">${sc.pretest} → ${sc.recall}</div><b style="color:${gain >= 0 ? "#1d6b5a" : "#b3261e"}">${gain >= 0 ? "+" : ""}${gain} gain</b></div>
   <div class="card"><div class="muted">Explanation quality</div><div style="font-size:30px;font-weight:700">${sc.explanation}/10</div><span class="muted">Fix: ${esc(sc.fix)}</span></div>
   <div class="card"><div class="muted">Contribution</div>spoke <b>${m.contribution.spoke}×</b> · questions <b>${m.contribution.questions}</b> · cited <b>${m.contribution.cited_source}</b> · changed mind <b>${m.contribution.changed_mind}×</b></div></div>
  <h2>Your contributions</h2><ul>${list(m.contributions)}</ul>
  <h2>Your verdict</h2><p>${esc(m.verdict) || '<span class="muted">Not written.</span>'}</p>
  ${m.unsourced_claims?.length ? `<h2>Claims without a registered source</h2><ul>${list(m.unsourced_claims)}</ul>` : ""}
  <h2>Sources</h2>${Object.entries(m.sources_by_agent).map(([n, xs]) => `<h3>${esc(n)}</h3><ul>${xs.map(x => `<li><a href="${esc(x.url)}" target="_blank" rel="noopener noreferrer">${esc(x.title)}</a> <span class="muted">${esc(x.site)}</span></li>`).join("")}</ul>`).join("")}
  <p><b>${m.cards_created}</b> review cards are scheduled for 1, 3, 7, 14 and 30 days.</p>
  <p>${m.next_mode ? `<button id="again">Run it again as “${esc(m.next_mode.label)}” →</button> ` : ""}<a href="/api/sessions/${id}/export.md"><button class="ghost">⬇ Notes (.md)</button></a> <a href="/api/cards/export.tsv?session_id=${id}"><button class="ghost">⬇ Cards for Anki</button></a> <a href="#home"><button class="ghost">Home</button></a></p></div>`;
  if (m.next_mode) $app.querySelector("#again").onclick = async () => { location.hash = "#panel/" + (await api("/sessions", "POST", { topic: s.topic, mode_id: m.next_mode.id })).id; };
}

// ---------- Reviews: type your answer, rate confidence, then check ----------
async function reviewScreen() {
  const cards = await api("/reviews/due"); let i = 0, stage = 0, conf = null, typed = "";
  const draw = () => {
    if (i >= cards.length) { $app.innerHTML = `<h1>Reviews</h1><div class="card">${cards.length ? "All done for today 🎉 See you tomorrow." : "No cards due. Finish a session and cards appear here on day 1, 3, 7, 14 and 30."}</div><p><a href="/api/cards/export.tsv"><button class="ghost">⬇ Export all cards (Anki)</button></a></p>`; return; }
    const c = cards[i];
    $app.innerHTML = `<h1>Reviews</h1><div class="bar"><i style="width:${100 * i / cards.length}%"></i></div><p class="muted">${i + 1} of ${cards.length} · ${esc(c.topic)} · box ${c.box}/5</p>
      <div class="card" style="font:600 24px Literata,serif;padding:30px">${esc(c.question)}</div>
      ${stage === 0 ? `<label for="ty">Try to recall first: type your answer (retrieval is what builds memory)</label><textarea id="ty"></textarea>
        <p class="muted">How sure are you?</p><div class="row"><button class="ghost" data-c="guess">😬 Guessing</button><button class="ghost" data-c="think">🙂 Think so</button><button class="ghost" data-c="sure">😎 Sure</button></div>`
      : `<div class="card" style="margin-top:12px"><div class="muted">You wrote${conf ? " (" + conf + ")" : ""}:</div>${esc(typed) || "<i>nothing</i>"}</div>
         <div class="card" style="margin-top:10px;font:20px Literata,serif"><div class="muted">Answer</div>${esc(c.answer)}</div>
         <p class="row"><button id="ok">✓ I knew it</button><button id="no" class="ghost">✗ I missed it</button></p>`}`;
    if (stage === 0) $app.querySelectorAll("[data-c]").forEach(b => b.onclick = () => { typed = $app.querySelector("#ty").value; conf = b.dataset.c; stage = 1; draw(); });
    else { $app.querySelector("#ok").onclick = () => rate(true); $app.querySelector("#no").onclick = () => rate(false); }
  };
  const rate = async ok => { await api(`/cards/${cards[i].id}/answer`, "POST", { correct: ok, confidence: conf, typed }); i++; stage = 0; conf = null; typed = ""; draw(); };
  draw();
}

// ---------- Progress ----------
async function progressScreen() {
  const p = await api("/progress"), ser = p.accuracy_series, W = 520, H = 120;
  const pts = ser.map((v, k) => `${ser.length > 1 ? k * W / (ser.length - 1) : W / 2},${H - v * H / 100}`).join(" ");
  $app.innerHTML = `<h1>Progress</h1><div class="grid g3"><div class="card">Sessions finished<br><b style="font-size:34px">${p.sessions_done}</b></div><div class="card">Review streak<br><b style="font-size:34px">${p.streak}</b> day(s)</div></div>
  <h2>Review accuracy</h2><div class="card">${ser.length ? `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="Review accuracy"><polyline fill="none" stroke="#37e0c1" stroke-width="3" points="${pts}"/></svg><div class="muted">Rolling accuracy of your last 10 answers</div>` : '<span class="muted">Answer some review cards to see this.</span>'}</div>
  <h2>How well do you know what you know?</h2><div class="grid g3">${[["guess", "😬 Guessing"], ["think", "🙂 Think so"], ["sure", "😎 Sure"]].map(([k, l]) => { const c = p.calibration[k]; return `<div class="card">${l}<br><b style="font-size:28px">${c.n ? Math.round(100 * c.ok / c.n) + "%" : "–"}</b> <span class="muted">correct of ${c.n}</span></div>`; }).join("")}</div>
  <p class="muted">If “Sure” is lower than it should be, those misses are your most valuable lessons.</p>
  ${p.weak.length ? `<h2>Weak spots</h2>${p.weak.map(w => `<div class="card" style="margin-bottom:8px">${w.confident ? "🎯 <b>Confident miss</b> · " : ""}<span class="muted">${esc(w.topic)}</span><br>${esc(w.question)}<div class="muted">${esc(w.answer)}</div></div>`).join("")}` : ""}
  <h2>Topics & mode passport</h2>${p.topics.map(t => `<div class="card" style="margin-bottom:10px"><b>${esc(t.title)}</b> · mastery ${t.mastery}%<div class="bar"><i style="width:${t.mastery}%"></i></div>
   <div style="margin-top:8px">${S.cfg.modes.map(m => `<span class="chip" style="${t.passport.includes(m.id) ? "background:var(--grad);color:#08101a;font-weight:700" : "opacity:.45"}">${METHOD[m.method].ic} ${esc(m.label)}</span>`).join("")}</div></div>`).join("") || '<p class="muted">No topics yet.</p>'}`;
}

init();
