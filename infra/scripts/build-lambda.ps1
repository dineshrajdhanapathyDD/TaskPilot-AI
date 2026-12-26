# Builds the Lambda code bundle for linux/arm64 on Python 3.13 into backend/build/lambda.
# Installs from a clean copy of the backend package so no build artifacts land in the source tree.
# Writes a new BUILD_ID.txt on every run so CDK sees a new asset hash each build.
$ErrorActionPreference = 'Stop'

$repo = Resolve-Path (Join-Path $PSScriptRoot '..\..')
$backend = Join-Path $repo 'backend'
$buildRoot = Join-Path $backend 'build'
$out = Join-Path $buildRoot 'lambda'
$stage = Join-Path $env:TEMP ('taskpilot-build-' + [guid]::NewGuid().ToString('N'))

if (Test-Path $buildRoot) { Remove-Item -Recurse -Force $buildRoot }
New-Item -ItemType Directory -Force -Path $stage | Out-Null
try {
    Copy-Item (Join-Path $backend 'pyproject.toml') $stage
    Copy-Item (Join-Path $backend 'app') (Join-Path $stage 'app') -Recurse

    # pip writes dependency-conflict warnings for the machine's global packages to stderr.
    # Under 'Stop' PowerShell would treat those as errors, so pip runs with 'Continue' and the
    # exit code decides success.
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    pip install $stage --target $out --platform manylinux2014_aarch64 --implementation cp `
        --python-version 3.13 --only-binary=:all: --upgrade --quiet
    $pipExit = $LASTEXITCODE
    $ErrorActionPreference = $previous
    if ($pipExit -ne 0) { throw "pip install failed with exit code $pipExit" }

    Get-ChildItem -Path $out -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force
    Set-Content -Path (Join-Path $out 'BUILD_ID.txt') -Value ('built ' + (Get-Date -Format 'o'))
    $count = (Get-ChildItem -Path $out -Recurse -File).Count
    Write-Output "Lambda bundle ready: $out ($count files)"
}
finally {
    Remove-Item -Recurse -Force $stage -ErrorAction SilentlyContinue
}
