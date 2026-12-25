param([string]$OutFile = "")
$procs = Get-CimInstance Win32_Process | Where-Object { $_.Name -match 'MuMuNx|CefViewWing|aria2|crashpad_handler' }
$rows = foreach ($p in $procs) {
  $gp = Get-Process -Id $p.ProcessId -ErrorAction SilentlyContinue
  if ($gp) {
    [pscustomobject]@{
      name = $p.Name; pid = $p.ProcessId; ppid = $p.ParentProcessId
      working_set_mb = [math]::Round($gp.WorkingSet64 / 1MB, 1)
      private_mb = [math]::Round($gp.PrivateMemorySize64 / 1MB, 1)
      cpu_s = [math]::Round($gp.CPU, 1)
    }
  }
}
$os = Get-CimInstance Win32_OperatingSystem
$group = $rows | Where-Object { $_.name -match 'MuMuNx|CefViewWing|aria2' }
$data = [ordered]@{
  timestamp = (Get-Date).ToString("s")
  host_total_gb = [math]::Round($os.TotalVisibleMemorySize / 1MB, 2)
  host_free_gb = [math]::Round($os.FreePhysicalMemory / 1MB, 2)
  host_commit_free_gb = [math]::Round($os.FreeVirtualMemory / 1MB, 2)
  mumu_group_working_set_mb = [math]::Round(($group | Measure-Object working_set_mb -Sum).Sum, 1)
  mumu_group_private_mb = [math]::Round(($group | Measure-Object private_mb -Sum).Sum, 1)
  device = $rows | Where-Object { $_.name -eq 'MuMuNxDevice.exe' }
  processes = $rows
}
$json = $data | ConvertTo-Json -Depth 5
if ($OutFile) { $json | Set-Content -Encoding utf8 $OutFile } else { $json }
