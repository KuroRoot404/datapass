// DataPass web app. Plain JavaScript, no build step: the FastAPI server serves this folder at /app/.
// Every decision comes from the API (and its agents); this file only displays and sends.
{
const VIEWS = [['today', 'Today'], ['diagnostic', 'Diagnostic'], ['academy', 'Academy'], ['training', 'Training'],
  ['explain', 'Code explanations'], ['tutor', 'Ask the tutor'], ['reviews', 'Reviews'], ['path', 'My path'],
  ['analytics', 'Analytics'], ['agents', 'AI agents'], ['peers', 'Peer help'], ['evaluation', 'Evaluation'], ['account', 'Account']];
const ui = { view: 'today', learner: null, meta: null, health: null, comp: 'all', level: 0, item: null, itemData: null,
  sel: null, num: '', hint: null, result: null, ctx: 'train', acadSec: null, acadLvl: 0, tq: '', tpref: 0, tres: null,
  llm: null, busy: false, task: 'T1', draft: {}, eres: null, run: null, sus: {}, dlg: null };
let renderToken = 0;

// ---------------- helpers
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const pct = v => v == null ? '–' : Math.round(v * 100) + '%';
const fmtDay = n => new Date((n - 719163) * 864e5).toLocaleDateString(undefined, { timeZone: 'UTC', day: 'numeric', month: 'short' });
const compName = c => ui.meta ? ui.meta.competencies[c].name : c;
const compShort = c => ui.meta ? ui.meta.competencies[c].short : c;
async function api(path, opts = {}) {
  const r = await fetch('../api' + path, { headers: { 'content-type': 'application/json' }, ...opts,
    body: opts.body ? JSON.stringify(opts.body) : undefined });
  if (!r.ok) { let msg = r.statusText; try { msg = (await r.json()).detail || msg; } catch (e) { } throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg)); }
  return r.json();
}
const post = (path, body) => api(path, { method: 'POST', body: body || {} });
function toast(msg) { let box = document.getElementById('toasts'); if (!box) { box = document.createElement('div'); box.id = 'toasts'; document.body.appendChild(box); } const t = document.createElement('div'); t.className = 'toast'; t.textContent = msg; box.appendChild(t); setTimeout(() => t.remove(), 3500); }
function store(k, v) { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch (e) { } }
function recall(k) { try { return localStorage.getItem(k); } catch (e) { return null; } }
function go(v) { if (location.hash.slice(1) !== v) location.hash = v; else render(); }
const L = () => ui.learner;

const top = (eyebrow, title) => `<div class="top"><div><button class="btn sm ghost menu-btn" data-act="menu">Menu</button><div class="eyebrow">${esc(eyebrow)}</div><h1>${esc(title)}</h1></div>
  <div class="pills"><span class="pill ok">Saved on the DataPass server</span>${L() ? `<span class="pill ${L().demo ? 'demo' : ''}">${esc(L().name)}</span>` : ''}${L() && L().study_arm ? `<span class="pill">Study arm: ${esc(L().study_arm)}</span>` : ''}</div></div>`;
const chainHtml = chain => `<div class="chain">${chain.map((a, i) => `${i ? '<span>→</span>' : ''}<span class="chip">${esc(a)}</span>`).join('')}</div>`;
const needLearner = () => `<div class="empty">Choose or create a learner in <a href="#account">Account</a> first.</div>`;

function itemBody(it, st = {}) {
  let h = `<div class="row"><span class="chip teal">${esc(it.id)} · L${it.level} · ${esc(compShort(it.comp))}</span>${it.role === 'transfer' ? '<span class="chip acc">Transfer · new context · no hint</span>' : ''}<span class="chip">${esc(it.section_title)}</span></div>`;
  if (it.code) h += `<pre class="code">${esc(it.code)}</pre>`;
  h += `<div class="stem">${esc(it.stem)}</div>`;
  if (it.type === 'mcq') {
    h += it.options.map((t, i) => {
      let cls = 'opt';
      if (st.result) { if (i === st.result.correct_option || (st.result.ok && i === st.sel)) cls += ' right'; else if (st.sel === i) cls += ' wrong'; }
      else if (st.sel === i) cls += ' sel';
      return `<button class="${cls}" data-act="pick" data-i="${i}" ${st.result ? 'disabled' : ''}>${esc(t)}</button>`;
    }).join('');
  } else {
    h += `<div class="row" style="margin:10px 0"><input id="numIn" inputmode="decimal" placeholder="Your answer" value="${esc(st.num || '')}" style="max-width:220px" ${st.result ? 'disabled' : ''} aria-label="Numeric answer">${st.result && !st.result.ok ? `<span class="chip good">Expected ${esc(st.result.correct_answer)}</span>` : ''}</div>`;
  }
  return h;
}
function readAnswer(it) { if (it.type === 'mcq') return ui.sel; const el = document.getElementById('numIn'); ui.num = el ? el.value : ui.num; return ui.num; }
function resetItem() { ui.sel = null; ui.num = ''; ui.hint = null; ui.result = null; }
async function openItem(id, ctx) { ui.item = id; ui.ctx = ctx || 'train'; resetItem(); ui.itemData = await api('/items/' + id); go('training'); }
async function openSectionItem(sid, role) { const s = await api('/sections/' + sid); const id = role === 'transfer' ? s.transfer_item : s.practice_item; if (id) openItem(id, 'train'); }

// ---------------- views
const V = {};
V.today = async () => {
  if (!L()) return top('Planner agent', 'Today') + needLearner();
  const t = await api(`/learners/${L().id}/today`);
  const mins = Math.round(t.answers_today * 1.5), goal = L().minutes;
  return top('Planner agent · today', `Hello, ${L().name.replace(/ \(.*\)$/, '')}`) + `<div class="stack">
  <div class="panel"><div class="lbl">Planner agent · ${esc(L().course)} · target L${L().target_level}</div>
   <div class="row" style="justify-content:space-between;margin:6px 0 12px"><h2 style="color:var(--deepink)">Your session · ${goal} minutes</h2><span class="chip acc">${L().study_arm === 'fixed' ? 'Fixed path' : 'Adaptive path'}</span></div>
   <div class="grid g3">${t.plan.length ? t.plan.map((p, i) => `<button class="tile" data-act="plan" data-i="${i}"><b>${p.minutes} min</b>${esc(p.title)}<div class="small" style="opacity:.75;margin-top:4px">${esc(p.why)} · Open →</div></button>`).join('') : '<div class="small">Nothing planned yet: start with the diagnostic or explore the Academy.</div>'}</div></div>
  ${t.nudge ? `<div class="notice row" style="justify-content:space-between"><span><b>Motivational agent:</b> ${esc(t.nudge.message)}</span><span class="row"><button class="btn sm" data-act="nudge" data-id="${t.nudge.id}" data-r="accepted">Start now</button><button class="btn sm ghost" data-act="nudge" data-id="${t.nudge.id}" data-r="dismissed">Not today</button></span></div>` : ''}
  <div class="grid g3">
   <div class="card"><div class="lbl">Today's goal</div><div class="big">${mins}<span class="muted" style="font-size:16px"> / ${goal} min</span></div><div class="meter" style="margin-top:8px"><i style="width:${Math.min(100, mins / goal * 100)}%"></i></div><div class="small muted" style="margin-top:6px">${t.answers_today} answer${t.answers_today === 1 ? '' : 's'} today (about 1.5 min each)</div></div>
   <div class="card"><div class="lbl">Reviews due</div><div class="big">${t.reviews_due}</div><button class="btn sm" style="margin-top:8px" data-act="go" data-v="reviews">Open reviews</button></div>
   <div class="card"><div class="lbl">Diagnostic</div><div class="big">${t.diagnostic === 'done' ? 'Done' : t.diagnostic ? 'In progress' : 'Not started'}</div><button class="btn sm" style="margin-top:8px" data-act="go" data-v="diagnostic">${t.diagnostic === 'in_progress' ? 'Resume' : t.diagnostic ? 'See results' : 'Start'}</button></div></div>
  <div class="card"><div class="lbl" style="margin-bottom:10px">Mastery by competency (latest 20 answers, last 8 weighted 70%)</div>
   ${Object.entries(t.mastery).map(([c, m]) => `<div class="row" style="margin:8px 0"><span style="width:220px">${esc(compName(c))}</span><div class="meter" style="flex:1"><i style="width:${(m || 0) * 100}%"></i></div><span class="kbd" style="width:52px;text-align:right">${pct(m)}</span></div>`).join('')}</div></div>`;
};

V.diagnostic = async () => {
  if (!L()) return top('Diagnostic agent', 'Adaptive diagnostic') + needLearner();
  const d = await api(`/learners/${L().id}/diagnostic`);
  if (!d.competencies) return top('Diagnostic agent', 'Adaptive diagnostic') + `<div class="card stack"><p style="margin:0">The diagnostic starts at the L2/L3 boundary. It always asks about the competency it knows least about, picks the question closest to your current estimate, and stops a competency once its uncertainty is low enough: 10 to 20 questions in total. You can leave and resume at any time.</p><div><button class="btn pri" data-act="diagStart">Start the diagnostic</button></div></div>`;
  const cards = `<div class="grid g5">${Object.entries(d.competencies).map(([c, s]) => `<div class="compcard ${d.current_item && d.current_item.comp === c ? 'cur' : ''}"><b>${esc(compShort(c))}</b><div class="s">${s.n ? `${s.done ? 'done' : 'exploring'} · ${s.n} item${s.n > 1 ? 's' : ''}` : 'to explore'}</div><div class="s">θ ${s.theta.toFixed(2)} · SE ${s.se == null ? '∞' : s.se.toFixed(2)}</div></div>`).join('')}</div>`;
  if (d.done) return top('Diagnostic agent', 'Diagnostic results') + `<div class="stack">${cards}<div class="card"><table><thead><tr><th>Competency</th><th class="num">Ability θ</th><th class="num">SE</th><th>Estimated level</th><th class="num">Items</th></tr></thead><tbody>${Object.entries(d.competencies).map(([c, s]) => `<tr><td>${esc(compName(c))}</td><td class="num">${s.theta.toFixed(2)}</td><td class="num">${s.se == null ? '–' : s.se.toFixed(2)}</td><td>${esc(ui.meta.levels[s.level])}</td><td class="num">${s.n}</td></tr>`).join('')}</tbody></table><p class="small muted">Internal readiness indicators for planning, not grades.</p><div class="row"><button class="btn pri" data-act="go" data-v="today">See my session</button><button class="btn ghost" data-act="diagStart">Retake the diagnostic</button></div></div></div>`;
  const it = d.current_item;
  return top('Diagnostic agent', 'Adaptive diagnostic') + `<div class="stack"><div class="card row" style="justify-content:space-between"><button class="btn sm ghost" data-act="go" data-v="today">← Leave and resume later</button><span class="small muted">Saved after every answer</span></div>${cards}
  <div class="card"><span class="chip teal">Chosen by the Diagnostic agent: ${esc(compShort(it.comp))} has the largest uncertainty</span><div style="margin-top:12px">${itemBody(it, { sel: ui.sel, num: ui.num })}</div><div class="row" style="margin-top:12px"><button class="btn pri" data-act="diagAnswer">Submit and continue</button></div></div></div>`;
};

let SECTIONS = null;
V.academy = async () => {
  SECTIONS = SECTIONS || await api('/sections');
  const states = L() ? Object.fromEntries((await api(`/learners/${L().id}/path`)).map(p => [p.section, p])) : {};
  const sel = SECTIONS.find(s => s.id === ui.acadSec), lv = ui.acadLvl;
  const list = Object.keys(ui.meta.competencies).map(c => `<div class="lbl" style="margin:10px 4px 4px">${esc(compName(c))}</div>` + SECTIONS.filter(s => s.comp === c && (!lv || s.level === lv)).map(s => { const st = states[s.id]; return `<button class="li ${sel && sel.id === s.id ? 'on' : ''}" data-act="sec" data-id="${s.id}"><span class="n">L${s.level}</span><span><span class="t">${esc(s.title)}</span><br><span class="s">${esc(s.course)}${st ? ` · <span class="state-${st.key}">${esc(st.label)}</span>` : ''}</span></span></button>`; }).join('')).join('');
  const reader = sel ? `<div class="card stack"><div class="row"><span class="chip teal">${esc(sel.id)}</span><span class="chip">${esc(ui.meta.levels[sel.level])}</span><span class="chip">${esc(compName(sel.comp))}</span></div><h2>${esc(sel.title)}</h2><p class="muted" style="margin:0"><b>Objective:</b> ${esc(sel.objective)}</p><p style="margin:0">${esc(sel.body)}</p><div class="output"><div class="lbl">Example</div><span class="mono">${esc(sel.example)}</span></div>
    ${sel.misconceptions.length ? `<div><div class="lbl">Misconceptions this section repairs</div><div class="row" style="margin-top:6px">${sel.misconceptions.map(m => `<span class="chip warn">${esc(m.label)}</span>`).join('')}</div></div>` : ''}
    <div class="row"><button class="btn pri" data-act="practiceSec" data-id="${sel.id}">Practise this section</button><button class="btn" data-act="practiceSec" data-id="${sel.id}" data-transfer="1">Transfer question</button></div></div>`
    : `<div class="empty">Pick a section. The Academy is always fully open: recommendations never lock content.</div>`;
  return top('Academy', 'Course library') + `<div class="card row" style="margin-bottom:14px"><span class="lbl">Level</span>${[0, 1, 2, 3, 4].map(l => `<button class="btn sm ${lv === l ? 'pri' : ''}" data-act="acadLvl" data-l="${l}">${l ? 'L' + l : 'All'}</button>`).join('')}<span class="small muted" style="margin-left:auto">${SECTIONS.length} sections</span></div><div class="split"><div class="card"><div class="list" style="max-height:640px">${list}</div></div>${reader}</div>`;
};

V.training = async () => {
  if (!L()) return top('Training', 'Practice with exact remediation') + needLearner();
  const q = new URLSearchParams({ role: 'practice' }); if (ui.comp !== 'all') q.set('comp', ui.comp); if (ui.level) q.set('level', ui.level);
  const [pool, path] = await Promise.all([api('/items?' + q), api(`/learners/${L().id}/path`)]);
  const states = Object.fromEntries(path.map(p => [p.section, p]));
  if (!ui.item) { ui.item = pool[0] && pool[0].id; ui.itemData = pool[0] || null; }
  if (ui.item && (!ui.itemData || ui.itemData.id !== ui.item)) ui.itemData = await api('/items/' + ui.item);
  const it = ui.itemData;
  const filters = `<div class="card stack" style="gap:10px"><div class="row"><span class="lbl" style="width:100px">Competency</span>${['all', ...Object.keys(ui.meta.competencies)].map(c => `<button class="btn sm ${ui.comp === c ? 'pri' : ''}" data-act="fComp" data-c="${c}">${c === 'all' ? 'All' : esc(compShort(c))}</button>`).join('')}</div><div class="row"><span class="lbl" style="width:100px">Level</span>${[0, 1, 2, 3, 4].map(l => `<button class="btn sm ${ui.level === l ? 'pri' : ''}" data-act="fLvl" data-l="${l}">${l ? 'L' + l : 'All'}</button>`).join('')}</div></div>`;
  const list = pool.map((i, n) => { const st = states[i.section]; return `<button class="li ${it && i.id === it.id ? 'on' : ''}" data-act="item" data-id="${i.id}"><span class="n">${String(n + 1).padStart(2, '0')}</span><span><span class="t">${esc(i.section_title)}</span><br><span class="s">${esc(i.id)} · L${i.level} · <span class="state-${st.key}">${esc(st.label)}</span></span></span></button>`; }).join('');
  let card = '<div class="empty">No items match these filters.</div>';
  if (it) {
    const r = ui.result;
    card = `<div class="card">${ui.ctx === 'review' ? '<span class="chip acc" style="margin-bottom:8px">Review session</span>' : ''}${itemBody(it, { sel: ui.sel, num: ui.num, result: r })}`;
    if (!r) card += `<div class="row" style="margin-top:12px"><button class="btn pri" data-act="submit">Check my answer</button>${it.has_hint ? (ui.hint ? `<span class="notice">${esc(ui.hint)}</span>` : '<button class="btn ghost" data-act="hint">Show a hint (recorded as hinted)</button>') : ''}</div>`;
    else card += feedback(it, r);
    card += '</div>';
  }
  return top('Training', 'Practice with exact remediation') + `<div class="stack">${filters}<div class="split"><div class="card"><div class="lbl" style="margin-bottom:6px">Choose an item</div><div class="list">${list}</div></div>${card}</div></div>`;
};
function feedback(it, r) {
  const st = r.profile.state;
  if (r.ok) return `<div class="notice" style="margin-top:12px;background:color-mix(in srgb,var(--good) 12%,var(--card));border-color:var(--good)"><b>Correct${it.role === 'transfer' ? ': transfer proven in a new context' : ''}.</b> ${esc(r.review.section)} next review in ${r.review.in_days} day(s). Section state: <b>${esc(st.label)}</b>.<div style="margin-top:6px">${chainHtml(r.agents)}</div></div>
    <div class="row" style="margin-top:12px">${it.role === 'practice' && r.transfer_item ? `<button class="btn acc" data-act="transfer" data-id="${r.transfer_item}">Prove it in a new context →</button>` : ''}<button class="btn pri" data-act="next">Next activity →</button></div>`;
  const rem = r.remediation;
  return `<div class="loop"><div class="head"><span class="ia">AI</span><div><b>Multi-agent loop triggered</b>${chainHtml(r.agents)}</div></div>
   <div style="margin-top:10px">${r.misconception ? `Your answer matches a known misconception: <b>${esc(r.misconception.label)}</b>.` : 'This answer is not linked to a catalogued misconception, so the item\'s own section is used.'} ${esc(rem.objective)}.</div>
   <div class="ex">${esc(rem.example)}</div>
   <div class="sec"><b>L${rem.level} · ${esc(rem.title)}</b><div class="small muted">${esc(rem.target)}${r.misconception ? ' · ' + esc(r.misconception.id) : ''}</div></div>
   <div class="steps"><div class="step"><b>1. Remediation</b>Reread the exact section and its example.</div><div class="step"><b>2. Transfer</b>Same idea, new context, no hint.</div><div class="step"><b>3. Review</b>${fmtDay(r.review.due)} (SM-2 reset to 1 day)</div></div>
   <div class="row" style="margin-top:12px"><button class="btn" data-act="openSec" data-id="${rem.target}">Open the exact section →</button>${rem.transfer_item ? `<button class="btn acc" data-act="transfer" data-id="${rem.transfer_item}">Do the transfer question →</button>` : ''}</div></div>
   <div class="row" style="margin-top:12px"><button class="btn ghost" data-act="retry">← Try again</button><button class="btn pri" data-act="next">Next activity →</button></div>`;
}

let TASKS = null;
V.explain = async () => {
  if (!L()) return top('Evaluator agent', 'Code explanations') + needLearner();
  TASKS = TASKS || await api('/tasks');
  const t = TASKS.find(x => x.id === ui.task) || TASKS[0];
  const hist = await api(`/learners/${L().id}/explanations/${t.id}`);
  const draft = ui.draft[t.id] != null ? ui.draft[t.id] : (hist.length ? hist.at(-1).text : '');
  const wc = (draft.match(/\S+/g) || []).length, sc = hist.map(h => h.score), r = ui.eres && ui.eres.task === t.id ? ui.eres : null;
  const list = TASKS.map((x, n) => `<button class="li ${x.id === t.id ? 'on' : ''}" data-act="task" data-id="${x.id}"><span class="n">${String(n + 1).padStart(2, '0')}</span><span><span class="t">L${x.level} · ${esc(x.title)}</span><br><span class="s">${esc(compShort(x.comp))}</span></span></button>`).join('');
  const stat = `<div class="card stats"><div><div class="lbl">Last score</div><div class="big">${sc.length ? sc.at(-1) : '–'}</div></div><div><div class="lbl">Best</div><div class="big">${sc.length ? Math.max(...sc) : '–'}</div></div><div><div class="lbl">Average</div><div class="big">${sc.length ? Math.round(sc.reduce((a, b) => a + b, 0) / sc.length) : '–'}</div></div><div><div class="lbl">Attempts</div><div class="big">${sc.length}</div></div><div><div class="lbl">History</div><div class="spark">${sc.slice(-10).map(v => `<i style="height:${Math.max(6, v)}%"></i>`).join('')}</div></div></div>`;
  let res = '';
  if (r) res = `<div class="card stack" style="margin-top:14px"><div class="row" style="justify-content:space-between"><h3>Indicative score ${r.score}/100</h3>${r.previous != null ? `<span class="chip ${r.score > r.previous ? 'good' : r.score < r.previous ? 'bad' : ''}">${r.score > r.previous ? '+' : ''}${r.score - r.previous} vs last attempt</span>` : ''}</div>
    <table><thead><tr><th>Rubric line</th><th class="num">Points</th><th>Course</th></tr></thead><tbody>
    ${r.elements.map(e => `<tr><td>${e.hit ? '✓' : '✗'} ${esc(e.label)}</td><td class="num">${e.hit ? Math.round(60 / r.elements.length) : 0}</td><td>${e.hit ? '' : `<button class="btn sm ghost" data-act="openSec" data-id="${e.section}">${esc(e.section)}</button>`}</td></tr>`).join('')}
    <tr><td>${r.lenPts === 20 ? '✓' : '✗'} Length 25–90 words (you wrote ${r.words})</td><td class="num">${r.lenPts}</td><td></td></tr>
    <tr><td>${r.misFound.length ? '✗' : '✓'} No misconception phrases ${r.misFound.map(m => `<span class="chip bad">${esc(m)}</span>`).join(' ')}</td><td class="num">${r.misPts}</td><td></td></tr></tbody></table>
    <div>${chainHtml(r.agents)}</div><p class="small muted" style="margin:0">Explainable heuristic: every point links to a visible rule. It is formative feedback, not a grade, and needs calibration against human raters.</p></div>`;
  return top('Evaluator agent', 'Code explanations') + `<div class="stack">${stat}<div class="split"><div class="card"><div class="lbl" style="margin-bottom:6px">Choose a task</div><div class="list">${list}</div></div>
  <div><div class="card stack"><div class="row"><span class="chip teal">${t.id} · L${t.level}</span><span class="chip">${esc(compName(t.comp))}</span></div><h2>${esc(t.title)}</h2><div class="output mono">${esc(t.output)}</div><p style="margin:0">${esc(t.prompt)}</p>
  <div><div class="row" style="justify-content:space-between"><label class="lbl" for="itext">Your explanation</label><span class="small" id="wc" style="color:${wc && (wc < 25 || wc > 90) ? 'var(--bad)' : ''}">${wc} / 25–90 words</span></div><textarea id="itext" placeholder="Write for the audience named above.">${esc(draft)}</textarea></div>
  <div class="row"><button class="btn pri" data-act="esubmit">Submit for feedback</button></div></div>${res}</div></div></div>`;
};

V.tutor = async () => {
  const pref = ui.tpref || (L() ? L().target_level : 2), r = ui.tres;
  let out = '';
  if (r) {
    if (r.abstain) out = `<div class="card stack"><div class="row" style="justify-content:space-between"><b>Extractive tutor</b><span class="chip bad">No reliable section found</span></div><p style="margin:0">No section in the course library covers this question well enough. I won't invent a source. Try rephrasing with a data science term, or browse the Academy.</p><div>${chainHtml(r.agents)}</div></div>`;
    else { const a = r.answer; out = `<div class="card stack"><div class="row" style="justify-content:space-between"><b>Extractive tutor (BM25 over every section)</b><span>Answer level: <b>L${a.level}</b> · confidence ${pct(r.confidence)}</span></div>
      ${a.level_differs ? `<div class="notice">L${pref} was your preferred level, but the most relevant section is at L${a.level}. Relevance always outranks level.</div>` : ''}
      <p style="margin:0"><b>${esc(a.title)}.</b> ${esc(a.body)}</p><div class="output mono">${esc(a.example)}</div>
      ${a.check_item ? `<div class="notice"><b>Check your understanding</b> with item ${esc(a.check_item)}. <button class="btn sm" data-act="openItem" data-id="${a.check_item}">Answer it →</button></div>` : ''}
      <div class="grid g3">${r.results.map(x => `<div class="compcard"><b>L${x.level} · ${esc(x.title)}</b><div class="s">${esc(x.section)} · score ${x.score}</div><button class="btn sm ghost" style="margin-top:6px" data-act="openSec" data-id="${x.section}">Open →</button></div>`).join('')}</div><div>${chainHtml(r.agents)}</div></div>`; }
    const l = ui.llm, provider = ui.health.llm_provider;
    out += `<div class="card stack"><div class="row" style="justify-content:space-between"><b>Optional generative mode · grounded in the retrieved sections</b>${l ? '' : `<button class="btn" data-act="askLLM" ${ui.busy ? 'disabled' : ''}>${ui.busy ? 'Asking…' : 'Compare with the LLM'}</button>`}</div>
      <p class="small muted" style="margin:0">Provider: <b>${esc(provider)}</b>${provider === 'mock' ? ' (offline stand-in that quotes the retrieved section; set a real provider in config.json)' : ''}. Sent: the question and the retrieved course text. Never sent: your name, profile or history.</p>
      ${l ? (l.error ? `<div class="notice">${esc(l.error)}</div>` : `<div class="output" style="white-space:pre-wrap">${esc(l.answer)}</div><div class="row">${l.cited.length ? l.cited.map(c => `<span class="chip ${l.outside.includes(c) ? 'bad' : 'good'}">${esc(c)} · ${l.outside.includes(c) ? 'not retrieved' : 'verified'}</span>`).join('') : `<span class="chip ${l.abstained ? 'good' : 'warn'}">${l.abstained ? 'Declined: not covered' : 'No section cited'}</span>`}</div><div>${chainHtml(l.agents)}</div>
       ${l.pref ? `<span class="chip good">Preference "${esc(l.pref)}" logged for the comparison study</span>` : `<div class="row"><span class="lbl">Which answer helped more?</span><button class="btn sm" data-act="pref" data-v="extractive">Extractive</button><button class="btn sm" data-act="pref" data-v="llm">LLM</button><button class="btn sm" data-act="pref" data-v="equal">About the same</button></div>`}`) : ''}</div>`;
  }
  return top('Tutor agent', 'Ask the course library') + `<div class="stack"><div class="card stack"><p class="muted" style="margin:0">The search covers L1 to L4. Your level is only a preference: the tutor shows the real level of the section it used.</p>
  <form class="row" id="tform"><select id="tpref" style="max-width:150px" aria-label="Preferred level">${[1, 2, 3, 4].map(l => `<option value="${l}" ${l === pref ? 'selected' : ''}>L${l} preferred</option>`).join('')}</select><input id="tq" style="flex:1;min-width:220px" placeholder="e.g. Why does my merge return more rows than expected?" value="${esc(ui.tq)}" aria-label="Your question"><button class="btn pri">Ask the tutor</button></form>
  <div class="row small"><span class="muted">Try:</span>${['How do I handle NaN values in pandas?', 'Is accuracy enough for rare fraud?', 'How do I repair a rocket engine?'].map(q => `<button class="btn sm ghost" data-act="tryQ" data-q="${esc(q)}">${esc(q)}</button>`).join('')}</div></div>${out}</div>`;
};

V.reviews = async () => {
  if (!L()) return top('Planner agent · SM-2', 'Reviews') + needLearner();
  const r = await api(`/learners/${L().id}/reviews`);
  return top('Planner agent · SM-2', 'Reviews') + `<div class="grid g2"><div class="card"><div class="lbl">To do now</div><h2 style="margin:4px 0 12px">Reviews due (${r.due.length})</h2>
  ${r.due.length ? r.due.map(x => `<div class="compcard" style="margin-bottom:10px"><div class="row" style="justify-content:space-between"><div><b>${esc(x.title)}</b><div class="s">${esc(x.section)} · repetition ${x.reps} · ease ${x.ef.toFixed(2)} · due ${fmtDay(x.due)}</div></div><button class="btn sm" data-act="reviewOpen" data-id="${x.section}">Open activity</button></div>
   <div class="grid g3" style="margin-top:8px"><button class="btn sm" data-act="rate" data-id="${x.section}" data-q="3">Hard</button><button class="btn sm" data-act="rate" data-id="${x.section}" data-q="4">Good</button><button class="btn sm" data-act="rate" data-id="${x.section}" data-q="5">Easy</button></div></div>`).join('') : '<div class="empty">Nothing due. A wrong answer schedules its section for tomorrow; correct answers push reviews further out.</div>'}</div>
  <div class="card"><div class="lbl">Coming up</div><table><thead><tr><th>Section</th><th class="num">Due</th><th class="num">Interval</th></tr></thead><tbody>${r.upcoming.map(x => `<tr><td>${esc(x.title)}<div class="small muted">${esc(x.section)}</div></td><td class="num">${fmtDay(x.due)}</td><td class="num">${x.interval} d</td></tr>`).join('') || '<tr><td colspan="3" class="muted">No reviews scheduled yet.</td></tr>'}</tbody></table></div></div>`;
};

V.path = async () => {
  if (!L()) return top('Profile agent', 'My path') + needLearner();
  const path = await api(`/learners/${L().id}/path`), ck = b => b ? '<span class="state-ready">✓</span>' : '<span class="muted">·</span>';
  return top('Profile agent', 'My path') + `<div class="stack"><div class="card small muted">Ready = mastery of 80% or more, 2 distinct items correct, one success without a hint and one transfer success. Rereading a section is not enough.</div>
  ${Object.keys(ui.meta.competencies).map(c => `<div class="card"><h3 style="margin-bottom:8px">${esc(compName(c))}</h3><table><thead><tr><th>Section</th><th>State</th><th class="num">Mastery</th><th class="num">≥80%</th><th class="num">2 items</th><th class="num">No hint</th><th class="num">Transfer</th><th class="num">Review</th></tr></thead><tbody>
  ${path.filter(p => p.comp === c).map(p => { const k = p.checks || {}; return `<tr><td><button class="btn sm ghost" data-act="openSec" data-id="${p.section}" style="white-space:normal;text-align:left">L${p.level} · ${esc(p.title)}</button></td><td class="state-${p.key}"><b>${esc(p.label)}</b></td><td class="num">${pct(p.m)}</td><td class="num">${ck(k.score)}</td><td class="num">${ck(k.distinct)}</td><td class="num">${ck(k.hintFree)}</td><td class="num">${ck(k.transfer)}</td><td class="num">${p.review_due ? fmtDay(p.review_due) : '–'}</td></tr>`; }).join('')}</tbody></table></div>`).join('')}</div>`;
};

V.analytics = async () => {
  if (!L()) return top('Analytics', 'Progress from your evidence') + needLearner();
  const a = await api(`/learners/${L().id}/analytics`); ui.analytics = a;
  return top('Analytics', 'Progress from your evidence') + `<div class="stack"><div class="grid g4"><div class="card"><div class="lbl">Answers</div><div class="big">${a.answers}</div></div><div class="card"><div class="lbl">Accuracy</div><div class="big">${pct(a.accuracy)}</div></div><div class="card"><div class="lbl">Active days (28)</div><div class="big">${a.active_days_28}</div></div><div class="card"><div class="lbl">Code explanations</div><div class="big">${a.explanations}</div></div></div>
  <div class="grid g2"><div class="card"><div class="lbl" style="margin-bottom:8px">Rolling accuracy (last 10 answers), past 28 days</div><div class="fig"><svg id="accsvg" role="img" aria-label="Rolling accuracy over the past 28 days"></svg></div></div>
  <div class="card"><div class="lbl" style="margin-bottom:8px">Activity · 28 days</div><div class="cal">${a.calendar.map(c => `<i data-v="${c.answers ? Math.min(3, Math.ceil(c.answers / 2)) : 0}" title="${fmtDay(c.day)}: ${c.answers} answers"></i>`).join('')}</div><div class="small muted" style="margin-top:8px">Darker = more answers that day.</div></div></div>
  <div class="grid g2"><div class="card"><div class="lbl" style="margin-bottom:8px">Mastery by competency</div>${Object.entries(a.mastery).map(([c, m]) => `<div style="margin:10px 0"><div class="row" style="justify-content:space-between"><span>${esc(compName(c))}</span><span class="kbd">${pct(m)} · ${a.comp_answers[c] || 0} answers</span></div><div class="meter"><i style="width:${(m || 0) * 100}%"></i></div></div>`).join('')}</div>
  <div class="card"><div class="lbl" style="margin-bottom:8px">Most frequent misconceptions</div>${a.misconceptions.length ? `<table><tbody>${a.misconceptions.map(m => `<tr><td>${esc(m.label)}<div class="small muted">${esc(m.id)}</div></td><td class="num">${m.count}×</td><td><button class="btn sm ghost" data-act="openSec" data-id="${m.section}">Section →</button></td></tr>`).join('')}</tbody></table>` : '<div class="empty">No misconceptions recorded yet.</div>'}</div></div></div>`;
};
function drawAcc() {
  const s = document.getElementById('accsvg'), a = ui.analytics; if (!s || !a) return;
  const W = s.clientWidth, H = s.clientHeight, Lm = 38, R = 10, T = 10, B = 24, d0 = a.today - 27;
  const X = x => Lm + (x - d0) / 27 * (W - Lm - R), Y = v => T + (1 - v) * (H - T - B);
  let g = [0, 0.5, 1].map(v => `<line x1="${Lm}" x2="${W - R}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--line)"/><text x="${Lm - 6}" y="${Y(v) + 4}" text-anchor="end" font-size="11" fill="var(--muted)">${v * 100}%</text>`).join('');
  g += `<text x="${Lm}" y="${H - 6}" font-size="11" fill="var(--muted)">${fmtDay(d0)}</text><text x="${W - R}" y="${H - 6}" font-size="11" text-anchor="end" fill="var(--muted)">today</text>`;
  const pts = a.rolling_accuracy;
  if (pts.length > 1) g += `<polyline fill="none" stroke="var(--teal)" stroke-width="2.5" points="${pts.map(p => X(p.day) + ',' + Y(p.accuracy)).join(' ')}"/>`;
  g += pts.map(p => `<circle cx="${X(p.day)}" cy="${Y(p.accuracy)}" r="3.5" fill="var(--accent)"/>`).join('');
  if (!pts.length) g += `<text x="${W / 2}" y="${H / 2}" text-anchor="middle" fill="var(--muted)" font-size="13">No answers in the past 28 days</text>`;
  s.innerHTML = g;
}

V.agents = async () => {
  const [agents, events] = await Promise.all([api('/agents' + (L() ? '?learner=' + L().id : '')), L() ? api(`/learners/${L().id}/events?limit=25`) : []]);
  return top('Agents Center', 'Eight specialised agents, one orchestrator') + `<div class="stack"><div class="card small muted">An agent is a module with one job; the orchestrator decides which agents act on each event, in which order, and logs every decision. All pedagogical decisions use transparent rules; the optional LLM only writes explanations and never changes a score.</div>
  <div class="grid g4">${agents.map(a => `<div class="agent"><span class="impl">${esc(a.implementation)}</span><h3 style="margin-top:2px">${esc(a.title)}</h3><p class="small muted" style="margin:6px 0">${esc(a.role)}</p><div class="tags">${a.tags.map(t => `<span class="chip">${esc(t)}</span>`).join('')}</div><b>${a.interventions}</b> <span class="small muted">decision(s)${L() ? ' for this learner' : ''}</span></div>`).join('')}</div>
  <div class="card"><div class="lbl" style="margin-bottom:6px">Orchestrator log (most recent first)</div>${events.length ? `<table><thead><tr><th>When</th><th>Event</th><th>Agents and decisions</th></tr></thead><tbody>${events.map(e => `<tr><td class="num small">${fmtDay(e.day)}</td><td>${esc(e.trigger)}</td><td><div class="small"><b>${esc(e.chain)}</b></div><ul class="steps-log">${e.steps.map(s => `<li><b>${esc(s.agent)}</b>: ${esc(s.summary)}</li>`).join('')}</ul></td></tr>`).join('')}</tbody></table>` : '<div class="empty">No events yet for this learner.</div>'}</div></div>`;
};

V.peers = async () => {
  if (!L()) return top('Collaborative agent', 'Peer help') + needLearner();
  const [groups, reqs] = await Promise.all([api('/groups?learner=' + L().id), api(`/learners/${L().id}/help`)]);
  const mine = groups.filter(g => g.member);
  return top('Collaborative agent', 'Peer help') + `<div class="stack"><div class="card small muted">Ask a group member who is strong in a competency for help. Nothing is shared until they accept, and then only the competency, the duration and the task you describe; never your answers or scores.</div>
  <div class="grid g2"><div class="card stack"><h3>Ask for help</h3>${mine.some(g => g.members.find(m => m.id === L().id).consent) ? `<form class="stack" id="hform"><label><span class="lbl">Competency</span><select id="hcomp">${Object.keys(ui.meta.competencies).map(c => `<option value="${c}">${esc(compName(c))}</option>`).join('')}</select></label><label><span class="lbl">Minutes</span><input id="hmin" type="number" min="5" max="60" value="15"></label><label><span class="lbl">What you are stuck on (shared only if they accept)</span><input id="htask" maxlength="200" placeholder="e.g. precision versus recall"></label><button class="btn pri">Find a helper</button></form>` : '<div class="empty">Join a group and give consent to peer help first (right).</div>'}</div>
  <div class="card stack"><h3>Groups</h3>${groups.map(g => { const me = g.members.find(m => m.id === L().id); return `<div class="compcard"><div class="row" style="justify-content:space-between"><div><b>${esc(g.name)}</b><div class="s">${g.members.length} member(s)${me ? (me.consent ? ' · you consented to peer help' : ' · no consent yet') : ''}</div></div>${me && me.consent ? '<span class="chip good">Member</span>' : `<button class="btn sm" data-act="join" data-id="${g.id}">Join and consent</button>`}</div></div>`; }).join('') || '<div class="empty">No groups yet.</div>'}
   <form class="row" id="gform"><input id="gname" placeholder="New group name" maxlength="60" style="flex:1"><button class="btn">Create</button></form></div></div>
  <div class="card"><h3 style="margin-bottom:8px">Requests</h3>${reqs.length ? `<table><thead><tr><th>Direction</th><th>With</th><th>Competency</th><th>Task</th><th>Status</th><th></th></tr></thead><tbody>${reqs.map(r => `<tr><td>${r.direction}</td><td>${esc(r.direction === 'incoming' ? r.requester_name : r.helper_name)}</td><td>${esc(r.comp_name)}</td><td>${r.status === 'accepted' || r.direction === 'outgoing' ? esc(r.task || '–') : '<span class="muted small">shared after you accept</span>'}</td><td><span class="chip ${r.status === 'accepted' ? 'good' : r.status === 'declined' ? 'bad' : 'warn'}">${r.status}</span></td><td>${r.direction === 'incoming' && r.status === 'pending' ? `<button class="btn sm pri" data-act="helpAnswer" data-id="${r.id}" data-a="1">Accept</button> <button class="btn sm ghost" data-act="helpAnswer" data-id="${r.id}" data-a="0">Decline</button>` : ''}</td></tr>`).join('')}</tbody></table>` : '<div class="empty">No requests yet.</div>'}</div></div>`;
};

V.evaluation = async () => {
  if (!L()) return top('Evaluation protocol', 'Study') + needLearner();
  if (ui.run) {
    const R = ui.run, it = R.items[R.i];
    return top('Evaluation protocol', `${R.label}: item ${R.i + 1} of ${R.items.length}`) + `<div class="card">${itemBody(it, { sel: ui.sel, num: ui.num })}<p class="small muted">No feedback during tests. Only your score is stored.</p><div class="row"><button class="btn pri" data-act="testNext">${R.i + 1 < R.items.length ? 'Next item' : 'Finish'}</button><button class="btn ghost" data-act="testQuit">Leave (this test is not saved)</button></div></div>`;
  }
  const s = await api(`/learners/${L().id}/study`);
  if (!s.consented) return top('Evaluation protocol', 'Take part in the study') + `<div class="card stack"><p style="margin:0">The study compares an adaptive path with a fixed path: consent, anonymous code, random assignment, pretest, use of the app, post-test, retention test at least 7 days later, the 10-item System Usability Scale and an overall satisfaction rating.</p><p class="small muted" style="margin:0">Only aggregates are exported: scores, counts and the SUS score. Your answers, texts and errors are never exported.</p><label class="check"><input type="checkbox" id="consent"> I agree to take part and understand I can stop at any time.</label><div><button class="btn pri" data-act="consent">Give consent and get my anonymous code</button></div></div>`;
  const sc = s.scores, today = ui.health.today;
  const rows = [['pre', 'Pretest (form A)', !sc.pre], ['post', 'Post-test (form B, parallel items)', sc.pre && !sc.post], ['ret', 'Retention (form A, 7+ days after the post-test)', sc.post && !sc.ret]];
  const exp = await api(`/learners/${L().id}/export`);
  return top('Evaluation protocol', 'Study dashboard') + `<div class="stack"><div class="grid g3"><div class="card"><div class="lbl">Anonymous code</div><div class="big mono" style="font-size:24px">${esc(s.code)}</div></div><div class="card"><div class="lbl">Randomised arm</div><div class="big">${esc(s.arm)}</div></div><div class="card"><div class="lbl">Gain (post − pre)</div><div class="big">${sc.pre && sc.post ? (sc.post.score - sc.pre.score > 0 ? '+' : '') + (sc.post.score - sc.pre.score) : '–'}</div></div></div>
  <div class="card"><table><thead><tr><th>Step</th><th class="num">Score</th><th class="num">Date</th><th></th></tr></thead><tbody>${rows.map(([k, label, open]) => `<tr><td>${label}</td><td class="num">${sc[k] ? sc[k].score + '/10' : '–'}</td><td class="num">${sc[k] ? fmtDay(sc[k].day) : '–'}</td><td>${open ? (k === 'ret' && sc.post && ui.health.today - sc.post.day < 7 ? `<span class="small muted">From ${fmtDay(sc.post.day + 7)}</span>` : `<button class="btn sm pri" data-act="testStart" data-k="${k}">Start</button>`) : ''}</td></tr>`).join('')}</tbody></table></div>
  <div class="card stack"><h3>System Usability Scale ${sc.sus ? '· ' + sc.sus.score + '/100' : ''}</h3>${sc.sus ? `<p class="small muted" style="margin:0">Thank you. Satisfaction: ${sc.satisfaction ? sc.satisfaction.score : '–'}/5.</p>` : ui.meta.sus_questions.map((q, i) => `<div><div class="small">${i + 1}. ${esc(q)}</div><div class="row" style="margin-top:4px">${[1, 2, 3, 4, 5].map(v => `<button class="btn sm ${ui.sus[i] === v ? 'pri' : ''}" data-act="sus" data-i="${i}" data-v="${v}">${v}</button>`).join('')}<span class="small muted">1 = strongly disagree · 5 = strongly agree</span></div></div>`).join('') + `<div><div class="small">Overall satisfaction</div><div class="row" style="margin-top:4px">${[1, 2, 3, 4, 5].map(v => `<button class="btn sm ${ui.sus.sat === v ? 'pri' : ''}" data-act="sus" data-i="sat" data-v="${v}">${v}</button>`).join('')}</div></div><div><button class="btn pri" data-act="susSave">Save questionnaire</button></div>`}</div>
  <div class="card stack"><div class="row" style="justify-content:space-between"><h3>Aggregated export</h3><button class="btn sm" data-act="copyExport">Copy JSON</button></div><pre class="code" id="expjson">${esc(JSON.stringify(exp, null, 2))}</pre></div></div>`;
};

V.account = async () => {
  const learners = await api('/learners');
  return top('Account', 'Learners') + `<div class="grid g2"><div class="card stack"><h3>Learners on this server</h3>${learners.map(q => `<div class="compcard row" style="justify-content:space-between"><div><b>${esc(q.name)}</b><div class="s">${esc(q.course)} · target L${q.target_level}${q.demo ? ' · synthetic demo data' : ''}</div></div>${L() && q.id === L().id ? '<span class="chip good">Active</span>' : `<button class="btn sm" data-act="switch" data-id="${q.id}">Switch</button>`}</div>`).join('') || '<div class="empty">No learners yet: create one.</div>'}
   ${ui.health.demo ? '<div class="notice">Demo mode: everything here is synthetic. <button class="btn sm" data-act="resetAsk" style="margin-left:6px">Reset the demo</button></div>' : ''}</div>
  <form class="card stack" id="pform"><h3>Create a learner</h3><label><span class="lbl">Name or nickname</span><input id="pname" required maxlength="40"></label><label><span class="lbl">Course</span><select id="pcourse"><option>Intro data science (Python)</option><option>Data wrangling with pandas</option><option>Machine learning foundations</option></select></label><label><span class="lbl">Target level</span><select id="ptarget">${[1, 2, 3, 4].map(l => `<option value="${l}" ${l === 2 ? 'selected' : ''}>${esc(ui.meta.levels[l])}</option>`).join('')}</select></label><label><span class="lbl">Minutes per day</span><input id="pmin" type="number" min="5" max="120" value="20"></label><button class="btn pri">Create and switch</button></form></div>`;
};

// ---------------- render
async function render() {
  const token = ++renderToken, main = document.getElementById('main');
  document.getElementById('nav').innerHTML = VIEWS.map(([k, n]) => `<a href="#${k}" class="${ui.view === k ? 'on' : ''}"><span class="dot"></span>${n}</a>`).join('');
  document.getElementById('who').innerHTML = L() ? `<b>${esc(L().name)}</b><br>${esc(L().course)}` : 'No learner selected';
  document.getElementById('demobar').innerHTML = ui.health && ui.health.demo ? '<div class="demo-bar">DEMO · synthetic data · nothing here comes from real learners</div>' : '';
  main.classList.add('loading');
  try {
    const html = await (V[ui.view] || V.today)();
    if (token !== renderToken) return;
    main.innerHTML = html;
  } catch (e) { if (token === renderToken) main.innerHTML = `<div class="notice">Could not load this screen: ${esc(e.message)}</div>`; }
  main.classList.remove('loading');
  document.getElementById('layer').innerHTML = ui.dlg ? `<div class="dialog" role="dialog" aria-modal="true"><div class="card stack"><h3>${esc(ui.dlg.title)}</h3><p style="margin:0">${esc(ui.dlg.text)}</p><div class="row"><button class="btn pri" data-act="dlgYes">${esc(ui.dlg.yes)}</button><button class="btn" data-act="dlgNo">Cancel</button></div></div></div>` : '';
  if (ui.view === 'analytics') drawAcc();
}
async function refreshLearner() { if (L()) { try { ui.learner = await api('/learners/' + L().id); } catch (e) { ui.learner = null; store('datapass.learner', null); } } }
async function ask() {
  ui.tres = null; ui.llm = null;
  ui.tres = await post('/tutor', { question: ui.tq, pref_level: ui.tpref || (L() ? L().target_level : null), learner: L() ? L().id : null });
  render();
}

// ---------------- actions
const A = {
  menu: () => document.getElementById('side').classList.toggle('open'),
  go: el => go(el.dataset.v),
  plan: async el => { const t = await api(`/learners/${L().id}/today`); const p = t.plan[+el.dataset.i]; if (!p) return; if (p.kind === 'reviews') return go('reviews'); openSectionItem(p.section, p.kind === 'transfer' ? 'transfer' : 'practice'); },
  nudge: async el => { await post(`/learners/${L().id}/nudge`, { nudge: +el.dataset.id, response: el.dataset.r }); if (el.dataset.r === 'accepted') A.plan({ dataset: { i: 0 } }); else render(); },
  diagStart: async () => { await post(`/learners/${L().id}/diagnostic`); resetItem(); render(); },
  diagAnswer: async () => { const d = await api(`/learners/${L().id}/diagnostic`), a = readAnswer(d.current_item); if (a == null || a === '') return toast('Choose or type an answer first.'); const r = await post(`/learners/${L().id}/diagnostic/answer`, { answer: a }); if (r.invalid) return toast(r.message); resetItem(); render(); },
  pick: el => { ui.sel = +el.dataset.i; document.querySelectorAll('.opt').forEach((b, i) => b.classList.toggle('sel', i === ui.sel)); },
  item: el => { ui.item = el.dataset.id; ui.itemData = null; ui.ctx = 'train'; resetItem(); render(); },
  openItem: el => openItem(el.dataset.id, 'check'),
  fComp: el => { ui.comp = el.dataset.c; ui.item = null; resetItem(); render(); },
  fLvl: el => { ui.level = +el.dataset.l; ui.item = null; resetItem(); render(); },
  hint: async () => { ui.hint = (await api(`/items/${ui.item}/hint`)).hint; render(); },
  submit: async () => { const it = ui.itemData, a = readAnswer(it); if (a == null || a === '') return toast('Choose or type an answer first.'); const r = await post(`/learners/${L().id}/answers`, { item: it.id, answer: a, hint: !!ui.hint, ctx: ui.ctx }); if (r.invalid) return toast(r.message); ui.result = r; render(); },
  retry: () => { resetItem(); render(); },
  transfer: el => openItem(el.dataset.id, 'train'),
  next: async () => { const q = new URLSearchParams({ role: 'practice' }); if (ui.comp !== 'all') q.set('comp', ui.comp); if (ui.level) q.set('level', ui.level); const pool = await api('/items?' + q); let i = pool.findIndex(x => x.id === ui.item || x.section === (ui.itemData && ui.itemData.section)); const nx = pool[(i + 1) % pool.length]; if (nx) openItem(nx.id, ui.ctx === 'review' ? 'review' : 'train'); },
  openSec: el => { ui.acadSec = el.dataset.id; ui.acadLvl = 0; go('academy'); },
  sec: el => { ui.acadSec = el.dataset.id; render(); },
  acadLvl: el => { ui.acadLvl = +el.dataset.l; render(); },
  practiceSec: el => openSectionItem(el.dataset.id, el.dataset.transfer ? 'transfer' : 'practice'),
  task: el => { ui.task = el.dataset.id; ui.eres = null; render(); },
  esubmit: async () => { const text = document.getElementById('itext').value.trim(); if (!text) return toast('Write your explanation first.'); ui.draft[ui.task] = text; const r = await post(`/learners/${L().id}/explanations`, { task: ui.task, text }); ui.eres = { ...r, task: ui.task }; render(); },
  tryQ: el => { ui.tq = el.dataset.q; ask(); },
  askLLM: async () => { ui.busy = true; render(); try { ui.llm = await post(`/tutor/${ui.tres.log_id}/llm`); } catch (e) { ui.llm = { error: e.message }; } ui.busy = false; render(); },
  pref: async el => { await post(`/tutor/${ui.tres.log_id}/preference`, { preference: el.dataset.v }); ui.llm.pref = el.dataset.v; render(); },
  reviewOpen: async el => { const s = await api('/sections/' + el.dataset.id); openItem(s.practice_item, 'review'); },
  rate: async el => { const r = await post(`/learners/${L().id}/reviews/${el.dataset.id}`, { quality: +el.dataset.q }); toast(`Next review in ${r.interval} day(s).`); render(); },
  join: async el => { await post(`/groups/${el.dataset.id}/join`, { learner: L().id, consent: true }); render(); },
  helpAnswer: async el => { const r = await post(`/help/${el.dataset.id}/respond`, { learner: L().id, accept: el.dataset.a === '1' }); toast(r.message); render(); },
  consent: async () => { if (!document.getElementById('consent').checked) return toast('Please tick the consent box first.'); await post(`/learners/${L().id}/study/consent`, { agree: true }); await refreshLearner(); render(); },
  testStart: async el => { const k = el.dataset.k; ui.run = { k, label: { pre: 'Pretest', post: 'Post-test', ret: 'Retention test' }[k], items: await api('/study/forms/' + k), i: 0, answers: [] }; resetItem(); render(); },
  testNext: async () => { const R = ui.run, a = readAnswer(R.items[R.i]); if (a == null || a === '') return toast('Choose or type an answer first.'); R.answers.push(a); R.i++; resetItem(); if (R.i >= R.items.length) { const r = await post(`/learners/${L().id}/study/${R.k}`, { answers: R.answers }); toast(`${R.label} saved: ${r.score}/${r.n}.`); ui.run = null; } render(); },
  testQuit: () => { ui.run = null; resetItem(); render(); },
  sus: el => { const i = el.dataset.i; ui.sus[i === 'sat' ? 'sat' : +i] = +el.dataset.v; render(); },
  susSave: async () => { const a = [...Array(10).keys()].map(i => ui.sus[i]); if (a.some(v => !v) || !ui.sus.sat) return toast('Please answer all 10 items and the satisfaction rating.'); await post(`/learners/${L().id}/sus`, { answers: a, satisfaction: ui.sus.sat }); render(); },
  copyExport: async () => { try { await navigator.clipboard.writeText(document.getElementById('expjson').textContent); toast('Copied the aggregated export.'); } catch (e) { toast('Copy was blocked: select the text and copy it manually.'); } },
  switch: async el => { ui.learner = await api('/learners/' + el.dataset.id); store('datapass.learner', ui.learner.id); Object.assign(ui, { item: null, itemData: null, tres: null, llm: null, eres: null, run: null }); resetItem(); render(); },
  resetAsk: () => { ui.dlg = { title: 'Reset the demo?', text: 'All demo learners and their history are recreated from the fixed seed.', yes: 'Reset', act: async () => { await post('/demo/reset'); const ls = await api('/learners'); ui.learner = ls[0]; store('datapass.learner', ui.learner.id); toast('Demo reset.'); } }; render(); },
  dlgYes: async () => { const d = ui.dlg; ui.dlg = null; await d.act(); render(); },
  dlgNo: () => { ui.dlg = null; render(); }
};
document.addEventListener('click', e => {
  const el = e.target.closest('[data-act]');
  if (!el) { if (e.target.closest('.nav a')) document.getElementById('side').classList.remove('open'); return; }
  const f = A[el.dataset.act]; if (!f) return; e.preventDefault();
  Promise.resolve(f(el)).catch(err => toast(err.message));
});
document.addEventListener('submit', async e => {
  e.preventDefault();
  try {
    if (e.target.id === 'tform') { ui.tq = document.getElementById('tq').value; ui.tpref = +document.getElementById('tpref').value; if (ui.tq.trim()) await ask(); }
    if (e.target.id === 'pform') { const name = document.getElementById('pname').value.trim(); if (!name) return; ui.learner = await post('/learners', { name, course: document.getElementById('pcourse').value, target_level: +document.getElementById('ptarget').value, minutes: +document.getElementById('pmin').value || 20 }); store('datapass.learner', ui.learner.id); toast('Learner created. Start with the diagnostic.'); go('diagnostic'); }
    if (e.target.id === 'gform') { const name = document.getElementById('gname').value.trim(); if (name) { await post('/groups', { name }); render(); } }
    if (e.target.id === 'hform') { const r = await post(`/learners/${L().id}/help`, { comp: document.getElementById('hcomp').value, minutes: +document.getElementById('hmin').value || 15, task: document.getElementById('htask').value }); toast(r.message); render(); }
  } catch (err) { toast(err.message); }
});
document.addEventListener('input', e => {
  if (e.target.id === 'itext') { ui.draft[ui.task] = e.target.value; const wc = (e.target.value.match(/\S+/g) || []).length, s = document.getElementById('wc'); if (s) { s.textContent = `${wc} / 25–90 words`; s.style.color = wc && (wc < 25 || wc > 90) ? 'var(--bad)' : ''; } }
  if (e.target.id === 'numIn') ui.num = e.target.value;
  if (e.target.id === 'tq') ui.tq = e.target.value;
});
document.addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.id === 'numIn') { e.preventDefault(); const f = { diagnostic: 'diagAnswer', evaluation: 'testNext' }[ui.view] || 'submit'; A[f]().catch(err => toast(err.message)); } if (e.key === 'Escape' && ui.dlg) { ui.dlg = null; render(); } });
function route() { const h = location.hash.slice(1); ui.view = VIEWS.some(v => v[0] === h) ? h : 'today'; if (ui.view !== 'evaluation') ui.run = null; render(); window.scrollTo(0, 0); }
window.addEventListener('hashchange', route);
const ro = new ResizeObserver(() => { if (ui.view === 'analytics') drawAcc(); }); ro.observe(document.body);

(async () => {
  try {
    [ui.health, ui.meta] = await Promise.all([api('/health'), api('/meta')]);
    const saved = recall('datapass.learner');
    if (saved) { try { ui.learner = await api('/learners/' + saved); } catch (e) { ui.learner = null; } }
    if (!ui.learner) { const ls = await api('/learners'); ui.learner = ls[0] || null; if (ui.learner) store('datapass.learner', ui.learner.id); }
  } catch (e) { document.getElementById('main').innerHTML = `<div class="notice">The DataPass API is not reachable. Start it with <span class="kbd">uvicorn datapass.api:app --port 8765</span>.</div>`; return; }
  route();
})();
}
