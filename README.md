# MCBA Scout

A web app with automated scouting and matchup analysis for every team in the Mongolian Collegiate
Basketball Association. The data comes from mcba.mn. Pick a division and a team, and the app finds
that team's next opponent from the published schedule. You can also pick any opponent.

The interface is in Mongolian by default. The МН / EN switch in the header changes the language
(`?lang=en` links straight to English), and the choice is remembered in the browser.
To add or change wording, edit `web/i18n.js`.

## Run locally

```
pip install -r requirements.txt
python build_site.py              # scrape (pages older than 3 h) and build ./site
python -m http.server -d site 8000   # open http://localhost:8000
```

`build_site.py --offline` rebuilds from the cache only. Finished games are cached permanently.

## Deploy to Cloudflare Pages

Live at **https://mcba-scout.pages.dev**. The data refreshes once a day at 02:00 Ulaanbaatar time (18:00 UTC).

### GitHub Actions (recommended, runs even when the PC is off)
1. Push this repository to GitHub. A public or private repository both work.
2. In Cloudflare, go to My Profile → API Tokens → Create Token → Custom token with the permission
   **Account → Cloudflare Pages → Edit**.
3. In the GitHub repository, go to Settings → Secrets and variables → Actions → New repository secret:
   - `CLOUDFLARE_API_TOKEN`: the token
   - `CLOUDFLARE_ACCOUNT_ID`: shown by `npx wrangler whoami`
4. Go to Actions → **Scrape mcba.mn and deploy** → Run workflow to test it.
   After that it runs daily, and on every push to `main`.
5. Remove the local fallback: `schtasks /delete /tn "MCBA Scout" /f`

### From this PC (fallback)
```
npx wrangler login              # once
powershell -File deploy.ps1     # scrape, build, deploy; output goes to deploy.log
```
The Windows task **MCBA Scout** runs it daily at 02:00 while the PC is on.

## Layout
- `mcba_scout/scraper.py`: HTML and Next.js payload parsers (standings, teams, shots, box scores, play-by-play)
- `mcba_scout/collect.py`: crawl of all divisions
- `mcba_scout/analysis.py`: ratings, four factors, quarter splits, runs, player tables, scouting notes
- `build_site.py`: writes `site/data/*.json` and logos, and copies `web/`
- `web/`: the static app (no build step)
- `run.py`: the older single-page HTML report
