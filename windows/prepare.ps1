param([string]$WebSdk = '')
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot)
New-Item -ItemType Directory -Force tools/web | Out-Null
$nsis = 'tools/nsis-3.13'
if (!(Test-Path "$nsis/Bin/makensis.exe")) {
    Invoke-WebRequest 'https://downloads.sourceforge.net/project/nsis/NSIS%203/3.13/nsis-3.13.zip' -OutFile tools/nsis.zip
    if ((Get-FileHash tools/nsis.zip).Hash -ne 'BA63DFFC4410EE89193E1CB5A41989991BD77C61068DA17E3156D136B7B0B3D8') {
        throw 'NSIS checksum failed'
    }
    Expand-Archive tools/nsis.zip tools -Force
}
if (!$WebSdk) {
    $WebSdk = 'tools/websdk'
    if (!(Test-Path "$WebSdk/lib/net462")) {
        $version = '1.0.2903.40'
        Invoke-WebRequest "https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/$version/microsoft.web.webview2.$version.nupkg" -OutFile tools/webview.zip
        Expand-Archive tools/webview.zip $WebSdk -Force
    }
}
$files = @{
    'lib/net462/Microsoft.Web.WebView2.Core.dll' = '88A3B62F45225A811CDB85DF6DFD95C2BFF9A0E43E3B04F813B125EACA56CC9F'
    'lib/net462/Microsoft.Web.WebView2.WinForms.dll' = '29FC954C3FDE1749817D158F3DD5EBE9EFD3B3CE9708D86092FB1E9F023A1CB0'
    'runtimes/win-x64/native/WebView2Loader.dll' = '462B36FD1BE6CA9F7563466A89E57C41EF4A4DEF3E0A84FA885D203AEA4A3AAF'
}
foreach ($file in $files.Keys) {
    if ((Get-FileHash "$WebSdk/$file").Hash -ne $files[$file]) {throw "Incorrect WebView2 file $file"}
    Copy-Item "$WebSdk/$file" tools/web
}
Copy-Item "$WebSdk/LICENSE.txt","$WebSdk/NOTICE.txt" tools/web
& "$env:windir\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /reference:System.Web.dll /reference:System.Net.Http.dll /target:winexe /platform:x64 /out:tools\web\WebHost.exe /reference:tools\web\Microsoft.Web.WebView2.Core.dll /reference:tools\web\Microsoft.Web.WebView2.WinForms.dll windows\WebHost.cs
if ($LASTEXITCODE) { throw 'WebHost compilation failed' }
& "$nsis/Bin/makensis.exe" /VERSION
if ($LASTEXITCODE) { throw 'NSIS unavailable' }
