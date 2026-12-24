# One-step Windows setup: gets the build tools if they are missing (asking
# first), then builds the game from your own disc image with setup_aczero.py.
#   Setup-ACZero.bat                       (double-click; asks for the ISO)
#   Setup-ACZero.bat -Iso "C:\path\to\game.iso" [-Jobs 6] [-Yes] [-DryRun]
#                    [-KeepTools] [-RemoveTools] [-ShaderCompiler]
# The tools come from MSYS2, which also provides Python and the Vulkan headers.
# An MSYS2 already in MSYS2_ROOT or C:\msys64 is used as it is. Otherwise a
# private copy is downloaded into .tools\msys64 in this folder: nothing is
# installed in Windows, no administrator rights are needed, and deleting the
# folder removes it. The shaders come compiled (runtime/shaders/spv), so no
# Vulkan SDK is needed. -ShaderCompiler adds glslc (MSYS2 shaderc) for changing
# the shaders, and keeps the tools.
param([string]$Iso = $env:ACZERO_ISO, [int]$Jobs = 0, [switch]$Yes, [switch]$DryRun,
      [switch]$KeepTools, [switch]$RemoveTools, [switch]$ShaderCompiler)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # Invoke-WebRequest is far faster without it
$repo = Split-Path (Split-Path $PSScriptRoot)
$packages = 'gcc cmake ninja pkgconf sdl3 zlib vulkan-headers vulkan-loader python' -split ' ' |
    ForEach-Object { "mingw-w64-ucrt-x86_64-$_" }
if ($ShaderCompiler) { $packages += 'mingw-w64-ucrt-x86_64-shaderc'; $KeepTools = $true }

# The MSYS2 base archive, pinned: the same file and SHA-256 as on
# https://github.com/msys2/msys2-installer/releases/tag/2026-11-20
$baseName = 'msys2-base-x86_64-20261120.sfx.exe'
$baseHash = '4F6DADFDB2C9BE5FC1938E30B635CB72BB4344C35E8B6FD225BC3250FCAB5897'
$baseUrls = @("https://github.com/msys2/msys2-installer/releases/download/2026-11-20/$baseName",
              "https://repo.msys2.org/distrib/x86_64/$baseName")

$tools = Join-Path $repo '.tools'
$private = Join-Path $tools 'msys64'
if ($env:MSYS2_ROOT) { $msys = $env:MSYS2_ROOT }
elseif (Test-Path 'C:\msys64\usr\bin\bash.exe') { $msys = 'C:\msys64' }
else { $msys = $private }
$isPrivate = ($msys -eq $private)

function Say($t) { Write-Host $t }
function Ask($q) {
    if ($Yes) { return $true }
    # Drop keys pressed while the checks ran, so an early Enter is not the answer.
    try { while ([Console]::KeyAvailable) { $null = [Console]::ReadKey($true) } } catch { }
    foreach ($try in 1..3) {
        $a = "$(Read-Host "$q [y/n]")".Trim()
        if ($a -match '^(y|yes)$') { return $true }
        if ($a -match '^(n|no)$') { return $false }
        Say "Please type y or n, then press Enter."
    }
    return $false
}
function Msys($cmd) {
    $env:MSYSTEM = 'UCRT64'; $env:CHERE_INVOKING = '1'
    & "$msys\usr\bin\bash.exe" -lc $cmd | Out-Host
    return $LASTEXITCODE
}
function Get-Base {
    New-Item -ItemType Directory -Force $tools | Out-Null
    $file = Join-Path $tools $baseName
    foreach ($u in $baseUrls) {
        if (-not (Test-Path $file)) {
            Say "Downloading $u"
            try { Invoke-WebRequest -Uri $u -OutFile "$file.part" -UseBasicParsing; Move-Item "$file.part" $file }
            catch { Say "  failed: $($_.Exception.Message)"; Remove-Item "$file.part" -ErrorAction SilentlyContinue; continue }
        }
        if ((Get-FileHash $file -Algorithm SHA256).Hash -eq $baseHash) { return $file }
        Say "  the download does not match the expected SHA-256; discarding it"
        Remove-Item $file
    }
    throw "Could not download MSYS2. Check the internet connection and run this again."
}

Say "Ace Combat Zero setup"
Say "Folder: $repo"
Say ""

# 1. MSYS2 (compiler, cmake, ninja, SDL3, zlib, Vulkan headers, Python)
if (-not (Test-Path "$msys\usr\bin\bash.exe")) {
    Say "The build tools are not here yet. They come from MSYS2: a private copy goes"
    Say "into $private (about 40 MB to download for the base, then about 300 MB of"
    Say "packages; about 2 GB on disk). Nothing is installed in Windows and no"
    Say "administrator rights are needed."
    if ($DryRun) { Say "(dry run: not downloading)"; exit 0 }
    if (-not (Ask "Download the build tools now?")) { throw "The build tools are needed. See docs/SETUP.md for installing them yourself." }
    $sfx = Get-Base
    Say "Unpacking MSYS2..."
    # The archive may return before it has finished; wait for the process itself.
    $p = Start-Process -FilePath $sfx -ArgumentList '-y', "-o$tools" -Wait -PassThru -WindowStyle Hidden
    if ($p.ExitCode -ne 0 -or -not (Test-Path "$msys\usr\bin\bash.exe")) { throw "Unpacking MSYS2 failed ($sfx, exit $($p.ExitCode))." }
    Remove-Item $sfx
    Say "Starting MSYS2 for the first time (sets up its package signing keys)..."
    $null = Msys "true"
}
if (-not (Test-Path "$msys\etc\pacman.d\gnupg\pubring.gpg")) {
    # The first start normally does this; do it if it did not.
    if ((Msys "pacman-key --init && pacman-key --populate msys2") -ne 0) { throw "Could not set up the MSYS2 package keys in $msys." }
}
$missing = @($packages | Where-Object { (Msys "pacman -Q $_ >/dev/null 2>&1") -ne 0 })
if ($missing.Count) {
    Say "MSYS2 packages to install: $($missing -join ', ')"
    if ($DryRun) { Say "(dry run: not installing)" }
    else {
        if (-not ($isPrivate -or (Ask "Update MSYS2 in $msys and install them now?"))) {
            throw "Install them in an MSYS2 UCRT64 shell: pacman -S --needed $($packages -join ' ')"
        }
        # The first update may only update pacman itself and close; the second finishes.
        $null = Msys "pacman -Syu --noconfirm"
        $null = Msys "pacman -Syu --noconfirm"
        if ((Msys "pacman -S --needed --noconfirm $($packages -join ' ')") -ne 0) { throw "pacman could not install the packages" }
        if ($isPrivate) { $null = Msys "pacman -Scc --noconfirm >/dev/null" }   # drop the download cache
    }
}
$py = "$msys\ucrt64\bin\python.exe"
if (-not $DryRun -and -not (Test-Path $py)) { throw "Python is missing from $msys\ucrt64\bin." }
Say "ok  build tools in $msys"
Say ""

# 2. The disc image, then the build
while (-not $Iso -or -not (Test-Path -LiteralPath $Iso -PathType Leaf) -or $Iso -match '\.(zip|7z|rar)$') {
    if ($Iso -match '\.(zip|7z|rar)$') {
        Say "That is a compressed archive, not the disc image. Extract the .iso from it"
        Say "first (a .zip: right-click > Extract All; a .7z or .rar: 7-Zip), then give"
        Say "the .iso. Keep the .iso where it is afterwards: the game reads it each time."
    } elseif ($Iso) { Say "Not found: $Iso" }
    $Iso = (Read-Host "Full path of your Ace Combat Zero (USA) ISO, or drag the ISO into this window, then press Enter").Trim('"', "'", ' ')
}
$setup = @('-u', "$repo\tools\setup\setup_aczero.py", '--iso', $Iso, '--msys2', $msys)
if ($Jobs -gt 0) { $setup += @('--jobs', "$Jobs") }
if ($Yes) { $setup += '--yes' }
if ($DryRun) { $setup += '--dry-run' }
Say "Building (this takes a while the first time; an interrupted build resumes)..."
& $py @setup
$rc = $LASTEXITCODE
if ($rc -ne 0) { exit $rc }

# 3. The private tools are only needed to build again (after an update).
if ($isPrivate -and -not $DryRun -and -not $KeepTools) {
    $gb = [math]::Round(((Get-ChildItem $tools -Recurse -File -Force -ErrorAction SilentlyContinue |
        Measure-Object Length -Sum).Sum) / 1GB, 1)
    Say ""
    if ($RemoveTools -or (Ask "Delete the build tools ($gb GB in .tools) now? The game does not need them; setup downloads them again if you rebuild.")) {
        Remove-Item -Recurse -Force $tools
        Say "Removed $tools"
    }
}
exit 0
