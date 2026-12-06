"""Scrape mcba.mn and build the static web app into ./site (deployable to Cloudflare Pages).

    python build_site.py            # refresh pages older than 3 h (finished games stay cached)
    python build_site.py --offline  # rebuild from cache only
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from mcba_scout.analysis import (elapsed_timeline, league_baseline, player_table, ratings,  # noqa: E402
                                 scouting_notes, side_records, team_profile)
from mcba_scout.collect import collect_all, division_view  # noqa: E402
from mcba_scout.scraper import Fetcher  # noqa: E402

DIV_NAMES = {"DIV1": "Men's D1", "DIV2": "Men's D2", "WOMEN": "Women's"}
DEFAULT_TEAM = "b76f10cd-8c7c-5f96-b21a-f45462416d67"  # UFE / СЭЗИС
PROFILE_KEYS = ["gp", "w", "l", "ppg", "opp_ppg", "margin", "margin_sd", "home", "away", "close", "ot_games",
                "high", "low", "q_for", "q_against", "q_diff", "h1_diff", "h2_diff", "pts_share", "opp_pts_share",
                "tpm_pg", "pf_pg", "opp_pf_pg", "avg_max_lead", "avg_opp_max_lead", "avg_max_run", "avg_opp_max_run",
                "best_run", "worst_run_allowed", "lead_changes_pg", "clutch", "off", "def", "oreb_pct", "dreb_pct",
                "drtg", "net_rtg", "last3_margin"]


def clean(o):
    """Round floats and drop private keys so the JSON stays small."""
    if isinstance(o, float):
        return round(o, 2)
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items() if not str(k).startswith("_")}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    return o


def fetch_logo(f: Fetcher, url: str, code: str, out: Path) -> str | None:
    if not url or not code:
        return None
    dest = out / f"{code}.webp"
    if not dest.exists():
        try:
            r = f.session.get(url, timeout=30)
            r.raise_for_status()
            dest.write_bytes(r.content)
        except Exception as ex:  # a missing logo must not break the build
            print(f"  logo {code}: {ex}")
            return None
    return f"logos/{code}.webp"


def build_division(all_data: dict, div: str, f: Fetcher, site: Path) -> dict:
    data = division_view(all_data, div)
    recs = side_records(data)
    tids = [r["team_id"] for r in data["standings"]]
    names = {r["team_id"]: r["team"] for r in data["standings"]}
    profiles = {t: team_profile(t, recs) for t in tids}
    for t in tids:
        profiles[t]["players"] = player_table(t, recs, data["teams"][t])
    rt = ratings(recs, tids)
    base = league_baseline(profiles)

    teams = {}
    for r in data["standings"]:
        t = r["team_id"]
        team = data["teams"][t]
        prof = profiles[t]
        notes = scouting_notes(team, prof, prof["players"], base, names, None, None, None) if prof.get("gp") else []
        teams[t] = {
            "id": t, "name": r["team"], "short": team.get("short"), "full_name": team.get("full_name"),
            "coach": team.get("coach"), "roster_size": team.get("roster_size"),
            "achievements": team.get("achievements", []),
            "logo": fetch_logo(f, team.get("logo_url"), team.get("logo"), site),
            "standing": {k: r[k] for k in ("rank", "gp", "w", "l", "pct", "home", "away", "ppg", "opp_ppg",
                                           "diff", "streak", "last5")},
            "rating": rt["teams"].get(t) if rt else None,
            "profile": {k: prof.get(k) for k in PROFILE_KEYS} if prof.get("gp") else None,
            "players": prof["players"],
            "roster": team.get("roster", []),
            "notes": notes,
            "shots": [[s["x"], s["y"], int(s["made"]), s["pts"], s["period"], s["player"], s["jersey"], s["game_id"]]
                      for s in team.get("shots", [])],
            "zones": team.get("shot_zones", {}),
        }

    games = []
    for g in data["games"].values():
        item = {"id": g["game_id"], "date": g["date"], "venue": g.get("venue"), "final": g.get("final"),
                "status": g.get("status"),
                "home": {"id": g["home"]["team_id"], "score": g.get("home_score"), "periods": g.get("home_periods")},
                "away": {"id": g["away"]["team_id"], "score": g.get("away_score"), "periods": g.get("away_periods")},
                "sheet": g.get("sheet_pdf")}
        if g.get("final"):
            item["tracked"] = all(g.get("box", {}).get(s, {}).get("tracked") for s in ("home", "away"))
            item["tl"] = elapsed_timeline(g.get("plays", []))
        games.append(item)
    games.sort(key=lambda x: x["date"])

    out = {"division": div, "name": DIV_NAMES.get(div, div), "updated": all_data["scraped_at"],
           "ratings": {k: rt[k] for k in ("mu", "hca", "sigma")} if rt else None,
           "baseline": base, "teams": teams, "games": games}
    return clean(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--site", default=str(ROOT / "site"))
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    site = Path(a.site)
    site.mkdir(parents=True, exist_ok=True)
    for child in site.iterdir():  # empty it in place (a preview server may hold the folder open)
        shutil.rmtree(child) if child.is_dir() else child.unlink()
    shutil.copytree(ROOT / "web", site, dirs_exist_ok=True)
    (site / "data").mkdir()
    (site / "logos").mkdir()
    logo_cache = ROOT / "cache" / "logos"
    logo_cache.mkdir(parents=True, exist_ok=True)

    f = Fetcher(ROOT / "cache", ttl_hours=0 if a.refresh else 3, offline=a.offline)
    all_data = collect_all(f)

    index = {"updated": all_data["scraped_at"], "built": dt.datetime.now().isoformat(timespec="seconds"),
             "default": {"division": "DIV1", "team": DEFAULT_TEAM}, "divisions": []}
    for div in ("DIV1", "DIV2", "WOMEN"):
        if div not in all_data["standings"]:
            continue
        d = build_division(all_data, div, f, logo_cache)
        for t in d["teams"].values():  # copy cached logos into the site
            if t["logo"]:
                shutil.copy(logo_cache / Path(t["logo"]).name, site / "logos")
        (site / "data" / f"{div}.json").write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")),
                                                   encoding="utf-8")
        index["divisions"].append({"code": div, "name": d["name"],
                                   "teams": [{"id": t["id"], "name": t["name"], "logo": t["logo"]}
                                             for t in sorted(d["teams"].values(), key=lambda x: x["standing"]["rank"])]})
        print(f"{div}: {len(d['teams'])} teams, {sum(g['final'] for g in d['games'])} finished games")
    (site / "data" / "index.json").write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    print(f"fetched {f.requests_made} pages -> {site}")


if __name__ == "__main__":
    main()
