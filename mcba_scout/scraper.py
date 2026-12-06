"""Scraper for mcba.mn (Mongolian Collegiate Basketball Association).

The site is a server-rendered Next.js app with no public JSON API, so every
parser here works on the rendered HTML. Pages are cached on disk; finished
games never change, so their pages are kept indefinitely.
"""
from __future__ import annotations

import hashlib
import re
import time
from pathlib import Path

import requests
from bs4 import BeautifulSoup

BASE = "https://mcba.mn"
UA = "Mozilla/5.0 (compatible; mcba-scout/1.0)"
DIVISIONS = {"ЭРЭГТЭЙ D1": "DIV1", "ЭРЭГТЭЙ D2": "DIV2", "ЭМЭГТЭЙ": "WOMEN"}
FINAL = "ДУУССАН"


class Fetcher:
    def __init__(self, cache_dir: Path, ttl_hours: float = 3, delay: float = 0.4, offline: bool = False):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.ttl = ttl_hours * 3600
        self.delay = delay
        self.offline = offline
        self.session = requests.Session()
        self.session.headers["User-Agent"] = UA
        self.requests_made = 0

    def _path(self, url: str) -> Path:
        return self.cache_dir / (hashlib.sha1(url.encode()).hexdigest() + ".html")

    def get(self, path: str, permanent_if=None) -> str:
        url = path if path.startswith("http") else BASE + path
        p = self._path(url)
        if p.exists():
            html = p.read_text(encoding="utf-8")
            fresh = time.time() - p.stat().st_mtime < self.ttl
            if self.offline or fresh or (permanent_if and permanent_if(html)):
                return html
        if self.offline:
            raise RuntimeError(f"offline and not cached: {url}")
        time.sleep(self.delay)
        r = self.session.get(url, timeout=30)
        r.raise_for_status()
        self.requests_made += 1
        html = r.text
        p.write_text(html, encoding="utf-8")
        return html


# ---------------------------------------------------------------- helpers
def soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "lxml")


def txt(el) -> str:
    return el.get_text(" ", strip=True) if el else ""


def num(s):
    """'12.7' -> 12.7, '–'/'' -> None, '+3' -> 3."""
    if s is None:
        return None
    s = str(s).strip().replace("−", "-").replace("%", "")
    if s in ("", "–", "-", "—"):
        return None
    try:
        v = float(s)
        return int(v) if v.is_integer() and "." not in s else v
    except ValueError:
        return None


def made_att(s):
    """'6/16' -> (6, 16); '8' -> (8, None) for points-only games."""
    s = (s or "").strip()
    if "/" in s:
        a, b = s.split("/")
        return int(a), int(b)
    v = num(s)
    return (int(v) if v is not None else None), None


def wl(s):
    m = re.match(r"(\d+)\s*[–-]\s*(\d+)", s or "")
    return (int(m.group(1)), int(m.group(2))) if m else (None, None)


def id_from(href: str) -> str:
    return href.rstrip("/").split("/")[-1].split("?")[0].split("#")[0]


def logo_code(src: str | None):
    m = re.search(r"/teams/figma/([^/]+?)-\d+\.\w+$", src or "")
    return m.group(1) if m else None


def own_spans(el):
    return el.find_all("span", recursive=False)


# ---------------------------------------------------------------- standings
def parse_standings(html: str) -> dict:
    """Returns {division_code: [row, ...]} for every table on the page."""
    s = soup(html)
    out: dict[str, list] = {}
    for a in s.find_all("a", href=re.compile(r"^/teams/[0-9a-f-]{36}$")):
        row = a.parent
        kids = own_spans(row)
        if len(kids) < 12 or not kids[0].get_text(strip=True).isdigit():
            continue
        # division = nearest preceding heading text that names a division
        div = None
        for prev in row.find_all_previous(string=True):
            t = prev.strip()
            if t in DIVISIONS:
                div = DIVISIONS[t]
                break
        v = [k.get_text("", strip=True) for k in kids]
        last5 = ["W" if x.get("title") == "Хожил" else "L" for x in kids[11].find_all("span", title=True)]
        nxt = row.find("a", href=re.compile(r"^/games/"))
        out.setdefault(div or "UNKNOWN", []).append({
            "rank": int(v[0]),
            "team_id": id_from(a["href"]),
            "team": a.find_all("span")[-1].get_text(strip=True),
            "logo": logo_code(a.find("img")["src"]) if a.find("img") else None,
            "gp": num(v[1]), "w": num(v[2]), "l": num(v[3]), "pct": num(v[4]),
            "home": wl(v[5]), "away": wl(v[6]),
            "ppg": num(v[7]), "opp_ppg": num(v[8]), "diff": num(v[9]),
            "streak": v[10], "last5": last5,
            "next_game_id": id_from(nxt["href"]) if nxt else None,
        })
    return out


# ---------------------------------------------------------------- RSC payload
def rsc_text(html: str) -> str:
    """Concatenate the Next.js flight payload embedded in the page."""
    import json
    parts = re.findall(r'self\.__next_f\.push\(\[1,"(.*?)"\]\)</script>', html, re.S)
    out = []
    for c in parts:
        try:
            out.append(json.loads('"' + c + '"'))
        except ValueError:
            pass
    return "".join(out)


def parse_shots(html: str) -> list:
    """Every charted shot of the season: x/y on a 1500x1400 half court (rim at 750,158)."""
    import json
    t = rsc_text(html)
    i = t.find('"shots":[')
    if i < 0:
        return []
    try:
        arr, _ = json.JSONDecoder().raw_decode(t[i + len('"shots":'):])
    except ValueError:
        return []
    shots = []
    for s in arr:
        if not isinstance(s, dict) or s.get("x") is None:
            continue
        pl = s.get("player") or {}
        shots.append({"x": s["x"], "y": s["y"], "made": bool(s.get("made")), "pts": s.get("points"),
                      "period": s.get("period"), "game_id": s.get("gameId"),
                      "player": pl.get("name"), "jersey": pl.get("jersey")})
    return shots


# ---------------------------------------------------------------- team page
SHOT_ZONES = {"БУДАГ ДОТОР": "paint", "ДУНД ЗАЙ": "midrange", "БУЛАНГИЙН 3": "corner3", "ДЭЭРХ 3": "above_break3"}


def parse_team(html: str, team_id: str) -> dict:
    s = soup(html)
    hero = s.find("section")
    h1 = hero.find("h1")
    team = {
        "id": team_id,
        "short": txt(h1),
        "full_name": txt(h1.find_previous("p")),
        "logo": logo_code(hero.find("img")["src"]) if hero.find("img") else None,
        "logo_url": hero.find("img")["src"] if hero.find("img") else None,
        "shots": parse_shots(html),
    }
    for sp in hero.find_all("span"):
        kids = own_spans(sp)
        if len(kids) == 2 and kids[0].get_text(strip=True).endswith(":"):
            k = kids[0].get_text(strip=True)
            v = kids[1].get_text(strip=True)
            if k.startswith("Дивизион"):
                team["division"] = DIVISIONS.get(v, v)
            elif k.startswith("Ахлах"):
                team["coach"] = v
            elif k.startswith("Тамирчид"):
                team["roster_size"] = num(v)
    labels = {"ХОЖИЛ – ХОЖИГДОЛ": "record", "БАЙР": "rank", "ДУНДАЖ ОНОО": "ppg",
              "АЛДСАН ОНОО": "opp_ppg", "ОНООНЫ ЗӨРҮҮ": "diff"}
    for d in hero.find_all("div"):
        kids = own_spans(d)
        if len(kids) == 2:
            lab = kids[1].get_text(strip=True)
            val = kids[0].get_text(strip=True)
            if lab in labels:
                team[labels[lab]] = val if lab == "ХОЖИЛ – ХОЖИГДОЛ" else num(val.lstrip("#"))
            elif lab.endswith("ЦУВРАЛ"):
                team["streak"] = f"{val} {'W' if 'ХОЖЛЫН' in lab else 'L'}"

    ov = s.find("section", id="overview")
    team["achievements"] = [txt(li) for li in ov.find_all("li")] if ov else []

    # roster
    roster = []
    sec = s.find("section", id="roster")
    for a in (sec.find_all("a", href=re.compile(r"^/players/")) if sec else []):
        ps = a.find_all("p")
        if not ps:
            continue
        name_spans = ps[0].find_all("span")
        info = ps[1].get_text(" ", strip=True) if len(ps) > 1 else ""
        pos, _, h = info.partition("·")
        hm = re.search(r"([\d.]+)\s*м", h)
        roster.append({
            "player_id": id_from(a["href"]),
            "number": num(name_spans[0].get_text(strip=True).lstrip("#")) if name_spans else None,
            "name": name_spans[-1].get_text(strip=True) if name_spans else "",
            "position": pos.strip(),
            "height_m": float(hm.group(1)) if hm else None,
            "captain": "АХЛАГЧ" in a.get_text(),
        })
    team["roster"] = roster

    # game ids (results + upcoming)
    games = []
    sec = s.find("section", id="games")
    for a in (sec.find_all("a", href=re.compile(r"^/games/")) if sec else []):
        date_p = a.find_previous("p")
        games.append({"game_id": id_from(a["href"]), "date": txt(date_p),
                      "final": FINAL in a.get_text()})
    team["games"] = games

    # player season averages (site's own numbers)
    sec = s.find("section", id="stats")
    avgs, cols = [], None
    if sec:
        for d in sec.find_all("div"):
            kids = own_spans(d)
            if len(kids) >= 10 and kids[0].get_text(strip=True) == "ТОГЛОГЧ":
                cols = [k.get_text(strip=True) for k in kids]
            elif cols and len(kids) == len(cols) and kids[0].find("a", href=re.compile(r"^/players/")):
                a = kids[0].find("a")
                row = {"player_id": id_from(a["href"]), "name": a.get_text(strip=True),
                       "number": num(kids[0].find("span").get_text(strip=True)) if kids[0].find("span") else None}
                keymap = {"Т": "gp", "МИН": "min", "ОНОО": "ppg", "САМ": "rpg", "ДАМ": "apg", "ТАС": "spg",
                          "ХААЛТ": "bpg", "НИЙТ ОН": "pts_total", "ИХ ОН": "pts_high",
                          "FG%": "fg_pct", "3P%": "tp_pct", "FT%": "ft_pct"}
                for c, k in zip(cols[1:], kids[1:]):
                    row[keymap.get(c, c)] = num(k.get_text(strip=True))
                avgs.append(row)
        # team shot zones (season, tracked games only)
        t = sec.get_text("|", strip=True)
        zones = {}
        m = re.search(r"ТАЛБАЙН ШИДЭЛТ\|([\d.]+)%", t)
        if m:
            zones["fg_pct"] = float(m.group(1))
        for mn, key in SHOT_ZONES.items():
            m = re.search(re.escape(mn) + r"\|(\d+)\|/\|(\d+)", t)
            if m:
                zones[key] = {"made": int(m.group(1)), "att": int(m.group(2))}
        m = re.search(r"\|(\d+)\|шидэлт", t)
        if m:
            zones["charted_shots"] = int(m.group(1))
        team["shot_zones"] = zones
    team["site_player_averages"] = avgs
    return team


# ---------------------------------------------------------------- game page
BOX_KEYS = {"МИН": "min", "ОНОО": "pts", "САМ": "reb", "ДАМ": "ast", "ТАС": "stl", "ХААЛТ": "blk",
            "FG": "fg", "3P": "tp", "FT": "ft", "+/-": "pm"}


def parse_game_header(s: BeautifulSoup, game_id: str) -> dict:
    hero = s.find("section")
    ps = hero.find_all("p")
    g = {"game_id": game_id}
    head = txt(ps[0])
    g["division"] = next((c for n, c in DIVISIONS.items() if n in head), None)
    date_venue = txt(ps[1]).split("·")
    g["date"] = date_venue[0].strip().replace(".", "-")
    g["venue"] = date_venue[1].strip() if len(date_venue) > 1 else None
    teams = hero.find_all("a", href=re.compile(r"^/teams/"))
    sides = []
    for a in teams[:2]:
        inner = a.find_all("span", recursive=True)
        texts = [x.get_text(strip=True) for x in inner if not x.find("span")]
        texts = [t for t in texts if t]
        rec = next((t for t in texts if "·" in t), "")
        sides.append({"team_id": id_from(a["href"]), "abbr": texts[0] if texts else "",
                      "nickname": texts[1] if len(texts) > 2 else "",
                      "record_rank": rec,
                      "logo": logo_code(a.find("img")["src"]) if a.find("img") else None})
    g["home"], g["away"] = sides[0], sides[1]
    score_p = next((p for p in ps if ":" in p.get_text() and len(p.find_all("span")) == 3), None)
    if score_p:
        sc = [x.get_text(strip=True) for x in score_p.find_all("span")]
        g["home_score"], g["away_score"] = num(sc[0]), num(sc[2])
        status = score_p.find_next_sibling("span")
        g["status"] = txt(status)
    g["final"] = FINAL in (g.get("status") or "")
    table = hero.find("table")
    if table:
        hdr = [th.get_text(strip=True) for th in table.find_all("th")]
        rows = table.find("tbody").find_all("tr")
        periods = hdr[1:-1]
        for side, tr in zip(("home", "away"), rows):
            vals = [td.get_text(strip=True) for td in tr.find_all("td")]
            g[side + "_periods"] = [num(v) for v in vals[1:1 + len(periods)]]
        g["periods"] = periods
    pdf = hero.find("a", href=re.compile(r"sheet\.pdf$"))
    g["sheet_pdf"] = BASE + pdf["href"] if pdf else None
    return g


def parse_box(s: BeautifulSoup) -> dict | None:
    sec = s.find("section", id="box-score")
    if not sec:
        return None
    cur = sec.find("a", attrs={"aria-current": "page"})
    team_id = None
    if cur:
        m = re.search(r"team=([0-9a-f-]{36})", cur["href"])
        team_id = m.group(1) if m else None
    cols, players, totals = None, [], None
    for d in sec.find_all("div"):
        kids = own_spans(d)
        if len(kids) < 8:
            continue
        first = kids[0].get_text(" ", strip=True)
        if first == "ТОГЛОГЧ":
            cols = [k.get_text(strip=True) for k in kids]
            continue
        if not cols:
            continue
        vals = [k.get_text(strip=True) for k in kids]
        if first == "НИЙТ":
            # totals row has the same columns, with MIN and +/- left blank
            totals = {}
            for c, v in zip(cols[1:], vals[1:]):
                k = BOX_KEYS.get(c)
                if k in ("fg", "tp", "ft"):
                    totals[k + "m"], totals[k + "a"] = made_att(v)
                elif k and k not in ("min", "pm"):
                    totals[k] = num(v)
            continue
        a = kids[0].find("a", href=re.compile(r"^/players/"))
        if not a or len(vals) != len(cols):
            continue
        num_span = kids[0].find("span")
        row = {"player_id": id_from(a["href"]), "name": a.get_text(strip=True),
               "number": num(num_span.get_text(strip=True)) if num_span else None,
               "starter": "ЭХНИЙ 5" in first}
        for c, v in zip(cols[1:], vals[1:]):
            k = BOX_KEYS.get(c)
            if k in ("fg", "tp", "ft"):
                row[k + "m"], row[k + "a"] = made_att(v)
            elif k:
                row[k] = num(v)
        players.append(row)
    tracked = any((p.get("min") or 0) > 0 or p.get("fga") is not None for p in players)
    return {"team_id": team_id, "tracked": tracked, "players": players, "totals": totals}


def parse_plays(s: BeautifulSoup, logo_to_team: dict) -> list:
    sec = s.find("section", id="plays")
    if not sec:
        return []
    plays, period = [], 0
    for el in sec.find_all(["p", "div"]):
        if el.name == "p":
            m = re.match(r"(\d+)-Р ҮЕ|(OT|ОТ|НЭМЭЛТ)", el.get_text(strip=True), re.I)
            if m:
                period = int(m.group(1)) if m.group(1) else period + 1
            continue
        kids = own_spans(el)
        if len(kids) != 4 or "grid" not in " ".join(el.get("class", [])):
            continue
        img = kids[1].find("img")
        b = kids[2].find("b")
        act = kids[2].find("span")
        sc = kids[3].get_text("", strip=True)
        m = re.match(r"(\d+)\s*–\s*(\d+)", sc)
        plays.append({
            "period": period,
            "clock": kids[0].get_text(strip=True),
            "team_id": logo_to_team.get(logo_code(img["src"])) if img else None,
            "player": b.get_text(" ", strip=True) if b else None,
            "action": act.get_text(" ", strip=True) if act else kids[2].get_text(" ", strip=True),
            "home": int(m.group(1)) if m else None,
            "away": int(m.group(2)) if m else None,
        })
    return plays


def scrape_game(f: Fetcher, game_id: str) -> dict:
    is_final = lambda h: FINAL in h[:200000] and "box-score" in h  # noqa: E731
    html = f.get(f"/games/{game_id}", permanent_if=is_final)
    s = soup(html)
    g = parse_game_header(s, game_id)
    if not g["final"]:
        return g
    logos = {g["home"]["logo"]: g["home"]["team_id"], g["away"]["logo"]: g["away"]["team_id"]}
    g["plays"] = parse_plays(s, logos)
    g["box"] = {}
    for side in ("home", "away"):
        tid = g[side]["team_id"]
        b = parse_box(soup(f.get(f"/games/{game_id}?team={tid}", permanent_if=is_final)))
        if b and b["team_id"] == tid:
            g["box"][side] = b
    return g


# ---------------------------------------------------------------- league leaders
def parse_stats_page(html: str) -> list:
    s = soup(html)
    sec = s.find("section", id="players")
    rows, cols = [], None
    if not sec:
        return rows
    keymap = {"Т": "gp", "МИН": "min", "ОНОО": "ppg", "САМ": "rpg", "ДАМ": "apg", "ТАС": "spg",
              "ХААЛТ": "bpg", "FG%": "fg_pct", "3P%": "tp_pct", "FT%": "ft_pct"}
    for d in sec.find_all("div"):
        kids = own_spans(d)
        if len(kids) < 10:
            continue
        a = d.find("a", href=re.compile(r"^/players/"))
        vals = [k.get_text(" ", strip=True) for k in kids]
        if a is None and "ТОГЛОГЧ" in vals:
            cols = [v.replace("▼", "").strip() for v in vals]
            continue
        if a is None or cols is None:
            continue
        ta = d.find("a", href=re.compile(r"^/teams/"))
        row = {"player_id": id_from(a["href"]), "name": a.get_text(strip=True),
               "team_id": id_from(ta["href"]) if ta else None}
        for c, v in zip(cols, vals):
            if c in keymap:
                row[keymap[c]] = num(v)
            elif c == "БАГ":
                row["team"] = v
        rows.append(row)
    return rows
