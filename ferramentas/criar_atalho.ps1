# Cria o atalho "Xadrez" na área de trabalho, abrindo o app sem terminal.
# Uso: powershell -NoProfile -ExecutionPolicy Bypass -File ferramentas\criar_atalho.ps1 [-Python <pythonw.exe>] [-Destino <pasta>]
#
# -Python: o pythonw.exe que abre o app. Sem ele: o Python embutido do pacote (python\pythonw.exe), se
#          existir; senão o da .venv de desenvolvimento.
# -Destino: a pasta do atalho (só para os testes). Sem ele: a área de trabalho, pelo GetFolderPath, que
#           respeita a área de trabalho movida para o OneDrive.
# -Conferir <arquivo.lnk>: só mostra o AppUserModelID gravado num atalho (para os testes).
#
# O atalho leva o AppUserModelID "Xadrez.App", o mesmo que o iniciar.pyw usa no processo: assim, fixar a
# janela na barra de tarefas fixa o atalho do Xadrez, e não o pythonw.exe.

param(
    [string]$Python = '',
    [string]$Destino = '',
    [string]$Conferir = ''
)

$ErrorActionPreference = 'Stop'
# A saída vai para o instalar_pacote.py (lida em UTF-8): sem isso, "João" sairia como "Jo�o"
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch { }
$raiz = Split-Path -Parent $PSScriptRoot
$script = Join-Path $raiz 'iniciar.pyw'
$icone = Join-Path $raiz 'app\web\img\icone.ico'
$appId = 'Xadrez.App'

$codigo = @'
using System;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
using System.Text;

namespace XadrezAtalho {
    [ComImport, Guid("000214F9-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IShellLinkW {
        void GetPath([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder pszFile, int cch, IntPtr pfd, uint fFlags);
        void GetIDList(out IntPtr ppidl);
        void SetIDList(IntPtr pidl);
        void GetDescription([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder pszName, int cch);
        void SetDescription([MarshalAs(UnmanagedType.LPWStr)] string pszName);
        void GetWorkingDirectory([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder pszDir, int cch);
        void SetWorkingDirectory([MarshalAs(UnmanagedType.LPWStr)] string pszDir);
        void GetArguments([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder pszArgs, int cch);
        void SetArguments([MarshalAs(UnmanagedType.LPWStr)] string pszArgs);
        void GetHotkey(out short pwHotkey);
        void SetHotkey(short wHotkey);
        void GetShowCmd(out int piShowCmd);
        void SetShowCmd(int iShowCmd);
        void GetIconLocation([Out, MarshalAs(UnmanagedType.LPWStr)] StringBuilder pszIconPath, int cch, out int piIcon);
        void SetIconLocation([MarshalAs(UnmanagedType.LPWStr)] string pszIconPath, int iIcon);
        void SetRelativePath([MarshalAs(UnmanagedType.LPWStr)] string pszPathRel, uint dwReserved);
        void Resolve(IntPtr hwnd, uint fFlags);
        void SetPath([MarshalAs(UnmanagedType.LPWStr)] string pszFile);
    }

    [StructLayout(LayoutKind.Sequential, Pack = 4)]
    struct PropertyKey {
        public Guid fmtid;
        public uint pid;
    }

    // PROPVARIANT com um texto (VT_LPWSTR): 24 bytes no Windows de 64 bits
    [StructLayout(LayoutKind.Explicit)]
    struct PropVariant {
        [FieldOffset(0)] public ushort vt;
        [FieldOffset(8)] public IntPtr valor;
        [FieldOffset(16)] public IntPtr resto;
    }

    [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IPropertyStore {
        void GetCount(out uint cProps);
        void GetAt(uint iProp, out PropertyKey pkey);
        void GetValue(ref PropertyKey key, out PropVariant pv);
        void SetValue(ref PropertyKey key, ref PropVariant pv);
        void Commit();
    }

    [ComImport, Guid("00021401-0000-0000-C000-000000000046")]
    class ShellLink { }

    public static class Atalho {
        const ushort VT_LPWSTR = 31;
        // PKEY_AppUserModel_ID
        static PropertyKey Chave() {
            PropertyKey k = new PropertyKey();
            k.fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3");
            k.pid = 5;
            return k;
        }

        public static void Criar(string arquivo, string alvo, string argumentos, string pasta, string icone,
                                 string descricao, string appId) {
            IShellLinkW link = (IShellLinkW)new ShellLink();
            link.SetPath(alvo);
            link.SetArguments(argumentos);
            link.SetWorkingDirectory(pasta);
            link.SetIconLocation(icone, 0);
            link.SetDescription(descricao);
            IPropertyStore loja = (IPropertyStore)link;
            PropertyKey chave = Chave();
            PropVariant valor = new PropVariant();
            valor.vt = VT_LPWSTR;
            valor.valor = Marshal.StringToCoTaskMemUni(appId);
            try {
                loja.SetValue(ref chave, ref valor);
                loja.Commit();
            } finally {
                Marshal.FreeCoTaskMem(valor.valor);
            }
            ((IPersistFile)link).Save(arquivo, true);
        }

        public static string LerAppId(string arquivo) {
            IShellLinkW link = (IShellLinkW)new ShellLink();
            ((IPersistFile)link).Load(arquivo, 0);
            IPropertyStore loja = (IPropertyStore)link;
            PropertyKey chave = Chave();
            PropVariant valor;
            loja.GetValue(ref chave, out valor);
            if (valor.vt != VT_LPWSTR) return "";
            string texto = Marshal.PtrToStringUni(valor.valor);
            Marshal.FreeCoTaskMem(valor.valor);
            return texto;
        }
    }
}
'@

function Carregar-Codigo {
    if (-not ('XadrezAtalho.Atalho' -as [type])) {
        Add-Type -TypeDefinition $codigo -Language CSharp
    }
}

if ($Conferir) {
    Carregar-Codigo
    Write-Output ([XadrezAtalho.Atalho]::LerAppId($Conferir))
    exit 0
}

if (-not $Python) {
    $Python = Join-Path $raiz 'python\pythonw.exe'
    if (-not (Test-Path -LiteralPath $Python)) {
        $Python = Join-Path $raiz '.venv\Scripts\pythonw.exe'
    }
}
if (-not (Test-Path -LiteralPath $Python)) {
    Write-Error "Não achei $Python. Rode o instalar.bat primeiro."
}

if (-not $Destino) {
    $Destino = [Environment]::GetFolderPath('Desktop')
}
$arquivo = Join-Path $Destino 'Xadrez.lnk'
$argumentos = '"' + $script + '"'
$descricao = 'Xadrez: jogar e aprender'

try {
    Carregar-Codigo
    [XadrezAtalho.Atalho]::Criar($arquivo, $Python, $argumentos, $raiz, $icone, $descricao, $appId)
} catch {
    # Sem o compilador de C# (ou com o PowerShell restrito): o atalho de sempre, sem o AppUserModelID
    $shell = New-Object -ComObject WScript.Shell
    $atalho = $shell.CreateShortcut($arquivo)
    $atalho.TargetPath = $Python
    $atalho.Arguments = $argumentos
    $atalho.WorkingDirectory = $raiz
    $atalho.IconLocation = "$icone,0"
    $atalho.Description = $descricao
    $atalho.Save()
    Write-Output "AVISO: o atalho ficou sem o AppUserModelID (fixar na barra de tarefas pode fixar o Python)."
}

Write-Output "Atalho criado: $arquivo"
