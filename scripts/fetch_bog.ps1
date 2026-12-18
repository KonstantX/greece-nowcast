# Download the Bank of Greece monthly balance of payments file into data/manual/ and push it.
# Run from anywhere:  powershell -ExecutionPolicy Bypass -File scripts\fetch_bog.ps1
# Schedule monthly (e.g. on the 22nd) with Windows Task Scheduler if GitHub's runners are refused.
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$out = Join-Path $repo "data\manual\bog_bop_monthly.xlsx"
$url = "https://www.bankofgreece.gr/RelatedDocuments/BPM6_Basic_data_of_Balance_of_Payments-Monthly_data.xlsx"
$tmp = "$out.download"
Invoke-WebRequest -UseBasicParsing -UserAgent "Mozilla/5.0" -Uri $url -OutFile $tmp
if ((Test-Path $out) -and ((Get-FileHash $tmp).Hash -eq (Get-FileHash $out).Hash)) {
    Remove-Item $tmp; Write-Host "Bank of Greece file unchanged"; exit 0
}
Move-Item -Force $tmp $out
Write-Host "Bank of Greece file updated"
Set-Location $repo
git pull --rebase --autostash
git add data/manual/bog_bop_monthly.xlsx
git commit -m "Bank of Greece monthly balance of payments (manual download)"
git push
