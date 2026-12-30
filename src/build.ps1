param(
    [string]$GameDir = '',
    [string]$CscPath = 'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe'
)

$ErrorActionPreference = 'Stop'
$srcDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$buildDir = Split-Path -Parent $srcDir
if ([string]::IsNullOrWhiteSpace($GameDir)) {
    $GameDir = Split-Path -Parent $buildDir
}
$managed = Join-Path $GameDir 'SoupForFour_Data\Managed'
$srcFile = Join-Path $srcDir 'SffZhMod.cs'
$outDll = Join-Path $buildDir 'SffZhMod.dll'

if (-not (Test-Path -LiteralPath $CscPath)) { throw "csc.exe not found at $CscPath" }
if (-not (Test-Path -LiteralPath $managed)) { throw "Managed dir not found at $managed" }
if (-not (Test-Path -LiteralPath $srcFile)) { throw "Source file not found at $srcFile" }

$refs = @(
    'mscorlib.dll',
    'netstandard.dll',
    'System.dll',
    'System.Core.dll',
    'Assembly-CSharp.dll',
    'UnityEngine.CoreModule.dll',
    'UnityEngine.TextRenderingModule.dll',
    'UnityEngine.UI.dll',
    'UnityEngine.UIModule.dll',
    'UnityEngine.ImageConversionModule.dll',
    'Unity.InputSystem.dll',
    'Newtonsoft.Json.dll'
)

$argsList = @(
    '/nologo',
    '/target:library',
    '/optimize+',
    '/langversion:5',
    '/nostdlib',
    '/noconfig',
    '/nowarn:1701',
    '/warnaserror+',
    "/out:$outDll"
)
foreach ($r in $refs) {
    $rp = Join-Path $managed $r
    if (-not (Test-Path -LiteralPath $rp)) { throw "Missing reference DLL: $rp" }
    $argsList += "/r:$rp"
}
$argsList += $srcFile

Write-Output "Compiling $srcFile -> $outDll ..."
& $CscPath @argsList
$code = $LASTEXITCODE
if ($code -ne 0) {
    throw "csc.exe failed with exit code $code"
}
$fi = Get-Item -LiteralPath $outDll
Write-Output ("SUCCESS: Built {0} ({1:N0} bytes, exit=0)" -f $fi.FullName, $fi.Length)
