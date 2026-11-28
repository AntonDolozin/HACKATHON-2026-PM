param(
    [string]$BaseUrl = 'http://localhost:18080',
    [ValidateSet('live', 'mock')][string]$ExpectedMode = 'live'
)
$ErrorActionPreference = 'Stop'
# Creates labelled synthetic QA incidents. Does not reset Redis or change runtime mode.
function Get-Api([string]$Path) { Invoke-RestMethod -Uri "$BaseUrl$Path" -TimeoutSec 75 }
function Post-Api([string]$Path, $Body) {
    $json = $Body | ConvertTo-Json -Depth 60
    Invoke-RestMethod -Uri "$BaseUrl$Path" -Method Post -ContentType 'application/json; charset=utf-8' -Body ([System.Text.Encoding]::UTF8.GetBytes($json)) -TimeoutSec 75
}
function Copy-Json($Value) { $Value | ConvertTo-Json -Depth 60 | ConvertFrom-Json }
function Check([bool]$Condition, [string]$Name) { if (-not $Condition) { throw "FAIL: $Name" }; Write-Output "PASS: $Name" }
$ready = Get-Api '/api/health/ready'
Check ($ready.status -eq 'UP') 'Java, Python and Redis readiness'
Check ($ready.components.python.mode -eq $ExpectedMode) "Expected runtime mode: $ExpectedMode"
$sample = Get-Api '/api/samples/vip-churn'
if ($ExpectedMode -eq 'mock') {
    foreach ($case in @('hidden_cause', 'initial_confirmed', 'insufficient_data')) {
        $inputCase = Copy-Json $sample
        $inputCase.data | Add-Member -NotePropertyName mockCase -NotePropertyValue $case -Force
        $result = Post-Api '/api/predictions' $inputCase
        $expected = @{hidden_cause='root_cause_found';initial_confirmed='initial_hypothesis_confirmed';insufficient_data='insufficient_data'}[$case]
        Check ($result.status -eq $expected -and $result.meta.mode -eq 'mock') "Labelled mock state: $case"
    }
    Write-Output 'Mock fixtures checked. Run again against a live stack for computed and persistence checks.'
    return
}
$create = Copy-Json $sample.data
$create.PSObject.Properties.Remove('incidentId')
$create.PSObject.Properties.Remove('mockCase')
$create.title = 'QA Michaela ' + (Get-Date -Format 'yyyyMMdd-HHmmss') + ': VIP churn'
$incident = Post-Api '/api/incidents' $create
$id = $incident.id
Check ([bool]$id) "Synthetic QA incident saved: $id"
$request = @{data=@{incidentId=$id}}
$stats = Post-Api '/api/statistics' $request
$diagnosis = Post-Api '/api/predictions' $request
Check ($stats.dataQuality.inputCount -eq 15 -and $stats.sources.Count -eq 5 -and $stats.timeline.Count -eq 15 -and $stats.meta.mode -eq 'live') 'Live statistics from 15 records / 5 sources'
Check ($diagnosis.status -eq 'completed' -and $diagnosis.meta.mode -eq 'live' -and $diagnosis.evidenceChain.Count -eq 3) 'Live hidden cause with three linked client chains'
Check ($diagnosis.hypotheses[0].contradictingEvidenceIds -contains 'CR-001') 'Misleading late competitor rate is counter-evidence'
$noisy = Copy-Json $sample
$noisy.data.sources += [PSCustomObject]@{id='qa_noise';records=@([PSCustomObject]@{id='QA-NOISE-1';timestamp='2026-11-09T12:00:00Z';topic='office_refurbishment';text='A meeting room was repainted.'})}
$result = Post-Api '/api/predictions' $noisy
Check ($result.status -eq 'completed' -and $result.evidenceChain.Count -eq 3) 'Unrelated noise preserves the supported chains'
$incomplete = Copy-Json $sample
$incomplete.data.sources = @($incomplete.data.sources | Where-Object { $_.id -ne 'push_log' })
$result = Post-Api '/api/predictions' $incomplete
Check ($result.status -eq 'insufficient_data' -and $null -eq $result.rootCause) 'Missing notification source produces insufficient_data'
$stored = Get-Api "/api/incidents/$id/analysis"
Check ($null -ne $stored.statistics -and $null -ne $stored.diagnosis) 'Both results are stored for the original revision'
$extra = @{id='QA-REVISION-1';source='qa-note';timestamp='2026-11-28T12:00:00Z';observation='Additional context for the revision-invalidation check.'}
$updated = Post-Api "/api/incidents/$id/evidence" $extra
$invalidated = Get-Api "/api/incidents/$id/analysis"
Check ($updated.revision -eq ($incident.revision + 1) -and $invalidated.revision -eq $updated.revision -and $null -eq $invalidated.statistics -and $null -eq $invalidated.diagnosis) 'Evidence change invalidates both stored results'
Write-Output "QA matrix passed. Synthetic incident $id remains available for inspection; no existing data was deleted."
