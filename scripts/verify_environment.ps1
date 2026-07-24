param(
    [string]$DependencyRoot = "G:\program\cavity-deps",
    [string]$Msys2Root = "G:\program\msys64",
    [string]$WorkDir
)

$ErrorActionPreference = "Stop"
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
if (-not $WorkDir) { $WorkDir = Join-Path $projectRoot "work\env-smoke" }
New-Item -ItemType Directory -Force -Path $WorkDir | Out-Null

$failures = [System.Collections.Generic.List[string]]::new()
function Check([string]$Name, [scriptblock]$Action) {
    try {
        $detail = & $Action
        Write-Host "[OK] $Name" -ForegroundColor Green
        if ($detail) { $detail | ForEach-Object { Write-Host "     $_" } }
    } catch {
        $failures.Add("${Name}: $($_.Exception.Message)")
        Write-Host "[FAIL] $Name - $($_.Exception.Message)" -ForegroundColor Red
    }
}
function To-MsysPath([string]$Path) {
    $full = [IO.Path]::GetFullPath($Path)
    $drive = $full.Substring(0, 1).ToLowerInvariant()
    return "/$drive/" + $full.Substring(3).Replace("\", "/")
}

$gmshExe = Join-Path $DependencyRoot "gmsh\gmsh-4.15.2-Windows64\gmsh.exe"
$vcpkgExe = Join-Path $DependencyRoot "vcpkg\vcpkg.exe"
$bashExe = Join-Path $Msys2Root "usr\bin\bash.exe"

Check "Gmsh 4.15.2 executable" {
    if (-not (Test-Path $gmshExe)) { throw "missing $gmshExe" }
    $version = (& $gmshExe --version 2>&1 | Select-Object -First 1)
    if ($version -ne "4.15.2") { throw "expected 4.15.2, got $version" }
    "version=$version"
}
Check "Gmsh tetrahedral mesh" {
    $mesh = Join-Path $WorkDir "gmsh_box.msh"
    & $gmshExe (Join-Path $projectRoot "scripts\smoke\gmsh_box.geo") -3 -format msh2 -o $mesh -v 1
    if (-not (Test-Path $mesh)) { throw "mesh output was not created" }
    if ((Get-Item $mesh).Length -lt 1000) { throw "mesh output is unexpectedly small" }
    "mesh=$mesh"
}
Check "vcpkg C++ dependencies" {
    if (-not (Test-Path $vcpkgExe)) { throw "missing $vcpkgExe" }
    $list = (& $vcpkgExe list | Out-String)
    foreach ($package in @("opencascade:x64-windows", "gtest:x64-windows", "pybind11:x64-windows")) {
        if ($list -notmatch [regex]::Escape($package)) { throw "missing $package" }
    }
    "opencascade + gtest + pybind11 present"
}
Check "PETSc/SLEPc packages" {
    if (-not (Test-Path $bashExe)) { throw "missing $bashExe" }
    $env:MSYSTEM = "MINGW64"
    $env:CHERE_INVOKING = "1"
    $output = & $bashExe -lc "export PATH=/mingw64/bin:/usr/bin:`$PATH; pacman -Q mingw-w64-x86_64-petsc mingw-w64-x86_64-slepc"
    if ($LASTEXITCODE -ne 0) { throw "pacman package query failed" }
    $output
}
Check "SLEPc eigenvalue runtime" {
    $env:MSYSTEM = "MINGW64"
    $env:CHERE_INVOKING = "1"
    $source = To-MsysPath (Join-Path $projectRoot "scripts\smoke\slepc_smoke.c")
    $binary = To-MsysPath (Join-Path $WorkDir "slepc_smoke.exe")
    $command = "export PATH=/mingw64/bin:/usr/bin:`$PATH; export PKG_CONFIG_PATH=/mingw64/lib/pkgconfig; gcc '$source' -o '$binary' `$(pkgconf --cflags --libs slepc-dso); '$binary'"
    $output = & $bashExe -lc $command
    if ($LASTEXITCODE -ne 0) { throw "compile or runtime smoke test failed" }
    $output
}

if ($failures.Count -gt 0) {
    Write-Host "Environment verification FAILED ($($failures.Count) checks)." -ForegroundColor Red
    $failures | ForEach-Object { Write-Host " - $_" }
    exit 1
}
Write-Host "Environment verification PASSED." -ForegroundColor Green
