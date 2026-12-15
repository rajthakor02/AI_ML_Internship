# Dot-source this script to add the repository-local Flutter SDK to the current shell.
$repoRoot = Split-Path -Parent $PSScriptRoot
$flutterBin = Join-Path $repoRoot '.tooling\flutter\bin'
if (-not (Test-Path -LiteralPath (Join-Path $flutterBin 'flutter.bat'))) {
  throw "Flutter SDK is missing at $flutterBin"
}
$env:PATH = "$flutterBin;$env:PATH"
$env:APPDATA = Join-Path $repoRoot '.tooling\appdata'
New-Item -ItemType Directory -Force -Path $env:APPDATA | Out-Null
