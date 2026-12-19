"use strict";
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const state = { resume: null, optimized: null, jd: "", role: "", rewrites: {}, tree: null, scores: {}, sim0: 0 };
let matchTimer = null, selNode = null;
const postJSON = (u, b) => fetch(u, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(b) }).then((r) => r.json());

fetch("/api/roles").then((r) => r.json()).then((roles) => {
  $("role").innerHTML = roles.map((r) => `<option>${esc(r)}</option>`).join("");
});

$("sample").onclick = async () => {
  const d = await (await fetch("/api/sample")).json();
  $("resumeText").value = d.resume_text; $("jd").value = d.jd; $("goal").value = d.goal;
  $("status").textContent = "Sample loaded. Click Analyze.";
};

$("analyze").onclick = async () => {
  const fd = new FormData();
  const f = $("file").files[0];
  if (f) fd.append("file", f);
  fd.append("resume_text", $("resumeText").value);
  fd.append("jd", $("jd").value);
  fd.append("goal", $("goal").value);
  fd.append("role", $("role").value);
  $("analyze").disabled = true; $("status").className = "small muted mt"; $("status").textContent = "Analyzing…";
  try {
    const r = await fetch("/api/analyze", { method: "POST", body: fd });
    if (!r.ok) throw new Error((await r.json()).detail || r.statusText);
    render(await r.json());
    $("status").textContent = "Done.";
  } catch (e) {
    $("status").className = "small err mt"; $("status").textContent = "Error: " + e.message;
  } finally { $("analyze").disabled = false; }
};

function render(d) {
  state.resume = d.resume; state.optimized = d.optimized; state.jd = $("jd").value; state.role = $("role").value;
  state.rewrites = {}; state.sim0 = d.match.before; selNode = null;
  $("nodePanel").className = "panel muted"; $("nodePanel").textContent = "Click a node to see evidence or a learning path.";
  d.rewrites.forEach((w) => (state.rewrites[`${w.section}|${w.entry}|${w.index}`] = w));
  $("results").hidden = false;
  $("engineInfo").textContent = `Embeddings: ${d.meta.embedder} · Rewrites: ${d.meta.rewrite_engine}`;
  $("mBefore").textContent = d.match.before.toFixed(2); $("mAfter").textContent = d.match.after.toFixed(2);
  $("mNote").textContent = "cosine similarity, before → after optimization";
  $("latVal").textContent = d.meta.timings.total_ms + " ms";
  $("metaNote").textContent = `${d.meta.filename} · ${d.meta.layout} · ${d.meta.pages} page(s)`;
  renderBullets(d.impact);
  renderTree(d.skill_tree);
  renderTimeline(d.timeline);
}

/* ---------------------------------------------------------------- impact */
function highlight(text, spans) {
  let out = "", pos = 0;
  const ordered = [...spans].sort((a, b) => a.start - b.start);
  for (const s of ordered) {
    if (s.start < pos) continue;
    out += esc(text.slice(pos, s.start)) + `<mark class="${s.type}">${esc(text.slice(s.start, s.end))}</mark>`;
    pos = s.end;
  }
  return out + esc(text.slice(pos));
}
const keyOf = (sec, i, j) => `${sec}|${i}|${j}`;

function renderBullets(impact) {
  const host = $("bullets"); host.innerHTML = "";
  state.scores = {};
  let lastHead = null;
  if (!impact.bullets.length) host.innerHTML = '<p class="muted">No experience or project bullets were detected.</p>';
  impact.bullets.forEach((b) => {
    const head = `${b.section}|${b.entry}`;
    if (head !== lastHead) {
      const h = document.createElement("div"); h.className = "entry-h";
      h.textContent = `${b.section} · ${state.resume[b.section][b.entry].heading || "(untitled)"}`;
      host.appendChild(h); lastHead = head;
    }
    const k = keyOf(b.section, b.entry, b.index);
    state.scores[k] = b.score;
    const el = document.createElement("div"); el.className = `b ${b.label}`; el.dataset.k = k;
    el.innerHTML = `<label class="sr" for="t${k}" style="position:absolute;left:-9999px">Bullet</label>
      <textarea id="t${k}" rows="2">${esc(b.text)}</textarea>
      <div class="prev"></div>
      <div class="meta"><span class="v"></span><button class="ghost sm rw">Suggest rewrite</button></div>
      <div class="why"></div><div class="sugg-host"></div>`;
    host.appendChild(el);
    paintBullet(el, b);
    const ta = el.querySelector("textarea");
    let t = null;
    ta.addEventListener("input", () => {
      state.resume[b.section][b.entry].bullets[b.index] = ta.value;
      clearTimeout(t);
      t = setTimeout(async () => {
        const r = await postJSON("/api/score", { text: ta.value });
        state.scores[k] = r.score; paintBullet(el, { ...r, text: ta.value }); updateOverall(); scheduleMatch();
      }, 250);
    });
    el.querySelector(".rw").onclick = () => suggest(el, b, ta);
  });
  updateOverall(impact.overall, impact.counts);
}

function paintBullet(el, r) {
  el.className = `b ${r.label}`;
  el.querySelector(".prev").innerHTML = highlight(r.text, r.spans || []);
  el.querySelector(".v").textContent = `${r.verdict.toUpperCase()} · ${r.score}/100`;
  el.querySelector(".why").textContent = (r.reasons || []).join(" · ");
}

function updateOverall(v, counts) {
  const vals = Object.values(state.scores);
  const overall = v ?? (vals.length ? Math.round(vals.reduce((a, b) => a + b, 0) / vals.length) : 0);
  $("impVal").textContent = overall; $("impBar").style.width = overall + "%";
  const c = counts || { green: 0, amber: 0, red: 0 };
  if (!counts) vals.forEach((s) => (s >= 70 ? c.green++ : s >= 45 ? c.amber++ : c.red++));
  $("impCounts").textContent = `${c.green} strong · ${c.amber} okay · ${c.red} weak`;
}

async function suggest(el, b, ta) {
  const btn = el.querySelector(".rw"); btn.disabled = true;
  const keywords = state.tree ? state.tree.have_direct : [];
  const r = await postJSON("/api/rewrite", { text: ta.value, keywords });
  btn.disabled = false;
  const host = el.querySelector(".sugg-host");
  host.innerHTML = `<div class="sugg"><div>${highlight(r.rewrite, [...r.rewrite.matchAll(/\[[^\]]+\]/g)].map((m) => ({ start: m.index, end: m.index + m[0].length, type: "ph" })))}</div>
    <div class="small muted" style="margin-top:4px">${esc(r.engine)} · score ${r.score}${r.guard_replaced.length ? " · invented numbers replaced: " + esc(r.guard_replaced.join(", ")) : ""}</div>
    <div class="row" style="margin-top:6px"><button class="primary sm ap">Apply</button><button class="ghost sm dm">Dismiss</button></div></div>`;
  host.querySelector(".ap").onclick = () => { ta.value = r.rewrite; ta.dispatchEvent(new Event("input")); host.innerHTML = ""; };
  host.querySelector(".dm").onclick = () => (host.innerHTML = "");
}

$("applyAll").onclick = () => {
  document.querySelectorAll("#bullets .b").forEach((el) => {
    const w = state.rewrites[el.dataset.k];
    const ta = el.querySelector("textarea");
    if (w && w.score >= state.scores[el.dataset.k] && ta.value === w.original) { ta.value = w.rewrite; ta.dispatchEvent(new Event("input")); }
  });
};

/* ----------------------------------------------------------- live match */
function scheduleMatch() {
  clearTimeout(matchTimer);
  matchTimer = setTimeout(async () => {
    const r = await postJSON("/api/match", { resume: state.resume, jd: state.jd, role: state.role });
    $("mAfter").textContent = r.similarity.toFixed(2);
    renderTree(r.skill_tree);
  }, 700);
}

/* ------------------------------------------------------------ skill tree */
const COL = { unlocked: ["#D6F2E0", "#047857", "#0B3D26"], partial: ["#FFF1CC", "#B07A00", "#4A3A06"], locked: ["#EDEDE8", "#8A8A85", "#33363B"] };

function renderTree(t) {
  state.tree = t;
  $("skVal").textContent = `${t.unlocked}/${t.required_total}`;
  $("skNote").textContent = t.missing.length ? `Missing: ${t.missing.slice(0, 4).join(", ")}${t.missing.length > 4 ? "…" : ""}` : "All required skills found";
  $("treeNote").textContent = `from ${t.source}`;
  const W = 138, H = 38, GX = 36, GY = 14, PAD = 12;
  const cols = {};
  t.nodes.forEach((n) => (cols[n.depth] = cols[n.depth] || []).push(n));
  const maxD = Math.max(...Object.keys(cols).map(Number));
  const maxRows = Math.max(...Object.values(cols).map((c) => c.length));
  const width = PAD * 2 + (maxD + 1) * W + maxD * GX, height = PAD * 2 + maxRows * H + (maxRows - 1) * GY;
  const pos = {};
  Object.entries(cols).forEach(([d, arr]) => {
    const colH = arr.length * H + (arr.length - 1) * GY, y0 = PAD + (height - 2 * PAD - colH) / 2;
    arr.forEach((n, i) => (pos[n.id] = { x: PAD + d * (W + GX), y: y0 + i * (H + GY) }));
  });
  let svg = `<defs><marker id="ar" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto"><path d="M2 1L8 5L2 9" fill="none" stroke="#8A8A85" stroke-width="1.5"/></marker></defs>`;
  t.nodes.forEach((n) => n.prereqs.forEach((p) => {
    if (!pos[p]) return;
    const a = pos[p], b = pos[n.id];
    svg += `<path d="M${a.x + W} ${a.y + H / 2} C${a.x + W + GX / 2} ${a.y + H / 2},${b.x - GX / 2} ${b.y + H / 2},${b.x - 2} ${b.y + H / 2}" fill="none" stroke="#8A8A85" stroke-width="1.3" marker-end="url(#ar)"/>`;
  }));
  t.nodes.forEach((n) => {
    const [fill, stroke, tx] = COL[n.status], p = pos[n.id];
    const dash = n.status !== "unlocked" ? "5 4" : "none";
    const label = n.name.length > 17 ? n.name.slice(0, 16) + "…" : n.name;
    svg += `<g class="node${selNode === n.id ? " sel" : ""}" tabindex="0" role="button" aria-label="${esc(n.name)}, ${n.status}${n.required ? "" : ", prerequisite"}" data-id="${esc(n.id)}">
      <rect x="${p.x}" y="${p.y}" width="${W}" height="${H}" rx="8" fill="${fill}" stroke="${stroke}" stroke-dasharray="${n.required ? dash : "2 3"}"/>
      <text x="${p.x + W / 2}" y="${p.y + H / 2 + 4}" text-anchor="middle" fill="${tx}">${esc(label)}</text></g>`;
  });
  const el = $("tree"); el.setAttribute("viewBox", `0 0 ${width} ${height}`); el.innerHTML = svg;
  el.querySelectorAll(".node").forEach((g) => {
    const open = () => { selNode = g.dataset.id; renderTree(state.tree); showNode(state.tree.nodes.find((x) => x.id === selNode)); };
    g.onclick = open; g.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } };
  });
  if (selNode) { const n = t.nodes.find((x) => x.id === selNode); if (n) showNode(n); }
}

function showNode(n) {
  const p = $("nodePanel"); p.classList.remove("muted");
  const label = { unlocked: "Unlocked", partial: "Partially evidenced", locked: "Locked" }[n.status];
  let h = `<h3>${esc(n.name)} · ${label}${n.required ? "" : " (prerequisite)"}</h3>`;
  if (n.status === "unlocked") {
    h += `<div>${n.inferred ? "Implied by a more advanced skill you already have." : "Found in your resume:"}</div>${n.evidence ? `<div class="small muted">“${esc(n.evidence)}”</div>` : ""}`;
  } else {
    if (n.status === "partial") h += `<div class="small muted">Closest resume line (${n.score}): “${esc(n.evidence)}”</div>`;
    h += `<div>Learning path:</div><ol>${n.path.map((s) => `<li>${esc(s)}</li>`).join("")}</ol>`;
  }
  p.innerHTML = h;
}

/* ----------------------------------------------------------- time machine */
function renderTimeline(tl) {
  $("goalLine").textContent = `Goal: ${tl.goal.title} in ${tl.goal.years} year(s) · role family: ${tl.goal.family}` +
    (tl.already_have.length ? ` · already have: ${tl.already_have.join(", ")}` : "");
  $("timeline").innerHTML = tl.years.map((y) => `<div class="yr${y.year === tl.goal.years ? " goal" : ""}">
    <div class="y">YEAR ${y.year} · ${esc(y.stage).toUpperCase()}</div><h3>${esc(y.title)}</h3>
    <div class="k">Skills to unlock</div>${y.skills.length ? `<ul>${y.skills.map((s) => `<li title="${esc(s.first_step)}">${esc(s.name)}</li>`).join("")}</ul>` : '<div class="small muted">Consolidate and deepen</div>'}
    <div class="k">Experience</div><div class="small">${esc(y.experience)}</div>
    <div class="k">Project</div><div class="small">${esc(y.project)}</div>
    <div class="k">Resume target</div><div class="small">${esc(y.resume_target)}</div></div>`).join("");
}

/* ----------------------------------------------------------------- export */
$("exportBtn").onclick = async () => {
  const btn = $("exportBtn"); btn.disabled = true; $("exportNote").textContent = "Rendering PDF…";
  try {
    const opt = JSON.parse(JSON.stringify(state.resume));
    opt.summary = state.optimized.summary; opt.skills = state.optimized.skills;
    const r = await fetch("/api/export", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ resume: opt, template: $("tpl").value }) });
    if (!r.ok) throw new Error((await r.json()).detail);
    const left = Number(r.headers.get("X-Unresolved-Placeholders") || 0);
    const url = URL.createObjectURL(await r.blob());
    const a = document.createElement("a"); a.href = url; a.download = "resume_ats.pdf"; a.click(); URL.revokeObjectURL(url);
    $("exportNote").textContent = left ? `Downloaded, but ${left} [placeholder] still need real numbers.` : "Downloaded.";
  } catch (e) { $("exportNote").textContent = "Error: " + e.message; } finally { btn.disabled = false; }
};
