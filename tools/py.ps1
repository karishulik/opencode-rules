# UTF-8 launcher for Python on Windows (PowerShell 5.1).
#
# Why: on Windows the console code page is usually cp866/cp1251, so any
# Cyrillic printed by a Python script (or echoed by PowerShell) comes out as
# mojibake, and scripts that read/write files with the default locale codec
# corrupt Russian text. This wrapper forces UTF-8 everywhere.
#
# Usage:
#   powershell -NoProfile -File C:\Users\kchip\.config\opencode\tools\py.ps1 <script.py> [args...]
#
# Rules for the scripts themselves (see AGENTS.md):
#   - always open() files with encoding='utf-8' (no BOM);
#   - never pass Cyrillic through `python -c "..."` inline, use a script file.

$ErrorActionPreference = 'Stop'

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
[Console]::InputEncoding  = [System.Text.Encoding]::UTF8
$OutputEncoding           = [System.Text.Encoding]::UTF8
$env:PYTHONUTF8           = '1'
$env:PYTHONIOENCODING     = 'utf-8'

$exe = (Get-Command python3 -ErrorAction SilentlyContinue).Source
if (-not $exe) { $exe = (Get-Command python -ErrorAction SilentlyContinue).Source }
if (-not $exe) { Write-Error 'python not found on PATH'; exit 127 }

& $exe @args
exit $LASTEXITCODE
