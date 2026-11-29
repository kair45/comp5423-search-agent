param([Parameter(ValueFromRemainingArguments=$true)][string[]]$Arguments)
$ErrorActionPreference='Stop'
$root=Split-Path $PSScriptRoot
$exe=Join-Path $root '.venv/gpu/Scripts/python.exe'
if (!(Test-Path -LiteralPath $exe)) { $exe=Join-Path $root '.venv/Scripts/python.exe' }
if (!(Test-Path -LiteralPath $exe)) { $exe=(Get-Command python).Source }
# FAISS and PyTorch can load different OpenMP runtimes on Windows.
$env:KMP_DUPLICATE_LIB_OK='TRUE'
$env:PYTHONUTF8='1'
if ($Arguments.Count -and $Arguments[0] -eq 'ui') {
    $uiArgs=@('run',(Join-Path $PSScriptRoot 'app.py'),'--server.address','127.0.0.1','--browser.gatherUsageStats','false')
    if ($Arguments.Count -gt 1) { $uiArgs += $Arguments[1..($Arguments.Count-1)] }
    & $exe -m streamlit @uiArgs
} else {
    & $exe (Join-Path $PSScriptRoot 'main.py') @Arguments
}
exit $LASTEXITCODE
