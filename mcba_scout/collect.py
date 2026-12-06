"""Crawl everything needed to scout one team's division."""
from __future__ import annotations

import datetime as dt

from .scraper import Fetcher, parse_standings, parse_team, scrape_game


def fetch_standings(f: Fetcher) -> dict:
    """One request per division, so rows never depend on guessing headings."""
    out = {}
    for code in ("DIV1", "DIV2", "WOMEN"):
        rows = [r for rs in parse_standings(f.get(f"/standings?division={code}")).values() for r in rs]
        if rows:
            out[code] = rows
    return out


def collect_all(f: Fetcher, log=print) -> dict:
    """Every division: standings, team pages and all listed games."""
    standings = fetch_standings(f)
    teams, games = {}, {}
    for div, rows in standings.items():
        log(f"{div}: {len(rows)} teams")
        for r in rows:
            teams[r["team_id"]] = parse_team(f.get(f"/teams/{r['team_id']}"), r["team_id"])
            teams[r["team_id"]]["division"] = teams[r["team_id"]].get("division") or div
    ids = list(dict.fromkeys(g["game_id"] for t in teams.values() for g in t["games"]))
    for i, gid in enumerate(ids, 1):
        games[gid] = scrape_game(f, gid)
        if i % 20 == 0 or i == len(ids):
            log(f"  games {i}/{len(ids)}")
    return {"scraped_at": dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).replace(tzinfo=None).isoformat(timespec="seconds"), "source": "https://mcba.mn",
            "standings": standings, "teams": teams, "games": games}


def division_view(all_data: dict, div: str, focus_team_id: str | None = None) -> dict:
    """Slice collect_all() output into the single-division shape analysis expects."""
    rows = all_data["standings"].get(div, [])
    ids = {r["team_id"] for r in rows}
    return {"scraped_at": all_data["scraped_at"], "source": all_data["source"],
            "focus_team_id": focus_team_id or (rows[0]["team_id"] if rows else None), "division": div,
            "standings": rows, "teams": {t: all_data["teams"][t] for t in ids},
            "games": {k: g for k, g in all_data["games"].items() if g.get("division") == div}}


def collect(f: Fetcher, focus_team_id: str, log=print) -> dict:
    log("standings ...")
    standings = fetch_standings(f)
    focus = parse_team(f.get(f"/teams/{focus_team_id}"), focus_team_id)
    div = focus["division"]
    rows = standings.get(div, [])
    log(f"focus team {focus['short']} plays in {div} ({len(rows)} teams)")

    teams = {}
    for r in rows:
        tid = r["team_id"]
        teams[tid] = focus if tid == focus_team_id else parse_team(f.get(f"/teams/{tid}"), tid)
        log(f"  team {teams[tid]['short']}: {len(teams[tid]['games'])} games listed")

    game_ids = []
    for t in teams.values():
        for g in t["games"]:
            if g["game_id"] not in game_ids:
                game_ids.append(g["game_id"])
    games = {}
    for i, gid in enumerate(game_ids, 1):
        g = scrape_game(f, gid)
        games[gid] = g
        if i % 10 == 0 or i == len(game_ids):
            log(f"  games {i}/{len(game_ids)}")

    return {
        "scraped_at": dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).replace(tzinfo=None).isoformat(timespec="seconds"),
        "source": "https://mcba.mn",
        "focus_team_id": focus_team_id,
        "division": div,
        "standings": rows,
        "teams": teams,
        "games": games,
    }
