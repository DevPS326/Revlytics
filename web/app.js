// Revlytics web dashboard: all filtered figures are recomputed in the browser from web/data/cube.json.
const $ = (id) => document.getElementById(id);
const NS = 'http://www.w3.org/2000/svg';
const state = { tab: 'exec', from: 0, to: 0, region: 'all', st: 'all', cat: 'all', catSort: ['revenue', -1] };
let CUBE, CUST, EXP, KPIS, M;

const fmtInt = (v) => Math.round(v).toLocaleString('en-US');
const fmtR = (v) => 'R$' + v.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const fmtRs = (v) => (v >= 1e6 ? 'R$' + (v / 1e6).toFixed(2) + 'M' : v >= 1e3 ? 'R$' + (v / 1e3).toFixed(1) + 'k' : 'R$' + v.toFixed(0));
const pct = (v, d = 1) => (v === null || !isFinite(v) ? '—' : (100 * v).toFixed(d) + '%');
const dec = (v, d = 2) => (v === null || !isFinite(v) ? '—' : v.toFixed(d));
const monthLabel = (m) => new Date(m + '-01T00:00:00Z').toLocaleDateString('en-US', { month: 'short', year: 'numeric', timeZone: 'UTC' });
const css = (name) => getComputedStyle(document.querySelector('.viz-root')).getPropertyValue(name).trim();

async function load() {
  const get = (f) => fetch(`data/${f}.json`).then((r) => { if (!r.ok) throw new Error(f); return r.json(); });
  [CUBE, CUST, EXP, KPIS] = await Promise.all(['cube', 'customers', 'experiment', 'kpis'].map(get));
  M = Object.fromEntries(CUBE.measures.map((k, i) => [k, i + 3]));
  setupFilters();
  setupTabs();
  render();
  window.addEventListener('resize', debounce(render, 150));
}

function debounce(fn, ms) { let t; return () => { clearTimeout(t); t = setTimeout(fn, ms); }; }

// ---------- filters ----------
function setupFilters() {
  const months = CUBE.months;
  const opt = (v, t) => `<option value="${v}">${t}</option>`;
  $('f-from').innerHTML = months.map((m, i) => opt(i, monthLabel(m))).join('');
  $('f-to').innerHTML = months.map((m, i) => opt(i, monthLabel(m))).join('');
  state.to = months.length - 1;
  const regions = [...new Set(Object.values(CUBE.state_meta).map((s) => s.region))].sort();
  $('f-region').innerHTML = opt('all', 'All regions') + regions.map((r) => opt(r, r)).join('');
  const catRevenue = new Map();
  for (const row of CUBE.rows) catRevenue.set(row[2], (catRevenue.get(row[2]) || 0) + row[M.revenue]);
  const cats = [...catRevenue.entries()].sort((a, b) => b[1] - a[1]).map(([i]) => i);
  $('f-cat').innerHTML = opt('all', 'All categories') + cats.map((i) => opt(i, catName(i))).join('');
  fillStates();
  $('f-from').value = state.from; $('f-to').value = state.to;
  const on = (id, fn) => $(id).addEventListener('change', (e) => { fn(e.target.value); render(); });
  on('f-from', (v) => { state.from = +v; if (state.to < state.from) { state.to = state.from; $('f-to').value = v; } });
  on('f-to', (v) => { state.to = +v; if (state.from > state.to) { state.from = state.to; $('f-from').value = v; } });
  on('f-region', (v) => { state.region = v; state.st = 'all'; fillStates(); });
  on('f-state', (v) => { state.st = v; });
  on('f-cat', (v) => { state.cat = v === 'all' ? 'all' : +v; });
  $('f-reset').addEventListener('click', () => {
    Object.assign(state, { from: 0, to: months.length - 1, region: 'all', st: 'all', cat: 'all' });
    $('f-from').value = 0; $('f-to').value = months.length - 1; $('f-region').value = 'all'; $('f-cat').value = 'all';
    fillStates(); render();
  });
}

function fillStates() {
  const codes = CUBE.states.map((c, i) => [c, i]).filter(([c]) => state.region === 'all' || CUBE.state_meta[c].region === state.region);
  $('f-state').innerHTML = '<option value="all">All states</option>' + codes.map(([c, i]) => `<option value="${i}">${c} · ${CUBE.state_meta[c].name}</option>`).join('');
  $('f-state').value = 'all';
}

const catName = (i) => (CUBE.category_meta[CUBE.categories[i]] || { name: CUBE.categories[i] }).name;
const regionOf = (si) => CUBE.state_meta[CUBE.states[si]].region;

function selected({ ignoreCat = false, ignoreGeo = false } = {}) {
  return CUBE.rows.filter((r) => r[0] >= state.from && r[0] <= state.to
    && (ignoreGeo || state.region === 'all' || regionOf(r[1]) === state.region)
    && (ignoreGeo || state.st === 'all' || r[1] === +state.st)
    && (ignoreCat || state.cat === 'all' || r[2] === state.cat));
}

function sum(rows) {
  const s = Object.fromEntries(CUBE.measures.map((k) => [k, 0]));
  for (const r of rows) for (const k of CUBE.measures) s[k] += r[M[k]];
  return s;
}

function groupBy(rows, keyFn) {
  const g = new Map();
  for (const r of rows) {
    const k = keyFn(r);
    if (!g.has(k)) g.set(k, []);
    g.get(k).push(r);
  }
  return new Map([...g.entries()].map(([k, v]) => [k, sum(v)]));
}

function isFiltered() {
  return state.from !== 0 || state.to !== CUBE.months.length - 1 || state.region !== 'all' || state.st !== 'all' || state.cat !== 'all';
}

// ---------- tabs ----------
function setupTabs() {
  document.querySelectorAll('.tabs button').forEach((b) => b.addEventListener('click', () => {
    state.tab = b.dataset.tab;
    document.querySelectorAll('.tabs button').forEach((x) => x.setAttribute('aria-selected', String(x === b)));
    document.querySelectorAll('[role="tabpanel"]').forEach((p) => { p.hidden = p.id !== `tab-${state.tab}`; });
    $('filters').hidden = ['cust', 'exp', 'kpi'].includes(state.tab);
    render();
  }));
}

// ---------- tooltip ----------
const tip = () => $('tip');
function bindTip(el, html) {
  el.addEventListener('mousemove', (e) => {
    const t = tip(); t.innerHTML = html; t.hidden = false;
    const x = Math.min(e.clientX + 14, window.innerWidth - t.offsetWidth - 8);
    t.style.left = x + 'px'; t.style.top = (e.clientY + 14) + 'px';
  });
  el.addEventListener('mouseleave', () => { tip().hidden = true; });
}

// ---------- charts (SVG, one axis each) ----------
function svgEl(name, attrs = {}, parent) {
  const el = document.createElementNS(NS, name);
  for (const [k, v] of Object.entries(attrs)) el.setAttribute(k, v);
  if (parent) parent.appendChild(el);
  return el;
}

function niceMax(v) {
  if (v <= 0) return 1;
  const p = 10 ** Math.floor(Math.log10(v));
  return [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10].map((m) => m * p).find((m) => m >= v);
}

function frame(id, padLeft = 56) {
  const box = $(id); box.innerHTML = '';
  const w = Math.max(280, box.clientWidth), h = Math.max(160, box.clientHeight);
  const svg = svgEl('svg', { viewBox: `0 0 ${w} ${h}`, role: 'img' }, box);
  return { svg, w, h, pad: { l: padLeft, r: 14, t: 10, b: 28 } };
}

function yAxis(f, max, fmt) {
  const { svg, w, h, pad } = f;
  for (let i = 0; i <= 4; i++) {
    const v = (max * i) / 4, y = h - pad.b - ((h - pad.t - pad.b) * i) / 4;
    svgEl('line', { x1: pad.l, x2: w - pad.r, y1: y, y2: y, class: i === 0 ? 'baseline' : 'gridline' }, svg);
    const t = svgEl('text', { x: pad.l - 6, y: y + 4, 'text-anchor': 'end', class: 'lbl' }, svg); t.textContent = fmt(v);
  }
}

function columnChart(id, data, { fmt, tipFmt, color = css('--series-1'), labelEvery = 1, aria }) {
  const f = frame(id); const { svg, w, h, pad } = f;
  svg.setAttribute('aria-label', aria);
  const max = niceMax(Math.max(...data.map((d) => d.v), 0));
  yAxis(f, max, fmt);
  const iw = (w - pad.l - pad.r) / data.length, bw = Math.max(2, iw - 2);
  data.forEach((d, i) => {
    const x = pad.l + i * iw + (iw - bw) / 2, bh = ((h - pad.t - pad.b) * d.v) / max, y = h - pad.b - bh;
    const r = Math.min(4, bw / 2, bh);
    svgEl('path', { d: `M${x},${h - pad.b} V${y + r} Q${x},${y} ${x + r},${y} H${x + bw - r} Q${x + bw},${y} ${x + bw},${y + r} V${h - pad.b} Z`, fill: color }, svg);
    if (i % labelEvery === 0) {
      const t = svgEl('text', { x: x + bw / 2, y: h - 10, 'text-anchor': 'middle', class: 'lbl' }, svg); t.textContent = d.short || d.label;
    }
    bindTip(svgEl('rect', { x: pad.l + i * iw, y: pad.t, width: iw, height: h - pad.t - pad.b, class: 'hit' }, svg), tipFmt(d));
  });
}

function lineChart(id, data, { fmt, tipFmt, color = css('--series-1'), labelEvery = 1, aria, min = 0, maxV }) {
  const f = frame(id); const { svg, w, h, pad } = f;
  svg.setAttribute('aria-label', aria);
  const vals = data.map((d) => d.v).filter((v) => v !== null && isFinite(v));
  const max = maxV ?? niceMax(Math.max(...vals, 0));
  const span = max - min;
  for (let i = 0; i <= 4; i++) {
    const v = min + (span * i) / 4, y = h - pad.b - ((h - pad.t - pad.b) * i) / 4;
    svgEl('line', { x1: pad.l, x2: w - pad.r, y1: y, y2: y, class: i === 0 ? 'baseline' : 'gridline' }, svg);
    const t = svgEl('text', { x: pad.l - 6, y: y + 4, 'text-anchor': 'end', class: 'lbl' }, svg); t.textContent = fmt(v);
  }
  const iw = (w - pad.l - pad.r) / data.length;
  const pt = (d, i) => [pad.l + i * iw + iw / 2, h - pad.b - ((h - pad.t - pad.b) * (d.v - min)) / span];
  let path = '';
  data.forEach((d, i) => { if (d.v === null || !isFinite(d.v)) return; const [x, y] = pt(d, i); path += (path ? 'L' : 'M') + x + ',' + y; });
  svgEl('path', { d: path, fill: 'none', stroke: color, 'stroke-width': 2, 'stroke-linejoin': 'round' }, svg);
  const cross = svgEl('line', { y1: pad.t, y2: h - pad.b, class: 'gridline', visibility: 'hidden' }, svg);
  data.forEach((d, i) => {
    const [x] = pt(d, i);
    if (i % labelEvery === 0) { const t = svgEl('text', { x, y: h - 10, 'text-anchor': 'middle', class: 'lbl' }, svg); t.textContent = d.short || d.label; }
    const hit = svgEl('rect', { x: pad.l + i * iw, y: pad.t, width: iw, height: h - pad.t - pad.b, class: 'hit' }, svg);
    if (d.v !== null && isFinite(d.v)) {
      bindTip(hit, tipFmt(d));
      hit.addEventListener('mouseenter', () => { cross.setAttribute('x1', x); cross.setAttribute('x2', x); cross.setAttribute('visibility', 'visible'); });
      hit.addEventListener('mouseleave', () => cross.setAttribute('visibility', 'hidden'));
    }
  });
}

function barList(id, data, { fmt, tipFmt, color = css('--series-1'), aria, labelWidth = 150 }) {
  const box = $(id); box.innerHTML = '';
  const w = Math.max(280, box.clientWidth), rowH = 26, h = data.length * rowH + 8;
  box.style.height = h + 'px';
  const svg = svgEl('svg', { viewBox: `0 0 ${w} ${h}`, role: 'img', 'aria-label': aria }, box);
  const max = Math.max(...data.map((d) => d.v), 0) || 1, x0 = labelWidth, bwMax = w - x0 - 70;
  data.forEach((d, i) => {
    const y = 4 + i * rowH, bw = Math.max(1, (bwMax * d.v) / max), r = Math.min(4, bw);
    const t = svgEl('text', { x: x0 - 8, y: y + 15, 'text-anchor': 'end', class: 'lbl-strong' }, svg); t.textContent = d.label;
    svgEl('path', { d: `M${x0},${y + 3} H${x0 + bw - r} Q${x0 + bw},${y + 3} ${x0 + bw},${y + 3 + r} V${y + 17 - r} Q${x0 + bw},${y + 17} ${x0 + bw - r},${y + 17} H${x0} Z`, fill: d.color || color }, svg);
    const v = svgEl('text', { x: x0 + bw + 6, y: y + 15, class: 'lbl' }, svg); v.textContent = fmt(d.v);
    bindTip(svgEl('rect', { x: 0, y, width: w, height: rowH, class: 'hit' }, svg), tipFmt(d));
  });
}

function table(id, cols, rows) {
  $(id).innerHTML = `<table><thead><tr>${cols.map((c) => `<th scope="col">${c}</th>`).join('')}</tr></thead><tbody>${rows.map((r) => `<tr>${r.map((c, i) => (i === 0 ? `<th scope="row">${c}</th>` : `<td>${c}</td>`)).join('')}</tr>`).join('')}</tbody></table>`;
}

function tiles(id, items) {
  $(id).innerHTML = items.map((t) => `<div class="tile"><div class="k">${t.k}</div><div class="v">${t.v}</div>${t.s ? `<div class="s">${t.s}</div>` : ''}</div>`).join('');
}

// ---------- pages ----------
function render() {
  if (!CUBE) return;
  const note = isFiltered()
    ? `Filtered: ${monthLabel(CUBE.months[state.from])} – ${monthLabel(CUBE.months[state.to])}${state.region !== 'all' ? ' · ' + state.region : ''}${state.st !== 'all' ? ' · ' + CUBE.states[+state.st] : ''}${state.cat !== 'all' ? ' · ' + catName(state.cat) : ''}`
    : 'Full scope. The figures equal the reconciled KPIs (pandas = PostgreSQL = DAX).';
  $('scope-note').textContent = note;
  ({ exec: renderExec, cust: renderCust, prod: renderProd, ops: renderOps, exp: renderExp, kpi: renderKpi })[state.tab]();
}

function monthSeries(rows) {
  const g = groupBy(rows, (r) => r[0]);
  const out = [];
  for (let i = state.from; i <= state.to; i++) out.push({ i, m: CUBE.months[i], s: g.get(i) || sum([]) });
  return out;
}

function renderExec() {
  const rows = selected(), s = sum(rows);
  tiles('exec-tiles', [
    { k: 'Revenue', v: fmtRs(s.revenue), s: fmtR(s.revenue) },
    { k: 'Delivered orders', v: fmtInt(s.orders) },
    { k: 'Average order value', v: s.orders ? fmtR(s.revenue / s.orders) : '—' },
    { k: 'Freight share of revenue', v: pct(s.freight / s.revenue) },
    { k: 'Revenue from high-value orders', v: pct(s.hv_revenue / s.revenue), s: `${pct(s.hv_orders / s.orders)} of orders above R$347.88` },
    { k: 'Unique customers', v: fmtInt(CUST.kpis.unique_customers), s: 'full scope (not filtered)' },
  ]);
  const ms = monthSeries(rows);
  const every = Math.max(1, Math.ceil(ms.length / 8));
  const revData = ms.map((d) => ({ label: monthLabel(d.m), short: d.m.slice(2).replace('-', '/'), v: d.s.revenue, o: d.s.orders }));
  columnChart('c-rev-month', revData, { fmt: fmtRs, labelEvery: every, aria: 'Monthly revenue column chart', tipFmt: (d) => `<b>${d.label}</b><br>Revenue ${fmtR(d.v)}<br>${fmtInt(d.o)} orders` });
  table('t-rev-month', ['Month', 'Revenue', 'Orders'], revData.map((d) => [d.label, fmtR(d.v), fmtInt(d.o)]));
  const aov = ms.map((d) => ({ label: monthLabel(d.m), short: d.m.slice(2).replace('-', '/'), v: d.s.orders >= 20 ? d.s.revenue / d.s.orders : null, o: d.s.orders }));
  lineChart('c-aov-month', aov, { fmt: (v) => 'R$' + v.toFixed(0), labelEvery: every, aria: 'Average order value by month', maxV: niceMax(Math.max(...aov.map((d) => d.v || 0))),
    tipFmt: (d) => `<b>${d.label}</b><br>AOV ${fmtR(d.v)}<br>${fmtInt(d.o)} orders` });
  table('t-aov-month', ['Month', 'AOV', 'Orders'], aov.map((d) => [d.label, d.v === null ? '— (under 20 orders)' : fmtR(d.v), fmtInt(d.o)]));
  const reg = groupBy(selected({ ignoreGeo: true }), (r) => regionOf(r[1]));
  const regTotal = [...reg.values()].reduce((a, b) => a + b.revenue, 0);
  const regData = [...reg.entries()].map(([k, v]) => ({ label: k, v: v.revenue / regTotal, rev: v.revenue, o: v.orders })).sort((a, b) => b.v - a.v);
  barList('c-region', regData, { fmt: (v) => pct(v), aria: 'Revenue share by region', labelWidth: 100, tipFmt: (d) => `<b>${d.label}</b><br>${pct(d.v)} of revenue<br>${fmtR(d.rev)} · ${fmtInt(d.o)} orders` });
  table('t-region', ['Region', 'Share', 'Revenue', 'Orders'], regData.map((d) => [d.label, pct(d.v), fmtR(d.rev), fmtInt(d.o)]));
  const cat = groupBy(selected({ ignoreCat: true }), (r) => r[2]);
  const catTotal = [...cat.values()].reduce((a, b) => a + b.revenue, 0);
  const top = [...cat.entries()].map(([k, v]) => ({ label: catName(k), v: v.revenue, o: v.orders, sh: v.revenue / catTotal })).sort((a, b) => b.v - a.v).slice(0, 10);
  barList('c-topcat', top, { fmt: fmtRs, aria: 'Top 10 categories by revenue', labelWidth: 170, tipFmt: (d) => `<b>${d.label}</b><br>${fmtR(d.v)} (${pct(d.sh)})<br>${fmtInt(d.o)} orders` });
  table('t-topcat', ['Category', 'Revenue', 'Share', 'Orders'], top.map((d) => [d.label, fmtR(d.v), pct(d.sh), fmtInt(d.o)]));
}

function renderCust() {
  const k = CUST.kpis;
  tiles('cust-tiles', [
    { k: 'Unique customers', v: fmtInt(k.unique_customers) },
    { k: 'Repeat-customer rate', v: pct(k.repeat_customer_rate, 2), s: `${fmtInt(k.repeat_customers)} with 2+ orders` },
    { k: 'Ordered again on a later day', v: pct(k.return_visit_repeat_rate, 2) },
    { k: 'Month-1 retention', v: pct(k.m1_retention, 2), s: 'customer-weighted' },
    { k: 'Month-3 retention', v: pct(k.m3_retention, 2) },
    { k: 'Revenue from top 10% customers', v: pct(k.top10pct_customer_revenue_share) },
  ]);
  const totalRev = CUST.rfm.reduce((a, b) => a + b.revenue, 0), totalCust = CUST.rfm.reduce((a, b) => a + b.customers, 0);
  const rows = CUST.rfm.map((r) => ({ label: r.segment, v: r.customers, rev: r.revenue, sh: r.revenue / totalRev, cs: r.customers / totalCust }));
  barList('c-rfm-cust', rows, { fmt: fmtInt, aria: 'Customers per RFM segment', labelWidth: 150, tipFmt: (d) => `<b>${d.label}</b><br>${fmtInt(d.v)} customers (${pct(d.cs)})` });
  barList('c-rfm-rev', rows.map((r) => ({ ...r, v: r.sh })), { fmt: (v) => pct(v), aria: 'Share of lifetime revenue per RFM segment', labelWidth: 150, tipFmt: (d) => `<b>${d.label}</b><br>${pct(d.sh)} of lifetime revenue<br>${fmtR(d.rev)}` });
  table('t-rfm', ['Segment', 'Customers', 'Share of customers', 'Lifetime revenue', 'Share of revenue'], rows.map((r) => [r.label, fmtInt(r.v), pct(r.cs), fmtR(r.rev), pct(r.sh)]));
  const cols = CUST.cohorts.columns.slice(1);
  const vals = CUST.cohorts.rows.flatMap((r) => r.values.slice(1).filter((v) => v !== null));
  const max = Math.max(...vals, 0.0001);
  const steps = ['--seq-0', '--seq-1', '--seq-2', '--seq-3', '--seq-4', '--seq-5', '--seq-6'].map(css);
  const cell = (v) => {
    if (v === null) return '<td></td>';
    const idx = v === 0 ? 0 : Math.min(6, 1 + Math.floor((v / max) * 5.999));
    const fg = idx >= 4 ? '#fff' : 'inherit';
    return `<td style="background:${steps[idx]};color:${fg}" title="${v.toFixed(2)}%">${v === 0 ? '0' : v.toFixed(2)}</td>`;
  };
  $('c-cohort').innerHTML = `<table class="heat"><thead><tr><th scope="col">Cohort</th><th scope="col">Size</th>${cols.map((c) => `<th scope="col">M${c}</th>`).join('')}</tr></thead><tbody>${CUST.cohorts.rows.map((r) => `<tr><th scope="row">${r.cohort}</th><td>${fmtInt(r.size)}</td>${r.values.slice(1).map(cell).join('')}</tr>`).join('')}</tbody></table>`;
}

function renderProd() {
  const rows = selected({ ignoreCat: true });
  const g = groupBy(rows, (r) => r[2]);
  const total = [...g.values()].reduce((a, b) => a + b.revenue, 0);
  const known = [...g.entries()].filter(([k]) => !['unknown', '(uncategorised)'].includes(CUBE.categories[k])).map(([k, v]) => ({ k, ...v })).sort((a, b) => b.revenue - a.revenue);
  const knownTotal = known.reduce((a, b) => a + b.revenue, 0);
  let cum = 0, core = 0;
  const pareto = known.map((c, i) => { const before = cum / knownTotal; cum += c.revenue; if (before < 0.8) core = i + 1; return { label: catName(c.k), short: String(i + 1), v: cum / knownTotal, rev: c.revenue }; });
  tiles('prod-tiles', [
    { k: 'Categories with sales', v: fmtInt(known.length) },
    { k: 'Categories reaching 80% of revenue', v: fmtInt(core), s: 'ranked by revenue, categorised only' },
    { k: 'Top 10 categories, share of revenue', v: pct(known.slice(0, 10).reduce((a, b) => a + b.revenue, 0) / total) },
    { k: 'Revenue in scope', v: fmtRs(total) },
  ]);
  lineChart('c-pareto', pareto, { fmt: (v) => pct(v, 0), labelEvery: Math.max(1, Math.ceil(pareto.length / 12)), aria: 'Cumulative revenue share by category rank', maxV: 1,
    tipFmt: (d) => `<b>#${d.short} ${d.label}</b><br>${fmtR(d.rev)}<br>cumulative ${pct(d.v)}` });
  const svg = $('c-pareto').querySelector('svg');
  if (svg) {
    const vb = svg.viewBox.baseVal, y = vb.height - 28 - (vb.height - 38) * 0.8;
    svgEl('line', { x1: 56, x2: vb.width - 14, y1: y, y2: y, stroke: css('--series-2'), 'stroke-width': 1.5, 'stroke-dasharray': '4 4' }, svg);
    const t = svgEl('text', { x: vb.width - 16, y: y - 5, 'text-anchor': 'end', class: 'lbl-strong' }, svg); t.textContent = '80% of categorised revenue';
  }
  drawCatTable(known.map((c) => ({ name: catName(c.k), orders: c.orders, revenue: c.revenue, share: c.revenue / total, aov: c.revenue / c.orders,
    review: c.reviews ? c.review_sum / c.reviews : null, late: c.with_date ? c.late / c.with_date : null })));
}

function drawCatTable(items) {
  const [key, dir] = state.catSort;
  const q = ($('cat-search').value || '').toLowerCase();
  const list = items.filter((r) => r.name.toLowerCase().includes(q)).sort((a, b) => ((a[key] ?? -1) > (b[key] ?? -1) ? 1 : -1) * dir);
  const cols = [['name', 'Category'], ['orders', 'Orders'], ['revenue', 'Revenue'], ['share', 'Share'], ['aov', 'AOV'], ['review', 'Avg review'], ['late', 'Late rate']];
  $('t-cats').innerHTML = `<table><thead><tr>${cols.map(([k, l]) => `<th scope="col" class="sortable" data-k="${k}" aria-sort="${k === key ? (dir > 0 ? 'ascending' : 'descending') : 'none'}">${l}${k === key ? (dir > 0 ? ' ▲' : ' ▼') : ''}</th>`).join('')}</tr></thead><tbody>${list.map((r) => `<tr><th scope="row">${r.name}</th><td>${fmtInt(r.orders)}</td><td>${fmtR(r.revenue)}</td><td>${pct(r.share, 2)}</td><td>${fmtR(r.aov)}</td><td>${dec(r.review)}</td><td>${pct(r.late)}</td></tr>`).join('')}</tbody></table>`;
  $('t-cats').querySelectorAll('th.sortable').forEach((th) => th.addEventListener('click', () => {
    const k = th.dataset.k; state.catSort = [k, state.catSort[0] === k ? -state.catSort[1] : (k === 'name' ? 1 : -1)]; drawCatTable(items);
  }));
  $('cat-search').oninput = () => drawCatTable(items);
}

function renderOps() {
  const rows = selected(), s = sum(rows);
  tiles('ops-tiles', [
    { k: 'Late-delivery rate', v: pct(s.late / s.with_date, 2), s: 'delivered after the promised date' },
    { k: 'Average delivery time', v: dec(s.delivery_days / s.with_date, 1) + ' days' },
    { k: 'Average promised time', v: dec(s.promised_days / s.with_promise, 1) + ' days' },
    { k: 'Average review score', v: dec(s.review_sum / s.reviews, 3) + ' / 5' },
    { k: '1–2★ review rate', v: pct(s.neg / s.reviews, 2) },
    { k: 'Late share of 1–2★ reviews', v: pct(s.neg_late / s.neg) },
  ]);
  const ms = monthSeries(rows), every = Math.max(1, Math.ceil(ms.length / 8));
  const late = ms.map((d) => ({ label: monthLabel(d.m), short: d.m.slice(2).replace('-', '/'), v: d.s.with_date >= 20 ? d.s.late / d.s.with_date : null, n: d.s.with_date }));
  lineChart('c-late-month', late, { fmt: (v) => pct(v, 0), labelEvery: every, aria: 'Late-delivery rate by month', maxV: niceMax(Math.max(...late.map((d) => d.v || 0))),
    tipFmt: (d) => `<b>${d.label}</b><br>Late ${pct(d.v)}<br>${fmtInt(d.n)} delivered orders with a date` });
  table('t-late-month', ['Month', 'Late rate', 'Delivered with date'], late.map((d) => [d.label, d.v === null ? '— (under 20)' : pct(d.v), fmtInt(d.n)]));
  const rev = ms.map((d) => ({ label: monthLabel(d.m), short: d.m.slice(2).replace('-', '/'), v: d.s.reviews >= 20 ? d.s.review_sum / d.s.reviews : null, n: d.s.reviews }));
  lineChart('c-review-month', rev, { fmt: (v) => v.toFixed(1), labelEvery: every, aria: 'Average review score by month', min: 1, maxV: 5,
    tipFmt: (d) => `<b>${d.label}</b><br>Average ${dec(d.v, 2)} / 5<br>${fmtInt(d.n)} reviews` });
  const ot = [
    { label: 'On time · avg review', v: s.review_sum_ontime / s.rev_ontime / 5, raw: dec(s.review_sum_ontime / s.rev_ontime, 2) + ' / 5', n: s.rev_ontime, color: css('--series-1') },
    { label: 'Late · avg review', v: s.review_sum_late / s.rev_late / 5, raw: dec(s.review_sum_late / s.rev_late, 2) + ' / 5', n: s.rev_late, color: css('--series-2') },
    { label: 'On time · 1–2★ rate', v: s.neg_ontime / s.rev_ontime, raw: pct(s.neg_ontime / s.rev_ontime), n: s.rev_ontime, color: css('--series-1') },
    { label: 'Late · 1–2★ rate', v: s.neg_late_rev / s.rev_late, raw: pct(s.neg_late_rev / s.rev_late), n: s.rev_late, color: css('--series-2') },
  ];
  barList('c-ontime-late', ot, { fmt: (v) => '', aria: 'Reviews for on-time versus late deliveries', labelWidth: 150, tipFmt: (d) => `<b>${d.label}</b><br>${d.raw}<br>${fmtInt(d.n)} reviewed orders` });
  $('c-ontime-late').querySelectorAll('text.lbl').forEach((t, i) => { t.textContent = ot[i].raw; });
  table('t-ontime-late', ['Group', 'Value', 'Reviewed orders'], ot.map((d) => [d.label, d.raw, fmtInt(d.n)]));
  const reg = groupBy(selected({ ignoreGeo: true }), (r) => regionOf(r[1]));
  const lr = [...reg.entries()].map(([k, v]) => ({ label: k, v: v.late / v.with_date, n: v.with_date })).sort((a, b) => b.v - a.v);
  barList('c-late-region', lr, { fmt: (v) => pct(v), aria: 'Late-delivery rate by region', labelWidth: 100, tipFmt: (d) => `<b>${d.label}</b><br>Late ${pct(d.v)}<br>${fmtInt(d.n)} delivered orders` });
  table('t-late-region', ['Region', 'Late rate', 'Delivered with date'], lr.map((d) => [d.label, pct(d.v, 2), fmtInt(d.n)]));
}

function renderExp() {
  const res = EXP.results, names = { risk_model: 'Risk model (logistic regression)', closest_promise_first: 'Closest promise date first', oldest_open_first: 'Oldest open order first', random_expectation: 'Random (expected)' };
  const order = ['risk_model', 'closest_promise_first', 'oldest_open_first', 'random_expectation'];
  const colors = { risk_model: css('--series-1'), closest_promise_first: css('--series-2'), oldest_open_first: css('--text-muted'), random_expectation: css('--line') };
  barList('c-exp', order.map((k) => ({ label: names[k], v: res[k].precision_at_10, color: colors[k], k })), { fmt: (v) => v.toFixed(3), aria: 'Precision at 10 by strategy', labelWidth: 230,
    tipFmt: (d) => `<b>${d.label}</b><br>P@10 ${res[d.k].precision_at_10.toFixed(3)} · P@25 ${res[d.k].precision_at_25.toFixed(3)} · P@50 ${res[d.k].precision_at_50.toFixed(3)}` });
  table('t-exp', ['Strategy', 'P@10', 'P@25', 'P@50', 'R@10', 'R@25', 'R@50'], order.map((k) => [names[k], ...['precision_at_10', 'precision_at_25', 'precision_at_50', 'recall_at_10', 'recall_at_25', 'recall_at_50'].map((m) => (res[k][m] === undefined ? '—' : res[k][m].toFixed(3)))]));
  const b = EXP.paired_bootstrap;
  $('exp-boot').innerHTML = `<p class="note">Paired bootstrap over test days, precision differences (95% CI):</p><ul>${Object.entries(b).map(([k, v]) => `<li>${k.replace(/_/g, ' ')}: ${v.mean >= 0 ? '+' : ''}${v.mean.toFixed(3)} [${v.ci95[0].toFixed(3)}, ${v.ci95[1].toFixed(3)}]</li>`).join('')}</ul>`;
  $('exp-decision').innerHTML = '<strong>Decision.</strong> The risk model beats oldest-first by about 0.28 precision@10 but is statistically tied with the one-line closest-promise rule (−0.009, CI −0.028 to +0.012). Recommend the rule: it gets the same precision without a model to maintain.';
  $('exp-leak').innerHTML = (EXP.leakage_controls || []).map((t) => `<li>${t}</li>`).join('');
}

function renderKpi() {
  $('kpi-prov').textContent = `Engines: ${KPIS.provenance.engines.join(' · ')}. Mismatches: ${KPIS.provenance.mismatches}.`;
  const draw = () => {
    const q = ($('kpi-search').value || '').toLowerCase();
    const rows = KPIS.reconciliation.filter((r) => r.kpi.toLowerCase().includes(q));
    table('t-recon', ['KPI', 'pandas', 'PostgreSQL', 'DAX', 'Status'], rows.map((r) => [r.kpi, r.pandas, r.postgresql, r.dax, r.status.replace('✅', '✓ match')]));
  };
  $('kpi-search').oninput = draw;
  draw();
  $('t-dict').innerHTML = KPIS.dictionary.map((s) => `<h3>${s.section}</h3><div class="table-scroll"><table><thead><tr>${s.columns.map((c) => `<th scope="col">${c}</th>`).join('')}</tr></thead><tbody>${s.rows.map((r) => `<tr>${r.map((c, i) => (i === 0 ? `<th scope="row">${md(c)}</th>` : `<td style="text-align:left">${md(c)}</td>`)).join('')}</tr>`).join('')}</tbody></table></div>`).join('');
}

function md(s) {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/`([^`]+)`/g, '<code>$1</code>').replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>').replace(/\*([^*]+)\*/g, '<em>$1</em>').replace(/\[([^\]]+)\]\([^)]+\)/g, '$1');
}

load().catch((e) => { document.querySelector('main').insertAdjacentHTML('afterbegin', `<p class="scope-banner">Could not load dashboard data (${e.message}).</p>`); });
