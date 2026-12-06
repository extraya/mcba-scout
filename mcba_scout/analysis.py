"""Turn scraped mcba.mn data into team, player and matchup analytics.

Two data tiers exist on the site:
  * fully tracked games: minutes, rebounds, assists, FG made/attempted, +/-,
    and a detailed play-by-play (turnovers, off/def rebounds, fouls)
  * points-only games: only made baskets, free throws, fouls and subs
Every rate stat below is computed only from the tier that supports it, and
each output says how many games it rests on.
"""
from __future__ import annotations

import math
import re
import statistics as st
from collections import defaultdict

import numpy as np

# ---------------------------------------------------------------- play-by-play
EVENT_RULES = [
    ("corr", r"Оноо засварлав"),
    ("fg2x", r"^2 онооны .*(алдсан|хаагдсан)"),   # misses first: they also start with "2 оноо"
    ("fg3x", r"^3 онооны .*(алдсан|хаагдсан)"),
    ("fg2m", r"^2 оноо"),
    ("fg3m", r"^3 оноо"),
    ("ftm", r"Чөлөөт шидэлт.*оносон"),
    ("ftx", r"Чөлөөт шидэлт.*алдсан"),
    ("oreb", r"Довтолгооны самбар"),
    ("dreb", r"Хамгаалалтын самбар"),
    ("treb", r"Багийн самбар"),
    ("ast", r"^(Дамжуулалт|Оновчтой дамжуулалт)"),
    ("tov", r"^(Алдаа:|Багийн алдаа)"),
    ("stl", r"^Таслалт"),
    ("tf", r"Техникийн алдаа"),
    ("pf", r"(Хувийн|Спортлог бус|Хөлөг бус).*алдаа"),
    ("timeout", r"завсарлага"),
    ("sub", r"(Талбайд орлоо|Солилт)"),
]
_RULES = [(k, re.compile(p)) for k, p in EVENT_RULES]


def classify(action: str) -> str:
    for k, rx in _RULES:
        if rx.search(action or ""):
            return k
    return "other"


def clock_secs(c: str) -> float:
    c = (c or "").strip()
    if ":" in c:
        m, s = c.split(":")
        return int(m) * 60 + float(s)
    try:
        return float(c)
    except ValueError:
        return 0.0


def period_lengths(plays: list) -> dict:
    """Infer each period's length in seconds from the largest clock value seen (8/10 min, 5 min OT)."""
    mx = defaultdict(float)
    for p in plays:
        mx[p["period"]] = max(mx[p["period"]], clock_secs(p["clock"]))
    out = {}
    for per, m in mx.items():
        default = 300 if per > 4 else 600
        out[per] = max(default if m <= 0 else math.ceil(m / 60) * 60, 300)
    return out


def elapsed_timeline(plays: list) -> list:
    """[[elapsed_seconds, home, away], ...] for score-flow charts."""
    lens = period_lengths(plays)
    start, acc = {}, 0
    for per in sorted(lens):
        start[per] = acc
        acc += lens[per]
    out = []
    for per, secs, h, a in score_timeline(plays):
        t = start.get(per, 0) + max(0, lens.get(per, 600) - secs)
        out.append([round(t), h, a])
    for i in range(1, len(out)):  # keep time monotone when clocks were mis-entered
        out[i][0] = max(out[i][0], out[i - 1][0])
    return out


def score_timeline(plays: list) -> list:
    """Running (period, clock_secs, home, away) with scorer corrections undone.

    When the score drops (a correction), earlier entries above the corrected
    score are discarded, so the timeline is monotone and ends at the final.
    """
    tl = []
    for p in plays:
        if p.get("home") is None:
            continue
        pt = (p["period"], clock_secs(p["clock"]), p["home"], p["away"])
        if tl and (pt[2] < tl[-1][2] or pt[3] < tl[-1][3]):
            while tl and (tl[-1][2] > pt[2] or tl[-1][3] > pt[3]):
                tl.pop()
        if not tl or (pt[2], pt[3]) != (tl[-1][2], tl[-1][3]):
            tl.append(pt)
    return tl


def game_flow(tl: list) -> dict:
    lead_changes = ties = 0
    max_lead = {"home": 0, "away": 0}
    runs = {"home": 0, "away": 0}
    cur_run_side, cur_run = None, 0
    prev_sign = 0
    ph = pa = 0
    for _, _, h, a in tl:
        dh, da = h - ph, a - pa
        side = "home" if dh > 0 and da == 0 else "away" if da > 0 and dh == 0 else None
        pts = dh if side == "home" else da if side == "away" else 0
        if side:
            if side == cur_run_side:
                cur_run += pts
            else:
                cur_run_side, cur_run = side, pts
            runs[side] = max(runs[side], cur_run)
        diff = h - a
        sign = (diff > 0) - (diff < 0)
        if sign == 0 and (h or a):
            ties += 1
        if sign and prev_sign and sign != prev_sign:
            lead_changes += 1
        if sign:
            prev_sign = sign
        max_lead["home"] = max(max_lead["home"], diff)
        max_lead["away"] = max(max_lead["away"], -diff)
        ph, pa = h, a
    return {"lead_changes": lead_changes, "ties": ties, "max_lead": max_lead, "max_run": runs,
            "end": (ph, pa)}


def clutch_points(tl: list, n_periods_reg: int = 4, window: float = 180, margin: int = 5) -> dict | None:
    """Points scored in the last `window` seconds of Q4 + OT, if close entering it."""
    entry = None
    prev = (0, 0)
    for per, secs, h, a in tl:
        if per >= n_periods_reg and secs <= window:
            entry = prev
            break
        prev = (h, a)
    if entry is None or abs(entry[0] - entry[1]) > margin:
        return None
    end = tl[-1]
    return {"home": end[2] - entry[0], "away": end[3] - entry[1], "entry_diff": entry[0] - entry[1]}


# ---------------------------------------------------------------- per-game sides
def side_records(data: dict) -> list:
    """One record per (finished game, team)."""
    recs = []
    for g in data["games"].values():
        if not g.get("final") or g.get("division") != data["division"]:
            continue
        tl = score_timeline(g.get("plays", []))
        flow = game_flow(tl)
        clutch = clutch_points(tl)
        ev = defaultdict(lambda: defaultdict(int))  # team_id -> event -> count
        pev = defaultdict(lambda: defaultdict(int))  # (team_id, player) -> event -> count
        for p in g.get("plays", []):
            k = classify(p["action"])
            if p.get("team_id"):
                ev[p["team_id"]][k] += 1
                if p.get("player"):
                    pev[(p["team_id"], p["player"])][k] += 1
        both_tracked = all(g.get("box", {}).get(s, {}).get("tracked") for s in ("home", "away"))
        n_reg = 4
        for side, other in (("home", "away"), ("away", "home")):
            tid, oid = g[side]["team_id"], g[other]["team_id"]
            box = g.get("box", {}).get(side)
            obox = g.get("box", {}).get(other)
            recs.append({
                "game_id": g["game_id"], "date": g["date"], "venue": g.get("venue"),
                "team_id": tid, "opp_id": oid, "home": side == "home",
                "pts": g[f"{side}_score"], "opp_pts": g[f"{other}_score"],
                "periods": g.get(f"{side}_periods") or [], "opp_periods": g.get(f"{other}_periods") or [],
                "ot": len(g.get("periods", [])) > n_reg,
                "tracked": both_tracked, "box": box, "opp_box": obox,
                "ev": dict(ev[tid]), "opp_ev": dict(ev[oid]),
                "pev": {name: dict(c) for (t, name), c in pev.items() if t == tid},
                "flow": {"lead_changes": flow["lead_changes"], "ties": flow["ties"],
                         "max_lead": flow["max_lead"][side], "opp_max_lead": flow["max_lead"][other],
                         "max_run": flow["max_run"][side], "opp_max_run": flow["max_run"][other],
                         "timeline_ok": flow["end"] == (g["home_score"], g["away_score"])},
                "clutch": ({"pts": clutch[side], "opp_pts": clutch[other],
                            "entry_diff": clutch["entry_diff"] * (1 if side == "home" else -1)}
                           if clutch else None),
                "sheet_pdf": g.get("sheet_pdf"),
            })
    recs.sort(key=lambda r: r["date"])
    return recs


# ---------------------------------------------------------------- team metrics
def _sum(recs, f):
    return sum(f(r) or 0 for r in recs)


def safe_div(a, b, scale=1.0):
    return (a / b * scale) if b else None


def shooting_from_box(recs: list, which: str = "box") -> dict:
    """Aggregate shooting/possession stats over tracked games."""
    t = defaultdict(float)
    n = 0
    for r in recs:
        if not r["tracked"]:
            continue
        b = r[which]
        if not b or not b.get("totals"):
            continue
        n += 1
        tot = b["totals"]
        for k in ("fgm", "fga", "tpm", "tpa", "ftm", "fta", "reb", "ast", "stl", "blk"):
            t[k] += tot.get(k) or 0
        e = r["ev"] if which == "box" else r["opp_ev"]
        t["oreb"] += e.get("oreb", 0)
        t["dreb"] += e.get("dreb", 0)
        t["tov"] += e.get("tov", 0)
        t["pts"] += r["pts"] if which == "box" else r["opp_pts"]
    if not n:
        return {"games": 0}
    poss = t["fga"] - t["oreb"] + t["tov"] + 0.44 * t["fta"]
    return {
        "games": n,
        "fg_pct": safe_div(t["fgm"], t["fga"], 100), "tp_pct": safe_div(t["tpm"], t["tpa"], 100),
        "ft_pct": safe_div(t["ftm"], t["fta"], 100),
        "two_pct": safe_div(t["fgm"] - t["tpm"], t["fga"] - t["tpa"], 100),
        "efg_pct": safe_div(t["fgm"] + 0.5 * t["tpm"], t["fga"], 100),
        "ts_pct": safe_div(t["pts"], 2 * (t["fga"] + 0.44 * t["fta"]), 100),
        "tpa_rate": safe_div(t["tpa"], t["fga"], 100), "ft_rate": safe_div(t["fta"], t["fga"], 100),
        "fga_pg": t["fga"] / n, "tpa_pg": t["tpa"] / n, "fta_pg": t["fta"] / n,
        "reb_pg": t["reb"] / n, "oreb_pg": t["oreb"] / n, "dreb_pg": t["dreb"] / n,
        "ast_pg": t["ast"] / n, "stl_pg": t["stl"] / n, "blk_pg": t["blk"] / n, "tov_pg": t["tov"] / n,
        "ast_per_fgm": safe_div(t["ast"], t["fgm"], 100),
        "poss_pg": poss / n, "ortg": safe_div(t["pts"], poss, 100), "tov_pct": safe_div(t["tov"], poss, 100),
        "_oreb": t["oreb"], "_dreb": t["dreb"],
    }


def team_profile(tid: str, recs_all: list) -> dict:
    recs = [r for r in recs_all if r["team_id"] == tid]
    n = len(recs)
    prof = {"team_id": tid, "gp": n}
    if not n:
        return prof
    w = sum(r["pts"] > r["opp_pts"] for r in recs)
    margins = [r["pts"] - r["opp_pts"] for r in recs]
    prof.update({
        "w": w, "l": n - w,
        "ppg": st.mean(r["pts"] for r in recs), "opp_ppg": st.mean(r["opp_pts"] for r in recs),
        "margin": st.mean(margins), "margin_sd": st.pstdev(margins) if n > 1 else None,
        "home": (sum(r["pts"] > r["opp_pts"] for r in recs if r["home"]), sum(r["pts"] < r["opp_pts"] for r in recs if r["home"])),
        "away": (sum(r["pts"] > r["opp_pts"] for r in recs if not r["home"]), sum(r["pts"] < r["opp_pts"] for r in recs if not r["home"])),
        "close": (sum(m > 0 for m in margins if abs(m) <= 5), sum(m < 0 for m in margins if abs(m) <= 5)),
        "ot_games": sum(r["ot"] for r in recs),
        "high": max(r["pts"] for r in recs), "low": min(r["pts"] for r in recs),
    })
    # quarters (regulation only)
    q_for, q_against = [[] for _ in range(4)], [[] for _ in range(4)]
    for r in recs:
        for i in range(4):
            if i < len(r["periods"]) and r["periods"][i] is not None:
                q_for[i].append(r["periods"][i])
                q_against[i].append(r["opp_periods"][i])
    prof["q_for"] = [st.mean(x) if x else None for x in q_for]
    prof["q_against"] = [st.mean(x) if x else None for x in q_against]
    prof["q_diff"] = [(a - b) if a is not None else None for a, b in zip(prof["q_for"], prof["q_against"])]
    prof["h1_diff"] = sum(d for d in prof["q_diff"][:2] if d is not None)
    prof["h2_diff"] = sum(d for d in prof["q_diff"][2:] if d is not None)
    # scoring sources: made 2s/3s/FTs come from the box score in every game (attempts only when tracked)
    def made(r, opp=False):
        b = r["opp_box"] if opp else r["box"]
        tot = (b or {}).get("totals") or {}
        if tot.get("fgm") is not None and tot.get("tpm") is not None and tot.get("ftm") is not None:
            return tot["fgm"] - tot["tpm"], tot["tpm"], tot["ftm"]
        e = r["opp_ev"] if opp else r["ev"]  # fallback: play-by-play makes
        return e.get("fg2m", 0), e.get("fg3m", 0), e.get("ftm", 0)
    for key, opp in (("", False), ("opp_", True)):
        m2, m3, ftm = (sum(made(r, opp)[i] for r in recs) for i in range(3))
        tot = 2 * m2 + 3 * m3 + ftm
        prof[key + "pts_share"] = {"two": safe_div(2 * m2, tot, 100), "three": safe_div(3 * m3, tot, 100),
                                   "ft": safe_div(ftm, tot, 100)}
        prof[key + "made_pg"] = {"two": m2 / n, "three": m3 / n, "ft": ftm / n}
    prof["tpm_pg"] = prof["made_pg"]["three"]
    prof["pf_pg"] = _sum(recs, lambda r: r["ev"].get("pf", 0) + r["ev"].get("tf", 0)) / n
    prof["opp_pf_pg"] = _sum(recs, lambda r: r["opp_ev"].get("pf", 0) + r["opp_ev"].get("tf", 0)) / n
    # flow
    ok = [r for r in recs if r["flow"]["timeline_ok"]]
    if ok:
        prof["avg_max_lead"] = st.mean(r["flow"]["max_lead"] for r in ok)
        prof["avg_opp_max_lead"] = st.mean(r["flow"]["opp_max_lead"] for r in ok)
        prof["avg_max_run"] = st.mean(r["flow"]["max_run"] for r in ok)
        prof["avg_opp_max_run"] = st.mean(r["flow"]["opp_max_run"] for r in ok)
        prof["best_run"] = max(r["flow"]["max_run"] for r in ok)
        prof["worst_run_allowed"] = max(r["flow"]["opp_max_run"] for r in ok)
        prof["lead_changes_pg"] = st.mean(r["flow"]["lead_changes"] for r in ok)
    cl = [r["clutch"] for r in recs if r["clutch"]]
    prof["clutch"] = {"games": len(cl), "pts": sum(c["pts"] for c in cl), "opp_pts": sum(c["opp_pts"] for c in cl)}
    # tracked-game advanced stats
    off = shooting_from_box(recs, "box")
    dfn = shooting_from_box(recs, "opp_box")
    prof["off"], prof["def"] = off, dfn
    if off.get("games"):
        tot_o = off["_oreb"] + dfn["_dreb"]
        tot_d = off["_dreb"] + dfn["_oreb"]
        prof["oreb_pct"] = safe_div(off["_oreb"], tot_o, 100)
        prof["dreb_pct"] = safe_div(off["_dreb"], tot_d, 100)
        prof["drtg"] = dfn.get("ortg")
        prof["net_rtg"] = (off["ortg"] - dfn["ortg"]) if off.get("ortg") and dfn.get("ortg") else None
    # form
    last = recs[-3:]
    prof["last3_margin"] = st.mean(r["pts"] - r["opp_pts"] for r in last)
    prof["games"] = [{"date": r["date"], "opp_id": r["opp_id"], "home": r["home"], "pts": r["pts"],
                      "opp_pts": r["opp_pts"], "tracked": r["tracked"], "ot": r["ot"],
                      "game_id": r["game_id"], "periods": r["periods"], "opp_periods": r["opp_periods"],
                      "max_run": r["flow"]["max_run"], "opp_max_run": r["flow"]["opp_max_run"]}
                     for r in recs]
    return prof


# ---------------------------------------------------------------- players
def player_table(tid: str, recs_all: list, team: dict) -> list:
    recs = [r for r in recs_all if r["team_id"] == tid]
    roster = {p["player_id"]: p for p in team.get("roster", [])}
    agg = {}
    team_pts = sum(r["pts"] for r in recs)
    for r in recs:
        b = r["box"]
        if not b:
            continue
        box_tracked = b.get("tracked")
        for p in b["players"]:
            a = agg.setdefault(p["player_id"], defaultdict(float, {"name": p["name"], "number": p["number"],
                                                                     "pts_list": []}))
            played = (p.get("pts") or 0) > 0 or (p.get("min") or 0) > 0 or any(
                (p.get(k) or 0) > 0 for k in ("reb", "ast", "stl", "blk", "fga", "fgm", "fta", "ftm"))
            a["gp_listed"] += 1
            if played:
                a["gp"] += 1
            a["pts"] += p.get("pts") or 0
            a["pts_list"].append(p.get("pts") or 0)
            a["starts"] += 1 if p.get("starter") else 0
            a["tpm_all"] += p.get("tpm") or 0
            a["fgm_all"] += p.get("fgm") or 0
            a["ftm_all"] += p.get("ftm") or 0
            pe = r["pev"].get(p["name"], {})
            a["pf_all"] += pe.get("pf", 0) + pe.get("tf", 0)
            if box_tracked and r["tracked"]:
                a["gp_tr"] += 1
                for k in ("min", "pts", "reb", "ast", "stl", "blk", "fgm", "fga", "tpm", "tpa", "ftm", "fta", "pm"):
                    a[k + "_tr"] += p.get(k) or 0
                a["tov_tr"] += pe.get("tov", 0)
                a["oreb_tr"] += pe.get("oreb", 0)
    out = []
    for pid, a in agg.items():
        gp = a["gp"] or 0
        if not gp:
            continue
        ro = roster.get(pid, {})
        tr = a["gp_tr"]
        row = {
            "player_id": pid, "name": a["name"], "full_name": ro.get("name"), "number": a["number"],
            "position": ro.get("position"), "height_m": ro.get("height_m"), "captain": ro.get("captain", False),
            "gp": int(gp), "starts": int(a["starts"]), "ppg": a["pts"] / gp,
            "pts_total": int(a["pts"]), "high": max(a["pts_list"]),
            "pts_sd": st.pstdev(a["pts_list"]) if len(a["pts_list"]) > 1 else 0.0,
            "share": safe_div(a["pts"], team_pts, 100),
            "tpm_pg": a["tpm_all"] / gp, "pf_pg": a["pf_all"] / gp,
            "made": {"two": int(a["fgm_all"] - a["tpm_all"]), "three": int(a["tpm_all"]), "ft": int(a["ftm_all"])},
            "gp_tr": int(tr),
        }
        if tr:
            row.update({
                "mpg": a["min_tr"] / tr, "rpg": a["reb_tr"] / tr, "apg": a["ast_tr"] / tr,
                "spg": a["stl_tr"] / tr, "bpg": a["blk_tr"] / tr, "topg": a["tov_tr"] / tr,
                "fg": (int(a["fgm_tr"]), int(a["fga_tr"])), "tp": (int(a["tpm_tr"]), int(a["tpa_tr"])),
                "ft": (int(a["ftm_tr"]), int(a["fta_tr"])),
                "fg_pct": safe_div(a["fgm_tr"], a["fga_tr"], 100), "tp_pct": safe_div(a["tpm_tr"], a["tpa_tr"], 100),
                "ft_pct": safe_div(a["ftm_tr"], a["fta_tr"], 100),
                "ts_pct": safe_div(a["pts_tr"], 2 * (a["fga_tr"] + 0.44 * a["fta_tr"]), 100),
                "pm_pg": a["pm_tr"] / tr,
                "pts_per40": safe_div(a["pts_tr"], a["min_tr"], 40) if a["min_tr"] >= 20 else None,
            })
        out.append(row)
    out.sort(key=lambda x: -x["ppg"])
    return out


# ---------------------------------------------------------------- ratings
def ratings(recs_all: list, team_ids: list, ridge: float = 1.5) -> dict:
    """Ridge-regularised offense/defense ratings with home-court term.

    pts_for = mu + off[team] - def[opp] + hca * is_home
    Net rating = off + def (points per game better than an average D1 team).
    """
    idx = {t: i for i, t in enumerate(team_ids)}
    n = len(team_ids)
    rows, y = [], []
    for r in recs_all:
        if r["team_id"] not in idx or r["opp_id"] not in idx:
            continue
        x = np.zeros(2 * n + 2)
        x[0] = 1
        x[1] = 1 if r["home"] else 0
        x[2 + idx[r["team_id"]]] = 1
        x[2 + n + idx[r["opp_id"]]] = -1
        rows.append(x)
        y.append(r["pts"])
    if not rows:
        return {}
    X, Y = np.array(rows), np.array(y, dtype=float)
    reg = np.eye(2 * n + 2) * ridge
    reg[0, 0] = reg[1, 1] = 0.01
    beta = np.linalg.solve(X.T @ X + reg, X.T @ Y)
    resid = Y - X @ beta
    # sd of game margin ~ sqrt(2) * sd of a team score residual
    sigma = max(10.0, float(np.sqrt(2 * np.mean(resid ** 2) * len(Y) / max(1, len(Y) - n))))
    out = {"mu": float(beta[0]), "hca": float(beta[1]), "sigma": sigma, "teams": {}}
    for t, i in idx.items():
        o, d = float(beta[2 + i]), float(beta[2 + n + i])
        out["teams"][t] = {"off": o, "def": d, "net": o + d}
    return out


def predict(rt: dict, a: str, b: str, a_home: bool | None) -> dict:
    ta, tb = rt["teams"][a], rt["teams"][b]
    hca = 0 if a_home is None else (rt["hca"] if a_home else 0)
    hcb = 0 if a_home is None else (0 if a_home else rt["hca"])
    pa = rt["mu"] + ta["off"] - tb["def"] + hca
    pb = rt["mu"] + tb["off"] - ta["def"] + hcb
    m = pa - pb
    wp = 0.5 * (1 + math.erf(m / (rt["sigma"] * math.sqrt(2))))
    return {"pts": pa, "opp_pts": pb, "margin": m, "win_prob": wp}


# ---------------------------------------------------------------- league baselines
def league_baseline(profiles: dict) -> dict:
    keys_off = ["fg_pct", "tp_pct", "ft_pct", "efg_pct", "ts_pct", "tpa_rate", "ft_rate", "tov_pct",
                "poss_pg", "ortg", "reb_pg", "ast_pg", "stl_pg", "blk_pg"]
    base = {}
    for k in keys_off:
        vals = [p["off"][k] for p in profiles.values() if p.get("off", {}).get("games") and p["off"].get(k) is not None]
        base[k] = st.mean(vals) if vals else None
    for k in ("oreb_pct", "dreb_pct", "ppg", "pf_pg"):
        vals = [p[k] for p in profiles.values() if p.get(k) is not None]
        base[k] = st.mean(vals) if vals else None
    sh = [p["pts_share"]["three"] for p in profiles.values() if p.get("pts_share", {}).get("three") is not None]
    base["three_share"] = st.mean(sh) if sh else None
    ft = [p["pts_share"]["ft"] for p in profiles.values() if p.get("pts_share", {}).get("ft") is not None]
    base["ft_share"] = st.mean(ft) if ft else None
    for k in ("two", "three", "ft"):
        v = [p["made_pg"][k] for p in profiles.values() if p.get("made_pg")]
        base[k + "_made_pg"] = st.mean(v) if v else None
    return base


# ---------------------------------------------------------------- scouting notes
def _fmt(v, d=1):
    return "–" if v is None else f"{v:.{d}f}"


def scouting_notes(opp: dict, prof: dict, players: list, base: dict, names: dict, focus: dict,
                   focus_prof: dict, focus_players: list) -> list:
    """Rule-based, evidence-backed notes. Each: (tag, english, mongolian)."""
    notes = []

    def add(tag, en, mn):
        notes.append((tag, en, mn))

    gp = prof.get("gp", 0)
    if not gp:
        return [("data", "No completed games yet, so there is nothing to scout from.",
                 "Дууссан тоглолт алга тул шинжлэх өгөгдөл байхгүй.")]
    off, dfn = prof.get("off", {}), prof.get("def", {})
    tr = off.get("games", 0)
    lg = base

    if players:
        top = players[0]
        if top["share"] and top["share"] >= 25:
            add("threat",
                f"Offense runs through #{top['number']} {top['name']}: {top['ppg']:.1f} PPG, {top['share']:.0f}% of team points. "
                f"Primary defensive assignment; face-guard him and make others beat us.",
                f"Довтолгоо #{top['number']} {top['name']}-аар дамждаг: дунджаар {top['ppg']:.1f} оноо, багийн онооны {top['share']:.0f}%. "
                f"Хамгаалалтын гол даалгавар: биеэр нь хааж, бусад тоглогчоор оноо авахуул.")
        scorers = [p for p in players if p["ppg"] >= 8]
        if len(scorers) >= 4:
            nm = ", ".join(p["name"] for p in scorers[:5])
            add("threat",
                f"Balanced attack: {len(scorers)} players average 8+ PPG ({nm}). Team defense over single-player focus.",
                f"Тэнцвэртэй довтолгоо: {len(scorers)} тоглогч дунджаар 8+ оноо авдаг ({nm}). Нэг тоглогч биш, багаараа хамгаал.")
        shooters = [p for p in players if p.get("tp") and p["tp"][1] >= 6 and (p.get("tp_pct") or 0) >= 35]
        if shooters:
            lst = ", ".join(f"{p['name']} ({p['tp'][0]}/{p['tp'][1]}, {p['tp_pct']:.0f}%)" for p in shooters[:3])
            add("threat",
                f"Respect the 3-point shooters: {lst}. Close out hard; no help off them.",
                f"3 онооны мэргэн шидэгчид: {lst}. Шидэлтэнд нь хурдан гарч хаа, тэднээс холдож туслалцаа бүү өг.")
        foulers = [p for p in players if p["gp"] >= 2 and p["pf_pg"] >= 3.5 and p["ppg"] >= 6]
        if foulers:
            lst = ", ".join(f"{p['name']} ({p['pf_pg']:.1f})" for p in foulers[:3])
            add("edge",
                f"Foul-trouble targets (fouls per game): {lst}. Attack them off the dribble early.",
                f"Алдаанд оруулах боломжтой (тоглолтын дундаж алдаа): {lst}. Эхнээс нь бөмбөг хөтөлж дайр.")
        bigs = [p for p in players if (p.get("rpg") or 0) >= 7]
        if bigs:
            lst = ", ".join(f"{p['name']} ({p['rpg']:.1f}{', ' + format(p['height_m'], '.2f') + ' m' if p.get('height_m') else ''})" for p in bigs[:3])
            add("threat",
                f"Strong on the boards (rebounds per game): {lst}. Box out on every shot.",
                f"Самбарт хүчтэй (тоглолтын дундаж самбар): {lst}. Шидэлт бүр дээр биеэрээ хааж самбар ав.")

    if tr:
        if off.get("tp_pct") is not None and lg.get("tp_pct"):
            d = off["tp_pct"] - lg["tp_pct"]
            if d <= -4:
                add("edge",
                    f"Poor from deep: {off['tp_pct']:.1f}% 3P (league {lg['tp_pct']:.1f}%) on {off['tpa_pg']:.0f} attempts per game. Pack the paint and dare them to shoot.",
                    f"3 оноог муу шиддэг: {off['tp_pct']:.1f}% (лигийн дундаж {lg['tp_pct']:.1f}%), тоглолтод {off['tpa_pg']:.0f} оролдлого. Будгийг шахаж хамгаалаад гаднаас шидүүл.")
            elif d >= 4:
                add("threat",
                    f"Dangerous from deep: {off['tp_pct']:.1f}% 3P (league {lg['tp_pct']:.1f}%). Run them off the line; switch screens on the perimeter.",
                    f"3 оноог сайн шиддэг: {off['tp_pct']:.1f}% (лигийн дундаж {lg['tp_pct']:.1f}%). Шугамаас холдуул, гадна талд хаалтыг сольж хамгаал.")
        if off.get("ft_rate") and lg.get("ft_rate") and off["ft_rate"] - lg["ft_rate"] >= 8:
            add("threat",
                f"Live at the line: {off['ft_rate']:.0f} free throws per 100 shots (league {lg['ft_rate']:.0f}). Wall up; avoid reach-ins and cheap fouls.",
                f"Чөлөөт шидэлтэнд их гардаг: 100 шидэлт тутамд {off['ft_rate']:.0f} чөлөөт шидэлт (лигийн дундаж {lg['ft_rate']:.0f}). Гараар сунгаж алдаа бүү хий.")
        if off.get("ft_pct") is not None and off["ft_pct"] < 60:
            add("edge",
                f"Weak free-throw team ({off['ft_pct']:.0f}% FT). Late-game fouling strategy is viable.",
                f"Чөлөөт шидэлт сул ({off['ft_pct']:.0f}%). Төгсгөлд санаатай алдаа хийх тактик үр дүнтэй.")
        if off.get("tov_pct") and lg.get("tov_pct") and off["tov_pct"] - lg["tov_pct"] >= 3:
            add("edge",
                f"Turnover-prone: {off['tov_pct']:.1f} turnovers per 100 possessions (league {lg['tov_pct']:.1f}). Full-court pressure and traps should pay.",
                f"Бөмбөг их алддаг: 100 эзэмшил тутамд {off['tov_pct']:.1f} алдагдал (лигийн дундаж {lg['tov_pct']:.1f}). Бүтэн талбайн дарамт, давхар хамгаалалт үр дүнтэй.")
        if prof.get("oreb_pct") and lg.get("oreb_pct") and prof["oreb_pct"] - lg["oreb_pct"] >= 5:
            add("threat",
                f"Crash the offensive glass: {prof['oreb_pct']:.0f}% offensive rebound rate (league {lg['oreb_pct']:.0f}%). All five must rebound, guards included.",
                f"Довтолгооны самбарт идэвхтэй: {prof['oreb_pct']:.0f}% (лигийн дундаж {lg['oreb_pct']:.0f}%). Хамгаалагчид ч гэсэн тав уулаа самбарт ор.")
        if prof.get("dreb_pct") and lg.get("dreb_pct") and lg["dreb_pct"] - prof["dreb_pct"] >= 5:
            add("edge",
                f"Soft on the defensive glass: {prof['dreb_pct']:.0f}% defensive rebound rate (league {lg['dreb_pct']:.0f}%). Send extra bodies to the offensive boards.",
                f"Хамгаалалтын самбар сул: {prof['dreb_pct']:.0f}% (лигийн дундаж {lg['dreb_pct']:.0f}%). Довтолгооны самбарт олон хүн ор.")
        if dfn.get("efg_pct") and lg.get("efg_pct"):
            d = dfn["efg_pct"] - lg["efg_pct"]
            if d >= 4:
                add("edge",
                    f"Porous defense: opponents shoot {dfn['efg_pct']:.1f}% eFG against them (league {lg['efg_pct']:.1f}%).",
                    f"Хамгаалалт сул: өрсөлдөгчид тэдний эсрэг {dfn['efg_pct']:.1f}% үр ашигтай шиддэг (лигийн дундаж {lg['efg_pct']:.1f}%).")
            elif d <= -4:
                add("threat",
                    f"Stingy defense: opponents held to {dfn['efg_pct']:.1f}% eFG (league {lg['efg_pct']:.1f}%). Expect a grind; value every possession.",
                    f"Хамгаалалт хатуу: өрсөлдөгчдийг {dfn['efg_pct']:.1f}% үр ашигтай шидэлтэд барьдаг (лигийн дундаж {lg['efg_pct']:.1f}%). Эзэмшил бүрийг үнэл.")
        if off.get("poss_pg") and lg.get("poss_pg"):
            d = off["poss_pg"] - lg["poss_pg"]
            if abs(d) >= 5:
                if d > 0:
                    add("style", f"Fast tempo: ~{off['poss_pg']:.0f} possessions per game (league {lg['poss_pg']:.0f}). Get back in transition.",
                        f"Хурдан хэмнэлтэй: тоглолтод ~{off['poss_pg']:.0f} эзэмшил (лигийн дундаж {lg['poss_pg']:.0f}). Сөрөг довтолгоонд хурдан буц.")
                else:
                    add("style", f"Slow tempo: ~{off['poss_pg']:.0f} possessions per game (league {lg['poss_pg']:.0f}). Push the pace to take them out of rhythm.",
                        f"Удаан хэмнэлтэй: тоглолтод ~{off['poss_pg']:.0f} эзэмшил (лигийн дундаж {lg['poss_pg']:.0f}). Хэмнэлийг нь эвдэхийн тулд хурдасга.")
    else:
        sh = prof["pts_share"]
        if sh.get("three") is not None and lg.get("three_share"):
            if sh["three"] - lg["three_share"] >= 6:
                add("threat", f"{sh['three']:.0f}% of their points come from 3s (league {lg['three_share']:.0f}%): a perimeter team.",
                    f"Онооных нь {sh['three']:.0f}% нь 3 онооноос (лигийн дундаж {lg['three_share']:.0f}%): гаднаас тоглодог баг.")
            elif lg["three_share"] - sh["three"] >= 6:
                add("edge", f"Only {sh['three']:.0f}% of points from 3s (league {lg['three_share']:.0f}%). Protect the paint first.",
                    f"Онооных нь ердөө {sh['three']:.0f}% нь 3 онооноос (лигийн дундаж {lg['three_share']:.0f}%). Эхлээд будгаа хамгаал.")

    if lg.get("pf_pg") and prof.get("pf_pg") and prof["pf_pg"] - lg["pf_pg"] >= 3:
        add("edge", f"Foul-heavy: {prof['pf_pg']:.1f} fouls per game (league {lg['pf_pg']:.1f}). Attack the rim; we should reach the bonus early.",
            f"Алдаа их хийдэг: тоглолтод {prof['pf_pg']:.1f} алдаа (лигийн дундаж {lg['pf_pg']:.1f}). Сагс руу дайрч, торгуулийн шидэлтэнд эрт хүр.")

    qd = prof.get("q_diff") or []
    if qd and all(x is not None for x in qd):
        best = max(range(4), key=lambda i: qd[i])
        worst = min(range(4), key=lambda i: qd[i])
        if qd[best] >= 3:
            add("style", f"Strongest in Q{best + 1} ({qd[best]:+.1f} avg). Be ready for their push then.",
                f"{best + 1}-р үедээ хамгийн хүчтэй (дунджаар {qd[best]:+.1f}). Тэр үед дайралтад нь бэлэн бай.")
        if qd[worst] <= -3:
            add("edge", f"Weakest in Q{worst + 1} ({qd[worst]:+.1f} avg). A window to build a lead.",
                f"{worst + 1}-р үедээ хамгийн сул (дунджаар {qd[worst]:+.1f}). Зөрүүг нэмэгдүүлэх боломж.")
        if prof["h2_diff"] - prof["h1_diff"] <= -8:
            add("edge", f"Fades after halftime: {prof['h1_diff']:+.1f} in the 1st half vs {prof['h2_diff']:+.1f} in the 2nd. Conditioning and depth edge for us.",
                f"Завсарлагааны дараа суларч: 1-р хагаст {prof['h1_diff']:+.1f}, 2-р хагаст {prof['h2_diff']:+.1f}. Бие бялдар, сэлгээгээр давуу.")
        elif prof["h2_diff"] - prof["h1_diff"] >= 8:
            add("threat", f"Second-half team: {prof['h1_diff']:+.1f} in the 1st half vs {prof['h2_diff']:+.1f} in the 2nd. Don't relax with a halftime lead.",
                f"2-р хагаст хүчтэй: 1-р хагаст {prof['h1_diff']:+.1f}, 2-р хагаст {prof['h2_diff']:+.1f}. Завсарлагаанд тэргүүлж байгаад бүү тайвшир.")

    if prof.get("worst_run_allowed") and prof["worst_run_allowed"] >= 14:
        add("edge", f"Prone to opponent runs (gave up a {prof['worst_run_allowed']}-0 run). Keep pressing when we have momentum.",
            f"Өрсөлдөгчид дараалан оноо алддаг ({prof['worst_run_allowed']}-0 цуврал алдсан). Давуу үедээ дарамтаа үргэлжлүүл.")
    if prof.get("best_run") and prof["best_run"] >= 14:
        add("threat", f"Can go on big runs (best {prof['best_run']}-0). Use timeouts early to stop their momentum.",
            f"Том цуврал оноо авч чаддаг (хамгийн их {prof['best_run']}-0). Эрч хүчийг нь минутын завсарлагаар эрт зогсоо.")

    cw, cl = prof.get("close", (0, 0))
    if cw + cl >= 2:
        add("style", f"Close games (5 points or fewer): {cw}–{cl}.", f"Ойрын тоглолтууд (5 ба түүнээс бага зөрүү): {cw}–{cl}.")
    if gp >= 3 and prof["last3_margin"] - prof["margin"] >= 6:
        add("threat", f"Trending up: last-3 margin {prof['last3_margin']:+.1f} vs season {prof['margin']:+.1f}.",
            f"Өсөх хандлагатай: сүүлийн 3 тоглолтын зөрүү {prof['last3_margin']:+.1f}, улирлын {prof['margin']:+.1f}.")
    elif gp >= 3 and prof["margin"] - prof["last3_margin"] >= 6:
        add("edge", f"Trending down: last-3 margin {prof['last3_margin']:+.1f} vs season {prof['margin']:+.1f}.",
            f"Буурах хандлагатай: сүүлийн 3 тоглолтын зөрүү {prof['last3_margin']:+.1f}, улирлын {prof['margin']:+.1f}.")

    fo = {g["opp_id"]: g for g in (focus_prof or {}).get("games", [])} if focus else {}
    common_en, common_mn = [], []
    for g in prof.get("games", []):
        if g["opp_id"] in fo and g["opp_id"] != focus["id"]:
            f = fo[g["opp_id"]]
            n = names.get(g["opp_id"], "?")
            common_en.append(f"{n}: them {g['pts'] - g['opp_pts']:+d}, us {f['pts'] - f['opp_pts']:+d}")
            common_mn.append(f"{n}: тэд {g['pts'] - g['opp_pts']:+d}, бид {f['pts'] - f['opp_pts']:+d}")
    if common_en:
        add("compare", "Common opponents: " + "; ".join(common_en) + ".", "Нийтлэг өрсөлдөгчид: " + "; ".join(common_mn) + ".")
    if tr < gp:
        add("data", f"Advanced stats rest on {tr} of {gp} games with full tracking; the rest are points-only.",
            f"Нарийвчилсан статистик {gp} тоглолтоос {tr}-д л бүрэн бүртгэгдсэн; бусад нь зөвхөн оноотой.")
    return notes


# ---------------------------------------------------------------- orchestrate
def analyze(data: dict, today: str) -> dict:
    recs = side_records(data)
    teams = data["teams"]
    names = {t: teams[t]["short"] for t in teams}
    tids = [r["team_id"] for r in data["standings"]]
    profiles = {t: team_profile(t, recs) for t in tids}
    for t in tids:
        profiles[t]["players"] = player_table(t, recs, teams[t])
    rt = ratings(recs, tids)
    base = league_baseline(profiles)
    focus = data["focus_team_id"]
    fprof = profiles[focus]

    # schedule: published fixtures for the focus team
    upcoming = []
    for g in data["games"].values():
        if g.get("final"):
            continue
        ids = (g["home"]["team_id"], g["away"]["team_id"])
        if focus in ids:
            opp = ids[1] if ids[0] == focus else ids[0]
            upcoming.append({"game_id": g["game_id"], "date": g["date"], "venue": g.get("venue"),
                             "status": g.get("status"), "opp_id": opp, "home": ids[0] == focus,
                             "past_due": g["date"] < today})
    upcoming.sort(key=lambda x: x["date"])
    played = {}
    for gm in fprof.get("games", []):
        played.setdefault(gm["opp_id"], []).append(gm)

    opponents = []
    for t in tids:
        if t == focus:
            continue
        fx = [u for u in upcoming if u["opp_id"] == t]
        nxt = next((u for u in fx if not u["past_due"]), None)
        pred = predict(rt, focus, t, nxt["home"] if nxt else None) if rt else None
        status = "scheduled" if nxt else ("played" if t in played else "not yet scheduled")
        opponents.append({
            "team_id": t, "status": status, "fixture": nxt, "h2h": played.get(t, []),
            "prediction": pred, "rating": rt["teams"].get(t) if rt else None,
            "notes": scouting_notes(teams[t], profiles[t], profiles[t]["players"], base, names,
                                    teams[focus], fprof, fprof["players"]),
        })
    order = {"scheduled": 0, "not yet scheduled": 1, "played": 2}
    opponents.sort(key=lambda o: (order[o["status"]], o["fixture"]["date"] if o["fixture"] else "",
                                  -(o["rating"]["net"] if o["rating"] else 0)))

    focus_notes = self_notes(fprof, base)
    return {"recs": recs, "profiles": profiles, "ratings": rt, "baseline": base, "names": names,
            "upcoming": upcoming, "opponents": opponents, "focus_notes": focus_notes}


def self_notes(prof: dict, base: dict) -> list:
    """Strengths / weaknesses of the focus team relative to the league."""
    out = []
    off, dfn = prof.get("off", {}), prof.get("def", {})
    checks = [
        ("Effective FG%", off.get("efg_pct"), base.get("efg_pct"), True, "%"),
        ("3P%", off.get("tp_pct"), base.get("tp_pct"), True, "%"),
        ("FT%", off.get("ft_pct"), base.get("ft_pct"), True, "%"),
        ("FT rate (FTA/100 FGA)", off.get("ft_rate"), base.get("ft_rate"), True, ""),
        ("Turnovers / 100 poss", off.get("tov_pct"), base.get("tov_pct"), False, ""),
        ("Offensive rebound %", prof.get("oreb_pct"), base.get("oreb_pct"), True, "%"),
        ("Defensive rebound %", prof.get("dreb_pct"), base.get("dreb_pct"), True, "%"),
        ("Opponent eFG%", dfn.get("efg_pct"), base.get("efg_pct"), False, "%"),
        ("Opponent TOV / 100 poss", dfn.get("tov_pct"), base.get("tov_pct"), True, ""),
        ("Fouls per game", prof.get("pf_pg"), base.get("pf_pg"), False, ""),
    ]
    for label, v, b, higher_good, unit in checks:
        if v is None or b is None:
            continue
        d = v - b
        good = d > 0 if higher_good else d < 0
        out.append({"label": label, "value": v, "league": b, "delta": d, "good": good,
                    "strong": abs(d) >= (4 if unit == "%" else 2)})
    return out
