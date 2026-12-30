# P1-06 toonflow server watchdog (ops-owner-2)
# Keeps toonflow server on 127.0.0.1:3000 alive until P1 closes.
# Started detached via Win32_Process.Create so it survives harness job reaping.
# ASCII-only on purpose (PS 5.1 may misread UTF-8 CJK as GBK).
$root = 'C:\AI\Ai_Agent\AI自媒体赛道'
$bun = "$root\.tools\bun-1.4.5\bun.exe"
$toonflow = "$root\toonflow"
$log = "$root\docs\baseline\_p106_server_watchdog.log"
$serverOut = "$root\docs\baseline\_p106_server_stdout.log"
$serverErr = "$root\docs\baseline\_p106_server_stderr.log"

function Log($msg) { "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss') $msg" | Out-File $log -Append -Encoding utf8 }

function Start-Server {
  $cmd = "`"$bun`" run start:server"
  $r = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
    CommandLine = "cmd /c `"cd /d `"$toonflow`" && set PATH=$root\.tools\bun-1.4.5;%PATH% && `"$bun`" run start:server 1> `"$serverOut`" 2> `"$serverErr`"`""
  }
  Log "start requested via WMI: ReturnValue=$($r.ReturnValue) pid=$($r.ProcessId)"
}

Log "watchdog started (pid $PID)"
Start-Sleep -Seconds 5
while ($true) {
  $listen = netstat -ano | Select-String ':3000\s.*LISTENING'
  if (-not $listen) {
    Log "3000 DOWN -> restarting server"
    Start-Server
    Start-Sleep -Seconds 20
  } else {
    Start-Sleep -Seconds 30
  }
}
