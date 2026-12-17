$ErrorActionPreference = 'Stop'
$previousQt = $env:QT_QPA_PLATFORM
$previousOutput = $env:EDITORPDF_REVIEW_OUTPUT
Push-Location $PSScriptRoot
try {
    Set-Location Proyecto
    $env:QT_QPA_PLATFORM = 'offscreen'
    $out = New-Item -ItemType Directory -Path ("build/review/" + [guid]::NewGuid().ToString('N'))
    $env:EDITORPDF_REVIEW_OUTPUT = $out.FullName
    Write-Output ("Evidencia Qt: " + $out.FullName)
    & ./.venv/Scripts/python.exe -m pytest -q -rs
    if ($LASTEXITCODE -ne 0) { throw "Falló la revisión ($LASTEXITCODE)." }
} finally {
    $env:QT_QPA_PLATFORM = $previousQt
    $env:EDITORPDF_REVIEW_OUTPUT = $previousOutput
    Pop-Location
}
