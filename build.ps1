$ErrorActionPreference = "Stop"
$root = (Resolve-Path -LiteralPath $PSScriptRoot).Path
if ($root -notmatch '^[EF]:[\\/]') { throw "Build inside the local E or F workspace." }
$oldTemp = $env:TEMP
$oldTmp = $env:TMP
try {
    $env:TEMP = $env:TMP = 'E:\Temp\bcm18'
    $exe = Join-Path $root 'Jiangtherapee-To-Foveon.exe'
    $source = Join-Path $root 'Launcher.cs'
    & "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:exe /codepage:65001 /optimize+ /platform:x64 "/out:$exe" $source
    if ($LASTEXITCODE -ne 0) { throw "Could not build console" }
    & $exe --version
    if ($LASTEXITCODE -ne 0) { throw "Console launch failed" }
    $gui = Join-Path $root 'Jiangtherapee-To-Foveon-GUI.exe'
    $desktop = Join-Path $root 'StudioLauncher.cs'
    $icon = Join-Path $root 'JTF.ico'
    & "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /target:winexe /codepage:65001 /r:System.Windows.Forms.dll /optimize+ /platform:x64 "/out:$gui" "/win32icon:$icon" $desktop
    if ($LASTEXITCODE -ne 0) { throw "Could not build editor" }
    $test = Start-Process -FilePath $gui -ArgumentList '--self-check' -WindowStyle Hidden -PassThru -Wait
    if ($test.ExitCode -ne 0) { throw "Desktop startup check failed" }
    Write-Output "GUI startup OK"
} finally {
    $env:TEMP = $oldTemp
    $env:TMP = $oldTmp
}
