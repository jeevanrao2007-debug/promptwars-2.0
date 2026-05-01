$coverageFile = Join-Path $env:TEMP "matdata_sahayak.coverage"
$env:COVERAGE_FILE = $coverageFile

python -m pytest @Args
exit $LASTEXITCODE
