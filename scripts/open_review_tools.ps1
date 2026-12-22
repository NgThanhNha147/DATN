$ErrorActionPreference = 'Stop'

$projectRoot = Resolve-Path (Join-Path $PSScriptRoot '..')
$pythonw = Join-Path $projectRoot '.venv\Scripts\pythonw.exe'
$python = Join-Path $projectRoot '.venv\Scripts\python.exe'
$dataset = Join-Path $projectRoot 'data\labels\night_cctv_v1'
$queue = Join-Path $dataset 'annotations\review_queue.json'
$gcpTemplate = Join-Path $projectRoot 'data\calibrations\demo_cadp_vivu_tbone_gcp_template.json'
$gcpImage = Join-Path $projectRoot 'data\streams\demo_cadp_vivu_tbone_thumb.jpg'

foreach ($path in @($pythonw, $python, $dataset, $queue, $gcpTemplate, $gcpImage)) {
    if (-not (Test-Path -LiteralPath $path)) {
        throw "Missing review tool path: $path"
    }
}

Start-Process -FilePath $pythonw `
    -ArgumentList 'scripts/annotate_night_cctv.py', '--queue', $queue `
    -WorkingDirectory $projectRoot

Start-Process -FilePath $pythonw `
    -ArgumentList 'scripts/collect_gcp.py', $gcpTemplate, $gcpImage `
    -WorkingDirectory $projectRoot

Write-Output 'Opened annotation GUI and GCP picker.'
