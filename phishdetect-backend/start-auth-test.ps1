# Start only the isolated auth application. Never starts/recreates Docker services.
$ErrorActionPreference = 'Stop'
$testRoot = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
$testPython = Join-Path $testRoot '.tmp\auth-google-venv\Scripts\python.exe'
$testCompose = [IO.Path]::GetFullPath((Join-Path $testRoot 'compose.auth-test.yaml'))
$testOrigin = 'http://127.0.0.1:18010'

if (-not (Test-Path -LiteralPath $testPython)) { throw 'The isolated auth virtualenv is missing.' }
if (-not (Test-Path -LiteralPath (Join-Path $testRoot 'phishdetect-frontend\dist\index.html'))) {
    throw 'Build the local frontend before starting the auth test app.'
}

foreach ($service in @('postgres', 'redis', 'mailpit')) {
    $containerName = "phishdetect-auth-test-$service-1"
    $inspection = & docker inspect $containerName 2>$null
    if ($LASTEXITCODE -ne 0) { throw "Missing test container: $containerName" }
    $container = @($inspection | ConvertFrom-Json)[0]
    $labels = $container.Config.Labels
    if ($labels.'com.docker.compose.project' -ne 'phishdetect-auth-test' -or
        $labels.'com.docker.compose.service' -ne $service -or
        [IO.Path]::GetFullPath($labels.'com.docker.compose.project.config_files') -ne $testCompose) {
        throw "Unexpected Compose ownership: $containerName"
    }
    if (-not $container.State.Running -or $container.State.Health.Status -ne 'healthy') {
        throw "Test service is not healthy: $containerName. No Docker changes were made."
    }
}

# TCP table snapshots can omit the listener on Windows. Probe the port directly
# before launching so repeating this command cannot spawn a competing server.
$probe = [Net.Sockets.TcpClient]::new()
$portOpen = $false
try { $probe.Connect('127.0.0.1', 18010); $portOpen = $probe.Connected } catch { } finally { $probe.Dispose() }
if ($portOpen) {
    $runners = @(Get-CimInstance Win32_Process | Where-Object {
        $_.Name -eq 'python.exe' -and $_.CommandLine -match 'auth_test_local\.py"?\s+serve'
    })
    if (-not $runners) { throw 'Port 18010 is occupied without a recognized auth runner. Nothing was replaced.' }
    $health = Invoke-RestMethod "$testOrigin/health" -TimeoutSec 5
    $oauth = Invoke-RestMethod "$testOrigin/api/auth/google/status" -TimeoutSec 5
    if ($health.status -ne 'ok') { throw 'The existing test app is not healthy; inspect its logs first.' }
    Write-Output "Auth test already running. OAuth enabled: $($oauth.enabled). No restart performed."
    return
}

$runtimeDir = Join-Path $testRoot '.tmp\auth-test-runtime'
New-Item -ItemType Directory -Path $runtimeDir -Force | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$stdoutPath = Join-Path $runtimeDir "$stamp.stdout.log"
$stderrPath = Join-Path $runtimeDir "$stamp.stderr.log"
$runnerPath = Join-Path $PSScriptRoot 'auth_test_local.py'
$testApp = Start-Process -FilePath $testPython -ArgumentList @('-B', ('"' + $runnerPath + '"'), 'serve') `
    -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -RedirectStandardOutput $stdoutPath `
    -RedirectStandardError $stderrPath -PassThru

$deadline = (Get-Date).AddSeconds(20)
while ((Get-Date) -lt $deadline) {
    if ($testApp.HasExited) { break }
    try {
        $health = Invoke-RestMethod "$testOrigin/health" -TimeoutSec 2
        $oauth = Invoke-RestMethod "$testOrigin/api/auth/google/status" -TimeoutSec 2
        if ($health.status -eq 'ok') {
            Start-Sleep -Milliseconds 300
            if ($testApp.HasExited) { break }
            @{ launcherPid = $testApp.Id; startedAt = (Get-Date).ToString('o'); origin = $testOrigin;
               stdout = $stdoutPath; stderr = $stderrPath } | ConvertTo-Json | Set-Content `
                -LiteralPath (Join-Path $runtimeDir 'latest.json') -Encoding UTF8
            Write-Output "Auth test ready: $testOrigin. OAuth enabled: $($oauth.enabled)."
            Write-Output 'Background app started. Docker, database schema and credentials were not changed.'
            return
        }
    } catch { }
    if ($testApp.HasExited) { break }
    Start-Sleep -Milliseconds 400
}
throw 'Auth test did not become healthy. Inspect the private .tmp/auth-test-runtime logs without sharing secrets.'
