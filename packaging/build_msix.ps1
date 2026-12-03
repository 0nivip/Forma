# Builds dist\msix\Forma-<version>.msix from dist\Forma (run build.ps1 first).
# Run from the repository root. Needs the Windows SDK build tools: the NuGet package
# Microsoft.Windows.SDK.BuildTools unpacked into .tools\sdk-buildtools (no installation).
#
# For the Microsoft Store: pass the values from Partner Center (Product identity) and upload
# the unsigned package; Microsoft signs it. -TestCertificate signs it with a self-signed
# certificate instead, so that it can be installed on this computer for testing.
param(
    [string]$IdentityName = "0nivip.FormaTest",
    [string]$Publisher = "CN=Forma Test",
    [string]$PublisherDisplayName = "0nivip",
    [string]$DisplayName = "Forma: File Converter",  # as reserved in Partner Center
    [switch]$TestCertificate
)
$ErrorActionPreference = "Stop"
$python = ".\.venv\Scripts\python.exe"

if (-not (Test-Path dist\Forma\Forma.exe)) { throw "dist\Forma is missing: run packaging\build.ps1" }
$tools = Get-ChildItem .tools\sdk-buildtools\bin\*\x64 -Directory -ErrorAction SilentlyContinue |
    Sort-Object FullName | Select-Object -Last 1
if (-not $tools) { throw "Windows SDK build tools not found in .tools\sdk-buildtools" }
$makeappx = Join-Path $tools.FullName makeappx.exe
$makepri = Join-Path $tools.FullName makepri.exe
$signtool = Join-Path $tools.FullName signtool.exe

$version = (& $python packaging\version_info.py build\version_info.txt).Trim()
$parts = @($version.Split(".") + @("0", "0", "0"))[0..2]
$packageVersion = ($parts -join ".") + ".0"  # the Store needs the last number to be 0

$layout = "build\msix\layout"
if (Test-Path build\msix) { Remove-Item build\msix -Recurse -Force }
New-Item -ItemType Directory -Force $layout | Out-Null
Copy-Item dist\Forma\* $layout -Recurse
& $python packaging\msix\make_assets.py "$layout\Assets"
if ($LASTEXITCODE -ne 0) { throw "Assets failed" }

$manifest = Get-Content packaging\msix\AppxManifest.xml -Raw -Encoding utf8
$values = @{
    IdentityName = [Security.SecurityElement]::Escape($IdentityName)
    Publisher = [Security.SecurityElement]::Escape($Publisher)
    PublisherDisplayName = [Security.SecurityElement]::Escape($PublisherDisplayName)
    DisplayName = [Security.SecurityElement]::Escape($DisplayName)
    Version = $packageVersion
}
foreach ($key in $values.Keys) { $manifest = $manifest.Replace("{$key}", $values[$key]) }
if ($manifest -match "\{[A-Za-z]+\}") { throw "Unfilled value in the manifest: $($Matches[0])" }
[IO.File]::WriteAllText("$PWD\$layout\AppxManifest.xml", $manifest, [Text.UTF8Encoding]::new($false))

# resources.pri: lets Windows pick the logo of the right size and scale.
& $makepri createconfig /cf build\msix\priconfig.xml /dq en-US /o | Out-Null
if ($LASTEXITCODE -ne 0) { throw "makepri createconfig failed" }
# One package, not a bundle: every scale in one resources.pri, no resource packs.
[xml]$config = Get-Content build\msix\priconfig.xml
$packaging = $config.SelectSingleNode("//packaging")
if ($packaging) { [void]$packaging.ParentNode.RemoveChild($packaging) }
$config.Save("$PWD\build\msix\priconfig.xml")
& $makepri new /pr $layout /cf build\msix\priconfig.xml /of "$layout\resources.pri" /o | Out-Null
if ($LASTEXITCODE -ne 0) { throw "makepri new failed" }

New-Item -ItemType Directory -Force dist\msix | Out-Null
$package = "dist\msix\Forma-$version.msix"
& $makeappx pack /d $layout /p $package /o | Out-Null
if ($LASTEXITCODE -ne 0) { throw "makeappx failed" }

if ($TestCertificate) {
    $cert = Get-ChildItem Cert:\CurrentUser\My |
        Where-Object { $_.Subject -eq $Publisher -and $_.NotAfter -gt (Get-Date) } |
        Select-Object -First 1
    if (-not $cert) {
        $cert = New-SelfSignedCertificate -Type Custom -Subject $Publisher `
            -KeyUsage DigitalSignature -FriendlyName "Forma MSIX test" `
            -CertStoreLocation Cert:\CurrentUser\My -NotAfter (Get-Date).AddMonths(3) `
            -TextExtension @("2.5.29.37={text}1.3.6.1.5.5.7.3.3", "2.5.29.19={text}")
    }
    & $signtool sign /fd SHA256 /sha1 $cert.Thumbprint /s My $package | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "signtool failed" }
    Export-Certificate -Cert $cert -FilePath dist\msix\forma-test.cer | Out-Null
    Write-Host "Signed for testing. Trust dist\msix\forma-test.cer once (Trusted People, Local Machine)."
}
if ($IdentityName -eq "0nivip.FormaTest") {
    Write-Warning ("Test identity: the Store accepts only the values from Partner Center " +
        "(-IdentityName, -Publisher, -PublisherDisplayName).")
}
Write-Host $package
