// Generates tests/golden/*.json from the JavaScript prototype engine.
// Run from the repository root:  node reference/make_golden.js
// The Python tests (tests/test_golden.py) must reproduce every value.
const fs = require('fs');
const path = require('path');
const E = require('./prototype/engine.js');
const C = JSON.parse(fs.readFileSync(path.join(__dirname, '..', 'data', 'datapass_content_bank.json'), 'utf8'));
const out = path.join(__dirname, '..', 'tests', 'golden');
fs.mkdirSync(out, { recursive: true });
const save = (name, obj) => fs.writeFileSync(path.join(out, name + '.json'), JSON.stringify(obj, null, 1));
const sec = Object.fromEntries(C.SECTIONS.map(s => [s.id, s]));
let seed = 42; const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };

// 1. difficulty
const diff = [];
for (const level of [1, 2, 3, 4]) for (const n of [0, 1, 5, 8, 20, 100]) for (const errors of [0, Math.floor(n / 3), n]) {
  if (errors <= n) diff.push({ level, n, errors, out: E.itemDifficulty(level, n, errors) });
}
save('difficulty', diff);

// 2. mastery and section states: 60 random evidence sequences
const mast = [];
for (let k = 0; k < 60; k++) {
  const len = Math.floor(rnd() * 26);
  const ev = Array.from({ length: len }, () => ({ item: 'I' + Math.floor(rnd() * 3), ok: rnd() < 0.65, hint: rnd() < 0.2, transfer: rnd() < 0.2 }));
  mast.push({ ev, mastery: E.mastery(ev), state: E.sectionState(ev) });
}
save('mastery', mast);

// 3. SM-2: 30 random rating sequences
const sm = [];
for (let k = 0; k < 30; k++) {
  let r = null, day = 1000; const steps = [];
  for (let j = 0; j < 8; j++) { const q = [1, 3, 4, 5][Math.floor(rnd() * 4)]; r = E.sm2(r, q, day); steps.push({ q, day, out: { ...r } }); day = r.due; }
  sm.push(steps);
}
save('sm2', sm);

// 4. grading every item with many answers
const grades = [];
for (const it of C.ITEMS) {
  const answers = it.type === 'mcq' ? [...it.options.keys(), 7, -1] :
    [String(it.answer), ...(it.wrong || []).map(w => String(w.v)), 'abc', '', String(it.answer).replace('.', ','), it.answer + '%', String(it.answer * 1.5), ' ' + it.answer + 'x'];
  for (const a of answers) grades.push({ item: it.id, answer: a, out: E.gradeItem(it, a) });
}
save('grade_item', grades);

// 5. interpretation rubric
const texts = [
  '', 'ok', 'The merge is broken.',
  'The customers table has duplicated customer_id values, so each order matches several customer rows and the merge creates one row per match. Check with customers.customer_id.duplicated().sum() or merge(..., validate="many_to_one"), otherwise totals will be double counted.',
  'There is a bug in pandas, the merge is wrong.',
  'The scaler was fitted on all the data before the split, so test set statistics leaked into training and the 0.93 score is too optimistic. Split first and fit the scaler on the training data only, ideally inside a pipeline.',
  'No problem here, scaling does not use the labels so it is fine.',
  'Fraud is rare (2%), so always predicting no fraud already gives 98% accuracy and 0.96 is misleading. Recall of 0.30 means the model misses 70% of fraud, and precision of 0.50 means half the alerts are false alarms.',
  'This is a great model with 96% accuracy.',
  'The real difference is only 2 percentage points; the y-axis starts at 95% instead of zero, so the bars exaggerate the gap. Start the axis at zero or use a dot plot with labels.',
  'Product B is three times better than product A.',
  'pandas skipped the 30% missing values at first, so 42,000 is the mean of known incomes. Filling with 0 pulls the mean down to 29,400; investigate why values are missing or impute with the median.',
  'The decision tree is overfitting: training accuracy 1.00 but test 0.71, a big gap on unseen data. Limit max_depth or use cross-validation.',
  'Perfect model, 100% accuracy.'
];
const interp = [];
for (const t of C.TASKS) for (const text of texts) interp.push({ task: t.id, text, out: E.gradeInterpretation(t, text) });
save('interpretation', interp);

// 6. tutor search
const queries = ['why does x[1:3] not include the third element', 'how do I convert a column of strings to numbers',
  'I changed a copy of my dataframe and the original changed too', 'my function prints the value but returns None',
  'why does multiplying a list by 2 repeat it', 'how do I filter rows in pandas with two conditions',
  'truth value of a Series is ambiguous error', 'how does groupby mean work in pandas', 'how do I handle NaN values in a column',
  'why does my merge return more rows than my table', 'difference between loc and iloc', 'which chart should I use to show a trend over time',
  'why should a bar chart axis start at zero', 'how many bins should my histogram have', 'my scatter plot of a million points is a blob',
  'how do I use plt.subplots with a grid of axes', 'why do we need a separate test set', 'should I fit the scaler before or after train test split',
  'what is k-fold cross-validation', 'how do I one-hot encode a categorical column', 'does a decision tree need feature scaling',
  'my model has 100% training accuracy but 70% test accuracy', 'is 99% accuracy good when fraud is rare', 'difference between precision and recall',
  'how do I compare my model with a dummy baseline', 'what does an ROC AUC of 0.5 mean', 'how do I repair an interplanetary rocket engine',
  'what is the capital of France', 'best pizza recipe', 'p values and R squared', 'Z-Scores?', 'df.merge NaN sklearn'];
const idx = E.buildIndex(C.SECTIONS);
const srch = [];
for (const q of queries) for (const pref of [null, 1, 4]) {
  const r = E.search(idx, q, C.SYNONYMS, pref);
  srch.push({ q, pref, out: { query: r.query, abstain: r.abstain, confidence: r.confidence, results: r.results.map(x => ({ id: x.section.id, score: x.score, raw: x.raw, matched: x.matched, strongHits: x.strongHits })) } });
}
save('search', srch);

// 7. diagnostic runs with simulated learners (difficulty = stated level)
const comps = Object.keys(C.COMPS);
const items = C.ITEMS.map(i => ({ ...i, comp: sec[i.section].comp, level: sec[i.section].level }));
const runs = [];
for (let k = 0; k < 40; k++) {
  const truth = Object.fromEntries(comps.map(c => [c, 1 + rnd() * 3]));
  let st = E.newDiag(comps), step; const steps = [];
  while ((step = E.nextDiagItem(st, items, it => it.level))) {
    const y = rnd() < E.logistic(truth[step.comp], step.item.level) ? 1 : 0;
    st = E.updateDiag(st, step.comp, step.item.level, y, step.item.section);
    const c = st[step.comp];
    steps.push({ comp: step.comp, item: step.item.id, y, theta: c.theta, info: c.info, n: c.n, done: c.done });
  }
  runs.push({ steps, final: Object.fromEntries(comps.map(c => [c, { theta: st[c].theta, level: E.levelOf(st[c].theta) }])) });
}
save('diagnostic', runs);
console.log('golden files written to tests/golden/');
