# Build the TinyASR C bridge with MSVC.
# Run from a "x64 Native Tools Command Prompt for VS", or after
# `ilammy/msvc-dev-cmd` in GitHub Actions, so cl.exe is on PATH.
#
# Usage:
#   pwsh packaging/windows/build-bridge.ps1 -TinyAsrSrc C:\src\tinyasr -Out native\tinyasr_bridge.exe
param(
    [string]$TinyAsrSrc = "$env:USERPROFILE\tinyasr",
    [string]$Out = "native\tinyasr_bridge.exe"
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Lib = Join-Path $TinyAsrSrc "target\release\tinyasr.lib"
$Inc = Join-Path $TinyAsrSrc "include"
$Src = Join-Path $Root "native\tinyasr_bridge.c"
$OutPath = if ([System.IO.Path]::IsPathRooted($Out)) { $Out } else { Join-Path $Root $Out }

if (-not (Get-Command cl.exe -ErrorAction SilentlyContinue)) {
    throw "cl.exe not found. Run from a Visual Studio x64 developer prompt or set up MSVC first."
}
if (-not (Test-Path $Lib)) {
    throw "TinyASR static library not found: $Lib (build it with: cargo build --release --features c-api)"
}
if (-not (Test-Path (Join-Path $Inc "tinyasr.h"))) {
    throw "TinyASR header not found: $Inc\tinyasr.h"
}

New-Item -ItemType Directory -Force -Path (Split-Path $OutPath) | Out-Null
Write-Host "==> Building TinyASR bridge -> $OutPath"
& cl.exe /nologo /O2 /std:c11 /I"$Inc" "$Src" "$Lib" /Fe:"$OutPath" /link `
    ws2_32.lib userenv.lib bcrypt.lib ntdll.lib advapi32.lib ole32.lib shell32.lib user32.lib kernel32.lib dbghelp.lib synchronization.lib
if ($LASTEXITCODE -ne 0) {
    throw "MSVC bridge build failed (exit $LASTEXITCODE)"
}
Write-Host "Built $OutPath"
