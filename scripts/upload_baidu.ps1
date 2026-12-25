param(
  [string]$Pant = "C:\Users\xy\AppData\Local\Programs\pant\pant.exe",
  [string]$BaiduPCS = "G:\MuMuLite\tools\BaiduPCS-Go\BaiduPCS-Go-v4.0.2-windows-x64\BaiduPCS-Go.exe",
  [string]$RemoteDir = "/MuMuLite/optimization_backup_20261226"
)
$ErrorActionPreference = "Stop"
$dist = "G:\MuMuLite\dist"
New-Item -ItemType Directory -Force $dist | Out-Null
$zip = Join-Path $dist "mumu-lite-optimization_20261226.zip"
if (-not (Test-Path $zip)) {
  $stage = Join-Path $env:TEMP ("mumu_lite_pack_" + (Get-Date -Format "yyyyMMdd_HHmmss"))
  New-Item -ItemType Directory -Force $stage | Out-Null
  foreach ($d in "reports","scripts","manifests","rollback","maa") {
    Copy-Item "G:\MuMuLite\repo\$d" (Join-Path $stage $d) -Recurse -Force
  }
  Copy-Item "G:\MuMuLite\repo\README.md" $stage -Force
  Compress-Archive -Path (Join-Path $stage "*") -DestinationPath $zip -Force
  Remove-Item $stage -Recurse -Force
}
if (Test-Path $Pant) {
  $who = (& $Pant --ascii --no-color who 2>&1 | Out-String)
  if ($who -notmatch "UID:") { throw "pant is not logged in. Run: `"$Pant`" login" }
  & $Pant --ascii --no-color mkdir "/MuMuLite"
  & $Pant --ascii --no-color mkdir $RemoteDir
  & $Pant --ascii --no-color upload $zip $RemoteDir
  if ($LASTEXITCODE -ne 0) { throw "pant upload failed: exit $LASTEXITCODE" }
  & $Pant --ascii --no-color ls $RemoteDir
  Write-Host "Uploaded via pant: $zip -> $RemoteDir/"
  exit 0
}
if (Test-Path $BaiduPCS) {
  $who = (& $BaiduPCS who 2>&1 | Out-String)
  if ($who -match "uid:\s*0\b") { throw "BaiduPCS-Go is not logged in. Run login interactively first." }
  & $BaiduPCS mkdir $RemoteDir
  & $BaiduPCS upload $zip "$RemoteDir/"
  if ($LASTEXITCODE -ne 0) { throw "BaiduPCS-Go upload failed: exit $LASTEXITCODE" }
  Write-Host "Uploaded via BaiduPCS-Go: $zip -> $RemoteDir/"
  exit 0
}
throw "No Baidu CLI found (pant or BaiduPCS-Go)."
