# Scrape mcba.mn, build ./site and deploy it to Cloudflare Pages (https://mcba-scout.pages.dev).
# First time only:  npx wrangler login
# Scheduled by:     Windows task "MCBA Scout" (daily). Output of the last run: deploy.log
Set-Location $PSScriptRoot
$env:PYTHONIOENCODING = "utf-8"
"=== $(Get-Date -Format s)" | Out-File deploy.log -Encoding utf8
cmd /c "python build_site.py >> deploy.log 2>&1"
if ($LASTEXITCODE -ne 0) { "build failed" | Out-File deploy.log -Append -Encoding utf8; exit 1 }
cmd /c "npx --yes wrangler pages deploy site --project-name=mcba-scout --branch=main --commit-dirty=true >> deploy.log 2>&1"
exit $LASTEXITCODE
