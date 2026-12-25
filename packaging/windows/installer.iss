; NeverRed — instalador de Windows (Inno Setup 6).
; Compila con:
;   ISCC.exe /DAppVersion=X.Y.Z /DPayload=C:\NeverRed\src\dist\windows\NeverRed installer.iss
; El alude {#Payload} es el árbol ya construido por build.ps1
; (NeverRed.exe + NeverRed-Update.exe + app + backend + cacert.pem).
; Instalación por usuario (sin elevación) en %LOCALAPPDATA%\NeverRed:
; el actualizador renombra su propio directorio en cada update, para lo que
; necesita permisos de escritura (Program Files no lo permitiría sin UAC).

#define AppVersionParam
#define AppName "NeverRed"
#define AppGuid "{9E7A2C1F-4B8D-4E3A-9F1C-6D2B5A7C8E90}"

[Setup]
AppId={{#AppGuid}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppName}
AppSupportURL=https://github.com/emilio-devesa/NeverRed/releases
; Por usuario, sin UAC:
PrivilegesRequired=lowest
DefaultDirName={localappdata}\{#AppName}
DisableProgramGroupPage=yes
; Establecer sí mismo como apagable: el launcher mantiene el mutex
; NeverRedAppMutex (ver packaging/windows/launcher.py) mientras corre.
AppMutex=NeverRedAppMutex
CloseApplications=force
RestartApplications=no
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\NeverRed.exe
; Icono del propio instalador (el de la app va dentro de NeverRed.exe).
#if FileExists(AddBackslash(Payload) + "assets\icon.ico")
SetupIconFile={#Payload}\assets\icon.ico
#endif
OutputBaseFilename=NeverRed-setup-{#AppVersion}
; Usa el idioma de Windows sin preguntar; solo pregunta si no es ninguno de estos.
ShowLanguageDialog=auto

; Los de la app con traducción oficial de Inno Setup (U-51). No la hay en gallego ni
; en chino: el instalador sale en español y en inglés, y la app, en su idioma.
[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "gl"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "zh"; MessagesFile: "compiler:Default.isl"
Name: "pt"; MessagesFile: "compiler:Languages\Portuguese.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "ja"; MessagesFile: "compiler:Languages\Japanese.isl"
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[LangOptions]
gl.LanguageID=$0456
gl.LanguageName=Galego
zh.LanguageID=$0804
zh.LanguageName=中文

[CustomMessages]
es.StartMenuIcon=Crear acceso directo en el menú de inicio
gl.StartMenuIcon=Crear acceso directo en el menú de inicio
en.StartMenuIcon=Create a Start menu shortcut
zh.StartMenuIcon=Create a Start menu shortcut
pt.StartMenuIcon=Criar um atalho no menu Iniciar
de.StartMenuIcon=Verknüpfung im Startmenü erstellen
fr.StartMenuIcon=Créer un raccourci dans le menu Démarrer
it.StartMenuIcon=Crea un collegamento nel menu Start
ja.StartMenuIcon=スタート メニューにショートカットを作成する
ru.StartMenuIcon=Создать ярлык в меню «Пуск»

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"
Name: "startmenu"; Description: "{cm:StartMenuIcon}"; Flags: checkedonce

[Files]
; recursesubdirs: assets/ y backend/ van dentro de {app} exactamente como en
; el ZIP del exe (raíz plana, estructuras anidadas).
Source: "{#Payload}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\NeverRed.exe"; WorkingDir: "{app}"; Tasks: startmenu
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\NeverRed.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\NeverRed.exe"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent; Description: "{cm:LaunchProgram,{#AppName}}"

[UninstallRun]
; El desinstalador de Inno NO aplica CloseApplications/AppMutex (solo el
; setup); con VERYSILENT aborta rc=1 si los ficheros están en uso. Este
; taskkill corre ANTES de borrar ficheros y garantiza el cierre correcto
; tanto del launcher como del hijo --serve (mismo .exe).
Filename: "taskkill.exe"; Parameters: "/F /IM NeverRed.exe /T"; Flags: runhidden

[Code]
// Barra de seguridad extra: si aún hay proceso vivo, matarlo en la
// inicialización de la desinstalación (antes de todo lo demás).
function InitializeUninstall(): Boolean;
var
  Res: Integer;
begin
  Exec('taskkill.exe', '/F /IM NeverRed.exe /T', '', SW_HIDE,
       ewWaitUntilTerminated, Res);
  Result := True;
end;

[UninstallDelete]
; Restos de un intercambio de update a medias: viven JUNTO a {app}
; (%LOCALAPPDATA%\.NeverRed.update-old / -new). Más allá no se borra
; nada: los datos del usuario (%APPDATA%\NeverRed) se conservan siempre.
Type: filesandordirs; Name: "{localappdata}\.NeverRed.update-old"
Type: filesandordirs; Name: "{localappdata}\.NeverRed.update-new"
