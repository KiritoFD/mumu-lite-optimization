param(
  [string]$BaiduPCS = "G:\MuMuLite\tools\BaiduPCS-Go\BaiduPCS-Go-v4.0.2-windows-x64\BaiduPCS-Go.exe",
  [string]$RemoteDir = "/MuMuLite/optimization_backup"
)
$ErrorActionPreference = "Stop"
if (-not (Test-Path $BaiduPCS)) { throw "BaiduPCS-Go not found: $BaiduPCS" }
$who = (& $BaiduPCS who 2>&1 | Out-String)
Write-Host $who.Trim()
if ($who -match "uid:\s*0\b") {
  Write-Host ""
  Write-Host "BaiduPCS-Go is not logged in. Run the interactive login yourself (do not paste credentials into chat or commit them):"
  Write-Host "  `"$BaiduPCS`" login"
  Write-Host "Then re-run this script."
  exit 2
}
$dist = "G:\MuMuLite\dist"
New-Item -ItemType Directory -Force $dist | Out-Null
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$zip = Join-Path $dist "mumu-lite-optimization_$stamp.zip"
$stage = Join-Path $env:TEMP "mumu_lite_pack_$stamp"
New-Item -ItemType Directory -Force $stage | Out-Null
foreach ($d in "reports","scripts","manifests","rollback") {
  Copy-Item "G:\MuMuLite\repo\$d" (Join-Path $stage $d) -Recurse -Force
}
Copy-Item "G:\MuMuLite\repo\README.md" $stage -Force
Compress-Archive -Path (Join-Path $stage "*") -DestinationPath $zip -Force
Remove-Item $stage -Recurse -Force
& $BaiduPCS mkdir $RemoteDir
& $BaiduPCS upload $zip "$RemoteDir/"
if ($LASTEXITCODE -ne 0) { throw "BaiduPCS-Go upload failed: exit $LASTEXITCODE" }
Write-Host "Uploaded: $zip -> $RemoteDir/"
