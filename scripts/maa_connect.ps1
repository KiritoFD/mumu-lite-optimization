param(
  [string]$Address = "127.0.0.1:16480",
  [int]$MumuIndex = 3,
  [ValidateSet("none","screenshot","screenshot_touch")][string]$Extras = "screenshot_touch",
  [string]$TouchMode = "MumuExtras",
  [string]$OutFile = "G:\MuMuLite\work\maa_connect_probe.png"
)
$env:PYTHONIOENCODING = "utf-8"
python "G:\MuMuLite\scripts\maa_core_harness.py" --address $Address --mumu-index $MumuIndex --extras $Extras --touch-mode $TouchMode --screenshot-out $OutFile --event-log "G:\MuMuLite\work\maa_connect_events.jsonl"
if ($LASTEXITCODE -ne 0) { throw "MAA connect/screencap failed: exit $LASTEXITCODE" }
"OK: $Address MAA connect + screencap succeeded ($OutFile)"
