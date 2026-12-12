# Hidden, silent, scripted Ace Combat Zero run on copies of the card and settings.
# Needs a developer build in build\zero-dev (cmake -DPS2_DIAG=ON).
# Hidden, silent, scripted Ace Combat Zero run for tests.  Uses COPIES of the
# memory card and settings inside build\<Run>.  Captures are game artwork: build\
# is git-ignored; never commit or share them.
#
#   python tools/debug/dev.py hiddenrun -Run name [-Preset replay]
#       [-Fields N] [-ShotEvery N] [-RepDir DIR] [-PostFx 'aircraft_shine = 3,...']
#       [-NoNames] [-Presses 'field:BUTTON ...'] [-BuildDir DIR]
#
# Presets (recorded with a Mission 05 save).  Screens by field, flight preset:
#   title/menu to ~4800, briefing ~5100-6600, hangar aircraft select ~7800,
#   weapons ~9900, standby (raised camera) ~10800, cockpit flight ~13200.
# replay: pauses in flight and opens Replay; the Replay screen is up by ~14000
#   (use -Fields 14420 and PS2_F12_AT=14300).
# Set PS2_DRAWLOG=<present> or PS2_F12_AT=<present> in the environment to capture
# a frame.  Only one game should run at a time: this refuses to start otherwise.
param([Parameter(Mandatory)][string]$Run, [int]$Fields = 13300, [string]$RepDir = '',
      [int]$ShotEvery = 0, [string]$Presses = '', [switch]$NoNames,
      [string]$PostFx = '', [ValidateSet('flight', 'replay')][string]$Preset = 'flight',
      [string]$BuildDir = '')
$d = Split-Path (Split-Path $PSScriptRoot)
if (!$BuildDir) { $BuildDir = "$d\build\zero-dev" }
if (Get-Process aczero -ErrorAction SilentlyContinue) { throw "a game is already running" }
$w = "$d\build\$Run"
if (Test-Path $w) { throw "$w already exists" }
$null = New-Item -ItemType Directory -Force "$w\saves", "$w\out"
Copy-Item "$d\saves-aczero\card0.ps2mc" "$w\saves\"
Copy-Item "$d\build\zero\aczero_settings.ini" "$w\settings.ini"
if ($PostFx) {   # "key = value,key = value" added under [postfx] in the copy
    $add = ($PostFx -split ',') -join "`r`n"
    (Get-Content "$w\settings.ini" -Raw) -replace '(?m)^\[postfx\]\s*?$', "[postfx]`r`n$add" |
        Set-Content "$w\settings.ini" -Encoding ascii
}
$flight = '900:START 1500:CROSS 1800:CROSS 2100:CROSS 2400:CROSS 2700:CROSS 3000:CROSS 3300:START 3600:CROSS 3900:CROSS 4200:START 4500:CROSS 4800:CROSS 5100:CROSS 5400:START 5700:CROSS 6000:CROSS 6600:START 7200:CROSS 7800:START 8400:CROSS 9000:START 9600:CROSS 10200:CROSS 10800:CROSS 11400:START 12000:CROSS 12600:CROSS 13200:CROSS'
if (!$Presses) {      # at most 32 presses
    $Presses = if ($Preset -eq 'replay') { "$flight 13500:START 13620:DOWN 13720:CROSS" } else { $flight }
}
$env:PS2_NO_AUDIO = '1'; $env:PS2_SAVE_DIR = "$w\saves"
$env:PS2_SETTINGS_FILE = "$w\settings.ini"; $env:PS2_PAD_SCRIPT = $Presses
if (!$NoNames) { $env:PS2_TEXNAMES = "$w\names.txt" }
if ($RepDir) { $env:PS2_TEXREP_DIR = $RepDir }
if ($ShotEvery) { $env:PS2_SHOT_EVERY = "$ShotEvery" }
$a = '--data', "$d\generated-zero", '--disc', "`"$env:ACZERO_ISO`"", '--watchdog', '0', '--hidden', '--vblanks', "$Fields"
try {
    $p = Start-Process -FilePath "$BuildDir\aczero.exe" -ArgumentList $a -WorkingDirectory $w -RedirectStandardError "$w\log.txt" -RedirectStandardOutput "$w\out.txt" -PassThru
    if (-not $p.WaitForExit(480000)) { Stop-Process -Id $p.Id -Confirm:$false; "stopped: did not exit by itself" }
} finally {
    Remove-Item Env:PS2_NO_AUDIO, Env:PS2_SAVE_DIR, Env:PS2_SETTINGS_FILE, Env:PS2_PAD_SCRIPT
    if (!$NoNames) { Remove-Item Env:PS2_TEXNAMES }
    if ($RepDir) { Remove-Item Env:PS2_TEXREP_DIR }
    if ($ShotEvery) { Remove-Item Env:PS2_SHOT_EVERY }
}
Select-String -Path "$w\log.txt" -Pattern '^.*texrep' | Select-Object -First 25 | ForEach-Object { $_.Line }
"names logged: $((Get-Content "$w\names.txt" -ErrorAction SilentlyContinue | Measure-Object).Count)"
