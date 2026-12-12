# Profile the running game a few times once it is in front and drawing.
# Waits until the running game is in front and drawing, then profiles it a few
# times without restarting it.  Read-only apart from brief thread pauses.
#   python tools/debug/dev.py watchlive [-Rounds 4] [-WaitMinutes 9] [-Out FILE]
param([int]$Rounds = 4, [int]$WaitMinutes = 9, [string]$Out = '')
$d = Split-Path (Split-Path $PSScriptRoot)
if (!$Out) { $Out = "$d\build\live_profile.txt" }
$env:PATH = "C:\msys64\ucrt64\bin;" + $env:PATH
Add-Type -Namespace W -Name U -MemberDefinition @'
[DllImport("user32.dll")] public static extern System.IntPtr GetForegroundWindow();
[DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(System.IntPtr h, out uint pid);
'@
function Get-Drawing {
    $p = Get-Process aczero -ErrorAction SilentlyContinue | Select-Object -First 1
    if (!$p) { return $null }
    $front = 0; $null = [W.U]::GetWindowThreadProcessId([W.U]::GetForegroundWindow(), [ref]$front)
    $fps = if ($p.MainWindowTitle -match '(\d+) fps') { [int]$matches[1] } else { -1 }
    [pscustomobject]@{ p = $p; front = ($front -eq $p.Id); fps = $fps; title = $p.MainWindowTitle }
}
"waiting for the game to be in front ($((Get-Date).ToString('HH:mm:ss')))" | Set-Content -Encoding utf8 $Out
$deadline = (Get-Date).AddMinutes($WaitMinutes)
$done = 0; $frontSince = $null
while ($done -lt $Rounds -and (Get-Date) -lt $deadline) {
    $s = Get-Drawing
    if (!$s) { "game closed $((Get-Date).ToString('HH:mm:ss'))" | Add-Content -Encoding utf8 $Out; break }
    if (!$s.front) { $frontSince = $null; Start-Sleep -Seconds 2; continue }
    if (!$frontSince) { $frontSince = Get-Date; Start-Sleep -Seconds 2; continue }
    if (((Get-Date) - $frontSince).TotalSeconds -lt 6) { Start-Sleep -Seconds 2; continue }
    $done++
    $lines = @("", "######## round $done at $((Get-Date).ToString('HH:mm:ss'))  title: $($s.title)")
    $lines += python -B "$d\tools\debug\dev.py" liveprofile $s.p.Id "$d\build\zero\aczero.exe" --seconds 6
    try {
        $c = Get-Counter '\GPU Engine(*)\Utilization Percentage' -SampleInterval 1 -MaxSamples 2 -ErrorAction Stop
        $mine = $c[-1].CounterSamples | Where-Object { $_.CookedValue -gt 0.5 }
        $lines += "graphics engines: " + (($mine | ForEach-Object { [pscustomobject]@{ k = $(if ($_.InstanceName -match "pid_$($s.p.Id)_") { 'game ' } else { 'other ' }) + ($_.InstanceName -replace '.*engtype_', ''); v = $_.CookedValue } } | Group-Object k | ForEach-Object { "$($_.Name) {0:N0}%" -f (($_.Group | Measure-Object v -Sum).Sum) }) -join ', ')
    } catch { $lines += "graphics counters unavailable" }
    $os = Get-CimInstance Win32_OperatingSystem
    $mem = Get-CimInstance Win32_PerfFormattedData_PerfOS_Memory
    $s.p.Refresh()
    $after = Get-Drawing
    $lines += "free RAM {0:N2} GB; hard page reads/s {1}; game private {2:N0} MB; title after: {3}; still in front: {4}" -f ($os.FreePhysicalMemory / 1MB), $mem.PageReadsPersec, ($s.p.PrivateMemorySize64 / 1MB), $after.title, $after.front
    $lines += Select-String "$d\aczero_log.txt" -Pattern 'alive: vblank pump|alive: present' | Select-Object -Last 2 | ForEach-Object { $_.Line }
    $lines | Add-Content -Encoding utf8 $Out
    Start-Sleep -Seconds 12
}
"finished: $done rounds at $((Get-Date).ToString('HH:mm:ss'))" | Add-Content -Encoding utf8 $Out
Get-Content $Out
