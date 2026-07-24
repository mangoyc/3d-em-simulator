param(
    [string]$DependencyRoot = "G:\program\cavity-deps",
    [string]$Msys2Root = "G:\program\msys64"
)

$ErrorActionPreference = "Stop"
$gmshVersion = "4.15.2"
$gmshDir = Join-Path $DependencyRoot "gmsh\gmsh-$gmshVersion-Windows64"
$gmshExe = Join-Path $gmshDir "gmsh.exe"
$vcpkgRoot = Join-Path $DependencyRoot "vcpkg"

if (-not (Test-Path -LiteralPath $gmshExe)) {
    throw "Gmsh is missing: $gmshExe. Run scripts\bootstrap_windows.ps1 first."
}
if (-not (Test-Path -LiteralPath (Join-Path $vcpkgRoot "vcpkg.exe"))) {
    throw "vcpkg is missing: $vcpkgRoot. Run scripts\bootstrap_windows.ps1 first."
}
if (-not (Test-Path -LiteralPath (Join-Path $Msys2Root "usr\bin\bash.exe"))) {
    throw "MSYS2 is missing: $Msys2Root. Run scripts\bootstrap_windows.ps1 first."
}

$env:GMSH_EXE = $gmshExe
$env:VCPKG_ROOT = $vcpkgRoot
$env:CAVITY_MSYS2_ROOT = $Msys2Root
$env:CAVITY_PETSC_VARIANT = "dso"
$env:Path = "$gmshDir;$(Join-Path $vcpkgRoot 'installed\x64-windows\bin');$env:Path"

# PETSc/SLEPc use a separate MinGW runtime. Do not expose these variables to
# the MSVC CMake build, otherwise two incompatible toolchains can be mixed.
Remove-Item Env:PETSC_DIR -ErrorAction SilentlyContinue
Remove-Item Env:SLEPC_DIR -ErrorAction SilentlyContinue

Write-Host "Cavity environment activated:" -ForegroundColor Cyan
Write-Host "  GMSH_EXE             = $env:GMSH_EXE"
Write-Host "  VCPKG_ROOT           = $env:VCPKG_ROOT"
Write-Host "  CAVITY_MSYS2_ROOT    = $env:CAVITY_MSYS2_ROOT"
Write-Host "  CAVITY_PETSC_VARIANT = $env:CAVITY_PETSC_VARIANT"
