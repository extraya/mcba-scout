"""Render the analysis as one self-contained HTML scouting report."""
from __future__ import annotations

import html
import math

POS = {"Холбогч": "PG", "Хамгаалагч": "G", "Довтлогч": "F", "Хүчний довтлогч": "PF",
       "Хөнгөн довтлогч": "SF", "Төвийн тоглогч": "C"}
TAG = {"threat": ("Threat", "t-threat"), "edge": ("Edge", "t-edge"), "style": ("Tendency", "t-style"),
       "compare": ("Compare", "t-style"), "data": ("Data", "t-data")}


def e(x) -> str:
    return html.escape("" if x is None else str(x))


def f1(v, d=1, plus=False):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "–"
    return f"{v:+.{d}f}" if plus else f"{v:.{d}f}"


def pct(v):
    return "–" if v is None else f"{v:.0f}%"


def fmt_date(d):
    if not d:
        return "–"
    y, m, dd = d.split("-")
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    return f"{months[int(m) - 1]} {int(dd)}"


def div_bar(v, scale, label=None):
    """Diverging HTML bar around a centre line; v in points."""
    w = min(50, abs(v) / scale * 50) if v is not None else 0
    side = "pos" if (v or 0) >= 0 else "neg"
    left = 50 if side == "pos" else 50 - w
    return (f'<span class="dbar"><span class="mid"></span><span class="fill {side}" '
            f'style="left:{left:.1f}%;width:{w:.1f}%"></span></span>'
            f'<span class="dval">{e(label if label is not None else f1(v, 1, True))}</span>')


def players_table(players, limit=10):
    rows = []
    for p in players[:limit]:
        shoot = (f"{p['fg'][0]}/{p['fg'][1]}" if p.get("fg") and p["fg"][1] else "–")
        tp = (f"{p['tp'][0]}/{p['tp'][1]}" if p.get("tp") and p["tp"][1] else "–")
        ft = (f"{p['ft'][0]}/{p['ft'][1]}" if p.get("ft") and p["ft"][1] else "–")
        ht = f"{p['height_m']:.2f}" if p.get("height_m") else "–"
        cap = ' <span class="cap">C</span>' if p.get("captain") else ""
        rows.append(
            f"<tr><td class=pl><b>#{e(p['number'])}</b> {e(p['name'])}{cap}</td>"
            f"<td>{e(POS.get(p.get('position'), p.get('position') or '–'))}</td><td class=n>{ht}</td>"
            f"<td class=n>{p['gp']}</td><td class='n b'>{f1(p['ppg'])}</td><td class=n>{pct(p['share'])}</td>"
            f"<td class=n>{p['high']}</td><td class=n>{p['gp_tr']}</td>"
            f"<td class=n>{f1(p.get('mpg'))}</td><td class=n>{f1(p.get('rpg'))}</td><td class=n>{f1(p.get('apg'))}</td>"
            f"<td class=n>{f1(p.get('spg'))}</td><td class=n>{f1(p.get('topg'))}</td>"
            f"<td class=n>{shoot}</td><td class=n>{tp}</td><td class=n>{ft}</td>"
            f"<td class=n>{pct(p.get('ts_pct'))}</td><td class=n>{f1(p['pf_pg'])}</td>"
            f"<td class=n>{f1(p.get('pm_pg'), 1, True) if p.get('pm_pg') is not None else '–'}</td></tr>")
    return ("<div class=scroll><table class=pt><thead><tr><th>Player</th><th>Pos</th><th class=n>Ht</th>"
            "<th class=n>GP</th><th class=n>PPG</th><th class=n>Share</th><th class=n>High</th>"
            "<th class=n title='Games with full tracking'>Trk</th><th class=n>MIN</th><th class=n>REB</th>"
            "<th class=n>AST</th><th class=n>STL</th><th class=n>TOV</th><th class=n>FG</th><th class=n>3P</th>"
            "<th class=n>FT</th><th class=n>TS%</th><th class=n>PF</th><th class=n>+/-</th></tr></thead><tbody>"
            + "".join(rows) + "</tbody></table></div>")


def compare_table(fp, op, base, us="UFE", them="Them"):
    fo, oo = fp.get("off", {}), op.get("off", {})
    fd, od = fp.get("def", {}), op.get("def", {})
    rows = [
        ("Points per game", fp.get("ppg"), op.get("ppg"), base.get("ppg"), 1, True),
        ("Points allowed", fp.get("opp_ppg"), op.get("opp_ppg"), base.get("ppg"), 1, False),
        ("Points / 100 possessions", fo.get("ortg"), oo.get("ortg"), base.get("ortg"), 1, True),
        ("Allowed / 100 possessions", fd.get("ortg"), od.get("ortg"), base.get("ortg"), 1, False),
        ("Possessions per game", fo.get("poss_pg"), oo.get("poss_pg"), base.get("poss_pg"), 0, None),
        ("Effective FG%", fo.get("efg_pct"), oo.get("efg_pct"), base.get("efg_pct"), 1, True),
        ("3P%", fo.get("tp_pct"), oo.get("tp_pct"), base.get("tp_pct"), 1, True),
        ("3PA share of shots", fo.get("tpa_rate"), oo.get("tpa_rate"), base.get("tpa_rate"), 0, None),
        ("FT%", fo.get("ft_pct"), oo.get("ft_pct"), base.get("ft_pct"), 1, True),
        ("FTA per 100 FGA", fo.get("ft_rate"), oo.get("ft_rate"), base.get("ft_rate"), 0, True),
        ("Turnovers / 100 poss", fo.get("tov_pct"), oo.get("tov_pct"), base.get("tov_pct"), 1, False),
        ("Offensive rebound %", fp.get("oreb_pct"), op.get("oreb_pct"), base.get("oreb_pct"), 0, True),
        ("Defensive rebound %", fp.get("dreb_pct"), op.get("dreb_pct"), base.get("dreb_pct"), 0, True),
        ("Opponent eFG%", fd.get("efg_pct"), od.get("efg_pct"), base.get("efg_pct"), 1, False),
        ("Fouls per game", fp.get("pf_pg"), op.get("pf_pg"), base.get("pf_pg"), 1, False),
        ("% of points from 3", fp["pts_share"]["three"], op["pts_share"]["three"], base.get("three_share"), 0, None),
    ]
    out = []
    for label, a, b, lg, d, hi in rows:
        mark = ""
        if hi is not None and a is not None and b is not None and abs(a - b) > (0.5 if d else 1):
            better_us = (a > b) == hi
            mark = ' class="adv-us"' if better_us else ' class="adv-them"'
        out.append(f"<tr{mark}><td>{label}</td><td class=n>{f1(a, d)}</td><td class=n>{f1(b, d)}</td>"
                   f"<td class='n muted'>{f1(lg, d)}</td></tr>")
    return (f"<div class=scroll><table class=cmp><thead><tr><th>Metric</th><th class=n>{e(us)}</th><th class=n>{e(them)}</th>"
            f"<th class=n>League</th></tr></thead><tbody>{''.join(out)}</tbody></table></div>")


def quarters(prof):
    qd = prof.get("q_diff") or []
    rows = []
    for i, v in enumerate(qd):
        if v is None:
            continue
        rows.append(f"<div class=qrow><span class=ql>Q{i + 1}</span>"
                    f"<span class=qs>{f1(prof['q_for'][i])}–{f1(prof['q_against'][i])}</span>{div_bar(v, 12)}</div>")
    return "<div class=quarters>" + "".join(rows) + "</div>"


def game_log(prof, names):
    rows = []
    for g in reversed(prof.get("games", [])):
        res = "W" if g["pts"] > g["opp_pts"] else "L"
        rows.append(
            f"<tr><td>{fmt_date(g['date'])}</td><td>{'vs' if g['home'] else '@'} {e(names.get(g['opp_id']))}</td>"
            f"<td class='n {'w' if res == 'W' else 'l'}'><b>{res}</b> {g['pts']}–{g['opp_pts']}{' OT' if g['ot'] else ''}</td>"
            f"<td class=n>{'–'.join(str(x) for x in g['periods'])}</td>"
            f"<td class=n>{g['max_run']} / {g['opp_max_run']}</td>"
            f"<td>{'full' if g['tracked'] else 'points only'}</td>"
            f"<td><a href='https://mcba.mn/games/{e(g['game_id'])}'>box</a></td></tr>")
    return ("<div class=scroll><table class=log><thead><tr><th>Date</th><th>Opponent</th><th class=n>Result</th>"
            "<th class=n>By quarter</th><th class=n>Best run for/against</th><th>Tracking</th><th></th></tr></thead><tbody>"
            + "".join(rows) + "</tbody></table></div>")


def zones(team):
    z = team.get("shot_zones") or {}
    if not z.get("charted_shots"):
        return ""
    parts = []
    tot = z["charted_shots"]
    for k, lab in (("paint", "Paint"), ("midrange", "Mid-range"), ("corner3", "Corner 3"), ("above_break3", "Above-break 3")):
        v = z.get(k)
        if not v:
            continue
        share = v["att"] / tot * 100 if tot else 0
        p = v["made"] / v["att"] * 100 if v["att"] else None
        parts.append(f"<div class=zrow><span class=zl>{lab}</span><span class=hbar><span style='width:{share:.0f}%'></span></span>"
                     f"<span class=zv>{share:.0f}% of shots · {v['made']}/{v['att']} ({pct(p)})</span></div>")
    return (f"<div class=zones><h4>Shot locations <span class=muted>({tot} charted shots, site shot chart)</span></h4>"
            + "".join(parts) + "</div>")


def notes_list(notes):
    li = []
    for tag, text, *_ in notes:
        lab, cls = TAG.get(tag, ("Note", "t-data"))
        li.append(f"<li><span class='tag {cls}'>{lab}</span><span>{e(text)}</span></li>")
    return "<ul class=notes>" + "".join(li) + "</ul>"


def render(data: dict, A: dict) -> str:
    names = A["names"]
    P = A["profiles"]
    rt = A["ratings"]
    base = A["baseline"]
    focus = data["focus_team_id"]
    fp = P[focus]
    fteam = data["teams"][focus]
    us = "UFE"
    div_name = {"DIV1": "Men's Division 1", "DIV2": "Men's Division 2", "WOMEN": "Women's"}.get(data["division"], data["division"])
    ranked = sorted(rt["teams"].items(), key=lambda kv: -kv[1]["net"])
    rank_of = {t: i + 1 for i, (t, _) in enumerate(ranked)}
    nxt = A["opponents"][0] if A["opponents"] and A["opponents"][0]["status"] == "scheduled" else None
    tracked_games = sum(1 for r in A["recs"] if r["home"] and r["tracked"])
    total_games = sum(1 for r in A["recs"] if r["home"])

    # headline
    if nxt:
        pr = nxt["prediction"]
        head = (f"UFE are {fp['w']}–{fp['l']} and rated #{rank_of[focus]} in D1. "
                f"Next: {names[nxt['team_id']].split()[0]}, {fmt_date(nxt['fixture']['date'])}, projected {pr['margin']:+.0f}")
    else:
        head = f"UFE are {fp['w']}–{fp['l']} and rated #{rank_of[focus]} in {div_name}."

    # rating ladder
    scale = max(abs(v["net"]) for _, v in ranked) or 1
    ladder = []
    for t, v in ranked:
        p = P[t]
        cls = " us" if t == focus else ""
        ladder.append(f"<div class='lrow{cls}'><span class=lr>{rank_of[t]}</span><span class=ln>{e(names[t])}</span>"
                      f"<span class=lrec>{p.get('w', 0)}–{p.get('l', 0)}</span>{div_bar(v['net'], scale)}</div>")

    # upcoming
    up_rows = []
    for u in A["upcoming"]:
        o = next(x for x in A["opponents"] if x["team_id"] == u["opp_id"])
        pr = o["prediction"]
        flag = " <span class=muted>(date passed, no result posted)</span>" if u["past_due"] else ""
        up_rows.append(f"<li><span class=when>{fmt_date(u['date'])}<small>{e((u.get('status') or '').split('·')[-1].strip())}</small></span>"
                       f"<span class=what><b>{'vs' if u['home'] else '@'} {e(names[u['opp_id']])}</b>{flag}<br>"
                       f"<span class=muted>{e(u.get('venue'))} · projected {pr['pts']:.0f}–{pr['opp_pts']:.0f}, "
                       f"win probability {pr['win_prob'] * 100:.0f}%</span></span>"
                       f"<a href='#t-{e(u['opp_id'][:8])}'>Scouting →</a></li>")
    if not up_rows:
        up_rows.append("<li><span class=what>No fixtures published yet.</span></li>")

    # UFE strengths/weaknesses
    sw = []
    for n in A["focus_notes"]:
        cls = "good" if n["good"] else "bad"
        sw.append(f"<tr class={cls}><td>{e(n['label'])}</td><td class=n>{f1(n['value'])}</td>"
                  f"<td class='n muted'>{f1(n['league'])}</td><td class=n>{'▲' if n['good'] else '▼'} "
                  f"{'better' if n['good'] else 'worse'}{' (big)' if n['strong'] else ''}</td></tr>")

    # opponent sections
    opp_nav, opp_secs = [], []
    for o in A["opponents"]:
        t = o["team_id"]
        p = P[t]
        team = data["teams"][t]
        anchor = f"t-{t[:8]}"
        st_lab = {"scheduled": f"Next game · {fmt_date(o['fixture']['date'])}" if o["fixture"] else "Scheduled",
                  "not yet scheduled": "Not yet scheduled", "played": "Already played"}[o["status"]]
        opp_nav.append(f"<a href='#{anchor}'>{e(names[t])}</a>")
        pr = o["prediction"]
        h2h = ""
        if o["h2h"]:
            h2h = "Head-to-head: " + "; ".join(
                f"{fmt_date(g['date'])} {'W' if g['pts'] > g['opp_pts'] else 'L'} {g['pts']}–{g['opp_pts']}" for g in o["h2h"]) + ". "
        venue = ""
        if o["fixture"]:
            venue = f"{'Home' if o['fixture']['home'] else 'Away'} at {o['fixture'].get('venue') or '–'}. "
        else:
            venue = "Neutral-court projection. "
        if not p.get("gp"):
            opp_secs.append(f"<section class='opp band' id='{anchor}'><h3>{e(names[t])}</h3><p>No completed games yet.</p></section>")
            continue
        opp_secs.append(f"""
<section class="opp band" id="{anchor}">
 <div class=ohead>
  <div><p class=status>{e(st_lab)} · D1 rating rank #{rank_of[t]}</p>
   <h3>{e(names[t])}</h3>
   <p class=muted>{e(team.get('full_name'))} · Coach {e(team.get('coach') or '–')} · {p['w']}–{p['l']}
   ({p['home'][0]}–{p['home'][1]} home, {p['away'][0]}–{p['away'][1]} away) · {f1(p['ppg'])} scored, {f1(p['opp_ppg'])} allowed</p></div>
  <div class=proj><span class=pbig>{pr['win_prob'] * 100:.0f}%</span><span>UFE win probability</span>
   <span class=muted>Projected UFE {pr['pts']:.0f}–{pr['opp_pts']:.0f} ({pr['margin']:+.0f})</span></div>
 </div>
 <p class=small>{e(venue + h2h)}Strength-adjusted rating {o['rating']['net']:+.1f} (offense {o['rating']['off']:+.1f}, defense {o['rating']['def']:+.1f}).</p>
 <div class=ogrid>
  <div><h4>How to beat them</h4>{notes_list(o['notes'])}</div>
  <div><h4>UFE vs {e(names[t])}</h4>{compare_table(fp, p, base, us, names[t].split()[0])}
   <p class=small>Green rows: UFE has the edge; red rows: they do. Rate stats use fully tracked games only
   (UFE {fp['off'].get('games', 0)}, them {p['off'].get('games', 0)}).</p></div>
 </div>
 <div class=ogrid>
  <div><h4>Quarter-by-quarter (avg scored–allowed, net)</h4>{quarters(p)}</div>
  <div>{zones(team)}</div>
 </div>
 <h4>Key players</h4>{players_table(p['players'], 9)}
 <h4>Game log</h4>{game_log(p, names)}
</section>""")

    standings = []
    for r in data["standings"]:
        p = P[r["team_id"]]
        cls = " class=us" if r["team_id"] == focus else ""
        standings.append(
            f"<tr{cls}><td class=n>{r['rank']}</td><td>{e(r['team'])}</td><td class=n>{r['w']}–{r['l']}</td>"
            f"<td class=n>{f1(r['ppg'])}</td><td class=n>{f1(r['opp_ppg'])}</td><td class=n>{f1(r['diff'], 1, True) if r['diff'] is not None else '–'}</td>"
            f"<td class=n>{f1(rt['teams'][r['team_id']]['net'], 1, True)}</td><td class=n>#{rank_of[r['team_id']]}</td>"
            f"<td>{''.join(r['last5'])}</td><td>{e(r['streak'])}</td></tr>")

    return TEMPLATE.format(
        title="UFE Scouting Report",
        head=e(head), updated=e(data["scraped_at"].replace("T", " ")),
        record=f"{fp['w']}–{fp['l']}", rank=rank_of[focus], ppg=f1(fp["ppg"]), opp=f1(fp["opp_ppg"]),
        margin=f1(fp["margin"], 1, True), net=f1(rt["teams"][focus]["net"], 1, True),
        nextwp=f"{nxt['prediction']['win_prob'] * 100:.0f}%" if nxt else "–",
        nextname=e(names[nxt["team_id"]].split()[0]) if nxt else "No fixture",
        ladder="".join(ladder), upcoming="".join(up_rows), sw="".join(sw),
        ufe_q=quarters(fp), ufe_zones=zones(fteam), ufe_players=players_table(fp["players"], 14),
        ufe_log=game_log(fp, names), opp_nav="".join(opp_nav), opp_secs="".join(opp_secs),
        standings="".join(standings), tracked=tracked_games, total=total_games,
        hca=f1(rt["hca"]), sigma=f1(rt["sigma"]), div_name=e(div_name),
        coach=e(fteam.get("coach")), ufe_id=e(focus),
    )


TEMPLATE = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@600;800&family=Barlow:wght@400;600;700&display=swap" rel="stylesheet">
<style>
/* VOICE: a coach's pre-game scouting packet — direct, tactical, numbers first.
   IDEA: the printed scouting sheet handed out in the locker room, one page per opponent.
   PICTURE: the D1 power ladder — every team's strength-adjusted rating as a bar off a centre line.
   COLOUR and TYPE: royal court-blue band, white sheet, basketball-orange accent; Barlow Condensed titles, Barlow text.
   LAYOUT: blue hero with finding + ladder, then schedule, UFE self-scout, one band per opponent, standings, method. */
:root{{color-scheme:light dark;--bg:light-dark(#ffffff,#0e1220);--ink:light-dark(#13161f,#eceef4);--muted:light-dark(#5d6474,#a2a9b8);
--rule:light-dark(#e2e5ec,#262c3d);--band:light-dark(#f4f6fa,#141a2b);--royal:#1c3fae;--royal2:#16348f;--orange:light-dark(#d9580f,#ff8a3d);
--pos:light-dark(#257de0,#338ced);--neg:light-dark(#ec4647,#eb6263);--good:light-dark(#0b7a20,#3cc95a);--bad:light-dark(#c62f30,#f07273)}}
:root[data-theme=light]{{color-scheme:light}}:root[data-theme=dark]{{color-scheme:dark}}
*{{box-sizing:border-box;min-width:0}}
body{{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 Barlow,system-ui,sans-serif;overflow-x:clip}}
h1,h2,h3{{font-family:"Barlow Condensed",sans-serif;font-weight:800;line-height:1.05;text-wrap:balance;margin:0 0 .4em}}
h1{{font-size:clamp(32px,4.4vw,50px)}}h2{{font-size:clamp(28px,3vw,38px)}}h3{{font-size:32px}}
h4{{font:700 16px/1.3 Barlow,sans-serif;margin:22px 0 10px}}
a{{color:var(--orange);font-weight:600}}
.band{{padding:clamp(28px,4vw,56px) max(5vw,16px)}}.wrap{{max-width:1240px;margin:0 auto}}
.hero{{background:var(--royal);color:#fff}}.hero .muted{{color:#c9d3f5}}
.hero-grid{{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.15fr);gap:clamp(24px,4vw,56px);max-width:1240px;margin:0 auto}}
.kpis{{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:2px;margin:22px 0;background:#ffffff33}}
.kpi{{background:var(--royal2);padding:14px 16px}}.kpi b{{display:block;font:800 clamp(28px,3.2vw,40px)/1 "Barlow Condensed",sans-serif}}
.kpi span{{font-size:13px;color:#c9d3f5}}
.ladder{{background:#0f2672;padding:16px 18px;align-self:start}}.ladder h4{{margin:0 0 8px;color:#fff}}
.lrow{{display:grid;grid-template-columns:22px minmax(0,1.3fr) 40px minmax(0,1.4fr) 46px;gap:8px;align-items:center;font-size:14px;padding:3px 0}}
.lrow.us{{background:#ffffff1f;outline:2px solid var(--orange);outline-offset:0}}
.lr{{color:#c9d3f5;text-align:right}}.ln{{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}}.lrec{{color:#c9d3f5;text-align:right}}
.dbar{{position:relative;height:12px;display:block}}.dbar .mid{{position:absolute;left:50%;top:-3px;bottom:-3px;width:1px;background:currentColor;opacity:.35}}
.dbar .fill{{position:absolute;top:0;bottom:0}}.fill.pos{{background:var(--pos);border-radius:0 4px 4px 0}}.fill.neg{{background:var(--neg);border-radius:4px 0 0 4px}}
.hero .fill.pos{{background:#7fb4ff}}.hero .fill.neg{{background:#ff8f8f}}
.dval{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}}
.nav{{position:sticky;top:0;z-index:5;background:var(--bg);border-bottom:1px solid var(--rule);display:flex;gap:18px;overflow-x:auto;padding:12px max(5vw,16px);font-size:14px}}
.nav a{{flex:none;color:var(--ink);text-decoration:none}}.nav a:hover{{color:var(--orange)}}
.alt{{background:var(--band)}}
.sched{{list-style:none;margin:0;padding:0}}.sched li{{display:grid;grid-template-columns:110px minmax(0,1fr) auto;gap:16px;align-items:center;padding:14px 0;border-bottom:1px solid var(--rule)}}
.when{{font:800 30px/1 "Barlow Condensed",sans-serif}}.when small{{display:block;font:600 13px Barlow,sans-serif;color:var(--muted);margin-top:4px}}
.cols{{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:clamp(20px,3vw,40px)}}
table{{border-collapse:collapse;width:100%;font-size:14px}}th{{text-align:left;font-weight:600;color:var(--muted);border-bottom:2px solid var(--rule);padding:6px 8px;white-space:nowrap}}
td{{padding:6px 8px;border-bottom:1px solid var(--rule);vertical-align:top}}.n{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}}
.b{{font-weight:700}}.muted{{color:var(--muted)}}.small{{font-size:14px;color:var(--muted)}}
tr.us td{{background:color-mix(in srgb,var(--orange) 12%,transparent);font-weight:600}}
.adv-us td:first-child{{box-shadow:inset 4px 0 var(--good)}}.adv-them td:first-child{{box-shadow:inset 4px 0 var(--bad)}}
tr.good td:last-child{{color:var(--good);font-weight:600}}tr.bad td:last-child{{color:var(--bad);font-weight:600}}
td.w{{color:var(--good)}}td.l{{color:var(--bad)}}.pl{{white-space:nowrap}}.cap{{background:var(--orange);color:#fff;font-size:11px;padding:0 4px;border-radius:3px}}
.opp{{border-top:6px solid var(--royal)}}.opp:nth-of-type(even){{background:var(--band)}}
.ohead{{display:flex;justify-content:space-between;gap:24px;flex-wrap:wrap;align-items:flex-end}}
.status{{color:var(--orange);font-weight:700;margin:0 0 4px}}
.proj{{display:flex;flex-direction:column;align-items:flex-end;text-align:right}}.pbig{{font:800 52px/1 "Barlow Condensed",sans-serif;color:var(--royal)}}
:root[data-theme=dark] .pbig{{color:#8fb0ff}}@media(prefers-color-scheme:dark){{:root:not([data-theme=light]) .pbig{{color:#8fb0ff}}}}
.ogrid{{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,1fr);gap:clamp(20px,3vw,40px)}}
.notes{{list-style:none;padding:0;margin:0}}.notes li{{display:grid;grid-template-columns:78px minmax(0,1fr);gap:10px;padding:7px 0;border-bottom:1px solid var(--rule)}}
.tag{{font-size:12px;font-weight:700;padding:2px 6px;border-radius:3px;height:fit-content;text-align:center}}
.t-threat{{background:color-mix(in srgb,var(--bad) 16%,transparent);color:var(--bad)}}.t-edge{{background:color-mix(in srgb,var(--good) 16%,transparent);color:var(--good)}}
.t-style{{background:color-mix(in srgb,var(--pos) 16%,transparent);color:var(--pos)}}.t-data{{background:var(--rule);color:var(--muted)}}
.quarters .qrow{{display:grid;grid-template-columns:30px 90px minmax(0,1fr) 52px;gap:10px;align-items:center;padding:5px 0}}
.ql{{font-weight:700}}.qs{{color:var(--muted);font-variant-numeric:tabular-nums}}
.zrow{{display:grid;grid-template-columns:110px minmax(0,1fr);gap:4px 10px;align-items:center;padding:4px 0}}.zv{{grid-column:2;font-size:13px;color:var(--muted)}}
.hbar{{display:block;height:10px;background:var(--rule);border-radius:4px}}.hbar span{{display:block;height:100%;background:var(--royal);border-radius:4px}}
:root[data-theme=dark] .hbar span{{background:#5b80f0}}
.scroll{{overflow-x:auto}}.pt td,.pt th{{padding:5px 7px}}
.oppnav{{display:flex;flex-wrap:wrap;gap:8px 16px;font-size:14px}}
footer{{font-size:14px;color:var(--muted)}}
html{{scroll-padding-top:56px}}
@media(max-width:900px){{.hero-grid,.cols,.ogrid{{grid-template-columns:minmax(0,1fr)}}.nav{{position:static}}}}
@media(max-width:600px){{table{{font-size:13px}}.sched li{{grid-template-columns:80px minmax(0,1fr)}}.sched li a{{grid-column:2}}
.lrow{{grid-template-columns:20px minmax(0,1fr) 34px minmax(0,1fr) 42px;font-size:13px}}.kpi b{{font-size:26px}}.proj{{align-items:flex-start;text-align:left}}}}
</style></head><body>
<header class="hero band"><div class=hero-grid>
 <div><p class=muted>Scouting report · {div_name} · 2026–27 · updated {updated}</p>
  <h1>{head}</h1>
  <div class=kpis>
   <div class=kpi><b>{record}</b><span>Record</span></div>
   <div class=kpi><b>{margin}</b><span>Avg margin ({ppg}–{opp})</span></div>
   <div class=kpi><b>{nextwp}</b><span>Win prob. vs {nextname}</span></div>
  </div>
  <p class=muted>Head coach {coach}. Strength-adjusted net rating {net} points per game versus an average D1 team (#{rank} of 15).</p>
 </div>
 <div class=ladder><h4>D1 power ladder — strength-adjusted net rating (pts/game)</h4>{ladder}</div>
</div></header>
<nav class=nav><a href="#schedule">Schedule</a><a href="#ufe">UFE self-scout</a><a href="#opponents">Opponents</a><a href="#standings">Standings</a><a href="#method">Method &amp; data</a></nav>
<main>
<section class=band id=schedule><div class=wrap>
 <h2>Published fixtures</h2>
 <p class=small>mcba.mn publishes about a week ahead. Every other D1 team is scouted below, so the report is ready when the next fixture appears; re-run the script to refresh.</p>
 <ul class=sched>{upcoming}</ul>
</div></section>
<section class="band alt" id=ufe><div class=wrap>
 <h2>UFE self-scout: where we stand against the league</h2>
 <div class=cols>
  <div><h4>Strengths and weaknesses vs league average</h4>
   <table><thead><tr><th>Metric</th><th class=n>UFE</th><th class=n>League</th><th class=n>Verdict</th></tr></thead><tbody>{sw}</tbody></table>
   <p class=small>Rate stats come from fully tracked games only; UFE have one so far, so treat them as early signals.</p></div>
  <div><h4>Quarter-by-quarter (avg scored–allowed, net)</h4>{ufe_q}{ufe_zones}</div>
 </div>
 <h4>Roster production</h4>{ufe_players}
 <p class=small>PPG and share use every game. MIN, REB, AST, STL, TOV, shooting, TS% and +/- use only fully tracked games (Trk column); the site's own averages divide those by all games, which understates them.</p>
 <h4>Game log</h4>{ufe_log}
</div></section>
<section class=band id=opponents><div class=wrap>
 <h2>Opponent scouting, in order we play them</h2>
 <p class=small>Confirmed fixtures first, then unscheduled opponents by strength, then teams already played.</p>
 <div class=oppnav>{opp_nav}</div>
</div></section>
<div class=wrap>{opp_secs}</div>
<section class="band alt" id=standings><div class=wrap>
 <h2>D1 standings and ratings</h2>
 <div class=scroll><table><thead><tr><th class=n>#</th><th>Team</th><th class=n>W–L</th><th class=n>PPG</th><th class=n>Opp</th><th class=n>Diff</th>
 <th class=n>Adj. net</th><th class=n>Rating rank</th><th>Last 5</th><th>Streak</th></tr></thead><tbody>{standings}</tbody></table></div>
</div></section>
<section class=band id=method><div class=wrap><footer>
 <h2>Method and data</h2>
 <p>Scraped from <a href="https://mcba.mn/stats">mcba.mn</a>: standings, team pages, and the game centre of every completed D1 game (both box scores and the full play-by-play).
 {tracked} of {total} D1 games have full tracking (minutes, rebounds, assists, attempts, turnovers); the others record points, fouls and substitutions only.</p>
 <p><b>Ratings</b>: ridge-regularised least squares on every D1 score, points = league average + team offense − opponent defense + home court (fitted home edge {hca} pts).
 Win probability treats the margin as normal with σ = {sigma} pts. Early-season samples are small, so ratings move a lot week to week.</p>
 <p><b>Possessions</b> = FGA − OREB + TOV + 0.44·FTA. eFG% = (FGM + 0.5·3PM)/FGA. TS% = PTS / (2·(FGA + 0.44·FTA)). Runs and leads come from the play-by-play score, with scorer corrections removed.
 Scouting notes fire only when a team differs clearly from the league average, and each shows its evidence.</p>
</footer></div></section>
</main>
</body></html>"""
