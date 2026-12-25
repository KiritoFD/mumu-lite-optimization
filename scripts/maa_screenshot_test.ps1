param(
  [string]$Address = "127.0.0.1:16480",
  [int]$MumuIndex = 3,
  [ValidateSet("none","screenshot","screenshot_touch")][string]$Extras = "screenshot_touch",
  [string]$TouchMode = "MumuExtras",
  [string]$Variant = "candidate",
  [string]$RunId = ""
)
$env:PYTHONIOENCODING = "utf-8"
$args2 = @("G:\MuMuLite\scripts\run_ab_matrix.py", "--variant", $Variant, "--address", $Address, "--mumu-index", "$MumuIndex", "--extras", $Extras, "--scenario", "screenshot_test")
if ($TouchMode) { $args2 += @("--touch-mode", $TouchMode) }
if ($RunId) { $args2 += @("--run-id", $RunId) }
python @args2
