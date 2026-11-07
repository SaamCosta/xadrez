# Cria o atalho "Xadrez" na área de trabalho, abrindo o app sem terminal.
# Uso: powershell -NoProfile -ExecutionPolicy Bypass -File ferramentas\criar_atalho.ps1

$ErrorActionPreference = 'Stop'
$raiz = Split-Path -Parent $PSScriptRoot
$pythonw = Join-Path $raiz '.venv\Scripts\pythonw.exe'
$script = Join-Path $raiz 'iniciar.pyw'
$icone = Join-Path $raiz 'app\web\img\icone.ico'

if (-not (Test-Path $pythonw)) {
    Write-Error "Não achei $pythonw. Rode o instalar.bat primeiro."
}

# GetFolderPath respeita a área de trabalho movida para o OneDrive
$areaDeTrabalho = [Environment]::GetFolderPath('Desktop')
$destino = Join-Path $areaDeTrabalho 'Xadrez.lnk'

$shell = New-Object -ComObject WScript.Shell
$atalho = $shell.CreateShortcut($destino)
$atalho.TargetPath = $pythonw
$atalho.Arguments = '"' + $script + '"'
$atalho.WorkingDirectory = $raiz
$atalho.IconLocation = "$icone,0"
$atalho.Description = 'Xadrez: jogar e aprender'
$atalho.Save()

Write-Output "Atalho criado: $destino"
