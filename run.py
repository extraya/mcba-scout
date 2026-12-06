"""Automated MCBA scouting report for UFE (СЭЗИС).

    python run.py                 # refresh pages older than 3 h, rebuild report
    python run.py --refresh       # ignore the cache (finished games stay cached)
    python run.py --offline       # rebuild from cache only
    python run.py --team <uuid>   # scout for a different team

Outputs in ./output: report.html, data/*.csv, data/mcba_raw.json
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mcba_scout.analysis import analyze  # noqa: E402
from mcba_scout.collect import collect  # noqa: E402
from mcba_scout.report import render  # noqa: E402
from mcba_scout.scraper import Fetcher  # noqa: E402

UFE_ID = "b76f10cd-8c7c-5f96-b21a-f45462416d67"
ROOT = Path(__file__).resolve().parent


def write_csv(path: Path, rows: list, cols: list):
    with path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 2) if isinstance(v, float) else v) for k, v in r.items()})


def export(data: dict, A: dict, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    names = A["names"]
    teams = []
    for tid, p in A["profiles"].items():
        rt = A["ratings"]["teams"][tid]
        row = {"team": names[tid], "team_id": tid, "gp": p.get("gp"), "w": p.get("w"), "l": p.get("l"),
               "ppg": p.get("ppg"), "opp_ppg": p.get("opp_ppg"), "margin": p.get("margin"),
               "adj_off": rt["off"], "adj_def": rt["def"], "adj_net": rt["net"],
               "tracked_games": p.get("off", {}).get("games"), "oreb_pct": p.get("oreb_pct"),
               "dreb_pct": p.get("dreb_pct"), "pf_pg": p.get("pf_pg"),
               "three_pts_share": p.get("pts_share", {}).get("three")}
        for k in ("ortg", "poss_pg", "efg_pct", "ts_pct", "fg_pct", "tp_pct", "ft_pct", "tpa_rate", "ft_rate", "tov_pct"):
            row[k] = p.get("off", {}).get(k)
            row["opp_" + k] = p.get("def", {}).get(k)
        for i in range(4):
            row[f"q{i + 1}_diff"] = (p.get("q_diff") or [None] * 4)[i]
        teams.append(row)
    write_csv(out / "teams.csv", teams, list(teams[0].keys()))

    players = []
    for tid, p in A["profiles"].items():
        for pl in p["players"]:
            r = dict(pl, team=names[tid])
            for k in ("fg", "tp", "ft"):
                if pl.get(k):
                    r[k + "m"], r[k + "a"] = pl[k]
            players.append(r)
    pcols = ["team", "number", "name", "full_name", "position", "height_m", "captain", "gp", "starts", "ppg",
             "share", "high", "pts_sd", "gp_tr", "mpg", "rpg", "apg", "spg", "bpg", "topg", "fgm", "fga", "fg_pct",
             "tpm", "tpa", "tp_pct", "ftm", "fta", "ft_pct", "ts_pct", "pf_pg", "pm_pg", "pts_per40", "player_id"]
    write_csv(out / "players.csv", players, pcols)

    games = [{"date": r["date"], "team": names[r["team_id"]], "opponent": names[r["opp_id"]],
              "home": r["home"], "pts": r["pts"], "opp_pts": r["opp_pts"], "ot": r["ot"], "tracked": r["tracked"],
              "periods": "-".join(map(str, r["periods"])), "opp_periods": "-".join(map(str, r["opp_periods"])),
              "max_run": r["flow"]["max_run"], "opp_max_run": r["flow"]["opp_max_run"],
              "max_lead": r["flow"]["max_lead"], "lead_changes": r["flow"]["lead_changes"],
              "game_id": r["game_id"], "sheet_pdf": r["sheet_pdf"]} for r in A["recs"]]
    write_csv(out / "games.csv", games, list(games[0].keys()))

    notes = [{"opponent": names[o["team_id"]], "status": o["status"],
              "fixture_date": o["fixture"]["date"] if o["fixture"] else "",
              "win_prob": o["prediction"]["win_prob"], "proj_margin": o["prediction"]["margin"],
              "tag": tag, "note": text, "note_mn": mn} for o in A["opponents"] for tag, text, mn in o["notes"]]
    write_csv(out / "scouting_notes.csv", notes, list(notes[0].keys()))

    (out / "mcba_raw.json").write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--team", default=UFE_ID)
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--out", default=str(ROOT / "output"))
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    f = Fetcher(ROOT / "cache", ttl_hours=0 if a.refresh else 3, offline=a.offline)
    data = collect(f, a.team)
    A = analyze(data, dt.date.today().isoformat())
    out = Path(a.out)
    export(data, A, out / "data")
    (out / "report.html").write_text(render(data, A), encoding="utf-8")
    print(f"fetched {f.requests_made} pages; wrote {out / 'report.html'} and {out / 'data'}")


if __name__ == "__main__":
    main()
