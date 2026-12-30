# P1-06 phase-2 zero-request probe (ops-owner-2)
# ASCII-only on purpose: the harness PowerShell may misread UTF-8 CJK as GBK and break parsing.
# Usage:
#   & _p106_zero_request_probe.ps1 -Phase baseline   # before server start: T0 snapshot
#   & _p106_zero_request_probe.ps1 -Phase verify     # after server start: evidence + diff
# Output: docs/baseline/_p106_baseline_<ts>.txt / _p106_verify_<ts>.txt (raw evidence)
param([Parameter(Mandatory = $true)][ValidateSet("baseline", "verify")] $Phase)
$ErrorActionPreference = "Continue"
$outDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$stamp = Get-Date -Format "yyyyMMdd-HHmmss"
$toonflow = Resolve-Path (Join-Path $outDir "..\..\toonflow")

function Get-ExternalTcp {
  Get-NetTCPConnection -State Established -ErrorAction SilentlyContinue |
    Where-Object { $_.RemoteAddress -notmatch '^(127\.|::1|0\.0\.0\.0|10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.|fe80)' -and $_.RemotePort -gt 0 } |
    Select-Object LocalAddress, LocalPort, RemoteAddress, RemotePort, OwningProcess,
      @{ n = 'ProcessName'; e = { (Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).ProcessName } }
}
function Get-UpdateDns {
  Get-DnsClientCache -ErrorAction SilentlyContinue |
    Where-Object { $_.Entry -match 'toonflow|github' } |
    Select-Object Entry, RecordType, Data, TimeToLive
}
function Write-Section($file, $title, $script) {
  "`n=== $title ===" | Out-File $file -Append -Encoding utf8
  $text = & $script | Out-String
  if ([string]::IsNullOrWhiteSpace($text)) { "(none)" | Out-File $file -Append -Encoding utf8 }
  else { $text | Out-File $file -Append -Encoding utf8 }
}

if ($Phase -eq "baseline") {
  $file = Join-Path $outDir "_p106_baseline_$stamp.txt"
  "P1-06 T0 baseline  $stamp" | Out-File $file -Encoding utf8
  Write-Section $file "git HEAD (toonflow)" { git -C $toonflow rev-parse HEAD 2>&1 }
  Write-Section $file "external established TCP (whole machine)" { Get-ExternalTcp | Format-Table -AutoSize | Out-String }
  Write-Section $file "DNS cache entries matching toonflow|github" { Get-UpdateDns | Format-Table -AutoSize | Out-String }
  Write-Host "baseline saved: $file"
  exit 0
}

# ---------------- verify ----------------
$file = Join-Path $outDir "_p106_verify_$stamp.txt"
"P1-06 verify  $stamp" | Out-File $file -Encoding utf8
Write-Section $file "git HEAD (toonflow)" { git -C $toonflow rev-parse HEAD 2>&1 }

# 1. port 3000 listen face + explicit loopback verdict (D13)
$listen = netstat -ano | Select-String ':3000\s.*LISTENING'
Write-Section $file "port 3000 LISTENING (expect 127.0.0.1 only)" { $listen | ForEach-Object { $_.Line.Trim() } }
$verdict = "NOT-LISTENING: 3000 has no listener (verify precondition not met)"
if ($listen) {
  $first = ($listen | Select-Object -First 1).Line
  if ($first -match '127\.0\.0\.1:3000') { $verdict = "OK: loopback ensured (127.0.0.1:3000)" }
  elseif ($first -match '0\.0\.0\.0:3000|\[::\]:3000|\[::0\]:3000') { $verdict = "VIOLATION: non-loopback bind ($($first.Trim())) -- D13 hard constraint, report to Lead immediately" }
  else { $verdict = "UNKNOWN: unrecognized bind form ($($first.Trim())), manual review needed" }
}
"LISTEN VERDICT: $verdict" | Out-File $file -Append -Encoding utf8
Write-Host "LISTEN VERDICT: $verdict"
$serverPid = $null
if ($listen) { $serverPid = ($listen | Select-Object -First 1) -replace '.*\s(\d+)$', '$1' }
Write-Section $file "server process (pid $serverPid)" {
  if (-not $serverPid) { "no listener -> no server process" }
  else {
    Get-CimInstance Win32_Process -Filter "ProcessId=$serverPid" |
      Select-Object ProcessId, ParentProcessId, CommandLine, CreationDate | Format-List | Out-String
  }
}
Write-Section $file "port 8091 (updateServer; expect absent)" {
  $u = netstat -ano | Select-String ':8091\s.*LISTENING'
  if ($u) { $u | ForEach-Object { $_.Line.Trim() } } else { "not listening (expected: not started -> cannot serve or request)" }
}

# 2. server process TCP snapshot BEFORE exercise
Write-Section $file "server pid $serverPid TCP connections BEFORE exercise" {
  if (-not $serverPid) { "no listener -> skipped" }
  else {
    Get-NetTCPConnection -OwningProcess $serverPid -ErrorAction SilentlyContinue |
      Select-Object LocalAddress, LocalPort, RemoteAddress, RemotePort, State | Format-Table -AutoSize | Out-String
  }
}

# 3. route behavior evidence (raw responses)
$routes = @(
  @{ m = "GET";  p = "/api/desktop/update" },
  @{ m = "POST"; p = "/api/desktop/update/check" },
  @{ m = "POST"; p = "/api/desktop/update/download" },
  @{ m = "POST"; p = "/api/desktop/update/apply" }
)
foreach ($r in $routes) {
  Write-Section $file "$($r.m) http://127.0.0.1:3000$($r.p) (raw response)" {
    try {
      $resp = Invoke-WebRequest -Uri "http://127.0.0.1:3000$($r.p)" -Method $r.m -UseBasicParsing -TimeoutSec 15
      "HTTP $($resp.StatusCode)`n$($resp.Content)"
    } catch {
      $code = $_.Exception.Response.StatusCode.value__
      $body = ""
      try { $body = (New-Object System.IO.StreamReader($_.Exception.Response.GetResponseStream())).ReadToEnd() } catch {}
      "HTTP $code`n$body`n(err: $($_.Exception.Message))"
    }
  }
}

# 4. AFTER exercise: server connections + whole-machine external + DNS
Write-Section $file "server pid $serverPid TCP connections AFTER exercise" {
  if (-not $serverPid) { "no listener -> skipped" }
  else {
    Get-NetTCPConnection -OwningProcess $serverPid -ErrorAction SilentlyContinue |
      Select-Object LocalAddress, LocalPort, RemoteAddress, RemotePort, State | Format-Table -AutoSize | Out-String
  }
}
Write-Section $file "external established TCP AFTER exercise (whole machine)" { Get-ExternalTcp | Format-Table -AutoSize | Out-String }
Write-Section $file "DNS cache entries matching toonflow|github AFTER exercise" { Get-UpdateDns | Format-Table -AutoSize | Out-String }

# 5. telemetry probe: headless chrome loads the home page (separate browser-side evidence)
$chrome = "C:\Program Files\Google\Chrome\Application\chrome.exe"
if (Test-Path $chrome) {
  $profile = Join-Path $env:TEMP "p106-chrome-$stamp"
  $dom = Join-Path $outDir "_p106_chrome_dom_$stamp.html"
  Write-Section $file "DNS BEFORE headless chrome" { Get-UpdateDns | Format-Table -AutoSize | Out-String }
  & $chrome --headless=new --disable-gpu --no-first-run --user-data-dir="$profile" --virtual-time-budget=20000 --dump-dom "http://127.0.0.1:3000/" *> $dom
  Write-Section $file "headless chrome DOM (first 40 lines; profile=$profile)" { Get-Content $dom -TotalCount 40 }
  Write-Section $file "chrome external TCP right after load" {
    Get-ExternalTcp | Where-Object { $_.ProcessName -match 'chrome' } | Format-Table -AutoSize | Out-String
  }
  Write-Section $file "DNS AFTER headless chrome (toonflow|github)" { Get-UpdateDns | Format-Table -AutoSize | Out-String }
} else {
  "chrome not found; telemetry probe skipped" | Out-File $file -Append -Encoding utf8
}

Write-Host "verify saved: $file"
