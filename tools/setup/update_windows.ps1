# Updates this folder to the newest release and rebuilds the game from the same
# disc image as before.  Run by Update-ACZero.bat and by the game's menu.
#   Update-ACZero.bat            (double-click)
#   Update-ACZero.bat -Zip "C:\path\to\a-release.zip"   (a download you have)
# What it does: downloads the release's zip from this project's GitHub page,
# checks it against the SHA-256 GitHub gives for it, replaces the project files
# that changed, and runs the new version's setup.  Saves, settings, texture
# packs and movies are not touched.  If the build fails, the old version is put
# back.
param([string]$Zip = '', [int]$WaitFor = 0, [switch]$NoStart, [switch]$Yes)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$project = 'Midwestraxx/ACZ-Recomp-of-the-Roundtable'
$repo = Split-Path (Split-Path $PSScriptRoot)
$game = Join-Path $repo 'build\aczero'
$work = Join-Path $repo 'build\update'
$cutOff = Join-Path $work 'unfinished.txt'      # there while an update is under way
$versionFile = 'runtime\include\ps2_version.h'
Add-Type -AssemblyName System.IO.Compression, System.IO.Compression.FileSystem

function Say($t) { Write-Host $t }
function Finish($code) {
    if (-not $NoStart) { Say ''; $null = Read-Host 'Press Enter to close this window' }
    exit $code
}
function Read-Version($text) {
    if ($text -match '#define\s+PS2_VERSION\s+"(\d+(?:\.\d+){1,2})"') { return [version]$Matches[1] }
    throw 'no version number found'
}
function Get-Sha($path) { (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash }
function Test-Free($path) {
    if (-not (Test-Path -LiteralPath $path)) { return $true }
    try { [IO.File]::Open($path, 'Open', 'ReadWrite', 'None').Close(); return $true } catch { return $false }
}

# The release's zip, checked: from GitHub, or the file given with -Zip.
function Get-Release {
    if ($Zip) { return (Resolve-Path -LiteralPath $Zip).ProviderPath }
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    Say 'Asking GitHub for the newest release...'
    $r = Invoke-RestMethod -Uri "https://api.github.com/repos/$project/releases/latest" -UserAgent 'ACZ-Recomp' -TimeoutSec 30
    $tag = [string]$r.tag_name
    if ($tag -notmatch '^v?(\d+(\.\d+){1,2})$') { throw "the newest release ($tag) has no version number" }
    if ([version]$Matches[1] -le $current) { Say "Version $current is the newest. Nothing to do."; return $null }
    $asset = @($r.assets | Where-Object { $_.name -match '^ACZ-Recomp-of-the-Roundtable-.*\.zip$' })
    if ($asset.Count -ne 1) { throw "release $tag does not have one zip of the project" }
    $asset = $asset[0]
    if ($asset.browser_download_url -notlike "https://github.com/$project/releases/download/*") { throw 'unexpected download address' }
    if ([string]$asset.digest -notmatch '^sha256:([0-9a-fA-F]{64})$') { throw 'GitHub gives no SHA-256 for the download' }
    $sha = $Matches[1]
    $file = Join-Path $work 'release.zip'
    Say "Downloading version $tag ($([math]::Round($asset.size / 1MB, 1)) MB)..."
    Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $file -UseBasicParsing
    if ((Get-Sha $file) -ne $sha) { throw 'the download does not match the SHA-256 GitHub gives for it' }
    return $file
}

# Unpacks the zip's project folder into $into, refusing paths that leave it.
function Expand-Release($file, $into) {
    $z = [IO.Compression.ZipFile]::OpenRead($file)
    try {
        $root = [IO.Path]::GetFullPath($into) + '\'
        foreach ($e in $z.Entries) {
            $cut = $e.FullName.IndexOf('/')
            $rel = $e.FullName.Substring($cut + 1).Replace('/', '\')
            if ($cut -lt 1 -or -not $rel -or $rel.EndsWith('\')) { continue }
            $to = [IO.Path]::GetFullPath($root + $rel)
            if ($rel.Contains(':') -or -not $to.StartsWith($root, 'OrdinalIgnoreCase') -or $rel -match '^(build|\.tools|\.git)\\') {
                throw "the zip holds an unexpected path: $($e.FullName)"
            }
            $null = New-Item -ItemType Directory -Force (Split-Path $to)
            [IO.Compression.ZipFileExtensions]::ExtractToFile($e, $to, $true)
        }
    } finally { $z.Dispose() }
}

function Copy-Into($from, $to) {
    $null = New-Item -ItemType Directory -Force (Split-Path $to)
    # A new date, so that the build sees the file as changed.
    [IO.File]::WriteAllBytes($to, [IO.File]::ReadAllBytes($from))
}

# Rebuilds the game with the setup that is here now; true when it worked.  Tools
# it has to download are removed again; tools that were here stay.
function Build-Game {
    $setup = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $repo 'tools\setup\setup_windows.ps1'), '-Iso', $iso)
    if (Test-Path -LiteralPath (Join-Path $repo '.tools\msys64')) { $setup += '-KeepTools' } else { $setup += '-RemoveTools' }
    $own = $env:MSYS2_ROOT -or (Test-Path 'C:\msys64\usr\bin\bash.exe')
    if ($Yes -or -not $own) { $setup += '-Yes' }      # your own MSYS2 is not changed unasked
    & powershell.exe @setup | Out-Host
    return $LASTEXITCODE -eq 0
}

Say 'Ace Combat Zero update'
Say "Folder: $repo"
Say ''
$changed = New-Object Collections.Generic.List[string]
$added = New-Object Collections.Generic.List[string]
$built = @()
$old = $null
try {
    if (Test-Path -LiteralPath (Join-Path $repo '.git')) { throw 'this is a git checkout: use git pull, then Setup-ACZero.bat' }
    $current = Read-Version ([IO.File]::ReadAllText((Join-Path $repo $versionFile)))
    $discFile = Join-Path $game 'disc_path.txt'
    if (-not (Test-Path -LiteralPath $discFile)) { throw 'the game was not built here with Setup-ACZero.bat, so there is nothing to update' }
    $iso = ([IO.File]::ReadAllLines($discFile)[0]).Trim().Trim('"')
    if (-not (Test-Path -LiteralPath $iso -PathType Leaf)) { throw "the disc image is not at $iso. Correct the path in $discFile first" }
    if ($WaitFor -gt 0) {
        Say 'Waiting for the game to close...'
        $p = Get-Process -Id $WaitFor -ErrorAction SilentlyContinue
        if ($p -and -not $p.WaitForExit(60000)) { throw 'the game is still running' }
    }
    $exe = Join-Path $game 'build\zero\aczero.exe'
    $launcher = Join-Path $game 'AceCombatZero.exe'
    for ($i = 0; $i -lt 20 -and -not ((Test-Free $exe) -and (Test-Free $launcher)); $i++) { Start-Sleep -Milliseconds 500 }
    if (-not ((Test-Free $exe) -and (Test-Free $launcher))) { throw 'the game is running. Close it and try again' }

    $null = New-Item -ItemType Directory -Force $work
    if (Test-Path -LiteralPath $cutOff) {
        Say "The last update was cut off. Building version $current first..."
        if (-not (Build-Game)) { throw "the build of version $current failed (logs: $(Join-Path $game 'logs'))" }
        Remove-Item -LiteralPath $cutOff -Force
    }
    $file = Get-Release
    if (-not $file) { Finish 0 }
    $new = Join-Path $work 'new'
    if (Test-Path -LiteralPath $new) { Remove-Item -LiteralPath $new -Recurse -Force }
    Expand-Release $file $new
    foreach ($need in 'Setup-ACZero.bat', 'CMakeLists.txt', 'tools\setup\setup_windows.ps1', $versionFile) {
        if (-not (Test-Path -LiteralPath (Join-Path $new $need))) { throw "the zip is not a release of this project (no $need)" }
    }
    $next = Read-Version ([IO.File]::ReadAllText((Join-Path $new $versionFile)))
    if ($next -le $current) { throw "the zip holds version $next, and this is $current" }
    Say "Version $current -> $next"

    # Keep what is about to change, then change it.
    $old = Join-Path $work "version-$current"
    if (Test-Path -LiteralPath $old) { Remove-Item -LiteralPath $old -Recurse -Force }
    foreach ($rel in 'AceCombatZero.exe', 'build\zero\aczero.exe', 'generated-zero\ps2_image.bin') { $built += $rel }
    $zero = Join-Path $game 'build\zero'
    foreach ($f in @(Get-ChildItem -LiteralPath $zero -Filter *.dll -File) + @(Get-ChildItem -LiteralPath (Join-Path $zero 'shaders') -File -ErrorAction SilentlyContinue)) {
        $built += $f.FullName.Substring($game.Length + 1)
    }
    $built = @($built | Where-Object { Test-Path -LiteralPath (Join-Path $game $_) })
    foreach ($rel in $built) { Copy-Into (Join-Path $game $rel) (Join-Path $old "game\$rel") }
    [IO.File]::WriteAllText($cutOff, "$next")
    foreach ($f in Get-ChildItem -LiteralPath $new -Recurse -File -Force) {
        $rel = $f.FullName.Substring($new.Length + 1)
        $here = Join-Path $repo $rel
        if (Test-Path -LiteralPath $here) {
            if ((Get-Sha $here) -eq (Get-Sha $f.FullName)) { continue }
            Copy-Into $here (Join-Path $old "project\$rel")
            $changed.Add($rel)
        } else { $added.Add($rel) }
        Copy-Into $f.FullName $here
    }
    Say "$($changed.Count) files changed, $($added.Count) new. The old ones are in $old"
    Say ''

    if (-not (Build-Game)) { throw "the build of version $next failed (logs: $(Join-Path $game 'logs'))" }
    Remove-Item -LiteralPath $cutOff -Force
    Remove-Item -LiteralPath $new -Recurse -Force
    Say ''
    Say "Updated to version $next. Your saves, settings, texture packs and movies are as they were."
} catch {
    Say ''
    Say "Not updated: $($_.Exception.Message)."
    if ($changed.Count + $added.Count) {
        Say "Putting version $current back..."
        $bad = 0
        foreach ($rel in $changed) { try { Copy-Into (Join-Path $old "project\$rel") (Join-Path $repo $rel) } catch { $bad++ } }
        foreach ($rel in $added) { try { if (Test-Path -LiteralPath (Join-Path $repo $rel)) { Remove-Item -LiteralPath (Join-Path $repo $rel) -Force } } catch { $bad++ } }
        foreach ($rel in $built) { try { Copy-Into (Join-Path $old "game\$rel") (Join-Path $game $rel) } catch { $bad++ } }
        if ($bad) { Say "$bad files could not be put back. They are in $old" }
        else {
            Remove-Item -LiteralPath $cutOff -Force
            Say "Version $current is back, and can be played as before."
        }
    }
    Finish 1
}
if (-not $NoStart) {
    Say ''
    if ((Read-Host 'Press Enter to start the game, or type N and Enter to close') -notmatch '^\s*n') {
        Start-Process -FilePath (Join-Path $game 'AceCombatZero.exe') -WorkingDirectory $game
    }
}
exit 0
