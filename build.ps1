# ================================================================
#  MA-PDF Gateway - Build-Script
#  Liest __version__ aus pdf-gateway.py, erzeugt version_info.txt,
#  ruft PyInstaller und Inno Setup auf. Endergebnis:
#  installer\MA-PDF-Gateway-Setup-v<version>.exe
#
#  Voraussetzungen:
#    - PyInstaller          (pip install pyinstaller)
#    - Inno Setup 6         (https://jrsoftware.org/isdl.php)
#    - Im Projekt-Root liegen: pdf-gateway.py, pdf-gateway.spec,
#      installer.iss, icon.ico
# ================================================================

[CmdletBinding()]
param(
    [switch]$SkipInstaller,
    [switch]$Clean
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot

Write-Host '==============================================' -ForegroundColor Cyan
Write-Host '  MA-PDF Gateway - Build' -ForegroundColor Cyan
Write-Host '==============================================' -ForegroundColor Cyan

# --- 1) Version aus pdf_gateway/__init__.py extrahieren ---
$sourceFile = Join-Path $root 'pdf_gateway\__init__.py'
if (-not (Test-Path $sourceFile)) {
    throw "pdf_gateway\__init__.py nicht gefunden: $sourceFile"
}

$versionLine = Get-Content -Path $sourceFile | Where-Object { $_.StartsWith('__version__') } | Select-Object -First 1
if (-not $versionLine) {
    throw 'Konnte __version__ in pdf_gateway\__init__.py nicht finden.'
}
$quote = [char]34
$parts = $versionLine.Split($quote)
if ($parts.Count -lt 2) {
    throw "__version__-Zeile hat unerwartetes Format: $versionLine"
}
$version = $parts[1]
Write-Host ''
Write-Host "Version aus Quellcode: $version" -ForegroundColor Green

# Version in 4-Tupel (fuer version_info.txt)
$vparts = $version.Split('.')
while ($vparts.Count -lt 4) { $vparts += '0' }
$vTuple = '(' + $vparts[0] + ', ' + $vparts[1] + ', ' + $vparts[2] + ', ' + $vparts[3] + ')'

# --- 2) version_info.txt schreiben ---
# Literal Here-String, danach Platzhalter ersetzen. Vermeidet PowerShell-Quote-Stolperfallen.
$template = @'
# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(
    filevers=__VTUPLE__,
    prodvers=__VTUPLE__,
    mask=0x3f,
    flags=0x0,
    OS=0x40004,
    fileType=0x1,
    subtype=0x0,
    date=(0, 0)
  ),
  kids=[
    StringFileInfo([
      StringTable(
        u'040704B0',
        [StringStruct(u'CompanyName', u'MA-Multiservice.de'),
         StringStruct(u'FileDescription', u'MA-PDF Gateway'),
         StringStruct(u'FileVersion', u'__VERSION__'),
         StringStruct(u'InternalName', u'MA-PDF-Gateway'),
         StringStruct(u'LegalCopyright', u'(c) MA-Multiservice.de'),
         StringStruct(u'OriginalFilename', u'MA-PDF-Gateway.exe'),
         StringStruct(u'ProductName', u'MA-PDF Gateway'),
         StringStruct(u'ProductVersion', u'__VERSION__')])
    ]),
    VarFileInfo([VarStruct(u'Translation', [0x0407, 1200])])
  ]
)
'@

$versionInfo = $template.Replace('__VTUPLE__', $vTuple).Replace('__VERSION__', $version)
$versionFile = Join-Path $root 'version_info.txt'
Set-Content -Path $versionFile -Value $versionInfo -Encoding utf8
Write-Host 'version_info.txt geschrieben.' -ForegroundColor DarkGray

# --- 3) Alte Builds wegraeumen ---
if ($Clean) {
    foreach ($d in @('build','dist','installer')) {
        $p = Join-Path $root $d
        if (Test-Path $p) {
            Write-Host "Entferne $p ..." -ForegroundColor DarkGray
            Remove-Item -Recurse -Force $p
        }
    }
}

# --- 4) PyInstaller ---
Write-Host ''
Write-Host '[1/2] PyInstaller laeuft ...' -ForegroundColor Yellow
$specFile = Join-Path $root 'pdf-gateway.spec'
# Native Tools schreiben INFO-Logs auf stderr; PowerShell wertet das sonst als Error.
$oldEAP = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & pyinstaller --noconfirm $specFile
    $piExit = $LASTEXITCODE
} finally {
    $ErrorActionPreference = $oldEAP
}
if ($piExit -ne 0) { throw "PyInstaller fehlgeschlagen (Exit $piExit)" }

$exeOut = Join-Path $root 'dist\MA-PDF-Gateway\MA-PDF-Gateway.exe'
if (-not (Test-Path $exeOut)) {
    throw "PyInstaller-Output nicht gefunden: $exeOut"
}
Write-Host "EXE gebaut: $exeOut" -ForegroundColor Green

if ($SkipInstaller) {
    Write-Host ''
    Write-Host 'Installer uebersprungen (-SkipInstaller). EXE liegt unter dist\MA-PDF-Gateway\.' -ForegroundColor Yellow
    return
}

# --- 5) Inno Setup ---
$inno = 'C:\Program Files (x86)\Inno Setup 6\ISCC.exe'
if (-not (Test-Path $inno)) {
    $inno = 'C:\Program Files\Inno Setup 6\ISCC.exe'
}
if (-not (Test-Path $inno)) {
    throw 'Inno Setup nicht gefunden. Bitte installieren: https://jrsoftware.org/isdl.php'
}

Write-Host ''
Write-Host '[2/2] Inno Setup laeuft ...' -ForegroundColor Yellow
$issFile = Join-Path $root 'installer.iss'
$oldEAP = $ErrorActionPreference
$ErrorActionPreference = 'Continue'
try {
    & $inno "/DAppVersion=$version" $issFile
    $issExit = $LASTEXITCODE
} finally {
    $ErrorActionPreference = $oldEAP
}
if ($issExit -ne 0) { throw "Inno Setup fehlgeschlagen (Exit $issExit)" }

$installerFile = Join-Path $root "installer\MA-PDF-Gateway-Setup-v$version.exe"
if (Test-Path $installerFile) {
    $sizeMB = [math]::Round((Get-Item $installerFile).Length / 1MB, 1)
    Write-Host ''
    Write-Host '==============================================' -ForegroundColor Green
    Write-Host '  Fertig!' -ForegroundColor Green
    Write-Host "  Installer: $installerFile" -ForegroundColor Green
    Write-Host "  Groesse:   $sizeMB MB" -ForegroundColor Green
    Write-Host '==============================================' -ForegroundColor Green
} else {
    Write-Warning "Installer wurde nicht im erwarteten Pfad gefunden: $installerFile"
}
