# Build the portable EXE against an owned, disposable PostgreSQL cluster.
# Java, PostgreSQL and both JARs remain external to the delivered archive.
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$OutputDirectory
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT) {
    throw 'The portable PostgreSQL fixture requires Windows.'
}

# Reject a reused destination before downloading, building or starting a server.
$taskOutput = [IO.Path]::GetFullPath($OutputDirectory)
if (Test-Path -LiteralPath $taskOutput) {
    throw 'The portable output directory must be new.'
}
if (-not (Test-Path -LiteralPath ([IO.Path]::GetDirectoryName($taskOutput)) -PathType Container)) {
    throw 'The portable output parent directory must exist.'
}
if (-not $env:RUNNER_TEMP -or -not (Test-Path -LiteralPath $env:RUNNER_TEMP -PathType Container)) {
    throw 'An existing runner temporary directory is required.'
}
if (-not $env:PGBIN -or -not $env:JAVA_HOME) {
    throw 'External PostgreSQL binaries and Java 21 are required.'
}
$taskPgBin = (Resolve-Path -LiteralPath $env:PGBIN).Path
$taskJavaRoot = (Resolve-Path -LiteralPath $env:JAVA_HOME).Path
$taskJava = Join-Path $taskJavaRoot 'bin/java.exe'
$taskPgCtl = Join-Path $taskPgBin 'pg_ctl.exe'
$taskInitDb = Join-Path $taskPgBin 'initdb.exe'
$taskPsql = Join-Path $taskPgBin 'psql.exe'
$taskCreatedb = Join-Path $taskPgBin 'createdb.exe'
foreach ($taskRequiredFile in @($taskJava, $taskPgCtl, $taskInitDb, $taskPsql, $taskCreatedb)) {
    if (-not (Test-Path -LiteralPath $taskRequiredFile -PathType Leaf)) {
        throw 'A required external Java or PostgreSQL executable is missing.'
    }
}
$taskPythonCommand = Get-Command python.exe -CommandType Application -ErrorAction Stop | Select-Object -First 1
$taskPython = [string]$taskPythonCommand.Source
if (-not [IO.Path]::IsPathFullyQualified($taskPython) -or
    [IO.Path]::GetExtension($taskPython) -ne '.exe' -or
    -not (Test-Path -LiteralPath $taskPython -PathType Leaf)) {
    throw 'A single existing Python executable is required for the portable build.'
}
# Validate the exact executable before copying Java or starting PostgreSQL.
# Diagnostic output is fixed; Python errors do not expose local environment text.
& $taskPython -c 'import importlib.metadata, struct, sys; sys.exit(0 if sys.version_info[:2] == (3, 12) and struct.calcsize("P") == 8 and importlib.metadata.version("pyinstaller") == "6.22.3" else 1)' 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw 'The portable build requires Python 3.12 x64 and PyInstaller 6.22.3.'
}
Write-Output 'PASS Windows portable Python build prerequisite.'
$taskRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$taskFixture = Join-Path $env:RUNNER_TEMP ('dbnavi-postgres-' + [guid]::NewGuid().ToString('N'))
$taskData = Join-Path $taskFixture 'data'
$taskPgLog = Join-Path $taskFixture 'postgres.log'
$taskAdminFile = Join-Path $taskFixture 'bootstrap-password.txt'
$taskConfig = Join-Path $taskFixture 'jdbc-check-config.json'
$taskExternal = Join-Path $taskFixture 'external JDBC files'
$taskJavaCopy = Join-Path $taskExternal 'external Java runtime'
$taskDriver = Join-Path $taskExternal 'postgresql-42.7.15.jar'
$taskWire = Join-Path $taskExternal 'dbnavi-wire.jar'
$taskPort = 55432
$taskDatabase = 'dbnavi_portable_check'
$taskFixtureOwned = $false
$taskStarted = $false
$taskStopped = $true
$taskFailure = $null
$taskFailureCategory = 'Other'
$taskFailureException = 'Other'
$taskFailureLine = 0
$taskStage = 'prepare'
$taskEnvironmentNames = @('PGPASSWORD', 'PGCONNECT_TIMEOUT', 'PGSSLMODE', 'PGSERVICE',
    'PGSERVICEFILE', 'PGOPTIONS', 'PGPASSFILE', 'DBNAVI_STUDIO_CHECK_PASSWORD')
$taskPreviousEnvironment = @{}
foreach ($taskName in $taskEnvironmentNames) {
    $taskPreviousEnvironment[$taskName] = [Environment]::GetEnvironmentVariable($taskName, 'Process')
}

Push-Location -LiteralPath $taskRoot
try {
    New-Item -ItemType Directory -Path $taskFixture | Out-Null
    $taskFixtureOwned = $true
    New-Item -ItemType Directory -Path $taskExternal | Out-Null
    # Java 21's Windows launcher uses native code-page paths for its own DLLs.
    # Keep this external runtime at an ASCII/spaced path. The portable EXE,
    # selected JARs and temporary profiles still exercise Unicode/spaced paths.
    # https://github.com/adoptium/adoptium-support/issues/1066
    $taskStage = 'java'
    if ($taskJavaCopy -match '[^\x00-\x7F]') {
        throw 'The fixture requires an ASCII runner temporary path for external Java.'
    }
    $taskJavaInventory = @(Get-ChildItem -LiteralPath $taskJavaRoot -Recurse -Force)
    $taskJavaFiles = @($taskJavaInventory | Where-Object { -not $_.PSIsContainer })
    $taskJavaBytes = ($taskJavaFiles | Measure-Object -Property Length -Sum).Sum
    if ($taskJavaInventory.Count -gt 10000 -or $taskJavaBytes -gt 1073741824 -or
        ($taskJavaInventory | Where-Object { $_.Attributes -band [IO.FileAttributes]::ReparsePoint })) {
        throw 'The external Java runtime exceeds the fixture copy limits or contains links.'
    }
    Copy-Item -LiteralPath $taskJavaRoot -Destination $taskJavaCopy -Recurse -Force
    $taskJava = Join-Path $taskJavaCopy 'bin/java.exe'
    foreach ($taskRuntimeFile in @('bin/java.exe', 'bin/java.dll', 'bin/server/jvm.dll', 'lib/modules')) {
        if (-not (Test-Path -LiteralPath (Join-Path $taskJavaCopy $taskRuntimeFile) -PathType Leaf)) {
            throw 'The copied external Java runtime is incomplete.'
        }
    }
    $taskCopiedJavaFiles = @(Get-ChildItem -LiteralPath $taskJavaCopy -File -Recurse -Force)
    if ($taskCopiedJavaFiles.Count -ne $taskJavaFiles.Count) {
        throw 'The copied external Java runtime file count did not match.'
    }
    foreach ($taskRuntimeFile in $taskJavaFiles) {
        $taskRelative = [IO.Path]::GetRelativePath($taskJavaRoot, $taskRuntimeFile.FullName)
        $taskCopiedFile = Join-Path $taskJavaCopy $taskRelative
        if (-not (Test-Path -LiteralPath $taskCopiedFile -PathType Leaf) -or
            (Get-Item -LiteralPath $taskCopiedFile).Length -ne $taskRuntimeFile.Length -or
            (Get-FileHash -LiteralPath $taskCopiedFile -Algorithm SHA256).Hash -ne
            (Get-FileHash -LiteralPath $taskRuntimeFile.FullName -Algorithm SHA256).Hash) {
            throw 'The copied external Java runtime file bytes did not match.'
        }
    }
    & $taskJava -version
    if ($LASTEXITCODE -ne 0) { throw 'The copied external Java runtime could not start.' }
    # The driver URL and digest are from the pgjdbc project's official release.
    # https://github.com/pgjdbc/pgjdbc/releases/tag/REL42.7.15
    $taskStage = 'driver'
    Invoke-WebRequest -Uri 'https://github.com/pgjdbc/pgjdbc/releases/download/REL42.7.15/postgresql-42.7.15.jar' `
        -OutFile $taskDriver -TimeoutSec 60
    if ((Get-Item -LiteralPath $taskDriver).Length -ne 1223422 -or
        (Get-FileHash -LiteralPath $taskDriver -Algorithm SHA256).Hash.ToLowerInvariant() -ne
        '9776fca62dfc84f312d5c1aff9791f6f3cf56d518a8eca4a3a8dca7a95ef8881') {
        throw 'The pinned PostgreSQL JDBC driver did not match its release digest.'
    }

    $taskStage = 'wire'
    & (Join-Path $taskRoot 'java-core/build-wire.ps1')
    Copy-Item -LiteralPath (Join-Path $taskRoot 'java-core/build/dbnavi-wire.jar') -Destination $taskWire

    $taskStage = 'initialize'
    # Only this newly allocated cluster is controlled. The installed PGDATA and
    # Windows PostgreSQL service are never started, modified or removed.
    $env:PGPASSWORD = 'dbnavi_ci_admin_' + [guid]::NewGuid().ToString('N')
    $env:DBNAVI_STUDIO_CHECK_PASSWORD = 'dbnavi_ci_reader_' + [guid]::NewGuid().ToString('N')
    $env:PGCONNECT_TIMEOUT = '10'
    $env:PGSSLMODE = 'disable'
    foreach ($taskName in @('PGSERVICE', 'PGSERVICEFILE', 'PGOPTIONS', 'PGPASSFILE')) {
        # PowerShell/.NET versions can retain an empty value when passed $null.
        # libpq distinguishes an absent setting from an empty service-file path.
        Remove-Item -LiteralPath ('Env:\' + $taskName) -ErrorAction SilentlyContinue
        if (Test-Path -LiteralPath ('Env:\' + $taskName)) {
            throw 'A conflicting PostgreSQL environment setting could not be removed.'
        }
    }
    [IO.File]::WriteAllText($taskAdminFile, $env:PGPASSWORD + [Environment]::NewLine, [Text.Encoding]::ASCII)
    & $taskInitDb --pgdata $taskData --username postgres --encoding UTF8 --no-locale `
        --auth=scram-sha-256 --pwfile $taskAdminFile --no-instructions
    if ($LASTEXITCODE -ne 0) { throw 'Disposable PostgreSQL initialization failed.' }
    Remove-Item -LiteralPath $taskAdminFile

    $taskStage = 'start'
    # A timed-out start may finish in the background; cleanup must still run.
    $taskStarted = $true
    $taskStopped = $false
    & $taskPgCtl start -D $taskData -l $taskPgLog -w -t 30 -o "-h 127.0.0.1 -p $taskPort"
    if ($LASTEXITCODE -ne 0) { throw 'Disposable PostgreSQL startup failed.' }
    & $taskCreatedb -h 127.0.0.1 -p $taskPort -U postgres -w $taskDatabase
    if ($LASTEXITCODE -ne 0) { throw 'Disposable PostgreSQL database creation failed.' }

    $taskStage = 'provision'
    # psql reads the reader password from its environment. It is not written into
    # the config, command line, fixture SQL or diagnostic report.
    $taskSql = '\getenv demo_password DBNAVI_STUDIO_CHECK_PASSWORD' + [Environment]::NewLine +
        (Get-Content -LiteralPath (Join-Path $taskRoot 'java-core/sql/demo.sql') -Raw -Encoding UTF8)
    $taskSql | & $taskPsql -X -w -h 127.0.0.1 -p $taskPort -U postgres -d $taskDatabase -v ON_ERROR_STOP=1
    if ($LASTEXITCODE -ne 0) { throw 'Disposable PostgreSQL fixture provisioning failed.' }
    $taskConfiguration = [ordered]@{
        schema_version = 1
        jdbc_url = "jdbc:postgresql://127.0.0.1:$taskPort/$taskDatabase"
        user = 'dbnavi_reader'
        schema = 'dbnavi_demo'
        wire_jar = $taskWire
        driver_jar = $taskDriver
        java_executable = [IO.Path]::GetFullPath($taskJava)
    }
    $taskConfiguration | ConvertTo-Json | Set-Content -LiteralPath $taskConfig -Encoding utf8NoBOM
    $taskStage = 'build'
    & $taskPython -m scripts.build_studio_windows --output-directory $taskOutput --jdbc-check-config $taskConfig
    if ($LASTEXITCODE -ne 0) { throw 'The portable build or frozen PostgreSQL check failed.' }
    $taskStage = 'complete'
} catch {
    # Never print an exception that might include a password or command payload.
    $taskFailure = if ($taskStage -in @('prepare', 'java', 'driver', 'wire', 'initialize', 'start', 'provision', 'build', 'complete')) {
        $taskStage
    } else { 'unknown' }
    $taskCategory = $_.CategoryInfo.Category.ToString()
    if ($taskCategory -in @('InvalidOperation', 'InvalidArgument', 'ResourceUnavailable',
        'ObjectNotFound', 'PermissionDenied', 'OperationStopped', 'NotSpecified',
        'ReadError', 'WriteError', 'SyntaxError', 'InvalidData', 'ParserError', 'LimitsExceeded')) {
        $taskFailureCategory = $taskCategory
    }
    $taskException = $_.Exception.GetType().FullName
    if ($taskException -in @('System.Management.Automation.RuntimeException',
        'System.Management.Automation.CommandNotFoundException',
        'System.Management.Automation.ParameterBindingException',
        'System.Management.Automation.ParseException', 'System.IO.IOException',
        'System.UnauthorizedAccessException', 'System.InvalidOperationException', 'System.ArgumentException')) {
        $taskFailureException = $taskException
    }
    $taskLine = $_.InvocationInfo.ScriptLineNumber
    if ($taskLine -is [int] -and $taskLine -ge 1 -and $taskLine -le 10000) {
        $taskFailureLine = $taskLine
    }
} finally {
    if ($taskStarted) {
        try {
            & $taskPgCtl stop -D $taskData -m fast -w -t 30
            if ($LASTEXITCODE -eq 0) {
                $taskStopped = $true
            } else {
                & $taskPgCtl status -D $taskData
                # pg_ctl status code 3 means no server is running.
                $taskStopped = $LASTEXITCODE -eq 3
            }
        } catch {
            $taskStopped = $false
        }
    }
    foreach ($taskName in $taskEnvironmentNames) {
        if ($null -eq $taskPreviousEnvironment[$taskName]) {
            Remove-Item -LiteralPath ('Env:\' + $taskName) -ErrorAction SilentlyContinue
        } else {
            [Environment]::SetEnvironmentVariable($taskName, $taskPreviousEnvironment[$taskName], 'Process')
        }
    }
    if ($taskFixtureOwned -and (Test-Path -LiteralPath $taskAdminFile)) {
        Remove-Item -LiteralPath $taskAdminFile -Force
    }
    if ($taskFixtureOwned -and $taskStopped -and (Test-Path -LiteralPath $taskFixture)) {
        Remove-Item -LiteralPath $taskFixture -Recurse -Force
    }
    Pop-Location
}
if (-not $taskStopped) {
    throw 'The disposable PostgreSQL fixture did not stop cleanly.'
}
if ($null -ne $taskFailure) {
    throw ('The portable PostgreSQL fixture failed at stage: ' + $taskFailure +
        '; category: ' + $taskFailureCategory + '; exception: ' + $taskFailureException +
        '; script line: ' + $taskFailureLine + '.')
}
Write-Output 'PASS frozen Windows Studio PostgreSQL fixture and portable archive; owned cluster stopped.'
