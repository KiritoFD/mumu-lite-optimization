param([string]$OutFile = "G:\MuMuLite\work\discover_mumu.json")
$ErrorActionPreference = "SilentlyContinue"
$mumu = "J:\MuMuPlayer\nx_main\mumu-cli.exe"
$adb = "J:\MuMuPlayer\nx_main\adb.exe"
$result = [ordered]@{
  timestamp = (Get-Date).ToString("s")
  mumu_version = (& $mumu version 2>&1 | Out-String).Trim()
  instances = (& $mumu info --vmindex all 2>&1 | Out-String).Trim()
  adb_devices = (& $adb devices -l 2>&1 | Out-String).Trim()
  maa_harness = "G:\MuMuLite\scripts\maa_core_harness.py"
  maa_core = "G:\MuMuLite\maa\data\lib\MaaCore.dll"
  maa_cli = "G:\MuMuLite\maa\maa-cli\maa.exe"
  candidate = @{ index = 3; address = "127.0.0.1:16480"; name = "mumu-lite-candidate" }
  baseline_clone = @{ index = 2; address = "127.0.0.1:16448"; name = "mumu-lite-baseline" }
  original = @{ index = 0; address = "127.0.0.1:16384"; name = "original (untouched)" }
}
$json = $result | ConvertTo-Json -Depth 5
New-Item -ItemType Directory -Force (Split-Path $OutFile) | Out-Null
$json | Set-Content -Encoding utf8 $OutFile
$json
