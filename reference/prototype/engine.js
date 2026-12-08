// DataPass engine: pure functions, no DOM. Mirrors the formulas in the design spec.
const ENGINE = (function () {
  const P = {
    K_SHRINK: 8,          // pseudo-count for item difficulty shrinkage
    THETA0: 2.5,          // diagnostic start (L2/L3 boundary)
    SE_STOP: 0.75,        // stop a competency when SE < this
    MIN_ITEMS: 2, MAX_ITEMS: 4,
    MASTERY_WINDOW: 20, MASTERY_RECENT: 8, MASTERY_W: 0.7,
    READY: 0.8, ALMOST: 0.7, CONSOLIDATE: 0.5,
    EF0: 2.5, EF_MIN: 1.3, EF_MAX: 2.8,
    RAG_MIN: 2.2          // minimum BM25 score for the tutor to cite a section
  };

  // ---------- dates as local day numbers ----------
  const dayNum = (d) => { const x = d instanceof Date ? d : new Date(d); return Math.floor((x.getTime() - x.getTimezoneOffset() * 60000) / 864e5); };
  const dayStr = (n) => { const d = new Date(n * 864e5); return d.toISOString().slice(0, 10); };

  // ---------- item difficulty: Beta-shrinkage toward observed error ----------
  function itemDifficulty(level, n, errors) {
    if (!n) return level;
    const e = errors / n, w = n / (n + P.K_SHRINK);
    return w * (1 + 3 * e) + (1 - w) * level;
  }

  // ---------- diagnostic: 1PL update with Fisher-information SE ----------
  const logistic = (theta, d) => 1 / (1 + Math.exp(-1.7 * (theta - d)));
  function newDiag(comps) {
    const s = {};
    comps.forEach(c => { s[c] = { theta: P.THETA0, info: 0, n: 0, used: [], done: false }; });
    return s;
  }
  const se = (c) => c.info > 0 ? 1 / Math.sqrt(c.info) : Infinity;
  function updateDiag(state, comp, d, y, sectionId) {
    const c = { ...state[comp] }, p = logistic(c.theta, d), j = c.n;
    c.theta = Math.min(4.5, Math.max(0.5, c.theta + (1.2 / (1 + j)) * (y - p)));
    c.info += 1.7 * 1.7 * p * (1 - p);
    c.n = j + 1; c.used = c.used.concat(sectionId);
    c.done = c.n >= P.MAX_ITEMS || (c.n >= P.MIN_ITEMS && se(c) < P.SE_STOP);
    return { ...state, [comp]: c };
  }
  // pick the least-documented open competency, then the closest-difficulty unused item
  function nextDiagItem(state, items, diffOf) {
    const open = Object.keys(state).filter(k => !state[k].done);
    if (!open.length) return null;
    open.sort((a, b) => (se(state[b]) - se(state[a])) || (state[a].n - state[b].n) || a.localeCompare(b));
    const comp = open[0], c = state[comp];
    const pool = items.filter(it => it.comp === comp && it.role === 'practice');
    let best = null, bestScore = Infinity;
    pool.forEach(it => {
      if (c.used.includes(it.section)) return;
      const s = Math.abs(diffOf(it) - c.theta);
      if (s < bestScore - 1e-9) { best = it; bestScore = s; }
    });
    if (!best) { // section penalty fallback: everything already used
      pool.forEach(it => { const s = Math.abs(diffOf(it) - c.theta) + 1; if (s < bestScore) { best = it; bestScore = s; } });
    }
    return best ? { comp, item: best } : null;
  }
  const levelOf = (theta) => Math.min(4, Math.max(1, Math.round(theta)));

  // ---------- mastery ----------
  function mastery(ev) {
    if (!ev.length) return null;
    const last = ev.slice(-P.MASTERY_WINDOW);
    const recent = last.slice(-P.MASTERY_RECENT), older = last.slice(0, -P.MASTERY_RECENT);
    const m = a => a.reduce((s, e) => s + (e.ok ? 1 : 0), 0) / a.length;
    return older.length ? P.MASTERY_W * m(recent) + (1 - P.MASTERY_W) * m(older) : m(recent);
  }
  function sectionState(ev) {
    if (!ev.length) return { key: 'discovery', label: 'Discovery' };
    const m = mastery(ev);
    const distinct = new Set(ev.filter(e => e.ok).map(e => e.item)).size;
    const hintFree = ev.some(e => e.ok && !e.hint);
    const transfer = ev.some(e => e.ok && e.transfer);
    const checks = { score: m >= P.READY, distinct: distinct >= 2, hintFree, transfer };
    if (checks.score && checks.distinct && checks.hintFree && checks.transfer) return { key: 'ready', label: 'Ready', m, checks };
    if (m >= P.ALMOST) return { key: 'almost', label: 'Almost ready', m, checks };
    if (ev.length >= 3 && m < P.CONSOLIDATE) return { key: 'consolidate', label: 'Needs consolidation', m, checks };
    return { key: 'training', label: 'In training', m, checks };
  }

  // ---------- SM-2 ----------
  function sm2(rev, q, today) {
    const r = rev ? { ...rev } : { ef: P.EF0, interval: 0, reps: 0 };
    if (q < 3) { r.reps = 0; r.interval = 1; }
    else { r.reps += 1; r.interval = r.reps === 1 ? 1 : r.reps === 2 ? 6 : Math.round(r.interval * r.ef); }
    r.ef = Math.min(P.EF_MAX, Math.max(P.EF_MIN, r.ef + 0.1 - (5 - q) * (0.08 + 0.02 * (5 - q))));
    r.due = today + r.interval;
    return r;
  }

  // ---------- grading ----------
  function gradeItem(item, answer) {
    if (item.type === 'mcq') {
      const o = item.options[answer];
      return { ok: !!(o && o.ok), mis: o && !o.ok ? (o.mis || null) : null };
    }
    const v = parseFloat(String(answer).replace(',', '.').replace('%', ''));
    if (!isFinite(v)) return { ok: false, mis: null, invalid: true };
    if (Math.abs(v - item.answer) <= (item.tol || 0.01) * Math.max(1, Math.abs(item.answer))) return { ok: true, mis: null };
    const w = (item.wrong || []).find(x => Math.abs(v - x.v) <= (x.tol || 0.01) * Math.max(1, Math.abs(x.v)));
    return { ok: false, mis: w ? w.mis : null };
  }

  function gradeInterpretation(task, text) {
    const t = (text || '').toLowerCase();
    const words = (t.match(/[a-z0-9.%±-]+/g) || []).length;
    const per = 60 / task.elements.length;
    const elements = task.elements.map(e => ({ ...e, hit: new RegExp(e.re, 'i').test(t) }));
    const elemPts = elements.filter(e => e.hit).length * per;
    const lenPts = words >= 25 && words <= 90 ? 20 : words >= 12 ? 10 : 0;
    const misFound = task.misconceptions.filter(m => new RegExp(m.re, 'i').test(t));
    const misPts = Math.max(0, 20 - 10 * misFound.length);
    return { score: Math.round(elemPts + lenPts + misPts), words, elements, lenPts, misPts, elemPts: Math.round(elemPts), misFound };
  }

  // ---------- extractive tutor: BM25 over every section, all levels ----------
  const STOP = new Set('a an the of to in on for and or is are be by with what how why when do does did i my me we it its this that as at from can should would which who whom vs versus than then there their about into if not no yes you your much many get use using explain mean'.split(' '));
  // note: 'mean' is a stopword only in phrasing like "what does X mean"; handled in normalise
  function tokenize(s) {
    return (s || '').toLowerCase().replace(/p[\s-]?values?/g, 'p-value').replace(/r[\s-]?squared|r²/g, 'r-squared')
      .replace(/z[\s-]?scores?/g, 'z-score').match(/[a-z0-9][a-z0-9-]*/g) || [];
  }
  const stem = (w) => w.length > 4 ? w.replace(/(ing|ed|es|s)$/, '') : w;
  function normaliseQuery(q, synonyms) {
    const raw = tokenize(q);
    const keepMean = /\b(the|a|sample|population|group) mean\b|\bmean (of|and|vs|versus|or)\b|\bmean\b.*\bmedian\b/i.test(q);
    let toks = raw.filter(w => !STOP.has(w) || (w === 'mean' && keepMean));
    const expanded = [];
    toks.forEach(w => { expanded.push(w); (synonyms[w] || []).forEach(x => tokenize(x).forEach(y => expanded.push(y))); });
    return [...new Set(expanded.map(stem))];
  }
  function buildIndex(sections) {
    const docs = sections.map(s => {
      const strong = tokenize([s.title, s.keywords.join(' '), s.course].join(' ')).map(stem);
      const weak = tokenize([s.objective, s.body, s.example].join(' ')).map(stem);
      const tf = {};
      strong.forEach(w => { tf[w] = (tf[w] || 0) + 3; });
      weak.forEach(w => { if (!STOP.has(w)) tf[w] = (tf[w] || 0) + 1; });
      const len = Object.values(tf).reduce((a, b) => a + b, 0);
      return { s, tf, len, strong: new Set(strong) };
    });
    const df = {};
    docs.forEach(d => Object.keys(d.tf).forEach(w => { df[w] = (df[w] || 0) + 1; }));
    const avg = docs.reduce((a, d) => a + d.len, 0) / docs.length;
    return { docs, df, N: docs.length, avg };
  }
  function search(index, query, synonyms, prefLevel) {
    const q = normaliseQuery(query, synonyms);
    const k1 = 1.4, b = 0.75;
    const res = index.docs.map(d => {
      let score = 0; const matched = [];
      q.forEach(w => {
        const f = d.tf[w]; if (!f) return;
        const idf = Math.log(1 + (index.N - index.df[w] + 0.5) / (index.df[w] + 0.5));
        score += idf * (f * (k1 + 1)) / (f + k1 * (1 - b + b * d.len / index.avg));
        matched.push(w);
      });
      const strongHits = matched.filter(w => d.strong.has(w)).length;
      // level is a tie-breaker preference only: it can never create a match
      const bonus = score > 0 && prefLevel && d.s.level === prefLevel ? 0.15 : 0;
      return { section: d.s, score: score + bonus, raw: score, matched, strongHits };
    }).filter(r => r.raw > 0).sort((a, b2) => b2.score - a.score);
    const top = res[0];
    const ok = !!top && top.raw >= P.RAG_MIN && top.strongHits >= 1;
    const conf = top ? Math.min(0.99, top.raw / (top.raw + 4)) : 0;
    return { query: q, results: res.slice(0, 3), abstain: !ok, confidence: conf };
  }

  return { P, dayNum, dayStr, itemDifficulty, logistic, newDiag, se, updateDiag, nextDiagItem, levelOf,
    mastery, sectionState, sm2, gradeItem, gradeInterpretation, tokenize, normaliseQuery, buildIndex, search };
})();
if (typeof module !== 'undefined') module.exports = ENGINE;
