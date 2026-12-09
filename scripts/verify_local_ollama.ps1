# Windows entry point for local, synthetic-only Issue #24 evidence.
# Default: read-only preflight. Model loading and evaluation require switches.
[CmdletBinding()]
param(
    [ValidatePattern('^[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}$')]
    [string]$Model = 'dbnavi-qwen38-eval:4k',
    [ValidatePattern('^http://(127\.0\.0\.1|\[::1\]):[0-9]{1,5}/v1/chat/completions$')]
    [string]$Endpoint = 'http://127.0.0.1:11434/v1/chat/completions',
    [string]$OutputDirectory,
    [switch]$LoadModel,
    [switch]$Evaluate,
    [ValidateSet('off', 'none', 'low', 'medium', 'high', 'xhigh')]
    [string]$ReasoningEffort,
    [ValidateRange(1, 10)]
    [int]$Repeats = 1,
    [ValidateRange(1, 600)]
    [int]$TimeoutSeconds = 180,
    [ValidateRange(128, 8192)]
    [int]$MaxTokens = 1024,
    [ValidateRange(1, 30)]
    [int]$CaseLimit
)

$ErrorActionPreference = 'Stop'
$taskExitCode = 0
$locationPushed = $false
try {
    if (-not $Evaluate -and ($PSBoundParameters.ContainsKey('ReasoningEffort') -or
                            $PSBoundParameters.ContainsKey('CaseLimit'))) {
        throw 'ReasoningEffort and CaseLimit apply only with -Evaluate.'
    }
    $repoRoot = [System.IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
    foreach ($requiredFile in @('scripts/ollama_preflight.py', 'scripts/evaluate_local_model.py')) {
        if (-not (Test-Path -LiteralPath (Join-Path $repoRoot $requiredFile) -PathType Leaf)) {
            throw 'Run this wrapper from a complete checkout containing the Issue #24 evaluation scripts.'
        }
    }

    # Prefer an activated environment's Python, then the Windows launcher.
    $pythonExecutable = $null
    $pythonPrefix = @()
    $pythonVersion = $null
    $pythonCandidates = @(
        @{ Name = 'python'; Prefix = @() },
        @{ Name = 'py'; Prefix = @('-3') }
    )
    foreach ($candidate in $pythonCandidates) {
        $command = Get-Command $candidate.Name -CommandType Application -ErrorAction SilentlyContinue |
                   Select-Object -First 1
        if ($null -eq $command) { continue }
        $candidateExecutable = $command.Source
        $candidateArguments = @($candidate.Prefix) + @('-c',
            'import sys; print(chr(46).join(map(str, sys.version_info[:3]))); sys.exit(0 if sys.version_info >= (3, 11) else 3)')
        try {
            $versionOutput = & $candidateExecutable @candidateArguments 2>$null
            $probeExitCode = $LASTEXITCODE
        } catch {
            continue
        }
        if ($probeExitCode -eq 0) {
            $pythonExecutable = $candidateExecutable
            $pythonPrefix = @($candidate.Prefix)
            $pythonVersion = ($versionOutput | Select-Object -Last 1)
            break
        }
    }
    if ($null -eq $pythonExecutable) {
        throw 'Python 3.11 or newer is required. Install it or activate a suitable environment, then retry.'
    }
    Write-Output ('Python ' + $pythonVersion)

    if ([string]::IsNullOrWhiteSpace($OutputDirectory)) {
        $runName = [DateTime]::UtcNow.ToString('yyyyMMddTHHmmssZ') + '-' +
                   [guid]::NewGuid().ToString('N').Substring(0, 8)
        $resultRoot = Join-Path (Join-Path $repoRoot 'build/local-model') $runName
    } else {
        $resultRoot = [System.IO.Path]::GetFullPath($OutputDirectory)
    }
    if (Test-Path -LiteralPath $resultRoot) {
        throw 'OutputDirectory already exists. Choose a new directory; existing reports are never overwritten.'
    }
    $resultParent = Split-Path -Parent $resultRoot
    [System.IO.Directory]::CreateDirectory($resultParent) | Out-Null
    New-Item -ItemType Directory -Path $resultRoot | Out-Null

    # Only these hardware fields are collected. No host, user, process or path data.
    $hardware = [ordered]@{
        schema = 'dbnavi.hardware/v1'
        observed_at_utc = [DateTime]::UtcNow.ToString("yyyy-MM-dd'T'HH:mm:ss.fff'Z'")
        cpu_name = $null
        ram_total_bytes = $null
        ram_free_bytes = $null
        gpus = @()
    }
    try {
        $cpu = Get-CimInstance -ClassName Win32_Processor -Property Name |
               Select-Object -First 1 -ExpandProperty Name
        if (-not [string]::IsNullOrWhiteSpace($cpu)) {
            $cpu = [regex]::Replace($cpu.Trim(), '[\x00-\x1F\x7F]', ' ')
            $hardware.cpu_name = $cpu.Substring(0, [Math]::Min(256, $cpu.Length))
        }
        $memory = Get-CimInstance -ClassName Win32_OperatingSystem -Property TotalVisibleMemorySize, FreePhysicalMemory
        if ($null -ne $memory.TotalVisibleMemorySize -and [long]$memory.TotalVisibleMemorySize -gt 0) {
            $hardware.ram_total_bytes = [long]$memory.TotalVisibleMemorySize * 1024
        }
        if ($null -ne $memory.FreePhysicalMemory -and [long]$memory.FreePhysicalMemory -ge 0) {
            $hardware.ram_free_bytes = [long]$memory.FreePhysicalMemory * 1024
        }
    } catch {
        Write-Warning 'Some CPU/RAM fields are unavailable; unavailable fields remain null.'
    }
    $nvidiaCommand = Get-Command 'nvidia-smi' -CommandType Application -ErrorAction SilentlyContinue |
                     Select-Object -First 1
    if ($null -ne $nvidiaCommand) {
        try {
            $nvidiaExecutable = $nvidiaCommand.Source
            $gpuOutput = & $nvidiaExecutable '--query-gpu=name,driver_version,memory.total,memory.free' '--format=csv,noheader,nounits' 2>$null
            if ($LASTEXITCODE -ne 0) { throw 'GPU metadata unavailable' }
            $gpuRows = @($gpuOutput | ConvertFrom-Csv -Header name, driver_version, memory_total_mib, memory_free_mib |
                         Select-Object -First 8)
            foreach ($gpu in $gpuRows) {
                $totalMiB = 0L
                $freeMiB = 0L
                if (-not [long]::TryParse($gpu.memory_total_mib.Trim(), [ref]$totalMiB) -or
                    -not [long]::TryParse($gpu.memory_free_mib.Trim(), [ref]$freeMiB) -or
                    $totalMiB -le 0 -or $freeMiB -lt 0 -or $freeMiB -gt $totalMiB) {
                    continue
                }
                $gpuName = [regex]::Replace($gpu.name.Trim(), '[\x00-\x1F\x7F]', ' ')
                $driver = [regex]::Replace($gpu.driver_version.Trim(), '[\x00-\x1F\x7F]', ' ')
                if ([string]::IsNullOrWhiteSpace($gpuName) -or [string]::IsNullOrWhiteSpace($driver)) { continue }
                $hardware.gpus += [ordered]@{
                    name = $gpuName.Substring(0, [Math]::Min(128, $gpuName.Length))
                    driver_version = $driver.Substring(0, [Math]::Min(64, $driver.Length))
                    memory_total_mib = $totalMiB
                    memory_free_mib = $freeMiB
                }
            }
        } catch {
            Write-Warning 'NVIDIA metadata could not be collected. Inspect GPU placement manually with ollama ps.'
        }
    } else {
        Write-Warning 'nvidia-smi was not found. GPU metadata will be empty.'
    }
    $hardwarePath = Join-Path $resultRoot 'hardware.json'
    $hardwareBytes = [System.Text.UTF8Encoding]::new($false).GetBytes(($hardware | ConvertTo-Json -Depth 5))
    $hardwareStream = [System.IO.File]::Open($hardwarePath, [System.IO.FileMode]::CreateNew,
                                           [System.IO.FileAccess]::Write, [System.IO.FileShare]::None)
    try {
        $hardwareStream.Write($hardwareBytes, 0, $hardwareBytes.Length)
    } finally {
        $hardwareStream.Dispose()
    }

    Push-Location -LiteralPath $repoRoot
    $locationPushed = $true
    $preflightPath = Join-Path $resultRoot 'preflight.json'
    $preflightArguments = $pythonPrefix + @('-m', 'scripts.ollama_preflight', '--model', $Model,
        '--endpoint', $Endpoint, '--timeout', [string]$TimeoutSeconds,
        '--hardware-file', $hardwarePath, '--output', $preflightPath)
    if ($LoadModel) { $preflightArguments += '--load-model' }
    & $pythonExecutable @preflightArguments
    if ($LASTEXITCODE -ne 0) {
        $taskExitCode = $LASTEXITCODE
        throw 'Preflight failed. Evaluation was not started. Inspect the sanitized report, if one was written.'
    }
    Write-Output ('Preflight evidence: ' + $preflightPath)

    if ($Evaluate) {
        Write-Output 'Evaluating synthetic SQLite cases with explicit metadata transfer and fixture-read consent.'
        $evaluationPath = Join-Path $resultRoot 'evaluation'
        $evaluationArguments = $pythonPrefix + @('-m', 'scripts.evaluate_local_model', '--model', $Model,
            '--endpoint', $Endpoint, '--repeats', [string]$Repeats, '--timeout', [string]$TimeoutSeconds,
            '--max-tokens', [string]$MaxTokens, '--output', $evaluationPath,
            '--allow-metadata-to-model', '--execute-fixture-reads', '--preflight', $preflightPath)
        if ($PSBoundParameters.ContainsKey('ReasoningEffort')) {
            $evaluationArguments += @('--reasoning-effort', $ReasoningEffort)
        }
        if ($PSBoundParameters.ContainsKey('CaseLimit')) {
            $evaluationArguments += @('--case-limit', [string]$CaseLimit)
        }
        & $pythonExecutable @evaluationArguments
        if ($LASTEXITCODE -ne 0) {
            $taskExitCode = $LASTEXITCODE
            throw 'Evaluation could not finish writing evidence. Existing output was retained for inspection.'
        }
        Write-Output ('Evaluation evidence: ' + $evaluationPath)
        Write-Output 'Exit 0 means reports were written. Inspect case outcomes; PostgreSQL and Issue #24 completion remain unverified.'
    } else {
        Write-Output 'Preflight only. Use -Evaluate explicitly to send synthetic metadata and run fixture reads.'
    }
} catch {
    if ($taskExitCode -eq 0) { $taskExitCode = 2 }
    [Console]::Error.WriteLine($_.Exception.Message)
} finally {
    if ($locationPushed) { Pop-Location }
}
exit $taskExitCode
