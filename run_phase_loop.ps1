# run_phase_loop.ps1 - thin wrapper around run_phase_loop.py (passes all arguments through).
# Examples:
#   .\run_phase_loop.ps1 --dry-run
#   .\run_phase_loop.ps1 --check-balance
#   .\run_phase_loop.ps1 --max-deepseek-usd 2.00
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $here
$py = Get-Command python -ErrorAction SilentlyContinue
if (-not $py) { $py = Get-Command py -ErrorAction SilentlyContinue }
if (-not $py) { Write-Error 'Python not found on PATH.'; exit 1 }
& $py.Source (Join-Path $here 'run_phase_loop.py') @args
exit $LASTEXITCODE
