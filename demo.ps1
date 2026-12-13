param(
    [string]$FilePath = "week7_demo.bin",
    [int]$Window = 32,
    [int]$Loss = 0,
    [int]$DelayMs = 0,
    [int]$OutageSeconds = 0,
    [int]$OutageLengthSeconds = 5,
    [int]$ChunkSize = 1024,
    [string]$OutputDir = "demo_received"
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if ($Window -lt 1 -or $Window -gt 256) {
    throw "Window must be from 1 to 256."
}
if ($Loss -lt 0 -or $Loss -gt 100) {
    throw "Loss must be from 0 to 100 percent."
}
if ($DelayMs -lt 0) {
    throw "DelayMs cannot be negative."
}

$python = $null
foreach ($candidate in @("py", "python")) {
    if (Get-Command $candidate -ErrorAction SilentlyContinue) {
        $python = $candidate
        break
    }
}
if (-not $python) {
    throw "Python 3.10 or newer was not found on PATH."
}

if (-not (Test-Path $FilePath)) {
    & $python -c "from pathlib import Path; import random; random.seed(347); p=Path(r'$FilePath'); p.write_bytes(random.randbytes(1048576))"
    if ($LASTEXITCODE -ne 0) {
        throw "Could not create the demo file."
    }
}

$source = (Resolve-Path $FilePath).Path
$sourceName = [IO.Path]::GetFileName($source)
if ([IO.Path]::IsPathRooted($OutputDir)) {
    $received = [IO.Path]::GetFullPath($OutputDir)
}
else {
    $received = Join-Path $PSScriptRoot $OutputDir
}
$receivedFile = Join-Path $received $sourceName
New-Item -ItemType Directory -Force -Path $received | Out-Null
$eventLog = Join-Path $received "client_events.csv"

$server = $null
$proxy = $null

try {
    Write-Host "Starting server on 127.0.0.1:5005..."
    $serverArgs = "-m rft.server --host 127.0.0.1 --port 5005 --outdir `"$received`""
    $server = Start-Process -FilePath $python -ArgumentList $serverArgs -PassThru -NoNewWindow
    Start-Sleep -Milliseconds 500

    $clientPort = 5005
    if ($Loss -gt 0 -or $DelayMs -gt 0 -or $OutageSeconds -gt 0) {
        $proxyArgs = "-m testbed.impair_proxy --listen 127.0.0.1:5006 --target 127.0.0.1:5005 --loss $Loss --delay $DelayMs --seed 347"
        if ($OutageSeconds -gt 0) {
            $proxyArgs += " --outage $OutageSeconds,$OutageLengthSeconds"
        }
        Write-Host "Starting impairment proxy on 127.0.0.1:5006..."
        $proxy = Start-Process -FilePath $python -ArgumentList $proxyArgs -PassThru -NoNewWindow
        Start-Sleep -Milliseconds 500
        $clientPort = 5006
    }

    Write-Host "Sending $sourceName with window $Window..."
    & $python -m rft.client $source --host 127.0.0.1 --port $clientPort --window $Window --chunk-size $ChunkSize --log $eventLog
    if ($LASTEXITCODE -ne 0) {
        throw "Demo transfer failed."
    }

    $sourceHash = (Get-FileHash -Algorithm SHA256 $source).Hash
    $receivedHash = (Get-FileHash -Algorithm SHA256 $receivedFile).Hash

    Write-Host ""
    Write-Host "Source hash:   $sourceHash"
    Write-Host "Received hash: $receivedHash"
    if ($sourceHash -ne $receivedHash) {
        throw "SHA-256 verification failed."
    }
    Write-Host "Demo verification: OK"
}
finally {
    if ($proxy -and -not $proxy.HasExited) {
        $proxy.Kill()
        $proxy.WaitForExit()
    }
    if ($server -and -not $server.HasExited) {
        $server.Kill()
        $server.WaitForExit()
    }
}
