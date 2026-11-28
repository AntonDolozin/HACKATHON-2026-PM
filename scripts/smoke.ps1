param([string]$BaseUrl = 'http://localhost:18080')
$ErrorActionPreference = 'Stop'
$sample = Join-Path $PSScriptRoot '../contracts/examples/request-vip-churn.json'
$request = Get-Content -LiteralPath $sample -Raw -Encoding UTF8 | ConvertFrom-Json
$ready = Invoke-RestMethod "$BaseUrl/api/health/ready" -TimeoutSec 10
if ($ready.status -ne 'UP') { throw 'Services are not ready' }
$statistics = Invoke-RestMethod "$BaseUrl/api/statistics" -Method Post -ContentType 'application/json' -Body ($request | ConvertTo-Json -Depth 30) -TimeoutSec 75
if ($statistics.sources.Count -ne 5 -or $statistics.dataQuality.inputCount -ne 15) { throw 'Unexpected source or record counts' }
if ($ready.components.python.mode -eq 'mock') {
    foreach ($case in @('hidden_cause', 'initial_confirmed', 'insufficient_data')) {
        $request.data | Add-Member -NotePropertyName mockCase -NotePropertyValue $case -Force
        $diagnosis = Invoke-RestMethod "$BaseUrl/api/predictions" -Method Post -ContentType 'application/json' -Body ($request | ConvertTo-Json -Depth 30) -TimeoutSec 75
        $expected = @{hidden_cause='root_cause_found'; initial_confirmed='initial_hypothesis_confirmed'; insufficient_data='insufficient_data'}[$case]
        if ($diagnosis.status -ne $expected -or $diagnosis.meta.mode -ne 'mock') { throw "Unexpected diagnosis for $case" }
        Write-Output "$case -> $($diagnosis.status) (demo)"
    }
} else {
    $diagnosis = Invoke-RestMethod "$BaseUrl/api/predictions" -Method Post -ContentType 'application/json' -Body ($request | ConvertTo-Json -Depth 30) -TimeoutSec 75
    if ($diagnosis.status -ne 'completed' -or $diagnosis.meta.mode -ne 'live' -or $diagnosis.evidenceChain.Count -ne 3) { throw 'Expected three computed finance chains' }
    Write-Output 'VIP churn -> completed (computed, 3 linked clients)'
    $request.data.sources = @($request.data.sources | Where-Object { $_.id -ne 'push_log' })
    $diagnosis = Invoke-RestMethod "$BaseUrl/api/predictions" -Method Post -ContentType 'application/json' -Body ($request | ConvertTo-Json -Depth 30) -TimeoutSec 75
    if ($diagnosis.status -ne 'insufficient_data' -or $null -ne $diagnosis.rootCause) { throw 'Missing notification evidence must change the diagnosis' }
    Write-Output 'Without notification evidence -> insufficient_data'
}
Write-Output 'Java -> Python checks passed.'
