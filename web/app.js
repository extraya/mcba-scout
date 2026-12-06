'use strict';
{
// ------------------------------------------------------------------ helpers
const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const num = v => v !== null && v !== undefined && !Number.isNaN(+v);
const f1 = (v, d = 1) => num(v) ? (+v).toFixed(d) : '–';
const sg = (v, d = 1) => num(v) ? ((v > 0 ? '+' : '') + (+v).toFixed(d)) : '–';
const pc = v => num(v) ? Math.round(v) + '%' : '–';
const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const POS_EN = { 'Холбогч': 'PG', 'Хамгаалагч': 'G', 'Довтлогч': 'F', 'Хүчний довтлогч': 'PF', 'Хөнгөн довтлогч': 'SF', 'Төвийн тоглогч': 'C' };
const localISO = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`; };
const TODAY = localISO();
const erf = x => { const k = 1 / (1 + 0.3275911 * Math.abs(x)); const y = 1 - (((((1.061405429 * k - 1.453152027) * k) + 1.421413741) * k - 0.284496736) * k + 0.254829592) * k * Math.exp(-x * x); return x >= 0 ? y : -y; };
const short = name => (name || '').split(' ')[0];

const S = { index: null, data: null, div: null, team: null, opp: null, auto: true, cache: {}, lang: 'mn' };

// i18n: t(key, params) fills {placeholders}; params go in as given, so callers escape them
const t = (k, p = {}) => String((window.I18N[S.lang] || {})[k] ?? window.I18N.en[k] ?? k).replace(/\{(\w+)\}/g, (_, n) => p[n] ?? '');
const fdate = d => { if (!d) return '–'; const [, m, dd] = d.split('-'); return S.lang === 'mn' ? `${m}.${dd}` : `${MONTHS[+m - 1]} ${+dd}`; };
const pos = p => S.lang === 'mn' ? (p || '–') : (POS_EN[p] || p || '–');
const streak = s => S.lang === 'mn' ? (s || '–') : (s || '–').replace(/(\d+)\s*хожигдол/i, 'L$1').replace(/(\d+)\s*хожил/i, 'W$1');
const last5 = arr => (arr || []).map(x => x === 'W' ? t('W') : t('L')).join('');
const dots = arr => (arr || []).length ? `<span class="dots" role="img" aria-label="${esc(last5(arr))}">${arr.map(x => `<i class="${x === 'W' ? 'dw' : 'dl'}"></i>`).join('')}</span>` : '–';
const streakTag = s => s ? `<span class="${/хожигдол/i.test(s) ? 'l' : 'w'}">${esc(streak(s))}</span>` : '–';
const wl = (a, b) => a > b ? t('W') : t('L');
const noteText = n => S.lang === 'mn' ? (n[2] || n[1]) : n[1];

// ------------------------------------------------------------------ tooltip
const tip = $('#tip');
document.addEventListener('mousemove', e => {
  const el = e.target.closest('[data-tip]');
  if (!el) { tip.hidden = true; return; }
  tip.innerHTML = el.getAttribute('data-tip');
  tip.hidden = false;
  const x = Math.min(e.clientX + 14, innerWidth - tip.offsetWidth - 8);
  const y = e.clientY + 16 + tip.offsetHeight > innerHeight ? e.clientY - tip.offsetHeight - 10 : e.clientY + 16;
  tip.style.left = x + 'px'; tip.style.top = y + 'px';
});
const tipAttr = html => `data-tip="${esc(html)}"`;

// ------------------------------------------------------------------ data access
async function getJSON(path) {
  if (S.cache[path]) return S.cache[path];
  const r = await fetch(path, { cache: 'no-cache' });
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return (S.cache[path] = await r.json());
}
const T = id => S.data.teams[id];
const tname = id => T(id)?.name ?? '?';
const logo = (id, cls = 'logo-s') => T(id)?.logo ? `<img class="${cls}" src="${esc(T(id).logo)}" alt="">` : '';
const divName = () => t('div_' + S.div);

function teamGames(id, finalOnly = true) {
  return S.data.games.filter(g => (g.home.id === id || g.away.id === id) && (!finalOnly || g.final)).map(g => {
    const home = g.home.id === id, me = home ? g.home : g.away, op = home ? g.away : g.home;
    return { ...g, isHome: home, opp: op.id, pts: me.score, opp_pts: op.score, per: me.periods || [], opp_per: op.periods || [] };
  });
}
function nextFixture(id) {
  const up = S.data.games.filter(g => !g.final && (g.home.id === id || g.away.id === id) && g.date >= TODAY).sort((a, b) => a.date.localeCompare(b.date));
  if (!up.length) return null;
  const g = up[0];
  return { game: g, opp: g.home.id === id ? g.away.id : g.home.id, home: g.home.id === id };
}
function predict(a, b, aHome) {
  const R = S.data.ratings, A = T(a)?.rating, B = T(b)?.rating;
  if (!R || !A || !B || !T(a).profile || !T(b).profile) return null;
  const ha = aHome == null ? 0 : (aHome ? R.hca : 0), hb = aHome == null ? 0 : (aHome ? 0 : R.hca);
  const pa = R.mu + A.off - B.def + ha, pb = R.mu + B.off - A.def + hb, m = pa - pb;
  return { pa, pb, m, wp: 0.5 * (1 + erf(m / (R.sigma * Math.SQRT2))) };
}
const hasData = id => !!T(id)?.profile;
function pctile(get, id, higher) {
  const vals = Object.keys(S.data.teams).map(x => get(T(x))).filter(num);
  const v = get(T(id));
  if (!num(v) || vals.length < 2) return null;
  const better = vals.filter(x => higher ? x < v : x > v).length;
  const ties = vals.filter(x => x === v).length - 1;
  return (better + ties / 2) / (vals.length - 1) * 100;
}

// ------------------------------------------------------------------ routing + pickers
function readURL() {
  const q = new URLSearchParams(location.search);
  return { div: q.get('div'), team: q.get('team'), opp: q.get('opp'), lang: q.get('lang') };
}
function writeURL() {
  const q = new URLSearchParams({ div: S.div, team: S.team });
  if (!S.auto && S.opp) q.set('opp', S.opp);
  if (S.lang !== 'mn') q.set('lang', S.lang);
  history.replaceState(null, '', `?${q}${location.hash}`);
  try { localStorage.setItem('mcba-pick', JSON.stringify({ div: S.div, team: S.team, lang: S.lang })); } catch (_) { /* storage may be blocked */ }
}
function staticText() {
  document.documentElement.lang = S.lang;
  for (const el of document.querySelectorAll('[data-i]')) el.textContent = t(el.dataset.i);
  for (const b of document.querySelectorAll('.lang button')) b.setAttribute('aria-pressed', String(b.dataset.lang === S.lang));
}
function fillPickers() {
  $('#selDiv').innerHTML = S.index.divisions.map(d => `<option value="${esc(d.code)}"${d.code === S.div ? ' selected' : ''}>${esc(t('div_' + d.code))}</option>`).join('');
  const ids = Object.values(S.data.teams).sort((a, b) => a.standing.rank - b.standing.rank);
  $('#selTeam').innerHTML = ids.map(x => `<option value="${esc(x.id)}"${x.id === S.team ? ' selected' : ''}>${esc(x.name)} (${x.standing.w}–${x.standing.l})</option>`).join('');
  const nf = nextFixture(S.team);
  const autoLab = nf ? t('autoNext', { opp: tname(nf.opp), d: fdate(nf.game.date) }) : t('autoStrong');
  $('#selOpp').innerHTML = `<option value="">${esc(autoLab)}</option>` + ids.filter(x => x.id !== S.team)
    .map(x => `<option value="${esc(x.id)}"${!S.auto && x.id === S.opp ? ' selected' : ''}>${esc(x.name)}</option>`).join('');
}
function autoOpponent() {
  const nf = nextFixture(S.team);
  if (nf) return nf.opp;
  const played = new Set(teamGames(S.team).map(g => g.opp));
  const pool = Object.values(S.data.teams).filter(x => x.id !== S.team && hasData(x.id));
  const unplayed = pool.filter(x => !played.has(x.id));
  const pick = (unplayed.length ? unplayed : pool).sort((a, b) => (b.rating?.net ?? -99) - (a.rating?.net ?? -99))[0];
  return pick?.id ?? Object.keys(S.data.teams).find(x => x !== S.team);
}
async function setDivision(code, keepTeam) {
  S.div = code;
  S.data = await getJSON(`data/${code}.json`);
  if (!keepTeam || !S.data.teams[S.team]) {
    const ranked = Object.values(S.data.teams).sort((a, b) => a.standing.rank - b.standing.rank);
    S.team = (S.index.default.division === code && S.data.teams[S.index.default.team]) ? S.index.default.team : ranked[0].id;
  }
}

// ------------------------------------------------------------------ hero
function renderHero() {
  const tm = T(S.team), p = tm.profile, o = T(S.opp);
  const nf = nextFixture(S.team), isNext = nf && nf.opp === S.opp;
  const pr = predict(S.team, S.opp, isNext ? nf.home : null);
  const n = Object.keys(S.data.teams).length;
  const rk = Object.values(S.data.teams).filter(x => x.rating && x.profile).sort((a, b) => b.rating.net - a.rating.net).findIndex(x => x.id === S.team) + 1;
  const ctx = isNext
    ? `${fdate(nf.game.date)} · ${esc((nf.game.status || '').split('·').pop().trim())} · ${t('homeAt', { ha: nf.home ? t('home') : t('away'), v: esc(nf.game.venue || '–') })}`
    : (nf ? t('ctxHypo', { opp: esc(tname(nf.opp)), d: fdate(nf.game.date) }) : t('ctxNone'));
  const h2h = teamGames(S.team).filter(g => g.opp === S.opp);
  const rec = `${tm.standing.w}–${tm.standing.l}`;
  const headline = !p ? t('headNone', { team: esc(tm.name) })
    : pr ? t(pr.m >= 0 ? 'headFav' : 'headDog', { team: esc(tm.name), rec, m: Math.abs(pr.m).toFixed(0), opp: esc(short(o.name)) })
      : `${esc(tm.name)} ${rec}`;
  $('#hero').innerHTML = `<div class="hgrid">
   <div>
    <p class="small">${t('heroSrc', { div: esc(divName()), d: esc(S.data.updated.replace('T', ' ').slice(0, 16)) })}</p>
    <div class="tname">${logo(S.team, '')}<h1>${headline}</h1></div>
    ${p ? `<div class="kpis">
      <div class="kpi"><b>${rec}</b><span>${t('kRecord', { r: tm.standing.rank })}</span></div>
      <div class="kpi"><b>${sg(p.margin)}</b><span>${t('kMargin', { a: f1(p.ppg), b: f1(p.opp_ppg) })}</span></div>
      <div class="kpi"><b>${sg(tm.rating?.net)}</b><span>${t('kNet', { r: rk, n })}</span></div>
      <div class="kpi"><b class="kstreak">${esc(streak(tm.standing.streak))}</b><span>${t('kStreak')}</span>${dots(tm.standing.last5)}</div>
    </div>` : `<p class="small">${t('noGamesYet')}</p>`}
    <p class="small">${t('coach', { c: esc(tm.coach || '–') })} · ${esc(tm.full_name || '')}${tm.achievements?.length ? ' · ' + esc(tm.achievements[0]) : ''}</p>
   </div>
   <div class="board">
    <p class="small" style="margin-top:0">${isNext ? t('boardNext') : t('boardSel')}</p>
    <div class="vs">
      <div class="side">${logo(S.team, '')}<b>${esc(tm.name)}</b></div>
      <div class="score">${pr ? `${pr.pa.toFixed(0)}<span class="muted">–</span>${pr.pb.toFixed(0)}` : t('vs')}</div>
      <div class="side">${logo(S.opp, '')}<b>${esc(o.name)}</b></div>
    </div>
    <p class="meta">${ctx}</p>
    ${pr ? `<div class="wp" role="img" aria-label="${Math.round(pr.wp * 100)}% – ${Math.round((1 - pr.wp) * 100)}%">
      <span class="u" style="width:${Math.max(pr.wp * 100, 14)}%">${esc(short(tm.name))} ${Math.round(pr.wp * 100)}%</span>
      <span class="t" style="width:${Math.max((1 - pr.wp) * 100, 14)}%">${Math.round((1 - pr.wp) * 100)}% ${esc(short(o.name))}</span></div>
      <p class="small">${t('wpNote', { s: f1(S.data.ratings.sigma, 0) })}</p>` : `<p class="small">${t('noProj')}</p>`}
    ${h2h.length ? `<p class="small">${t('met', { g: h2h.map(g => `${fdate(g.date)} <b class="${g.pts > g.opp_pts ? 'w' : 'l'}">${wl(g.pts, g.opp_pts)} ${g.pts}–${g.opp_pts}</b>`).join(', ') })}</p>` : ''}
   </div></div>`;
}

// ------------------------------------------------------------------ matchup
const METRICS = [
  ['m_net', x => x.rating?.net, true, 1, true],
  ['m_ppg', x => x.profile?.ppg, true, 1],
  ['m_opp', x => x.profile?.opp_ppg, false, 1],
  ['m_ortg', x => x.profile?.off?.ortg, true, 1],
  ['m_drtg', x => x.profile?.def?.ortg, false, 1],
  ['m_efg', x => x.profile?.off?.efg_pct, true, 1],
  ['m_tp', x => x.profile?.off?.tp_pct, true, 1],
  ['m_ft', x => x.profile?.off?.ft_pct, true, 1],
  ['m_ftr', x => x.profile?.off?.ft_rate, true, 0],
  ['m_tov', x => x.profile?.off?.tov_pct, false, 1],
  ['m_oreb', x => x.profile?.oreb_pct, true, 0],
  ['m_dreb', x => x.profile?.dreb_pct, true, 0],
  ['m_oefg', x => x.profile?.def?.efg_pct, false, 1],
  ['m_forced', x => x.profile?.def?.tov_pct, true, 1],
  ['m_pf', x => x.profile?.pf_pg, false, 1],
  ['m_q4', x => x.profile?.q_diff?.[3], true, 1, true],
];
function tape() {
  const a = T(S.team), b = T(S.opp);
  const rows = METRICS.map(([key, get, hi, d, signed]) => {
    const va = get(a), vb = get(b);
    if (!num(va) && !num(vb)) return '';
    const pa = pctile(get, S.team, hi), pb = pctile(get, S.opp, hi);
    const winA = num(va) && num(vb) && va !== vb && ((va > vb) === hi);
    const winB = num(va) && num(vb) && va !== vb && !winA;
    const fmt = v => signed ? sg(v, d) : f1(v, d);
    return `<div class="trow">
      <span class="v left${winA ? ' win' : ''}">${fmt(va)}</span>
      <span class="bar l" ${tipAttr(t('betterThan', { t: esc(a.name), v: fmt(va), p: pc(pa) }))}><span style="width:${pa ?? 0}%"></span></span>
      <span class="lab">${t(key)}</span>
      <span class="bar r" ${tipAttr(t('betterThan', { t: esc(b.name), v: fmt(vb), p: pc(pb) }))}><span style="width:${pb ?? 0}%"></span></span>
      <span class="v${winB ? ' win' : ''}">${fmt(vb)}</span></div>`;
  }).join('');
  return `<div class="thead"><span></span><span class="r">${esc(short(a.name))}</span><span></span><span>${esc(short(b.name))}</span><span></span></div>
    <div class="tape">${rows}</div>
    <p class="small">${t('tapeNote', { a: esc(short(a.name)), na: a.profile?.off?.games ?? 0, b: esc(short(b.name)), nb: b.profile?.off?.games ?? 0 })}</p>`;
}

const FACTORS = [
  ['f_shoot', 'u_efg', x => x.profile?.off?.efg_pct, x => x.profile?.def?.efg_pct, true],
  ['f_tov', 'u_tov', x => x.profile?.off?.tov_pct, x => x.profile?.def?.tov_pct, false],
  ['f_oreb', 'u_oreb', x => x.profile?.oreb_pct, x => num(x.profile?.dreb_pct) ? 100 - x.profile.dreb_pct : null, true],
  ['f_ft', 'u_ft', x => x.profile?.off?.ft_rate, x => x.profile?.def?.ft_rate, true],
];
function factorPanel(offId, defId, weDefend = false) {
  const all = Object.values(S.data.teams);
  return FACTORS.map(([nm, unit, getO, getD, hi]) => {
    const vo = getO(T(offId)), vd = getD(T(defId));
    const vals = all.flatMap(x => [getO(x), getD(x)]).filter(num);
    if (!vals.length) return '';
    const avgs = all.map(getO).filter(num);
    const avg = avgs.reduce((s, x) => s + x, 0) / (avgs.length || 1);
    let lo = Math.min(...vals), hiV = Math.max(...vals);
    const pad = (hiV - lo) * 0.08 || 1; lo -= pad; hiV += pad;
    const exp = num(vo) && num(vd) ? vo + vd - avg : null;
    if (num(exp)) { lo = Math.min(lo, exp - pad); hiV = Math.max(hiV, exp + pad); }
    const x = v => Math.max(0, Math.min(100, (v - lo) / (hiV - lo) * 100)).toFixed(1);
    const good = num(exp) ? (((exp > avg) === hi) !== weDefend) : null;
    const strong = num(exp) && Math.abs(exp - avg) > Math.abs(avg) * 0.08;
    const verdict = good === null ? `<span class="verdict">${t('noTracked')}</span>`
      : `<span class="verdict ${good ? 'good' : 'bad'}">${good ? t('edge') : t('disadv')}${strong ? '' : t('slight')}: ${t('expect', { e: f1(exp), a: f1(avg) })}</span>`;
    return `<div class="ffrow"><div class="nm">${t(nm)}<small>${t(unit)}</small></div><div>
      <div class="track">
        <span class="ax"></span><span class="avg" style="left:${x(avg)}%" ${tipAttr(t('leagueAvg', { v: f1(avg) }))}></span>
        ${num(vo) ? `<span class="dot o" style="left:${x(vo)}%" ${tipAttr(t('offTip', { t: esc(T(offId).name), v: f1(vo) }))}></span>` : ''}
        ${num(vd) ? `<span class="dot d" style="left:${x(vd)}%" ${tipAttr(t('defTip', { t: esc(T(defId).name), v: f1(vd) }))}></span>` : ''}
        ${num(exp) ? `<span class="dot e" style="left:${x(exp)}%" ${tipAttr(t('expTip', { v: f1(exp) }))}></span>` : ''}
      </div>${verdict}</div></div>`;
  }).join('');
}

function quarterChart(el) {
  const a = T(S.team).profile, b = T(S.opp).profile;
  if (!a || !b) { el.innerHTML = `<div class="empty">${t('qEmpty')}</div>`; return; }
  const draw = () => {
    const W = el.clientWidth, H = el.clientHeight, padL = 36, padB = 26, padT = 14;
    const vals = [...a.q_diff, ...b.q_diff].filter(num);
    const m = Math.max(4, ...vals.map(Math.abs)) * 1.15;
    const y = v => padT + (H - padT - padB) / 2 - v / m * (H - padT - padB) / 2;
    const gw = (W - padL) / 4, bw = Math.min(46, gw / 3.2);
    let s = `<line x1="${padL}" x2="${W}" y1="${y(0)}" y2="${y(0)}" stroke="currentColor" opacity=".35"/>`;
    for (const tk of [m / 1.15, -m / 1.15].map(v => Math.round(v))) s += `<text class="mut" x="${padL - 6}" y="${y(tk) + 4}" text-anchor="end" font-size="12">${sg(tk, 0)}</text>`;
    for (let q = 0; q < 4; q++) {
      const cx = padL + gw * q + gw / 2;
      [[a, 'var(--us)', -1, S.team], [b, 'var(--them)', 1, S.opp]].forEach(([p, col, side, id]) => {
        const v = p.q_diff[q]; if (!num(v)) return;
        const x0 = cx + side * (bw / 2 + 1) - bw / 2, y0 = Math.min(y(0), y(v)), h = Math.max(1, Math.abs(y(v) - y(0)));
        const r = Math.min(4, h / 2), top = v >= 0;
        const path = top ? `M${x0},${y0 + h}V${y0 + r}q0,-${r} ${r},-${r}h${bw - 2 * r}q${r},0 ${r},${r}V${y0 + h}Z`
          : `M${x0},${y0}V${y0 + h - r}q0,${r} ${r},${r}h${bw - 2 * r}q${r},0 ${r},-${r}V${y0}Z`;
        s += `<path d="${path}" fill="${col}" ${tipAttr(t('qTip', { t: esc(T(id).name), q: q + 1, f: f1(p.q_for[q]), a: f1(p.q_against[q]), d: sg(v) }))}/>`;
        s += `<text x="${x0 + bw / 2}" y="${top ? y(v) - 5 : y(v) + 14}" text-anchor="middle" font-size="12">${sg(v)}</text>`;
      });
      s += `<text class="mut" x="${cx}" y="${H - 6}" text-anchor="middle" font-size="13">${t('qLab', { q: q + 1 })}</text>`;
    }
    el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(t('qTitle'))}">${s}</svg>`;
  };
  new ResizeObserver(draw).observe(el);
}

function matchupNotes() {
  const a = T(S.team), b = T(S.opp), out = [];
  const pa = a.profile, pb = b.profile;
  if (!pa || !pb) return out;
  const A = short(a.name), B = short(b.name);
  const ga = teamGames(S.team), gb = teamGames(S.opp);
  const common = gb.filter(g => g.opp !== S.team && ga.some(x => x.opp === g.opp)).map(g => {
    const mine = ga.filter(x => x.opp === g.opp).map(x => x.pts - x.opp_pts);
    return `${tname(g.opp)}: ${B} ${sg(g.pts - g.opp_pts, 0)}, ${A} ${mine.map(m => sg(m, 0)).join('/')}`;
  });
  if (common.length) out.push(['compare', t('nCommon', { l: common.join('; ') })]);
  if (pa.q_diff?.every(num) && pb.q_diff?.every(num)) {
    const gap = pa.q_diff.map((v, i) => v - pb.q_diff[i]);
    const best = gap.indexOf(Math.max(...gap)), worst = gap.indexOf(Math.min(...gap));
    out.push(['style', t('nQuarter', { q: best + 1, a: A, va: sg(pa.q_diff[best]), b: B, vb: sg(pb.q_diff[best]), w: worst + 1 })]);
  }
  const ta = pa.off?.poss_pg, tb = pb.off?.poss_pg;
  if (num(ta) && num(tb) && Math.abs(ta - tb) >= 5) out.push(['style', t(ta > tb ? 'nTempoFast' : 'nTempoSlow', { a: A, ta: f1(ta, 0), b: B, tb: f1(tb, 0) })]);
  const za = pa.pts_share?.three, zb = pb.opp_pts_share?.three;
  if (num(za) && num(zb) && za > 38 && zb > 38) out.push(['edge', t('nThree', { a: A, za: f1(za, 0), b: B, zb: f1(zb, 0) })]);
  const fb = (b.players || []).filter(p => p.gp >= 2 && p.pf_pg >= 3.5 && p.ppg >= 6);
  if (fb.length) out.push(['edge', t('nFoul', { l: fb.map(p => `${p.name} (${f1(p.pf_pg)})`).join(', ') })]);
  return out;
}
function notesList(notes) {
  return `<ul class="notes">${notes.map(([tag, text]) => `<li><span class="tag t-${esc(tag)}">${t('tag_' + tag)}</span><span>${esc(text)}</span></li>`).join('')}</ul>`;
}
function renderMatchup() {
  const a = T(S.team), b = T(S.opp), el = $('#s-matchup');
  if (!a.profile || !b.profile) {
    el.innerHTML = `<h2>${t('navMatchup')}</h2><div class="empty">${t('mEmpty', { t: esc(!a.profile ? a.name : b.name), div: esc(divName()) })}</div>`;
    return;
  }
  const oppNotes = (b.notes || []).map(n => [n[0], noteText(n)]);
  el.innerHTML = `<h2>${t('mTitle', { a: esc(short(a.name)), b: esc(short(b.name)) })}</h2>
   <div class="legend"><span><i class="i-us"></i>${esc(a.name)}</span><span><i class="i-them"></i>${esc(b.name)}</span></div>
   <div class="duo">
     <div><h3>${t('tape')}</h3>${tape()}</div>
     <div><h3>${t('ourOff')}</h3>${factorPanel(S.team, S.opp)}
       <h3>${t('theirOff')}</h3>${factorPanel(S.opp, S.team, true)}
       <p class="small">${t('ffNote')}</p></div>
   </div>
   <div class="duo">
     <div><h3>${t('qTitle')}</h3><div class="fig qfig" id="qfig"></div></div>
     <div><h3>${t('plan', { b: esc(short(b.name)) })}</h3>${notesList([...matchupNotes(), ...oppNotes])}</div>
   </div>`;
  quarterChart($('#qfig'));
}

// ------------------------------------------------------------------ shooting: 2PT / 3PT / FT
const SHOT = ['two', 'three', 'ft'];
// per-game [made, attempted] from an off/def block (tracked games only)
function shotLine(o) {
  const a2 = (o.fga_pg || 0) - (o.tpa_pg || 0);
  return { two: [(o.two_pct || 0) * a2 / 100, a2], three: [(o.tp_pct || 0) * (o.tpa_pg || 0) / 100, o.tpa_pg || 0], ft: [(o.ft_pct || 0) * (o.fta_pg || 0) / 100, o.fta_pg || 0] };
}
function leagueShooting() {
  const s = { two: [0, 0], three: [0, 0], ft: [0, 0] };
  for (const tm of Object.values(S.data.teams)) {
    const o = tm.profile?.off; if (!o?.games) continue;
    const l = shotLine(o);
    for (const k of SHOT) { s[k][0] += l[k][0] * o.games; s[k][1] += l[k][1] * o.games; }
  }
  return Object.fromEntries(SHOT.map(k => [k, s[k][1] ? s[k][0] / s[k][1] * 100 : null]));
}
// made per game, every finished game (box score)
function madePanel() {
  const bl = S.data.baseline || {}, rows = [[S.team, '--us'], [S.opp, '--them']];
  const max = k => Math.max(1, ...rows.map(([id]) => T(id).profile?.made_pg?.[k] || 0), bl[k + '_made_pg'] || 0) * 1.1;
  return SHOT.map(k => {
    const lg = bl[k + '_made_pg'], mx = max(k);
    return `<div class="sgroup"><div class="sk">${t('sh_' + k)} <span class="small">${t('league')} ${f1(lg)}</span></div>${rows.map(([id, col]) => {
      const tm = T(id), v = tm.profile?.made_pg?.[k], gp = tm.profile?.gp || 0;
      return `<div class="srow" ${tipAttr(t('sTipMade', { t: esc(tm.name), k: t('sh_' + k), v: f1(v), n: gp, l: f1(lg) }))}><span class="who">${esc(short(tm.name))}</span>
        <div class="strack"><span style="width:${num(v) ? v / mx * 100 : 0}%;background:var(${col})"></span>${num(lg) ? `<i style="left:${lg / mx * 100}%"></i>` : ''}</div>
        <span class="sv"><b>${f1(v)}</b> ${t('perG')}</span></div>`;
    }).join('')}</div>`;
  }).join('');
}
// percentages: only fully tracked games log attempts
function pctPanel() {
  const lg = leagueShooting();
  const row = (id, k) => {
    const tm = T(id), o = tm.profile?.off, us = id === S.team;
    if (!o?.games) return `<div class="srow"><span class="who">${esc(short(tm.name))}</span><div class="strack"></div><span class="sv muted">–</span></div>`;
    const [m, at] = shotLine(o)[k], p = at ? m / at * 100 : null;
    const tipTxt = t('sTipPct', { t: esc(tm.name), k: t('sh_' + k), p: pc(p), m: f1(m, 0), a: f1(at, 0), n: o.games, l: pc(lg[k]) });
    return `<div class="srow" ${tipAttr(tipTxt)}><span class="who">${esc(short(tm.name))}</span>
      <div class="strack"><span style="width:${Math.min(100, p || 0)}%;background:var(${us ? '--us' : '--them'})"></span>${num(lg[k]) ? `<i style="left:${lg[k]}%"></i>` : ''}</div>
      <span class="sv"><b>${pc(p)}</b> ${f1(m * o.games, 0)}/${f1(at * o.games, 0)}</span></div>`;
  };
  return SHOT.map(k => `<div class="sgroup"><div class="sk">${t('sh_' + k)} <span class="small">${t('league')} ${pc(lg[k])}</span></div>${row(S.team, k)}${row(S.opp, k)}</div>`).join('');
}
function mixBar(name, share, colVar) {
  if (!share) return `<div class="mixrow"><span class="who">${esc(name)}</span><div class="empty">–</div></div>`;
  const seg = SHOT.map((k, i) => [k, share[k] || 0, [100, 68, 40][i]]);
  return `<div class="mixrow"><span class="who">${esc(name)}</span><div class="dist">${seg.map(([k, v, w]) =>
    `<span style="width:${v}%;background:color-mix(in srgb,${colVar} ${w}%,#5a6172)" ${tipAttr(t('sTipMix', { t: esc(name), k: t('sh_' + k), p: pc(v) }))}>${v >= 12 ? t('s_' + k) + ' ' + pc(v) : ''}</span>`).join('')}</div></div>`;
}
function playerShooting(id) {
  const pl = (T(id).players || []).filter(p => p.made && (p.made.two || p.made.three || p.made.ft)).slice(0, 8);
  if (!pl.length) return `<div class="empty">–</div>`;
  return `<div class="scroll"><table class="zt"><thead><tr><th>${t('player')}</th><th class="n">${t('gpH')}</th><th class="n">${t('s_two')}</th><th class="n">${t('s_three')}</th><th class="n">${t('s_ft')}</th></tr></thead><tbody>
   ${pl.map(p => `<tr><td>#${esc(p.number)} ${esc(p.name)}</td><td class="n">${p.gp}</td>${SHOT.map(k => `<td class="n">${p.made[k]}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}
function renderShots() {
  const a = T(S.team), b = T(S.opp), bl = S.data.baseline || {};
  const lgMix = num(bl.three_share) ? { two: 100 - bl.three_share - bl.ft_share, three: bl.three_share, ft: bl.ft_share } : null;
  $('#s-shots').innerHTML = `<h2>${t('sTitle')}</h2><p class="small">${t('sNote')}</p>
   <div class="legend"><span><i class="i-us"></i>${esc(a.name)}</span><span><i class="i-them"></i>${esc(b.name)}</span><span><i class="i-lg"></i>${t('league')}</span></div>
   <div class="duo">
     <div><h3>${t('sMade', { n: '' })}</h3>${madePanel()}</div>
     <div><h3>${t('sMix')}</h3>${mixBar(short(a.name), a.profile?.pts_share, 'var(--us)')}${mixBar(short(b.name), b.profile?.pts_share, 'var(--them)')}${mixBar(t('league'), lgMix, '#8a91a3')}
       <p class="small">${t('sMixNote')}</p>
       <h3>${t('sPct')}</h3><p class="small">${t('sPctNote', { a: esc(short(a.name)), na: a.profile?.off?.games || 0, b: esc(short(b.name)), nb: b.profile?.off?.games || 0 })}</p>${pctPanel()}</div>
   </div>
   <div class="duo">
     <div><h3>${t('sPlayers', { t: esc(a.name) })}</h3>${playerShooting(S.team)}</div>
     <div><h3>${t('sPlayers', { t: esc(b.name) })}</h3>${playerShooting(S.opp)}</div>
   </div><p class="small">${t('sPlNote')}</p>`;
}

// ------------------------------------------------------------------ players
function distBar(id, colVar) {
  const pl = (T(id).players || []).filter(p => p.share > 0);
  if (!pl.length) return `<div class="empty">${t('pNoData')}</div>`;
  const top = pl.slice(0, 5), rest = pl.slice(5).reduce((s, p) => s + p.share, 0);
  const seg = [...top.map((p, i) => [p.name, p.share, 100 - i * 13]), ...(rest > 0 ? [[t('others'), rest, 28]] : [])];
  return `<div class="dist">${seg.map(([n, sh, k]) => `<span style="width:${sh}%;background:color-mix(in srgb,${colVar} ${k}%,#5a6172)" ${tipAttr(t('shareTip', { n: esc(n), s: f1(sh, 0) }))}>${sh >= 13 ? esc(n.split(' ').pop()) + ' ' + f1(sh, 0) + '%' : ''}</span>`).join('')}</div>`;
}
function pcard(p, us) {
  const sh = (a, b) => b ? `${a}/${b}` : '–';
  return `<div class="pcard${us ? ' us' : ''}"><div class="pn">#${esc(p.number)} ${esc(p.name)}${p.captain ? '<span class="cap">C</span>' : ''}</div>
   <div class="small">${esc(pos(p.position))} · ${p.height_m ? f1(p.height_m, 2) + ' m' : '–'} · ${t('gp', { n: p.gp })}</div>
   <div class="pp">${f1(p.ppg)}<small>${t('ppg', { s: pc(p.share) })}</small></div>
   <dl><dt>${t('REB')}</dt><dt>${t('AST')}</dt><dt>${t('STL')}</dt><dd>${f1(p.rpg)}</dd><dd>${f1(p.apg)}</dd><dd>${f1(p.spg)}</dd>
   <dt>${t('TP')}</dt><dt>${t('TS')}</dt><dt>${t('PF')}</dt><dd>${sh(p.tp?.[0], p.tp?.[1])}</dd><dd>${pc(p.ts_pct)}</dd><dd>${f1(p.pf_pg)}</dd></dl>
   ${p.gp_tr < p.gp ? `<p class="small">${t('fromTracked', { n: p.gp_tr })}</p>` : ''}</div>`;
}
function renderPlayers() {
  const a = T(S.team), b = T(S.opp), none = `<div class="empty">${t('pNoData')}</div>`;
  $('#s-players').innerHTML = `<h2>${t('pTitle')}</h2>
   <div class="duo"><div><h3>${t('pShare', { t: esc(a.name) })}</h3>${distBar(S.team, 'var(--us)')}</div>
   <div><h3>${t('pShare', { t: esc(b.name) })}</h3>${distBar(S.opp, 'var(--them)')}</div></div>
   <h3>${t('pStop', { t: esc(b.name) })}</h3><div class="cards">${(b.players || []).slice(0, 5).map(p => pcard(p, false)).join('') || none}</div>
   <h3>${t('pOurs', { t: esc(a.name) })}</h3><div class="cards">${(a.players || []).slice(0, 5).map(p => pcard(p, true)).join('') || none}</div>`;
}

// ------------------------------------------------------------------ game flow
function flowSVG(el, g, id) {
  const draw = () => {
    const W = el.clientWidth, H = el.clientHeight, home = g.home.id === id;
    const pts = (g.tl || []).map(([tt, h, a]) => [tt, home ? h - a : a - h]);
    if (pts.length < 2) { el.innerHTML = `<p class="small">${t('noPbp')}</p>`; return; }
    const tMax = Math.max(...pts.map(p => p[0]), 2400), m = Math.max(8, ...pts.map(p => Math.abs(p[1])));
    const x = v => v / tMax * W, y = v => H / 2 - v / m * (H / 2 - 6);
    let d = `M0,${y(0)}`, prev = 0;
    for (const [tt, v] of pts) { d += `H${x(tt).toFixed(1)}V${y(v).toFixed(1)}`; prev = v; }
    d += `H${W}`;
    const area = `${d}V${y(0)}H0Z`, cid = `${g.id}-${id.slice(0, 4)}`;
    const qs = [600, 1200, 1800].filter(q => q < tMax).map(q => `<line x1="${x(q)}" x2="${x(q)}" y1="0" y2="${H}" stroke="currentColor" opacity=".12"/>`).join('');
    const maxLead = Math.max(0, ...pts.map(p => p[1])), maxTrail = Math.min(0, ...pts.map(p => p[1]));
    el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(t('fTitle'))}">
      <defs><clipPath id="up-${cid}"><rect x="0" y="0" width="${W}" height="${y(0)}"/></clipPath><clipPath id="dn-${cid}"><rect x="0" y="${y(0)}" width="${W}" height="${H}"/></clipPath></defs>
      ${qs}<line x1="0" x2="${W}" y1="${y(0)}" y2="${y(0)}" stroke="currentColor" opacity=".35"/>
      <path d="${area}" fill="var(--hot)" opacity=".35" clip-path="url(#up-${cid})"/><path d="${area}" fill="var(--cold)" opacity=".35" clip-path="url(#dn-${cid})"/>
      <path d="${d}" fill="none" stroke="var(--ink)" stroke-width="1.5"/>
      <text x="4" y="13" font-size="11" class="mut">${t('ledBy', { n: maxLead })}</text><text x="4" y="${H - 4}" font-size="11" class="mut">${t('trailedBy', { n: -maxTrail })}</text>
      <rect x="0" y="0" width="${W}" height="${H}" fill="transparent" ${tipAttr(t('flowTip', { a: maxLead, b: -maxTrail, c: sg(prev, 0) }))}/></svg>`;
  };
  new ResizeObserver(draw).observe(el);
}
function renderFlow() {
  const blocks = [S.opp, S.team].map(id => {
    const gs = teamGames(id).slice(-4).reverse();
    return `<h3>${t('fRecent', { t: esc(T(id).name) })}</h3>
     ${gs.length ? `<div class="flows">${gs.map(g => `<div class="flow"><h4>${fdate(g.date)} ${g.isHome ? t('vs') : t('at')} ${esc(tname(g.opp))} · <span class="${g.pts > g.opp_pts ? 'w' : 'l'}">${wl(g.pts, g.opp_pts)} ${g.pts}–${g.opp_pts}</span></h4>
       <div class="fig flowfig" data-g="${esc(g.id)}" data-t="${esc(id)}"></div>
       <p class="small">${t('byQ', { a: g.per.join('–'), b: g.opp_per.join('–') })} · ${g.tracked ? t('full') : t('ptsOnly')} · <a href="https://mcba.mn/games/${esc(g.id)}" target="_blank" rel="noopener">${t('gameCentre')}</a></p></div>`).join('')}</div>`
      : `<div class="empty">${t('noGames')}</div>`}`;
  }).join('');
  $('#s-flow').innerHTML = `<h2>${t('fTitle')}</h2><p class="small">${t('fNote')}</p>${blocks}`;
  for (const el of document.querySelectorAll('.flowfig')) flowSVG(el, S.data.games.find(g => g.id === el.dataset.g), el.dataset.t);
}

// ------------------------------------------------------------------ league
function scatter(el) {
  const teams = Object.values(S.data.teams).filter(x => x.rating && x.profile);
  const draw = () => {
    const W = el.clientWidth, H = el.clientHeight, pad = 40;
    const xs = teams.map(x => x.rating.off), ys = teams.map(x => x.rating.def);
    const mx = Math.max(4, ...xs.map(Math.abs)) * 1.15, my = Math.max(4, ...ys.map(Math.abs)) * 1.15;
    const x = v => pad + (v + mx) / (2 * mx) * (W - pad * 1.5), y = v => (H - pad) - (v + my) / (2 * my) * (H - pad * 1.6);
    let s = `<line x1="${x(0)}" x2="${x(0)}" y1="10" y2="${H - pad}" stroke="currentColor" opacity=".25"/>
     <line x1="${pad}" x2="${W}" y1="${y(0)}" y2="${y(0)}" stroke="currentColor" opacity=".25"/>
     <text class="mut" x="${W - 4}" y="${H - pad + 18}" text-anchor="end" font-size="12">${t('betterOff')}</text>
     <text class="mut" x="${x(0) + 6}" y="20" font-size="12">${t('betterDef')}</text>
     <text class="mut" x="${W - 4}" y="22" text-anchor="end" font-size="12">${t('bothGood')}</text>`;
    const hlFirst = (a, b) => (a.id === S.team || a.id === S.opp) - (b.id === S.team || b.id === S.opp);
    for (const tm of teams.sort(hlFirst)) {
      const hl = tm.id === S.team ? 'var(--us)' : tm.id === S.opp ? 'var(--them)' : null;
      s += `<circle cx="${x(tm.rating.off)}" cy="${y(tm.rating.def)}" r="${hl ? 9 : 6}" fill="${hl || 'var(--muted)'}" opacity="${hl ? 1 : .55}" stroke="var(--bg)" stroke-width="2"
        ${tipAttr(t('mapTip', { t: esc(tm.name), r: `${tm.standing.w}–${tm.standing.l}`, o: sg(tm.rating.off), d: sg(tm.rating.def), n: sg(tm.rating.net) }))}/>`;
      if (hl) s += `<text x="${x(tm.rating.off) + 13}" y="${y(tm.rating.def) + 4}" font-size="14" font-weight="600">${esc(short(tm.name))}</text>`;
    }
    el.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(t('map'))}">${s}</svg>`;
  };
  new ResizeObserver(draw).observe(el);
}
function seasonPath() {
  const played = teamGames(S.team);
  const rows = Object.values(S.data.teams).filter(x => x.id !== S.team).map(tm => {
    const fx = S.data.games.filter(g => !g.final && g.date >= TODAY && ((g.home.id === S.team && g.away.id === tm.id) || (g.away.id === S.team && g.home.id === tm.id)))[0];
    const res = played.filter(g => g.opp === tm.id);
    const pr = predict(S.team, tm.id, fx ? fx.home.id === S.team : null);
    const st = res.length ? res.map(g => `<b class="${g.pts > g.opp_pts ? 'w' : 'l'}">${wl(g.pts, g.opp_pts)} ${g.pts}–${g.opp_pts}</b>`).join(' ')
      : fx ? `${fdate(fx.date)} · ${fx.home.id === S.team ? t('home') : t('away')}` : t('notSched');
    return { tm, pr, st, order: fx ? 0 : res.length ? 2 : 1, date: fx?.date || '' };
  }).sort((a, b) => a.order - b.order || a.date.localeCompare(b.date) || (a.pr?.wp ?? 1) - (b.pr?.wp ?? 1));
  return `<div class="path">${rows.map(r => `<button type="button" class="prow${r.tm.id === S.opp ? ' sel' : ''}" data-opp="${esc(r.tm.id)}">
     <span>${logo(r.tm.id)}${esc(r.tm.name)}</span><span class="st">${r.st}</span>
     <span class="wpbar"><span class="bar" ${tipAttr(r.pr ? t('projTip', { a: r.pr.pa.toFixed(0), b: r.pr.pb.toFixed(0) }) : t('noData'))}><span style="width:${r.pr ? r.pr.wp * 100 : 0}%;background:var(--us)"></span></span>
     <span class="n">${r.pr ? Math.round(r.pr.wp * 100) + '%' : '–'}</span></span></button>`).join('')}</div>`;
}
function renderLeague() {
  const rows = Object.values(S.data.teams).sort((a, b) => a.standing.rank - b.standing.rank).map(tm => {
    const s = tm.standing, cls = tm.id === S.team ? ' class="us"' : tm.id === S.opp ? ' class="them"' : '';
    return `<tr${cls}><td class="n">${s.rank}</td><td>${logo(tm.id)}${esc(tm.name)}</td><td class="n">${s.w}–${s.l}</td><td class="n">${f1(s.ppg)}</td>
      <td class="n">${f1(s.opp_ppg)}</td><td class="n">${sg(s.diff)}</td><td class="n">${sg(tm.rating?.net)}</td><td>${streakTag(s.streak)}</td><td>${dots(s.last5)}</td></tr>`;
  }).join('');
  $('#s-league').innerHTML = `<h2>${t('lTitle', { t: esc(short(T(S.team).name)) })}</h2>
   <div class="duo"><div><h3>${t('wpAll')}</h3><p class="small">${t('wpAllNote')}</p>${seasonPath()}</div>
   <div><h3>${t('map')}</h3><div class="fig scfig" id="scfig"></div><p class="small">${t('mapNote', { div: esc(divName()) })}</p></div></div>
   <h3>${t('standings')}</h3><div class="scroll"><table class="t"><thead><tr><th class="n">#</th><th>${t('team')}</th><th class="n">${t('wl')}</th><th class="n">${t('ppgH')}</th><th class="n">${t('opp')}</th>
   <th class="n">${t('diff')}</th><th class="n">${t('adjNet')}</th><th>${t('streakH')}</th><th>${t('last5')}</th></tr></thead><tbody>${rows}</tbody></table></div>`;
  scatter($('#scfig'));
  for (const b of document.querySelectorAll('.prow')) b.addEventListener('click', () => { S.opp = b.dataset.opp; S.auto = false; renderAll(); $('#hero').scrollIntoView({ behavior: 'smooth' }); });
}

// ------------------------------------------------------------------ our team
function renderTeam() {
  const tm = T(S.team);
  const mk = (p, k) => p.made ? p.made[k] : '–';
  const pl = (tm.players || []).map(p => `<tr><td><b>#${esc(p.number)}</b> ${esc(p.name)}${p.captain ? '<span class="cap">C</span>' : ''}</td><td>${esc(pos(p.position))}</td>
    <td class="n">${p.height_m ? f1(p.height_m, 2) : '–'}</td>
    <td class="n gsep">${p.gp}</td><td class="n"><b>${f1(p.ppg)}</b></td><td class="n">${pc(p.share)}</td><td class="n">${p.high}</td>
    <td class="n">${mk(p, 'two')}</td><td class="n">${mk(p, 'three')}</td><td class="n">${mk(p, 'ft')}</td><td class="n">${f1(p.pf_pg)}</td>
    <td class="n gsep">${p.gp_tr}</td><td class="n">${f1(p.mpg)}</td><td class="n">${f1(p.rpg)}</td><td class="n">${f1(p.apg)}</td><td class="n">${f1(p.spg)}</td><td class="n">${f1(p.topg)}</td>
    <td class="n">${p.fg?.[1] ? p.fg.join('/') : '–'}</td><td class="n">${p.tp?.[1] ? p.tp.join('/') : '–'}</td><td class="n">${p.ft?.[1] ? p.ft.join('/') : '–'}</td>
    <td class="n">${pc(p.ts_pct)}</td><td class="n">${sg(p.pm_pg)}</td></tr>`).join('');
  const ntr = teamGames(S.team).filter(g => g.tracked).length, nall = teamGames(S.team).length;
  const gl = teamGames(S.team).reverse().map(g => `<tr><td>${fdate(g.date)}</td><td>${g.isHome ? t('vs') : t('at')} ${logo(g.opp)}${esc(tname(g.opp))}</td>
    <td class="n ${g.pts > g.opp_pts ? 'w' : 'l'}">${wl(g.pts, g.opp_pts)} ${g.pts}–${g.opp_pts}</td><td class="n">${g.per.join('–')}</td>
    <td>${g.tracked ? t('full') : t('ptsOnly')}</td><td><a href="https://mcba.mn/games/${esc(g.id)}" target="_blank" rel="noopener">${t('gameCentre')}</a>${g.sheet ? ` · <a href="${esc(g.sheet)}" target="_blank" rel="noopener">PDF</a>` : ''}</td></tr>`).join('');
  const none = `<div class="empty">${t('noGames')}</div>`;
  $('#s-team').innerHTML = `<h2>${t('tTitle', { t: esc(tm.name) })}</h2><p class="small">${t('tNote')}</p>
   ${pl ? `<div class="scroll"><table class="t roster"><thead><tr><th colspan="3"></th><th class="grp gsep" colspan="8">${t('grpAll', { n: nall })}</th><th class="grp gsep" colspan="11">${t('grpTr', { n: ntr })}</th></tr>
   <tr><th>${t('player')}</th><th>${t('pos')}</th><th class="n">${t('ht')}</th>
   <th class="n gsep">${t('gpH')}</th><th class="n">${t('ppgH')}</th><th class="n">${t('share')}</th><th class="n">${t('high')}</th><th class="n">${t('in2')}</th><th class="n">${t('in3')}</th><th class="n">${t('inFt')}</th><th class="n">${t('PF')}</th>
   <th class="n gsep">${t('trk')}</th><th class="n">${t('min')}</th><th class="n">${t('REB')}</th><th class="n">${t('AST')}</th><th class="n">${t('STL')}</th><th class="n">${t('tov')}</th><th class="n">FG</th><th class="n">3P</th><th class="n">${t('ft')}</th>
   <th class="n">TS%</th><th class="n">+/-</th></tr></thead><tbody>${pl}</tbody></table></div>` : none}
   <h3>${t('log')}</h3>${gl ? `<div class="scroll"><table class="t"><thead><tr><th>${t('date')}</th><th>${t('opponent')}</th><th class="n">${t('result')}</th><th class="n">${t('byQuarter')}</th><th>${t('tracking')}</th><th>${t('links')}</th></tr></thead><tbody>${gl}</tbody></table></div>` : none}`;
}
function renderFoot() {
  const n = S.data.games.filter(g => g.final).length, tr = S.data.games.filter(g => g.final && g.tracked).length;
  const d = esc(S.data.updated.replace('T', ' ').slice(0, 16));
  $('#foot').innerHTML = `<div><h3>${t('mTitleFoot')}</h3><p>${t('foot1', { div: esc(divName()), n, tr })}</p>
   <p>${t('foot2', { h: f1(S.data.ratings?.hca), s: f1(S.data.ratings?.sigma) })}</p><p>${t('foot3', { d })}</p></div>`;
}

function renderAll() {
  if (!S.opp || S.opp === S.team || !S.data.teams[S.opp] || S.auto) { S.opp = autoOpponent(); S.auto = true; }
  staticText();
  fillPickers();
  writeURL();
  $('#updated').textContent = t('updated', { d: S.data.updated.replace('T', ' ').slice(0, 16) });
  document.title = t('titleDoc', { a: short(T(S.team).name), b: short(T(S.opp).name) });
  renderHero(); renderMatchup(); renderShots(); renderPlayers(); renderFlow(); renderLeague(); renderTeam(); renderFoot();
}

// ------------------------------------------------------------------ boot
async function boot() {
  const u = readURL();
  let saved = {};
  try { saved = JSON.parse(localStorage.getItem('mcba-pick') || '{}'); } catch (_) { /* ignore */ }
  S.lang = [u.lang, saved.lang].find(l => l === 'mn' || l === 'en') || 'mn';
  staticText();
  $('#hero').innerHTML = `<p class="loading">${t('loading')}</p>`;
  try {
    S.index = await getJSON('data/index.json');
    const div = [u.div, saved.div, S.index.default.division].find(d => d && S.index.divisions.some(x => x.code === d));
    S.team = u.team || saved.team || S.index.default.team;
    await setDivision(div, true);
    if (u.opp && S.data.teams[u.opp] && u.opp !== S.team) { S.opp = u.opp; S.auto = false; }
    renderAll();
    if (location.hash) document.getElementById(location.hash.slice(1))?.scrollIntoView();
  } catch (err) {
    $('#hero').innerHTML = `<p class="loading">${esc(t('loadErr', { e: err.message }))}</p>`;
  }
}
$('#selDiv').addEventListener('change', async e => { await setDivision(e.target.value, false); S.auto = true; S.opp = null; renderAll(); });
$('#selTeam').addEventListener('change', e => { S.team = e.target.value; S.auto = true; S.opp = null; renderAll(); });
$('#selOpp').addEventListener('change', e => { S.auto = !e.target.value; S.opp = e.target.value || null; renderAll(); });
for (const b of document.querySelectorAll('.lang button')) b.addEventListener('click', () => { S.lang = b.dataset.lang; if (S.data) renderAll(); else staticText(); });
boot();
}
