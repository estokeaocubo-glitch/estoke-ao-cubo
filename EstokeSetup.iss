; Script único Inno Setup 6 para o Estoke Ao Cubo (Full e Trial)
; Recebe parametros via linha de comando ISCC.exe:
;   /DMyAppVersion=5.0.0
;   /DMyAppEdition=full|trial

#ifndef MyAppVersion
  #define MyAppVersion "5.0.0"
#endif

#ifndef MyAppEdition
  #define MyAppEdition "full"
#endif

#ifdef DevBuild
  #define MyDevSuffix " DEV - NAO DISTRIBUIR"
#else
  #define MyDevSuffix ""
#endif

#if MyAppEdition == "trial"
  #define MyAppName "Estoke Ao Cubo (Trial)" + MyDevSuffix
  #define MyDistFolder "EstokeAoCubo_Trial"
  #define MyExeName "EstokeAoCubo_Trial.exe"
  #define MyOutputBaseFilename "EstokeAoCubo_Trial_Setup_v" + MyAppVersion + MyDevSuffix
#else
  #define MyAppName "Estoke Ao Cubo" + MyDevSuffix
  #define MyDistFolder "EstokeAoCubo"
  #define MyExeName "EstokeAoCubo.exe"
  #define MyOutputBaseFilename "EstokeAoCubo_Setup_v" + MyAppVersion + MyDevSuffix
#endif

#ifndef MyDistSource
  #define MyDistSource "dist\" + MyDistFolder
#endif

[Setup]
; Mesmo AppId para que instalar a versao Full substitua o Trial sem duplicar entrada no Painel de Controle
AppId={{D3E83C56-B1A4-4A68-9A7B-9A3E4562B2F4}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher=Estoke Ao Cubo
AppPublisherURL=https://dommotta.com
DefaultDirName={autopf}\Estoke Ao Cubo
DefaultGroupName=Estoke Ao Cubo
AllowNoIcons=yes
OutputDir=release
OutputBaseFilename={#MyOutputBaseFilename}
SetupIconFile=icon\icon-cubo.ico
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
CloseApplications=yes
RestartApplications=no
UninstallDisplayIcon={app}\{#MyExeName}
VersionInfoVersion=5.0.0.0
VersionInfoCompany=Estoke Ao Cubo
VersionInfoDescription=Estoke Ao Cubo - Sistema de Gestao Comercial e PDV
VersionInfoCopyright=Copyright (C) 2026 Estoke Ao Cubo
VersionInfoProductName=Estoke Ao Cubo
VersionInfoProductVersion={#MyAppVersion}

#ifdef DevBuild
[Messages]
brazilianportuguese.WelcomeLabel2=ATENÇÃO: ESTA É UMA VERSÃO DE DESENVOLVIMENTO.%n%nNÃO DISTRIBUIR PARA CLIENTES.%n%nEste instalador foi gerado em modo DEV e não passou pela validação completa de release. Use apenas para testes internos.
#endif

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "firewallrule"; Description: "Liberar porta 5050 TCP no Firewall do Windows (App Mobile / PDV Web no Wi-Fi)"; GroupDescription: "Rede e Integracoes:"; Flags: unchecked

[Files]
; Pacote completo --onedir gerado pelo PyInstaller
Source: "{#MyDistSource}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

; F8c-r: insumos externos ao repo (caminho configurável via /DInsumosDir)
#ifndef InsumosDir
 #define InsumosDir "C:\dev\EstokeAoCubo-builds\insumos"
#endif

; Visual C++ 2013 Redistributable x64 (exigido por pyzbar/libzbar — msvcr120.dll)
Source: "{#InsumosDir}\vcredist_2013_x64.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall skipifsourcedoesntexist

; Visual C++ 2015-2022 Redistributable x64 (>= 14.44 para Python 3.14 MSVC v1944)
Source: "{#InsumosDir}\vc_redist.x64.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall skipifsourcedoesntexist

; Bootstrapper evergreen do WebView2 Runtime
; (link oficial: https://go.microsoft.com/fwlink/p/?LinkId=2124703). Sem o arquivo, o instalador sai sem ele.
Source: "{#InsumosDir}\MicrosoftEdgeWebview2Setup.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall skipifsourcedoesntexist

[Icons]
Name: "{group}\Estoke Ao Cubo"; Filename: "{app}\{#MyExeName}"; IconFilename: "{app}\{#MyExeName}"
Name: "{group}\Guia do Usuario"; Filename: "{app}\_internal\GUIA_DO_USUARIO.txt"
Name: "{group}\Desinstalar Estoke Ao Cubo"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Estoke Ao Cubo"; Filename: "{app}\{#MyExeName}"; Tasks: desktopicon

[Run]
; Instala VC++ 2013 Redistributable x64 silenciosamente se ausente (exigido por pyzbar/libzbar)
Filename: "{tmp}\vcredist_2013_x64.exe"; Parameters: "/install /quiet /norestart"; StatusMsg: "Instalando Microsoft Visual C++ 2013 Redistributable (x64)..."; Check: NeedsVC2013 and FileExists(ExpandConstant('{tmp}\vcredist_2013_x64.exe')); Flags: waituntilterminated

; Instala VC++ Redistributable x64 silenciosamente se ausente ou < 14.44
Filename: "{tmp}\vc_redist.x64.exe"; Parameters: "/install /quiet /norestart"; StatusMsg: "Instalando Microsoft Visual C++ Redistributable (x64)..."; Check: NeedsVCRedist and FileExists(ExpandConstant('{tmp}\vc_redist.x64.exe')); Flags: waituntilterminated

; Instala o WebView2 Runtime (obrigatorio para a janela do app) se ausente
Filename: "{tmp}\MicrosoftEdgeWebview2Setup.exe"; Parameters: "/silent /install"; StatusMsg: "Instalando Microsoft Edge WebView2 Runtime..."; Check: NeedsWebView2 and FileExists(ExpandConstant('{tmp}\MicrosoftEdgeWebview2Setup.exe')); Flags: waituntilterminated

; Regra idempotente de Firewall (remove anterior antes de adicionar para evitar duplicatas)
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""Estoke Ao Cubo API (TCP 5050)"""; Tasks: firewallrule; Flags: runhidden waituntilterminated
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""Estoke Ao Cubo API (TCP 5050)"" dir=in action=allow protocol=TCP localport=5050"; Tasks: firewallrule; Flags: runhidden waituntilterminated

; Iniciar apos concluir
Filename: "{app}\{#MyExeName}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall delete rule name=""Estoke Ao Cubo API (TCP 5050)"""; Flags: runhidden waituntilterminated; RunOnceId: "DelFirewallEstoke5050"

[UninstallDelete]
; Preserva 100% dos bancos de dados, backups e configs em {localappdata}\EstokeAoCubo
Type: files; Name: "{app}\*.log"

[Code]
const
  WV2_GUID = '{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';

// Verifica se o WebView2 Runtime esta presente (HKLM 32/64 bits e HKCU), valor pv valido
function WebView2Presente(): Boolean;
var
  Ver: String;
begin
  Result := False;
  if RegQueryStringValue(HKLM32, 'SOFTWARE\Microsoft\EdgeUpdate\Clients' + WV2_GUID, 'pv', Ver) and (Ver <> '') and (Ver <> '0.0.0.0') then
    Result := True
  else if RegQueryStringValue(HKLM64, 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients' + WV2_GUID, 'pv', Ver) and (Ver <> '') and (Ver <> '0.0.0.0') then
    Result := True
  else if RegQueryStringValue(HKCU, 'Software\Microsoft\EdgeUpdate\Clients' + WV2_GUID, 'pv', Ver) and (Ver <> '') and (Ver <> '0.0.0.0') then
    Result := True;
end;

function NeedsWebView2(): Boolean;
begin
  Result := not WebView2Presente();
end;

// Avisa que a instalacao do WebView2 precisa de internet (so quando ausente e com o bootstrapper embutido)
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if NeedsWebView2() and (not WizardSilent()) then
    MsgBox('O Microsoft Edge WebView2 Runtime nao foi encontrado neste computador.' + #13#10 +
           'Ele sera instalado agora e precisa de conexao com a internet.', mbInformation, MB_OK);
end;
// Verifica se o VC++ 2013 x64 está instalado (exigido por pyzbar/libzbar — msvcr120.dll)
function NeedsVC2013(): Boolean;
var
  Installed: Cardinal;
begin
  Result := True;
  if RegQueryDWordValue(HKEY_LOCAL_MACHINE, 'SOFTWARE\Microsoft\VisualStudio\12.0\VC\Runtimes\x64', 'Installed', Installed) then
  begin
    if Installed = 1 then
      Result := False;
  end;
end;

function NeedsVCRedist(): Boolean;
var
  Installed, Major, Minor: Cardinal;
begin
  Result := True;
  if RegQueryDWordValue(HKEY_LOCAL_MACHINE, 'SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64', 'Installed', Installed) then
  begin
    if (Installed = 1) and
       RegQueryDWordValue(HKEY_LOCAL_MACHINE, 'SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64', 'Major', Major) and
       RegQueryDWordValue(HKEY_LOCAL_MACHINE, 'SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64', 'Minor', Minor) then
    begin
      if (Major > 14) or ((Major = 14) and (Minor >= 44)) then
        Result := False;
    end;
  end;
end;
