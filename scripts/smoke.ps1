param([string]$BaseUrl = 'http://localhost:18080')
$ErrorActionPreference = 'Stop'
$sample = Join-Path $PSScriptRoot '../contracts/examples/request-vip-churn.json'
$request = Get-Content -LiteralPath $sample -Raw -Encoding UTF8 | ConvertFrom-Json
$health = Invoke-RestMethod "$BaseUrl/api/health" -TimeoutSec 10
if ($health.status -ne 'ok') { throw 'Java health check failed' }
$statistics = Invoke-RestMethod "$BaseUrl/api/statistics" -Method Post -ContentType 'application/json' -Body ($request | ConvertTo-Json -Depth 30) -TimeoutSec 75
if ($statistics.meta.mode -ne 'mock' -or $statistics.sources.Count -ne 5) { throw 'Unexpected statistics result; this check expects mock mode' }
foreach ($case in @('hidden_cause', 'initial_confirmed', 'insufficient_data')) {
    $request.data | Add-Member -NotePropertyName mockCase -NotePropertyValue $case -Force
    $diagnosis = Invoke-RestMethod "$BaseUrl/api/predictions" -Method Post -ContentType 'application/json' -Body ($request | ConvertTo-Json -Depth 30) -TimeoutSec 75
    $expected = @{hidden_cause='root_cause_found'; initial_confirmed='initial_hypothesis_confirmed'; insufficient_data='insufficient_data'}[$case]
    if ($diagnosis.status -ne $expected -or $diagnosis.meta.mode -ne 'mock') { throw "Unexpected diagnosis for $case" }
    Write-Output "$case -> $($diagnosis.status) (demo)"
}
Write-Output 'Java -> Python demo checks passed.'
