param(
    [ValidateSet("arm64", "x64")]
    [string]$Architecture
)

$ErrorActionPreference = "Stop"
$Root = (Resolve-Path -LiteralPath $PSScriptRoot).Path
Set-Location $Root
$VenvPython = Join-Path $Root ".venv\Scripts\python.exe"
if (Test-Path -LiteralPath $VenvPython -PathType Leaf) {
    $Python = $VenvPython
} else {
    $Python = "python"
}

if (-not $Architecture) {
    if ($env:SNAPCOMPLETE_BUILD_ARCH) {
        $Architecture = $env:SNAPCOMPLETE_BUILD_ARCH.ToLowerInvariant()
    } else {
        $Machine = (& $Python -c "import platform; print(platform.machine().lower())").Trim()
        if ($LASTEXITCODE -ne 0) { throw "Could not detect the Python host architecture." }
        if ($Machine -in @("arm64", "aarch64")) { $Architecture = "arm64" }
        else { $Architecture = "x64" }
    }
}
if ($Architecture -notin @("arm64", "x64")) {
    throw "Unsupported build architecture '$Architecture'. Use arm64 or x64."
}

$Name = "snapcomplete-windows-$Architecture"
$DataFiles = @(
    "data\en.txt",
    "data\ru.txt",
    "data\uz.txt",
    "data\words.txt",
    "data\config.example.json"
)
$PyInstallerArgs = @(
    "--noconfirm", "--clean", "--onefile", "--noconsole",
    "--name", $Name,
    "--icon", (Resolve-Path -LiteralPath (Join-Path $Root "assets\snapcomplete.ico")).Path,
    "--distpath", (Join-Path $Root "dist"),
    "--workpath", (Join-Path $Root "build\pyinstaller"),
    "--specpath", (Join-Path $Root "build")
)
foreach ($Icon in @("snapcomplete.ico", "snapcomplete_paused.ico")) {
    $IconPath = (Resolve-Path -LiteralPath (Join-Path $Root "assets\$Icon")).Path
    $PyInstallerArgs += @("--add-data", "$IconPath;assets")
}
foreach ($File in $DataFiles) {
    $DataPath = (Resolve-Path -LiteralPath (Join-Path $Root $File)).Path
    $PyInstallerArgs += @("--add-data", "$DataPath;data")
}
$EntryScript = (Resolve-Path -LiteralPath (Join-Path $Root "src\main.py")).Path
$PyInstallerArgs += $EntryScript

& $Python -m PyInstaller @PyInstallerArgs
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed with exit code $LASTEXITCODE." }

$Output = Join-Path $Root "dist\$Name.exe"
if (-not (Test-Path -LiteralPath $Output -PathType Leaf)) {
    throw "Expected executable was not created: $Output"
}
Write-Host "Built $Output"
