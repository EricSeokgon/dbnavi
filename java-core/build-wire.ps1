$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
$out = Join-Path ([System.IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
try {
    New-Item -ItemType Directory -Path $out | Out-Null
    New-Item -ItemType Directory -Force build | Out-Null
    $src = Get-ChildItem src/main/java -Recurse -Filter *.java | ForEach-Object { $_.FullName }
    javac --release 21 -d $out $src
    if ($LASTEXITCODE -ne 0) { throw 'javac failed' }
    jar --create --file build/dbnavi-wire.jar --main-class io.dbnavi.WireMain -C $out .
    if ($LASTEXITCODE -ne 0) { throw 'jar failed' }
    Write-Output (Resolve-Path build/dbnavi-wire.jar).Path
} finally {
    if (Test-Path -LiteralPath $out) { Remove-Item -LiteralPath $out -Recurse -Force }
    Pop-Location
}
