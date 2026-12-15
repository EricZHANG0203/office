# Thin wrapper for the portable office runtime & modelsData setup script.
$script = Join-Path $PSScriptRoot '..\.agents\skills\office-doc-processor\scripts\setup_office_runtime.ps1'
& $script @args
exit $LASTEXITCODE
