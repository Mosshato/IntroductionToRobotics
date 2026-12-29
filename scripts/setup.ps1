# Creates .venv with the pinned libraries and downloads the models.
# Usage: powershell -ExecutionPolicy Bypass -File scripts\setup.ps1
# Safe to run again. Installs nothing outside this folder.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'  # downloads are very slow with it on
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
$models = Join-Path $root 'models'

if (-not (Test-Path $python)) {
    Write-Host 'Creating .venv with Python 3.12...'
    & py -3.12 -m venv (Join-Path $root '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.12 is required: https://www.python.org/downloads/' }
}

Write-Host 'Installing the pinned libraries...'
& $python -m pip install --disable-pip-version-check --quiet -r (Join-Path $root 'requirements.txt')
if ($LASTEXITCODE -ne 0) { throw 'Installing the libraries failed.' }
& $python -m pip install --disable-pip-version-check --quiet --no-deps -e $root
if ($LASTEXITCODE -ne 0) { throw 'Installing the project failed.' }

function Get-Model($Url, $Name, $Sha256) {
    $path = Join-Path $models $Name
    if (-not (Test-Path $path)) {
        Write-Host "Downloading $Name..."
        Invoke-WebRequest -Uri $Url -OutFile "$path.part" -UseBasicParsing
        Move-Item "$path.part" $path
    }
    if ((Get-FileHash $path -Algorithm SHA256).Hash -ne $Sha256) {
        throw "$path has an unexpected checksum. Delete it and run this script again."
    }
}

New-Item -ItemType Directory -Force $models | Out-Null
Get-Model 'https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/1/pose_landmarker_full.task' `
    'pose_landmarker_full.task' '5134a3aad27a58b93da0088d431f366da362b44e3ccfbe3462b3827a839011b1'
Get-Model 'https://storage.googleapis.com/mediapipe-assets/pose.jpg' `
    'pose_test.jpg' 'c8a830ed683c0276d713dd5aeda28f415f10cd6291972084a40d0d8b934ed62b'
$vosk = 'vosk-model-small-en-us-0.15'
Get-Model "https://alphacephei.com/vosk/models/$vosk.zip" "$vosk.zip" '30f26242c4eb449f948e42cb302dd7a686cb29a3423a8367f99ff41780942498'
if (-not (Test-Path (Join-Path $models $vosk))) {
    Expand-Archive (Join-Path $models "$vosk.zip") -DestinationPath $models
}

Write-Host 'Done. Next: .venv\Scripts\python scripts\check_env.py'
