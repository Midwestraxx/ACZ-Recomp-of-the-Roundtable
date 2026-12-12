# One-step Windows setup: installs the build tools if they are missing (asking
# first), then builds the game from your own disc image with setup_aczero.py.
#   Setup-ACZero.bat                       (double-click; asks for the ISO)
#   Setup-ACZero.bat -Iso "C:\path\to\game.iso" [-Jobs 6] [-Yes] [-DryRun]
# What it may install, each only after you say yes:
#   MSYS2 (winget MSYS2.MSYS2), then in it gcc, cmake, ninja, pkgconf, SDL3, zlib
#   Vulkan SDK (winget KhronosGroup.VulkanSDK; asks for administrator rights)
#   Python 3 (winget Python.Python.3.13)
param([string]$Iso = $env:ACZERO_ISO, [int]$Jobs = 0, [switch]$Yes, [switch]$DryRun)
$ErrorActionPreference = 'Stop'
$repo = Split-Path (Split-Path $PSScriptRoot)
$msys = if ($env:MSYS2_ROOT) { $env:MSYS2_ROOT } else { 'C:\msys64' }
$packages = 'gcc cmake ninja pkgconf sdl3 zlib' -split ' ' | ForEach-Object { "mingw-w64-ucrt-x86_64-$_" }

function Say($t) { Write-Host $t }
function Ask($q) {
    if ($Yes) { return $true }
    return (Read-Host "$q [y/N]") -match '^(y|yes)$'
}
function Need-Winget {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
        throw "winget is not available. Install 'App Installer' from the Microsoft Store, or install the tools by hand (docs/SETUP.md)."
    }
}
function Winget-Install($id) {
    Need-Winget
    winget install --id $id -e --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -ne 0) { throw "winget could not install $id (exit $LASTEXITCODE)" }
}
function Refresh-Env {
    foreach ($n in 'VULKAN_SDK', 'Path') {
        $m = [Environment]::GetEnvironmentVariable($n, 'Machine')
        $u = [Environment]::GetEnvironmentVariable($n, 'User')
        if ($n -eq 'Path') { $env:Path = "$m;$u" }
        elseif ($m -or $u) { Set-Item "env:$n" ($(if ($u) { $u } else { $m })) }
    }
}
function Msys($cmd) {
    $env:MSYSTEM = 'UCRT64'; $env:CHERE_INVOKING = '1'
    & "$msys\usr\bin\bash.exe" -lc $cmd | Out-Host
    return $LASTEXITCODE
}
function Find-Python {
    foreach ($c in @(@('py', '-3'), @('python'))) {
        if (-not (Get-Command $c[0] -ErrorAction SilentlyContinue)) { continue }
        $a = @($c | Select-Object -Skip 1) + @('-c', 'import sys; print(sys.version_info >= (3, 8))')
        try { $ok = & $c[0] @a 2>$null } catch { $ok = $null }
        if ($ok -eq 'True') { return ,$c }
    }
    return $null
}

Say "Ace Combat Zero setup"
Say "Repository: $repo"
Say ""

# 1. MSYS2 and the compiler packages
if (-not (Test-Path "$msys\usr\bin\bash.exe")) {
    Say "MSYS2 (compiler environment) is not installed in $msys."
    if (-not (Ask "Install MSYS2 with winget now?")) { throw "MSYS2 is needed: https://www.msys2.org/" }
    Winget-Install 'MSYS2.MSYS2'
    if (-not (Test-Path "$msys\usr\bin\bash.exe")) { throw "MSYS2 did not appear in $msys; pass its folder in MSYS2_ROOT." }
}
$missing = @($packages | Where-Object { (Msys "pacman -Q $_ >/dev/null 2>&1") -ne 0 })
if ($missing.Count) {
    Say "Missing MSYS2 packages: $($missing -join ', ')"
    if (-not (Ask "Update MSYS2 and install them now?")) { throw "Install them in an MSYS2 UCRT64 shell: pacman -S --needed $($packages -join ' ')" }
    # The first update may only update pacman itself and close; the second finishes.
    $null = Msys "pacman -Syu --noconfirm"
    $null = Msys "pacman -Syu --noconfirm"
    if ((Msys "pacman -S --needed --noconfirm $($packages -join ' ')") -ne 0) { throw "pacman could not install the packages" }
}
Say "ok  MSYS2 UCRT64 tools"

# 2. Vulkan SDK (glslc and the Vulkan headers)
Refresh-Env
if (-not $env:VULKAN_SDK -or -not (Test-Path "$env:VULKAN_SDK\Include\vulkan")) {
    Say "The Vulkan SDK (shader compiler and headers) is not installed."
    if (-not (Ask "Install the Vulkan SDK with winget now? (Windows asks for administrator rights)")) {
        throw "The Vulkan SDK is needed: https://vulkan.lunarg.com/sdk/home"
    }
    Winget-Install 'KhronosGroup.VulkanSDK'
    Refresh-Env
    if (-not $env:VULKAN_SDK) {
        $sdk = Get-ChildItem 'C:\VulkanSDK' -Directory -ErrorAction SilentlyContinue | Sort-Object Name | Select-Object -Last 1
        if ($sdk) { $env:VULKAN_SDK = $sdk.FullName } else { throw "VULKAN_SDK is not set; open a new terminal and run this again." }
    }
}
Say "ok  Vulkan SDK $env:VULKAN_SDK"

# 3. Python
$py = Find-Python
if (-not $py) {
    Say "Python 3.8 or newer is not installed."
    if (-not (Ask "Install Python 3 with winget now?")) { throw "Python 3 is needed: https://www.python.org/downloads/" }
    Winget-Install 'Python.Python.3.13'
    Refresh-Env
    $py = Find-Python
    if (-not $py) { throw "Python was installed but is not on PATH yet; open a new terminal and run this again." }
}
Say "ok  Python ($($py -join ' '))"
Say ""

# 4. The disc image, then the build
while (-not $Iso -or -not (Test-Path -LiteralPath $Iso -PathType Leaf)) {
    if ($Iso) { Say "Not found: $Iso" }
    $Iso = (Read-Host "Full path of your Ace Combat Zero (USA) ISO").Trim('"', ' ')
}
$setup = @($py | Select-Object -Skip 1) + @('-u', "$repo\tools\setup\setup_aczero.py", '--iso', $Iso, '--msys2', $msys)
if ($Jobs -gt 0) { $setup += @('--jobs', "$Jobs") }
if ($Yes) { $setup += '--yes' }
if ($DryRun) { $setup += '--dry-run' }
Say "Building (this takes a while the first time; an interrupted build resumes)..."
& $py[0] @setup
exit $LASTEXITCODE
