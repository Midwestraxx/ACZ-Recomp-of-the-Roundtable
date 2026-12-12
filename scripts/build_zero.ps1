# Recompile Ace Combat Zero (US) and build it.
#   powershell -File scripts\build_zero.ps1 -Elf C:\path\to\SLUS_213.46
# Change the MSYS2 path below if it is not installed in C:\msys64.
param([Parameter(Mandatory)][string]$Elf)
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot)
$want = '34ee58ca92a6e8913aa84b6dc5af3534b878a44ca4e33173e962c6090ea243c1'
if ((Get-FileHash $Elf -Algorithm SHA256).Hash -ne $want) { throw "Not the supported SLUS_213.46: $Elf" }
$env:PATH = "C:\msys64\ucrt64\bin;$env:PATH"
$env:PYTHONPATH = 'tools'
python -m ps2recomp $Elf -o generated-zero --ida-db config/zero/ida_db.json --ida-seeds config/zero/ida_seeds.json --symbols config/zero/sdk_symbols.json --symbols config/zero/manual_symbols.json --overrides config/zero/overrides.json --hooks config/zero/hooks.json --report build/recomp_report.json
if ($LASTEXITCODE) { throw "recompiler failed" }
cmake -S . -B build/zero -G Ninja -DCMAKE_BUILD_TYPE=Release -DPS2_GAME=aczero "-DPS2_GENERATED_DIR=generated-zero" -DCMAKE_C_COMPILER=C:/msys64/ucrt64/bin/gcc.exe -DCMAKE_CXX_COMPILER=C:/msys64/ucrt64/bin/c++.exe
if ($LASTEXITCODE) { throw "configure failed" }
cmake --build build/zero --target aczero -- -j6
if ($LASTEXITCODE) { throw "build failed" }
# SDL3 needs libiconv at run time as well as the two DLLs the AC5 README lists.
Copy-Item C:\msys64\ucrt64\bin\SDL3.dll, C:\msys64\ucrt64\bin\libwinpthread-1.dll, C:\msys64\ucrt64\bin\libiconv-2.dll build\zero\

# Double-click launcher in the project folder.
C:\msys64\ucrt64\bin\gcc.exe -O2 -municode -mwindows -static tools\launcher\launcher.c -o AceCombatZero.exe
if ($LASTEXITCODE) { throw "launcher build failed" }
