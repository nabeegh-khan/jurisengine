# Hosted reload (DESIGN 5.12 "Hosted reload", #177). Windows PowerShell 5.1.
#
# Loads data\corpus and data\seed into a NEW, EMPTY database named by $env:JRAG_DATABASE_URL (the
# owner connection string), runs the database integrity checks, applies db\app_role.sql in one
# transaction, then asks the public page every prepared entry and compares each answer, and the
# page's list itself, with this checkout's data\demo\prepared.json. The loader refuses a database
# that already holds instruments, so nothing already loaded is ever changed. The connection string
# is never printed.
#
# Create the new database as a new project (its own cluster). In the live database's cluster the
# jrag_app role and its password already exist: do not change that password, or the live page loses
# its login until the redeploy.
#
# Run from any folder, in one PowerShell window, without piping or redirecting the script's output:
#   $env:JRAG_DATABASE_URL="<owner connection string of the new database>"
#   & "C:\path\to\checkout\scripts\reload_hosted.ps1" -Python "C:\path\to\.venv\Scripts\python.exe"
#   Remove-Item Env:JRAG_DATABASE_URL
#
# The script runs its own checkout's code and data (it sets PYTHONPATH to its src folder), so any
# venv with the project's dependencies will do. It leaves the window in the checkout folder with
# that PYTHONPATH set; close the window afterwards, or Remove-Item Env:PYTHONPATH.
#
# If step 2 cannot read the database, or step 3 fails, the data is already loaded: fix the cause,
# then rerun with -SkipLoad (steps 2 to 4; the role script can be run again safely). If a check in
# step 2 FAILS, the loaded data is wrong: do not use this database; load into another new one.
#
# The page answers from the database its host variable names. Until that variable points at the
# new database (with the jrag_app password set there) and the page is redeployed, the page check
# shows the OLD database's answers. Afterwards, rerun only the page check:
#   & "C:\path\to\checkout\scripts\reload_hosted.ps1" -Python "C:\path\to\.venv\Scripts\python.exe" -CheckOnly

param(
    [string]$Python = (Join-Path $PSScriptRoot "..\.venv\Scripts\python.exe"),
    [string]$Url = "https://jurisengine-demo.vercel.app",
    [int]$Timeout = 60,
    [switch]$CheckOnly,
    [switch]$SkipLoad
)

$Python = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Python)
$ErrorActionPreference = "Continue"
$root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
Set-Location $root
$env:PYTHONPATH = Join-Path $root "src"
if (-not (Test-Path -LiteralPath $Python -PathType Leaf) -or $Python -notlike "*.exe") { Write-Host "Python not found: $Python (pass -Python with the path of python.exe)"; exit 2 }
$python = $Python

if (-not $CheckOnly) {
    if ([string]::IsNullOrEmpty($env:JRAG_DATABASE_URL)) { Write-Host "Set JRAG_DATABASE_URL to the new database's owner connection string first."; exit 2 }

    if (-not $SkipLoad) {
        Write-Host "Step 1 of 4: load the corpus and seed into the new database"
        $global:LASTEXITCODE = $null
        & $python -m jurisengine.load --fixtures data\corpus --seed data\seed
        if ($LASTEXITCODE -ne 0) { Write-Host "Step 1 failed (exit $(if ($null -eq $LASTEXITCODE) { 'none: did not start' } else { $LASTEXITCODE })). Stopped. If a rerun says the database already holds instruments, the data did load: rerun with -SkipLoad."; exit 1 }
    }

    Write-Host "Step 2 of 4: integrity checks on the loaded database"
    $global:LASTEXITCODE = $null
    & $python -m jurisengine.checks --database --locales locales --as-of 2026-11-12
    if ($LASTEXITCODE -eq 1) { Write-Host "Step 2: a check FAILED on the loaded data (FAIL lines above). Do not point the host at this database; fix the data, then load into another new, empty database. If there are no FAIL lines above (a Python traceback instead), the checks crashed: fix the cause, then rerun with -SkipLoad. Stopped."; exit 1 }
    if ($LASTEXITCODE -ne 0) { Write-Host "Step 2 failed (exit $(if ($null -eq $LASTEXITCODE) { 'none: did not start' } else { $LASTEXITCODE })): the checks could not read the database. If step 1 completed, the data is loaded: fix the cause, then rerun with -SkipLoad. Stopped before the app role."; exit 1 }

    Write-Host "Step 3 of 4: app role script (db\app_role.sql, one transaction)"
    $global:LASTEXITCODE = $null
    & $python -c "from pathlib import Path; from jurisengine.dbconnect import connect; c = connect(); c.execute(Path('db/app_role.sql').read_text(encoding='utf-8')); c.commit(); print('app role script: done')"
    if ($LASTEXITCODE -ne 0) { Write-Host "Step 3 failed (exit $(if ($null -eq $LASTEXITCODE) { 'none: did not start' } else { $LASTEXITCODE })); the role script rolled back. If step 1 completed, the data is loaded: fix the cause, then rerun with -SkipLoad. Stopped."; exit 1 }
}

Write-Host "Step 4 of 4: ask the public page every prepared entry ($Url)"
$global:LASTEXITCODE = $null
& $python scripts\deploy\check_prepared.py $Url --timeout $Timeout
if ($LASTEXITCODE -ne 0) { Write-Host "Step 4 failed (exit $(if ($null -eq $LASTEXITCODE) { 'none: did not start' } else { $LASTEXITCODE })): the page did not answer, its prepared list differs, or an entry did not match (lines above). If the host still reads the old database this is expected: set the jrag_app password in the new database, point the host's JRAG_DATABASE_URL at it, redeploy, then rerun with -CheckOnly."; exit 1 }
Write-Host "Done: every prepared entry matches on $Url"
