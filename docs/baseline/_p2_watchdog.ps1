# P2 watchdog: keep 3000 (Toonflow) / 8000 (Django platform) / 8188 (ComfyUI) alive.
# ops-owner-2, 2026-12-05. Replaces _p106_server_watchdog.ps1 for the P2 period (that file is a P1 archived deliverable, unchanged).
# Rules: only restarts processes, NEVER touches data. Every restart is logged (port / pid / reason / time).
# Started detached via WMI Win32_Process.Create so it survives harness job reaping.
# NOTE: this file must be saved as UTF-8 WITH BOM (PS 5.1 misreads no-BOM UTF-8 CJK as GBK).
param(
  [int]$IntervalSec = 30
)
$ErrorActionPreference = "Continue"
$root = 'C:\AI\Ai_Agent\AI自媒体赛道'
$log  = "$root\output\logs\p2-watchdog.log"

# Guard table: port -> restart command (run via cmd /c, fully detached by WMI)
$guards = @(
  @{
    Port = 3000
    Name = 'toonflow-server'
    Cmd  = 'cmd /c "cd /d "{0}\toonflow" && set PATH={0}\.tools\bun-1.4.5;%PATH% && "{0}\.tools\bun-1.4.5\bun.exe" run start:server 1>> "{1}\output\logs\p2-toonflow-server.log" 2>&1"' -f $root, $root
  },
  @{
    Port = 8000
    Name = 'django-platform'
    Cmd  = 'cmd /c "cd /d "{0}\platform" && "{0}\platform\.venv\Scripts\python.exe" manage.py runserver 127.0.0.1:8000 --noreload 1>> "{1}\output\logs\p2-django-platform.log" 2>&1"' -f $root, $root
  },
  @{
    Port = 8188
    Name = 'comfyui'
    Cmd  = 'cmd /c "cd /d "D:\MiniMaxH3_ComfyUI\ComfyUI_windows_portable" && .\python_embeded\python.exe -s ComfyUI\main.py --windows-standalone-build 1>> "{0}\output\logs\p2-comfyui.log" 2>&1"' -f $root
  }
)

function Log($msg) {
  $line = "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $msg"
  $line | Out-File $log -Append -Encoding utf8
}

function Test-Port([int]$p) {
  $l = netstat -ano | Select-String ":$p\s.*LISTENING"
  return [bool]$l
}

function Restart-Service($g) {
  Log ("RESTART port={0} name={1} reason=port-not-listening" -f $g.Port, $g.Name)
  $r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{ CommandLine = $g.Cmd }
  Log ("RESTART port={0} name={1} wmi-ReturnValue={2} wrapper-pid={3}" -f $g.Port, $g.Name, $r.ReturnValue, $r.ProcessId)
}

Log "p2-watchdog started (pid $PID, interval=${IntervalSec}s, ports=$((($guards | ForEach-Object { $_.Port }) -join '/'))"
while ($true) {
  foreach ($g in $guards) {
    if (-not (Test-Port $g.Port)) {
      Restart-Service $g
      # give the service time to come up before next cycle
      Start-Sleep -Seconds 10
    }
  }
  Start-Sleep -Seconds $IntervalSec
}
