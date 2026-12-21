param(
    [string]$OutDir = "F:\Lập trình\Dashboard-Watersilk\_public_site"
)
$root = "F:\Lập trình\Dashboard-Watersilk"
if (Test-Path $OutDir) {
    Remove-Item -Path $OutDir -Recurse -Force
}
New-Item -ItemType Directory -Path (Join-Path $OutDir "data") -Force | Out-Null
Copy-Item -Path (Join-Path $root "index.html") -Destination (Join-Path $OutDir "index.html") -Force
Get-ChildItem -Path (Join-Path $root "data") -Filter "*.json" -File | ForEach-Object {
    if (-not $_.Name.StartsWith(".")) {
        Copy-Item -Path $_.FullName -Destination (Join-Path $OutDir "data\$($_.Name)") -Force
    }
}
Write-Host "Exported read-only dashboard to $OutDir"
