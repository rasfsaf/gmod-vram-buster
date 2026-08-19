$ErrorActionPreference = 'Stop'

$projectRoot = Split-Path -Parent $PSScriptRoot
$venv = Join-Path $projectRoot '.venv'
$python = Join-Path $venv 'Scripts\python.exe'
$monitorDist = Join-Path $projectRoot 'build\monitor-dist'
$profileSource = Join-Path $projectRoot 'src\gmod_vram_optimizer\profiles'
$profileDestination = 'gmod_vram_optimizer\profiles'
$versionFile = Join-Path $PSScriptRoot 'version_info.txt'
$entrypoint = Join-Path $PSScriptRoot 'entrypoint.py'
$msvcp = Join-Path $env:WINDIR 'System32\msvcp140.dll'
$vcruntime = Join-Path $env:WINDIR 'System32\vcruntime140.dll'
if (-not (Test-Path -LiteralPath $msvcp) -or -not (Test-Path -LiteralPath $vcruntime)) {
    throw 'Microsoft Visual C++ x64 runtime DLLs are required on the build machine'
}

if (-not (Test-Path -LiteralPath $python)) {
    py -3.13 -m venv $venv
}
& $python -m pip install --disable-pip-version-check --requirement (Join-Path $projectRoot 'requirements-build.txt')
& $python -m pip install --disable-pip-version-check --no-deps -e $projectRoot

$common = @(
    '--onefile',
    '--clean',
    '--noupx',
    '--paths', (Join-Path $projectRoot 'src'),
    '--add-data', "$profileSource;$profileDestination",
    '--workpath', (Join-Path $projectRoot 'build\pyinstaller'),
    '--specpath', (Join-Path $projectRoot 'build'),
    '--version-file', $versionFile,
    '--add-binary', "$msvcp;.",
    '--add-binary', "$vcruntime;."
)

# The quiet monitor is embedded into the public setup executable. A release
# therefore consists of one EXE plus its checksum.
& $python -m PyInstaller @common --noconsole --name GModVRAMBusterMonitor --distpath $monitorDist $entrypoint
$monitorExe = Join-Path $monitorDist 'GModVRAMBusterMonitor.exe'
if (-not (Test-Path -LiteralPath $monitorExe)) { throw "Monitor build missing: $monitorExe" }

& $python -m PyInstaller @common --console --name GModVRAMBuster `
    --add-binary "$monitorExe;." --distpath (Join-Path $projectRoot 'dist') $entrypoint

$releaseExe = Join-Path $projectRoot 'dist\GModVRAMBuster.exe'
if (-not (Test-Path -LiteralPath $releaseExe)) { throw "Release build missing: $releaseExe" }
$hash = (Get-FileHash -LiteralPath $releaseExe -Algorithm SHA256).Hash.ToLowerInvariant()
Set-Content -LiteralPath "$releaseExe.sha256" -Value "$hash  GModVRAMBuster.exe" -Encoding ascii
Write-Output $releaseExe
Write-Output "SHA256: $hash"
