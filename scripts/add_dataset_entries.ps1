
# Helper script to merge new entries into existing dataset JSON files
param([string]$File, [string]$NewData)

$existing = Get-Content $File | ConvertFrom-Json
$new = $NewData | ConvertFrom-Json
$combined = @($existing) + @($new)
$combined | ConvertTo-Json -Depth 3 | Set-Content $File -Encoding UTF8
Write-Host "Updated $File - now has $($combined.Count) entries"
