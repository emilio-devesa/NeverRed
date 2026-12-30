# NeverRed — instala en el equipo del CI la versión fijada de Inno Setup 6 (D-151).
# La baja de donde la publica su autor, con su hash: Chocolatey la ofrece meses después.
# Al cambiarla, prueba el instalador nuevo en un Windows de verdad.
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"  # la barra de progreso hace muy lenta la descarga
$Version = "6.7.4"
$Sha256 = "a549929319f9120716677c685535ca4671e4b937b5fdc87e2585f32d8eb30e8c"

$Name = "innosetup-$Version.exe"
$Exe = Join-Path ([IO.Path]::GetTempPath()) $Name
$Tag = "is-" + $Version.Replace(".", "_")
Invoke-WebRequest -UseBasicParsing -OutFile $Exe `
    -Uri "https://github.com/jrsoftware/issrc/releases/download/$Tag/$Name"
if ((Get-FileHash -Algorithm SHA256 $Exe).Hash -ne $Sha256) { throw "$Name no tiene el hash esperado" }
$Setup = Start-Process -FilePath $Exe -Wait -PassThru `
    -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/SP-", "/ALLUSERS"
if ($Setup.ExitCode -ne 0) { throw "El instalador de Inno Setup ha terminado con $($Setup.ExitCode)" }
Write-Host "Inno Setup $Version instalado"
