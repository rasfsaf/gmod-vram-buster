$ErrorActionPreference = 'Stop'

$version = '2.1.10'
$expectedHash = '9b221a3f3e00502275f5eda79305ec4bcb0032dc7905620cd02d4f74992ba4d7'
$url = "https://github.com/Sky-rym/VTFEdit-Reloaded/releases/download/$version/VTFEdit_Reloaded_v$version.zip"
$projectRoot = Split-Path -Parent $PSScriptRoot
$targetDir = Join-Path $projectRoot ".tools\vtfedit-$version"
$archive = Join-Path $targetDir "VTFEdit_Reloaded_v$version.zip"

New-Item -ItemType Directory -Path $targetDir -Force | Out-Null
Invoke-WebRequest -Uri $url -OutFile $archive -UseBasicParsing
$actualHash = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actualHash -ne $expectedHash) {
    throw "VTFEdit checksum mismatch: $actualHash"
}
Expand-Archive -LiteralPath $archive -DestinationPath $targetDir -Force
Write-Output (Join-Path $targetDir 'VTFCmd.exe')

