# Stop on a failed native command so a stale model cannot drive a new report.
$ErrorActionPreference = 'Stop'

function Invoke-PipelineDocker {
    & docker @args
    if ($LASTEXITCODE -ne 0) {
        throw "Docker step failed with exit code $LASTEXITCODE. Do not use previous reports."
    }
}

Push-Location (Join-Path $PSScriptRoot '..')
try {
    Invoke-PipelineDocker compose up -d
    $ready = $false
    for ($i = 0; $i -lt 45; $i++) {
        & docker compose exec -T db pg_isready -U seo -d seodb
        if ($LASTEXITCODE -eq 0) {
            $ready = $true
            break
        }
        Start-Sleep -Seconds 1
    }
    if (-not $ready) { throw 'PostgreSQL did not become ready.' }
    Invoke-PipelineDocker compose exec -T db psql -X -v ON_ERROR_STOP=1 -U seo -d seodb -f /sql/run-daily.sql
    Invoke-PipelineDocker compose exec -T ml python /app/ml/train-model.py
    Invoke-PipelineDocker compose exec -T ml python /app/ml/explain-model.py
    Invoke-PipelineDocker compose exec -T ml python /app/ml/decision-engine.py
    Write-Host "===== SEO Growth System | DAILY RUN DONE ====="
}
finally {
    Pop-Location
}
