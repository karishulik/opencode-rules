# -*- generic PowerShell parse check -*-
<#
.SYNOPSIS
  Syntax check of a .ps1 file via PSParser tokenize (no execution).
.PARAMETER Path
  Path to the .ps1 file to check.
.EXAMPLE
  powershell -NoProfile -File ps-parse-check.ps1 C:\proj\run-tests.ps1
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$Path
)

if (-not (Test-Path $Path)) {
    Write-Host "NOT FOUND: $Path"
    exit 2
}
$errors = $null
$tokens = [System.Management.Automation.PSParser]::Tokenize(
    [System.IO.File]::ReadAllText($Path),
    [ref]$errors
)
if ($errors.Count -eq 0) {
    Write-Host "OK: no parse errors, tokens=$($tokens.Count)"
    exit 0
}
foreach ($e in $errors) {
    Write-Host "ERROR line $($e.Token.StartLine): $($e.Message)"
}
exit 1
