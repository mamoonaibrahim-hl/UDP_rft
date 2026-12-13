param(
    [switch]$SkipFullTests,
    [switch]$SkipNetworkDemo,
    [switch]$SkipFinalImpairmentDemo
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$pythonCommand = Get-Command py -ErrorAction SilentlyContinue
if (-not $pythonCommand) {
    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
}
if (-not $pythonCommand) {
    throw "Python 3.10 or newer was not found on PATH."
}
$script:Python = $pythonCommand.Source

$runRoot = Join-Path $env:TEMP ("udp_rft_all_weeks_" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $runRoot | Out-Null
$script:RunRoot = $runRoot
$script:EchoProcess = $null
$script:ProxyProcess = $null

function Write-Stage {
    param([string]$Title, [string]$Description)
    Write-Host ""
    Write-Host ("=" * 76) -ForegroundColor Cyan
    Write-Host $Title -ForegroundColor Cyan
    Write-Host $Description
    Write-Host ("=" * 76) -ForegroundColor Cyan
}

function Invoke-PythonChecked {
    param([string]$Title, [string[]]$Arguments)
    Write-Host "`n>>> $Title" -ForegroundColor Yellow
    & $script:Python @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Title failed with exit code $LASTEXITCODE."
    }
}

function Stop-DemoProcess {
    param([System.Diagnostics.Process]$Process)
    if ($Process -and -not $Process.HasExited) {
        Stop-Process -Id $Process.Id -Force
        $Process.WaitForExit()
    }
}

function Assert-UdpPortAvailable {
    param([int]$Port)
    $socket = New-Object System.Net.Sockets.UdpClient
    try {
        $endpoint = New-Object System.Net.IPEndPoint(
            [System.Net.IPAddress]::Loopback,
            $Port
        )
        $socket.Client.Bind($endpoint)
    }
    catch {
        throw "UDP port $Port is already in use; stop its process and rerun the demo."
    }
    finally {
        $socket.Dispose()
    }
}

function Start-BackgroundPython {
    param(
        [string[]]$Arguments,
        [string]$Name
    )
    $stdout = Join-Path $script:RunRoot "$Name.stdout.log"
    $stderr = Join-Path $script:RunRoot "$Name.stderr.log"
    return Start-Process -FilePath $script:Python `
        -ArgumentList $Arguments `
        -WorkingDirectory $PSScriptRoot `
        -RedirectStandardOutput $stdout `
        -RedirectStandardError $stderr `
        -PassThru -WindowStyle Hidden
}

function New-DemoFile {
    param([string]$Path, [int]$Size)
    $code = "import random,sys; from pathlib import Path; Path(sys.argv[1]).write_bytes(random.Random(347).randbytes($Size))"
    Invoke-PythonChecked "Create deterministic $Size-byte demo file" @("-c", $code, $Path)
}

try {
    $weekOneMiB = Join-Path $runRoot "week2_direct.bin"
    $weekSevenMiB = Join-Path $runRoot "week7_loss.bin"
    $weekSevenOutage = Join-Path $runRoot "week7_outage.bin"
    New-DemoFile $weekOneMiB 1048576
    New-DemoFile $weekSevenMiB 1048576
    New-DemoFile $weekSevenOutage 10485760

    Write-Stage "WEEK 0 - SCOPE AND DESIGN" "agreed scope and the protocol specification."
    Write-Host "16-byte header, UDP-only transport,"
    Write-Host "stop-and-wait, Go-Back-N, integrity checking, concurrent sessions and evaluation plan."
    Write-Host "Planned Linux tc/netem feasibility is not claimed: this project uses the Windows proxy."

    Write-Stage "WEEK 1 - PACKET CODEC AND TEST BED" "Run packet tests, then send probe datagrams through delay/loss emulation."
    Invoke-PythonChecked "Packet codec tests" @("-m", "pytest", "tests\test_packet.py", "-q")

    if (-not $SkipNetworkDemo) {
        Assert-UdpPortAvailable 5005
        Assert-UdpPortAvailable 5006
        try {
            $script:EchoProcess = Start-BackgroundPython `
                @("testbed\echo_server.py", "--host", "127.0.0.1", "--port", "5005") `
                "week1_echo"
            Start-Sleep -Milliseconds 700
            if ($script:EchoProcess.HasExited) {
                throw "Week 1 echo server exited early. See $runRoot\week1_echo.stderr.log"
            }

            $script:ProxyProcess = Start-BackgroundPython `
                @("testbed\impair_proxy.py", "--listen", "127.0.0.1:5006",
                  "--target", "127.0.0.1:5005", "--delay", "10",
                  "--loss", "5", "--seed", "347") `
                "week1_proxy"
            Start-Sleep -Milliseconds 700
            if ($script:ProxyProcess.HasExited) {
                throw "Week 1 proxy exited early. See $runRoot\week1_proxy.stderr.log"
            }
            Invoke-PythonChecked "UDP probe through the impairment proxy" `
                @("testbed\probe.py", "--host", "127.0.0.1", "--port", "5006",
                  "--count", "100", "--interval", "0.01")
        }
        finally {
            Stop-DemoProcess $script:ProxyProcess
            Stop-DemoProcess $script:EchoProcess
            $script:ProxyProcess = $null
            $script:EchoProcess = $null
        }
    }
    else {
        Write-Host "Skipped Week 1 live network probe by request."
    }

    Write-Stage "WEEK 2 - HANDSHAKE, RECEIVER AND HASH VERIFICATION" "Perform a real 1 MiB direct transfer."
    & (Join-Path $PSScriptRoot "demo.ps1") `
        -FilePath $weekOneMiB `
        -Window 1 `
        -OutputDir (Join-Path $runRoot "week2_received")
    if ($LASTEXITCODE -ne 0) {
        throw "Week 2 direct transfer failed."
    }

    Write-Stage "WEEK 3 - RECEIVER RELIABILITY AND CONCURRENCY" "Exercise duplicate, ordering, corruption and concurrent-client cases."
    Invoke-PythonChecked "Focused F7-F12 receiver tests" `
        @("-m", "pytest", "tests\test_receiver.py", "tests\test_week3_f7_f12.py",
          "-k", "duplicate or out_of_order or reordered or corrupt or two_clients",
          "-q")

    Write-Stage "WEEK 4 - EXPERIMENT RUNNER AND S1-S3" "Run a short S1 smoke campaign; retain the full historical measurements."
    Invoke-PythonChecked "S1 runner plan" `
        @("experiments\run_experiments.py", "--scenario", "s1", "--dry-run")
    Invoke-PythonChecked "Reduced S1 smoke campaign" `
        @("experiments\run_experiments.py", "--scenario", "s1", "--quick",
          "--reps", "1", "--out", (Join-Path $runRoot "week4_s1_smoke.csv"))
    Write-Host "Historical S1-S3 evidence: results\s1.csv, results\s2.csv, results\s3.csv"
    Write-Host "The smoke campaign is a demonstration only; it does not replace the reported repetitions."

    Write-Stage "WEEK 5 - WINDOW SWEEP, RECOVERY AND E1 SELECTIVE RETRANSMISSION" "Run E1 tests and inspect retained S4-S7 results."
    Invoke-PythonChecked "Selective retransmission tests" `
        @("-m", "pytest", "tests\test_selective.py", "-q")
    Write-Host "S4 window sweep: results\s4.csv"
    Write-Host "S5 outage/server failure: results\s5a.csv and results\s5b.csv"
    Write-Host "S6 impairments and S7 concurrency: results\s6.csv and results\s7.csv"

    Write-Stage "WEEK 6 - FULL VALIDATION AND FINAL GRAPHS" "Run the suite and regenerate G1-G7/T1 from the checked-in measurements."
    if (-not $SkipFullTests) {
        Invoke-PythonChecked "Full automated test suite" @("-m", "pytest", "-q")
    }
    else {
        Write-Host "Skipped the full test suite by request."
    }
    Invoke-PythonChecked "Generate validated graphs and summaries" `
        @("experiments\plot.py", "--out", (Join-Path $runRoot "week6_plots"))

    Write-Stage "WEEK 7 - FINAL LIVE DEMONSTRATIONS" "Show successful transfer, loss recovery and a 5-second outage."
    if (-not $SkipFinalImpairmentDemo) {
        & (Join-Path $PSScriptRoot "demo.ps1") `
            -FilePath $weekSevenMiB `
            -Window 32 `
            -Loss 5 `
            -DelayMs 10 `
            -OutputDir (Join-Path $runRoot "week7_loss_received")
        if ($LASTEXITCODE -ne 0) {
            throw "Week 7 loss-recovery demonstration failed."
        }

        & (Join-Path $PSScriptRoot "demo.ps1") `
            -FilePath $weekSevenOutage `
            -Window 128 `
            -DelayMs 50 `
            -OutageSeconds 1 `
            -OutageLengthSeconds 5 `
            -OutputDir (Join-Path $runRoot "week7_outage_received")
        if ($LASTEXITCODE -ne 0) {
            throw "Week 7 outage-recovery demonstration failed."
        }
    }
    else {
        Write-Host "Skipped Week 7 impairment demonstrations by request."
    }
    Write-Host "Optional E2 adaptive timeout remains unimplemented; no E2 result is claimed."

    Write-Stage "WEEK 8 - BUFFER AND FINAL SUBMISSION" "Week 8 is reserved for instructor feedback and final fixes."


    Write-Host "`nAll requested demo stages finished." -ForegroundColor Green
    Write-Host "Temporary demo files, event logs and generated plots: $runRoot"
}
finally {
    Stop-DemoProcess $script:ProxyProcess
    Stop-DemoProcess $script:EchoProcess
}
