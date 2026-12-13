"use strict";
const $app = document.getElementById("app");
const S = { cfg: null, session: null, poll: null, loop: null, playing: false, voice: false, muted: new Set(), busy: false, seen: new Set() };
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const api = async (path, method = "GET", body) => {
  const r = await fetch("/api" + path, { method, headers: { "Content-Type": "application/json" }, body: body ? JSON.stringify(body) : undefined });
  if (!r.ok) { let m = r.statusText; try { m = (await r.json()).detail || m; } catch (e) {} throw new Error(m); }
  return r.json();
};
const dot = a => `<span class="dot ${a.shape}" style="background:${a.color}"></span>`;
const stop = () => { clearInterval(S.poll); S.playing = false; clearTimeout(S.loop); speechSynthesis?.cancel?.(); };

async function init() {
  S.cfg = await api("/config");
  document.getElementById("liveFlag").textContent = S.cfg.live ? "Live: Claude + web search" : "Demo mode (no API key)";
  document.getElementById("liveFlag").className = "flag" + (S.cfg.live ? " live" : "");
  window.addEventListener("hashchange", route);
  route();
}

async function route() {
  stop();
  document.body.classList.remove("night", "call");
  const [page, id] = location.hash.slice(1).split("/");
  api("/home").then(h => document.getElementById("dueBadge").textContent = h.due || "").catch(() => {});
  try {
    if (page === "pick") return pickScreen();
    if (page === "panel") return panelScreen(+id);
    if (page === "research") return researchScreen(+id);
    if (page === "warmup") return warmupScreen(+id);
    if (page === "call") return callScreen(+id);
    if (page === "minutes") return minutesScreen(+id);
    if (page === "reviews") return reviewScreen();
    if (page === "progress") return progressScreen();
    return homeScreen();
  } catch (e) { $app.innerHTML = `<div class="card">Something went wrong: ${esc(e.message)}</div>`; }
}

// ---------- Home ----------
async function homeScreen() {
  const h = await api("/home");
  $app.innerHTML = `<h1>Study any topic with a team of AI agents</h1>
  <div class="grid g2">
   <div class="card"><h3>Today</h3><p><b>${h.due}</b> review cards due · streak <b>${h.streak}</b> day(s)</p>
     <a href="#reviews"><button class="ghost">Review now</button></a></div>
   <div class="card"><h3>Start a session</h3><p class="muted">Pick a topic and one of 10 learning modes.</p>
     <a href="#pick"><button>Start session</button></a></div></div>
  <h2>Recent sessions</h2>
  ${h.recent.length ? h.recent.map(r => `<div class="card" style="margin-bottom:8px"><b>${esc(r.title)}</b> · ${esc(r.mode_id)} · <span class="pill">${esc(r.status)}</span>
     ${r.status === "ended" ? `<a href="#minutes/${r.id}">Minutes</a>` : `<a href="#${{ planning: "panel", researching: "research", warmup: "warmup", live: "call" }[r.status]}/${r.id}">Resume</a>`}</div>`).join("") : '<p class="muted">Nothing yet.</p>'}`;
}

// ---------- Topic and mode picker ----------
let pickState = { topic: "", mode: "controversy_group", solo: "group", sources: "" };
function pickScreen() {
  const modes = S.cfg.modes.filter(m => m.solo_or_group === pickState.solo);
  $app.innerHTML = `<h1>What do you want to understand?</h1>
  <label for="topic">Topic or question</label>
  <input id="topic" placeholder="Who really pays for tariffs?" value="${esc(pickState.topic)}">
  <label for="srcs">Your own sources (optional, one link per line)</label>
  <textarea id="srcs" placeholder="https://...">${esc(pickState.sources)}</textarea>
  <h2>Mode</h2>
  <div class="tabs row" role="tablist"><button data-solo="solo" class="${pickState.solo === "solo" ? "on" : ""}">Solo</button><button data-solo="group" class="${pickState.solo === "group" ? "on" : ""}">Group</button></div>
  <div class="grid g2" style="margin-top:12px">${modes.map(m => `<div class="card modecard ${pickState.mode === m.id ? "sel" : ""}" tabindex="0" role="radio" aria-checked="${pickState.mode === m.id}" data-mode="${m.id}">
    <h3>${esc(m.label)}</h3><div class="muted">${esc(m.method.replace(/_/g, " "))} · ~${m.min_minutes} min</div>
    <p>${esc(m.tagline)}</p><div class="muted">You must: ${m.learner_must.map(x => esc(x.replace(/_/g, " "))).join(", ")}</div>
    <p class="muted">Evidence: ${esc(m.evidence)} ${m.evidence_link ? `<a href="${esc(m.evidence_link)}" target="_blank" rel="noopener">source</a>` : ""}</p></div>`).join("")}</div>
  <p><button id="go">Meet the panel →</button> <span id="err" class="muted"></span></p>`;
  const sync = () => { pickState.topic = $app.querySelector("#topic").value; pickState.sources = $app.querySelector("#srcs").value; };
  $app.querySelectorAll("[data-solo]").forEach(b => b.onclick = () => { sync(); pickState.solo = b.dataset.solo; pickState.mode = S.cfg.modes.find(m => m.solo_or_group === pickState.solo).id; pickScreen(); });
  $app.querySelectorAll("[data-mode]").forEach(c => { const f = () => { sync(); pickState.mode = c.dataset.mode; pickScreen(); }; c.onclick = f; c.onkeydown = e => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), f()); });
  $app.querySelector("#go").onclick = async () => {
    sync();
    if (!pickState.topic.trim()) { $app.querySelector("#err").textContent = "Enter a topic first."; return; }
    const sources = pickState.sources.split("\n").map(x => x.trim()).filter(x => /^https?:\/\//.test(x)).map(url => ({ url }));
    const s = await api("/sessions", "POST", { topic: pickState.topic, mode_id: pickState.mode, sources });
    location.hash = "#panel/" + s.id;
  };
}

// ---------- Panel builder ----------
async function panelScreen(id) {
  const s = await api("/sessions/" + id);
  const lanes = S.cfg.lanes;
  $app.innerHTML = `<h1>Meet the panel</h1><p class="muted">Topic: <b>${esc(s.topic)}</b> · ${esc(s.mode.label)}. Every researching agent needs a different source lane.</p>
  <div class="grid g2">${s.agents.map((a, i) => `<div class="card" style="border-top:5px solid ${a.color}" data-i="${i}">
    <h3>${dot(a)}${esc(a.name)} <span class="muted">${esc(a.title)}</span></h3>
    <div class="muted">${esc(S.cfg.roles[a.role].job)}${a.stance ? ` · stance: <b>${esc(a.stance)}</b>` : ""}</div>
    <label>Model</label><select data-f="model">${Object.entries(S.cfg.models).map(([k, m]) => `<option value="${k}" ${a.model === k ? "selected" : ""}>${esc(m.label)}</option>`).join("")}</select>
    <label>Source lane</label><select data-f="lane"><option value="">(does not research)</option>${Object.entries(lanes).filter(([k]) => k !== "uploads").map(([k, l]) => `<option value="${k}" ${a.lane === k ? "selected" : ""}>${esc(l.label)}</option>`).join("")}</select>
    ${a.role !== "chair" && s.agents.length > 1 ? `<p><button class="ghost" data-rm="${i}">Remove</button></p>` : ""}</div>`).join("")}</div>
  <p class="row"><select id="add" style="width:auto"><option value="">Add an agent…</option>${Object.entries(S.cfg.roles).filter(([k]) => k !== "chair" && !s.agents.some(a => a.role === k)).map(([k, r]) => `<option value="${k}">${esc(r.title)}</option>`).join("")}</select>
  <button id="start">Start research →</button> <span id="err" style="color:#b3261e"></span></p>`;
  const cur = () => s.agents.map((a, i) => { const el = $app.querySelector(`[data-i="${i}"]`); return { role: a.role, name: a.name, stance: a.stance, model: el.querySelector("[data-f=model]").value, lane: el.querySelector("[data-f=lane]").value || null }; });
  const save = async (agents) => { try { await api(`/sessions/${id}/panel`, "PUT", { agents }); return true; } catch (e) { $app.querySelector("#err").textContent = e.message; return false; } };
  $app.querySelectorAll("[data-rm]").forEach(b => b.onclick = async () => { const a = cur(); a.splice(+b.dataset.rm, 1); if (await save(a)) panelScreen(id); });
  $app.querySelector("#add").onchange = async e => { if (!e.target.value) return; const r = S.cfg.roles[e.target.value]; const a = cur(); a.push({ role: e.target.value, model: r.model, lane: null }); if (await save(a)) panelScreen(id); };
  $app.querySelectorAll("select[data-f]").forEach(el => el.onchange = () => save(cur()));
  $app.querySelector("#start").onclick = async () => { if (await save(cur())) { await api(`/sessions/${id}/research`, "POST"); location.hash = "#research/" + id; } };
}

// ---------- Research board ----------
async function researchScreen(id) {
  const draw = async () => {
    const s = await api("/sessions/" + id);
    if (s.status === "warmup") { stop(); location.hash = "#warmup/" + id; return; }
    const researchers = s.agents.filter(a => a.lane);
    $app.innerHTML = `<h1>Research</h1><p class="muted">Agents search inside their own lane. Duplicates are removed on arrival.</p>
    <div class="board">${researchers.map(a => `<div class="col" style="--c:${a.color}"><b>${dot(a)}${esc(a.name)}</b> <span class="pill">${esc(a.lane_label)}</span>
      <div class="muted">${a.status === "done" ? "done" : "searching…"}</div>
      ${s.sources.filter(x => x.agent_id === a.id).map(linkCard).join("")}</div>`).join("")}
      ${s.sources.some(x => !x.agent_id) ? `<div class="col" style="--c:#999"><b>Your uploads</b>${s.sources.filter(x => !x.agent_id).map(linkCard).join("")}</div>` : ""}</div>`;
  };
  await draw();
  S.poll = setInterval(draw, 1200);
}
const linkCard = x => `<div class="link"><a href="${esc(x.url)}" target="_blank" rel="noopener noreferrer">${esc(x.title)}</a>
  <div class="muted">${esc(x.site)}${x.published ? " · " + esc(x.published) : ""}</div><div>${esc(x.takeaway)}</div>${x.quote ? `<div class="muted">“${esc(x.quote)}”</div>` : ""}</div>`;

// ---------- Warm-up ----------
async function warmupScreen(id) {
  const s = await api("/sessions/" + id);
  if (s.status === "researching" || s.status === "planning") { location.hash = "#research/" + id; return; }
  const own = s.mode.learner_must.includes("state_position") || s.mode.method === "structured_academic_controversy";
  $app.innerHTML = `<h1>Your warm-up</h1><p class="muted">Guess first. It makes the discussion stick, and gives a baseline. No looking things up.</p>
  ${s.pretest.questions.map((q, i) => `<label for="q${i}">${i + 1}. ${esc(q)}</label><textarea id="q${i}"></textarea>`).join("")}
  <label for="pos">${own ? "Your position on the question (one sentence)" : "Your first attempt or current position"}</label><textarea id="pos"></textarea>
  <details class="card" style="margin-top:12px"><summary>Shared pack: what the agents found (read before the call)</summary>
   ${s.agents.filter(a => a.brief).map(a => `<p><b>${dot(a)}${esc(a.name)}</b>: ${esc(a.brief)}<br><i>Position: ${esc(a.position)}</i></p>`).join("")}</details>
  <p><button id="go">Join the call →</button></p>`;
  $app.querySelector("#go").onclick = async () => {
    await api(`/sessions/${id}/warmup`, "POST", { answers: s.pretest.questions.map((_, i) => $app.querySelector("#q" + i).value), position: $app.querySelector("#pos").value });
    await api(`/sessions/${id}/live`, "POST"); location.hash = "#call/" + id;
  };
}

// ---------- Call room ----------
async function callScreen(id) {
  document.body.classList.add("night", "call");
  let s = await api("/sessions/" + id);
  if (s.status === "ended") { location.hash = "#minutes/" + id; return; }
  const tr = await api(`/sessions/${id}/transcript`);
  let speaker = null, drawerSrc = null, floorUser = false, nextPhase = false, closing = false, board = {};
  $app.innerHTML = `<div class="room"><div class="stage">
    <div class="phases" id="phases" aria-label="Phase bar"></div>
    <div class="tiles" id="tiles"></div>
    <div class="caption" id="cap" aria-live="polite">Press “Continue” to begin. You can interrupt any time.</div>
    <div id="nudge"></div>
    <div class="compose"><input id="msg" placeholder="Type to interrupt or answer…" aria-label="Your message"><button id="send">Send</button><button id="mic" class="ghost" title="Speak">🎤</button></div>
    <div class="controls" id="ctl"></div></div>
    <aside class="side">
      <div class="panel"><h4>Source drawer</h4><div id="drawer" class="muted">Sources appear here as agents cite them.</div></div>
      <div class="panel"><h4>Idea board</h4><div id="board" class="notes"></div></div>
      <div class="panel"><h4>Transcript</h4><div id="log" class="transcript"></div></div>
      <div class="panel muted" id="budget"></div></aside></div>`;
  const $ = q => $app.querySelector(q);
  const col = a => a ? a.color : "#888";
  function drawTiles() {
    $("#tiles").innerHTML = s.agents.map(a => `<div class="tile ${speaker === a.id ? "speaking" : ""} ${S.muted.has(a.id) ? "muted" : ""}" style="--c:${a.color}" data-id="${a.id}">
      <div class="avatar ${a.shape}"><span>${esc(a.name[0])}</span></div><b>${esc(a.name)}</b><small>${esc(a.title)}</small>
      ${a.lane_label ? `<span class="badge">${esc(a.lane_label)}</span>` : ""}
      <div class="row" style="justify-content:center;margin-top:6px"><button class="ghost" style="padding:2px 8px;font-size:12px;color:#ddd;border-color:#555" data-ask="${a.id}">Ask</button>
      <button class="ghost" style="padding:2px 8px;font-size:12px;color:#ddd;border-color:#555" data-mute="${a.id}">${S.muted.has(a.id) ? "Unmute" : "Mute"}</button></div></div>`).join("")
      + `<div class="tile" style="--c:#fff"><div class="avatar circle" style="--c:#fff"><span>You</span></div><b>You</b><small>Learner</small></div>`;
    $app.querySelectorAll("[data-ask]").forEach(b => b.onclick = () => { addressed = +b.dataset.ask; $("#msg").placeholder = "Ask " + s.agents.find(a => a.id === addressed).name + "…"; $("#msg").focus(); });
    $app.querySelectorAll("[data-mute]").forEach(b => b.onclick = () => { const k = +b.dataset.mute; S.muted.has(k) ? S.muted.delete(k) : S.muted.add(k); drawTiles(); });
  }
  const phaseLabel = p => p.replace(/_/g, " ");
  function drawMeta() {
    $("#phases").innerHTML = s.mode.phases.map(p => `<span class="${p === s.phase ? "on" : ""}">${esc(phaseLabel(p))}</span>`).join("");
    $("#board").innerHTML = ["agreed:", "disputed:d", "open:o"].map(k => { const [n, c] = k.split(":"); return (board[n] || []).map(t => `<div class="note ${c}"><b>${n}</b> ${esc(t)}</div>`).join(""); }).join("") || '<span class="muted">Nothing pinned yet.</span>';
    $("#budget").innerHTML = `Spent $${s.budget.spent.toFixed(2)} of $${s.budget.limit.toFixed(2)}${s.budget.warn ? ' <b style="color:#f2b84b">· 80% budget warning</b>' : ""}`;
    $("#nudge").innerHTML = floorUser ? '<div class="nudge">🙋 The floor is yours. Answer, ask, or challenge.</div>' : nextPhase ? `<div class="nudge">This phase has run its course. <button id="np">Move to next phase</button></div>` : closing ? '<div class="nudge">All phases covered. Keep going, or press End call when you are ready.</div>' : "";
    if ($("#np")) $("#np").onclick = async () => { s = await api(`/sessions/${id}/phase/next`, "POST"); nextPhase = false; drawMeta(); };
    $("#ctl").innerHTML = `<button id="go">${S.playing ? "Pause" : "Continue"}</button><button id="ev">Show me the evidence</button><button id="simple">Explain simpler</button><button id="hand">Raise hand</button><button id="pin">Pin last point</button><button id="skip">Skip to next phase</button><button id="vo">${S.voice ? "Voice: on" : "Voice: off"}</button><button id="end" class="danger">End call</button>`;
    $("#go").onclick = () => { S.playing = !S.playing; drawMeta(); if (S.playing) step(); };
    $("#ev").onclick = () => step({ action: "evidence" });
    $("#simple").onclick = () => step({ action: "simpler" });
    $("#hand").onclick = () => { S.playing = false; floorUser = true; clearTimeout(S.loop); speechSynthesis?.cancel?.(); drawMeta(); $("#msg").focus(); };
    $("#pin").onclick = async () => { const last = [...document.querySelectorAll("#log p")].pop(); if (last) { board = await api(`/sessions/${id}/pin`, "POST", { user_text: last.textContent }); drawMeta(); } };
    $("#skip").onclick = async () => { s = await api(`/sessions/${id}/phase/next`, "POST"); drawMeta(); };
    $("#vo").onclick = () => { S.voice = !S.voice; if (!S.voice) speechSynthesis?.cancel?.(); drawMeta(); };
    $("#end").onclick = () => endFlow();
  }
  function logTurn(t) {
    const who = t.speaker === "user" ? "You" : t.agent?.name || "?";
    const c = t.speaker === "user" ? "#fff" : col(t.agent);
    $("#log").insertAdjacentHTML("beforeend", `<p style="--c:${c}"><b>${esc(who)}</b>: ${esc(t.text)}</p>`);
    $("#log").scrollTop = 1e9;
  }
  function showCaption(t) {
    const cap = $("#cap"); cap.style.setProperty("--c", col(t.agent));
    const text = esc(t.text).replace(/\[S(\d+)\]/g, '<sup>[S$1]</sup>');
    cap.innerHTML = `<b>${esc(t.agent.name)}:</b> ${text}`;
    const ids = t.cited_source_ids || [];
    if (ids.length) { const src = s.sources.find(x => x.id === ids[0]); if (src) $("#drawer").innerHTML = `<div class="link" style="color:#222;border-left:4px solid ${col(t.agent)}"><a href="${esc(src.url)}" target="_blank" rel="noopener noreferrer">${esc(src.title)}</a><div class="muted">${esc(src.site)} ${esc(src.published || "")}</div>${src.quote ? `<div><span class="hl">“${esc(src.quote)}”</span></div>` : `<div>${esc(src.takeaway)}</div>`}</div>`; }
  }
  function speak(t) {
    return new Promise(res => {
      if (!S.voice || !window.speechSynthesis || S.muted.has(t.agent.id)) { return setTimeout(res, Math.min(6000, 1500 + t.text.length * 25)); }
      const u = new SpeechSynthesisUtterance(t.text.replace(/\[S\d+\]/g, ""));
      const v = t.agent.voice || {}; u.pitch = v.pitch || 1; u.rate = v.rate || 1;
      const voices = speechSynthesis.getVoices().filter(x => /en/i.test(x.lang)); if (voices.length) u.voice = voices[t.agent.id % voices.length];
      u.onend = res; u.onerror = res; speechSynthesis.speak(u);
    });
  }
  let addressed = null, pendingUser = null;
  async function step(extra = {}) {
    if (S.busy) { if (extra.user_text) pendingUser = extra; return; }   // never drop the learner's message
    S.busy = true;
    try {
      const userText = extra.user_text;
      if (userText) { speechSynthesis?.cancel?.(); clearTimeout(S.loop); logTurn({ speaker: "user", text: userText }); floorUser = false; }
      const r = await api(`/sessions/${id}/turn`, "POST", { user_text: userText, addressed: userText ? addressed : null, action: extra.action });
      addressed = null; $("#msg").placeholder = "Type to interrupt or answer…";
      s = r.session; board = r.board; floorUser = r.floor === "user"; nextPhase = r.suggest_next_phase; closing = r.closing_offer;
      speaker = r.turn.agent_id; drawTiles(); drawMeta(); logTurn(r.turn); showCaption(r.turn);
      if (floorUser) S.playing = false;
      await speak(r.turn);
    } catch (e) { $("#cap").textContent = "Error: " + e.message; S.playing = false; }
    finally {
      S.busy = false; speaker = null; drawTiles(); drawMeta();
      if (pendingUser) { const p = pendingUser; pendingUser = null; step(p); }
      else if (S.playing) S.loop = setTimeout(step, 400);
    }
  }
  async function send() { const v = $("#msg").value.trim(); if (!v) return; $("#msg").value = ""; S.playing = true; speechSynthesis?.cancel?.(); await step({ user_text: v }); }
  $("#send").onclick = send; $("#msg").onkeydown = e => e.key === "Enter" && send();
  $("#msg").oninput = () => { if (S.voice) speechSynthesis.cancel(); };   // barge-in: typing stops the speaker
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (SR) $("#mic").onclick = () => { speechSynthesis?.cancel?.(); const r = new SR(); r.lang = "en-IN"; r.onresult = e => { $("#msg").value = e.results[0][0].transcript; send(); }; r.start(); };
  else $("#mic").style.display = "none";
  function endFlow() {
    S.playing = false; clearTimeout(S.loop); speechSynthesis?.cancel?.();
    $app.innerHTML = `<div class="paper"><h1>Closed-book recall</h1><p>No peeking. In about 60 seconds, write or speak everything you now understand about <b>${esc(s.topic)}</b>.</p>
      <textarea id="recall" style="min-height:160px"></textarea><p class="muted" id="timer">60s</p>
      <label for="verdict">Your verdict (one paragraph, in your own words)</label><textarea id="verdict"></textarea>
      <p><button id="fin">Finish and write the minutes</button> <button class="ghost" id="back">Back to the call</button></p></div>`;
    document.body.classList.remove("night");
    let t = 60; const iv = setInterval(() => { t--; const el = document.getElementById("timer"); if (el) el.textContent = t > 0 ? t + "s" : "time is up, finish when ready"; if (t <= 0) clearInterval(iv); }, 1000);
    $app.querySelector("#back").onclick = () => { clearInterval(iv); callScreen(id); };
    $app.querySelector("#fin").onclick = async e => { e.target.disabled = true; e.target.textContent = "Writing minutes…"; clearInterval(iv);
      await api(`/sessions/${id}/end`, "POST", { recall: $app.querySelector("#recall").value, verdict: $app.querySelector("#verdict").value }); location.hash = "#minutes/" + id; };
  }
  tr.forEach(t => logTurn(t));
  const ts = await api("/sessions/" + id); s = ts;
  drawTiles(); drawMeta();
  if (tr.length) { const last = [...tr].reverse().find(t => t.speaker === "agent"); if (last) showCaption(last); }
  S.playing = false;
}

// ---------- Minutes ----------
async function minutesScreen(id) {
  const s = await api("/sessions/" + id);
  const m = s.minutes; if (!m) { $app.innerHTML = '<div class="card">Minutes are not ready.</div>'; return; }
  const sc = m.scores, list = a => (a || []).map(x => `<li>${esc(x)}</li>`).join("") || '<li class="muted">None recorded.</li>';
  $app.innerHTML = `<div class="paper serif"><h1>Minutes: ${esc(s.topic)}</h1><p class="muted">${esc(s.mode.label)}</p>
  <h2>Summary</h2><ol>${list(m.summary)}</ol>
  <div class="grid g2"><div class="card"><h3>Agreed</h3><ul>${list(m.agreed)}</ul></div><div class="card"><h3>Still disputed</h3><ul>${list(m.disputed)}</ul></div></div>
  <h2>Scores</h2><div class="grid g2">
   <div class="card">Pretest <b>${sc.pretest}</b>/10 → recall <b>${sc.recall}</b>/10<br>Gain: <b>${m.gain >= 0 ? "+" : ""}${m.gain}</b></div>
   <div class="card">Explanation quality <b>${sc.explanation}</b>/10<br><span class="muted">Fix: ${esc(sc.fix)}</span></div>
   <div class="card">Contribution: spoke ${m.contribution.spoke}× · asked ${m.contribution.questions} question(s) · cited ${m.contribution.cited_source} source(s) · changed mind ${m.contribution.changed_mind}×</div></div>
  <h2>Your contributions</h2><ul>${list(m.contributions)}</ul>
  <h2>Your verdict</h2><p>${esc(m.verdict) || '<span class="muted">Not written.</span>'}</p>
  ${m.unsourced_claims?.length ? `<h2>Claims without a registered source</h2><ul>${list(m.unsourced_claims)}</ul>` : ""}
  <h2>Sources</h2>${Object.entries(m.sources_by_agent).map(([n, xs]) => `<h3>${esc(n)}</h3><ul>${xs.map(x => `<li><a href="${esc(x.url)}" target="_blank" rel="noopener noreferrer">${esc(x.title)}</a> <span class="muted">${esc(x.site)}</span></li>`).join("")}</ul>`).join("")}
  <p><b>${m.cards_created}</b> review cards were scheduled for 1, 3, 7, 14 and 30 days.</p>
  <p>${m.next_mode ? `<button id="again">Run it again as “${esc(m.next_mode.label)}”</button> ` : ""}<a href="#home"><button class="ghost">Home</button></a></p></div>`;
  if (m.next_mode) $app.querySelector("#again").onclick = async () => { const n = await api("/sessions", "POST", { topic: s.topic, mode_id: m.next_mode.id }); location.hash = "#panel/" + n.id; };
}

// ---------- Reviews ----------
async function reviewScreen() {
  const cards = await api("/reviews/due");
  let i = 0, shown = false;
  const draw = () => {
    if (i >= cards.length) { $app.innerHTML = `<h1>Reviews</h1><div class="card">${cards.length ? "All done for today. 🎉" : "No cards due. Come back tomorrow."}</div>`; return; }
    const c = cards[i];
    $app.innerHTML = `<h1>Reviews</h1><p class="muted">${i + 1} of ${cards.length} · ${esc(c.topic)} · box ${c.box}/5</p>
      <div class="card serif" style="font-size:20px">${esc(c.question)}</div>
      ${shown ? `<div class="card serif" style="margin-top:10px">${esc(c.answer)}</div><p class="row"><button id="ok">I knew it</button><button id="no" class="ghost">I missed it</button></p>` : `<p><button id="show">Show answer</button></p>`}`;
    if (shown) { $app.querySelector("#ok").onclick = () => rate(true); $app.querySelector("#no").onclick = () => rate(false); }
    else $app.querySelector("#show").onclick = () => { shown = true; draw(); };
  };
  const rate = async ok => { await api(`/cards/${cards[i].id}/answer`, "POST", { correct: ok }); i++; shown = false; draw(); };
  draw();
}

// ---------- Progress ----------
async function progressScreen() {
  const p = await api("/progress");
  const ser = p.accuracy_series, W = 520, H = 120;
  const pts = ser.map((v, k) => `${ser.length > 1 ? k * W / (ser.length - 1) : W / 2},${H - v * H / 100}`).join(" ");
  $app.innerHTML = `<h1>Progress</h1><div class="grid g2"><div class="card">Sessions finished<br><b style="font-size:28px">${p.sessions_done}</b></div><div class="card">Review streak<br><b style="font-size:28px">${p.streak}</b> day(s)</div></div>
  <h2>Review accuracy over time</h2><div class="card">${ser.length ? `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="Review accuracy line chart"><polyline fill="none" stroke="#2f6f5e" stroke-width="3" points="${pts}"/></svg><div class="muted">Rolling accuracy of the last 10 answers (0–100%)</div>` : '<span class="muted">Answer some review cards to see this.</span>'}</div>
  <h2>Topics</h2>${p.topics.map(t => `<div class="card" style="margin-bottom:8px"><b>${esc(t.title)}</b> · mastery ${t.mastery}%<div class="bar"><i style="width:${t.mastery}%"></i></div>
   <div class="muted">Mode passport: ${S.cfg.modes.map(m => `<span class="pill" style="${t.passport.includes(m.id) ? "background:#cfe8dc" : "opacity:.4"}">${esc(m.label)}</span>`).join("")}</div></div>`).join("") || '<p class="muted">No topics yet.</p>'}`;
}

init();
