; Installer of Forma: for the current user, without administrator rights.
; Built by packaging\build.ps1 -Installer, which passes the version.

#ifndef AppVersion
  #error Pass the version: ISCC /DAppVersion=1.2.3
#endif
#define RunKey "Software\Microsoft\Windows\CurrentVersion\Run"
#define RunValue "FormaFileConverter"
#define Mutex "FormaFileConverter"

[Setup]
AppId={{6E0E2E5B-4B0C-4C55-9E0B-3C1B7B0F5A11}
AppName=Forma
AppVersion={#AppVersion}
AppVerName=Forma {#AppVersion}
AppPublisher=0nivip
AppPublisherURL=https://github.com/0nivip/Forma
AppSupportURL=https://github.com/0nivip/Forma/issues
AppUpdatesURL=https://github.com/0nivip/Forma/releases
VersionInfoVersion={#AppVersion}
DefaultDirName={autopf}\Forma
DefaultGroupName=Forma
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
MinVersion=10.0.17763
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\build\license.txt
OutputDir=..\dist\installer
OutputBaseFilename=Forma-Setup
SetupIconFile=..\build\forma.ico
UninstallDisplayIcon={app}\Forma.exe
UninstallDisplayName=Forma
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern dynamic
ShowLanguageDialog=auto
UsePreviousTasks=yes
; Forma closes itself when asked (see PrepareToInstall), so nothing is forced to end.
CloseApplications=no
RestartApplications=no
SetupMutex=FormaSetup

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "zh"; MessagesFile: "ChineseSimplified.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "ja"; MessagesFile: "compiler:Languages\Japanese.isl"
Name: "ko"; MessagesFile: "compiler:Languages\Korean.isl"

[CustomMessages]
en.Autostart=Start Forma with Windows (in the background)
zh.Autostart=随 Windows 启动 Forma（在后台运行）
es.Autostart=Iniciar Forma con Windows (en segundo plano)
pt.Autostart=Iniciar o Forma com o Windows (em segundo plano)
ru.Autostart=Запускать Forma вместе с Windows (в фоне)
de.Autostart=Forma mit Windows starten (im Hintergrund)
fr.Autostart=Démarrer Forma avec Windows (en arrière-plan)
ja.Autostart=Windows と同時に Forma を起動（バックグラウンド）
ko.Autostart=Windows와 함께 Forma 시작(백그라운드)
en.StillRunning=Forma is still running. Please finish its conversions, close it (icon next to the clock > Quit) and try again.
zh.StillRunning=Forma 仍在运行。请等待转换完成并将其关闭（时钟旁的图标 > 退出），然后重试。
es.StillRunning=Forma sigue en ejecución. Termina las conversiones, ciérralo (icono junto al reloj > Salir) e inténtalo de nuevo.
pt.StillRunning=O Forma ainda está em execução. Conclua as conversões, feche-o (ícone ao lado do relógio > Sair) e tente de novo.
ru.StillRunning=Forma ещё работает. Дождитесь конца конвертации, закройте её (значок у часов > Выход) и попробуйте снова.
de.StillRunning=Forma läuft noch. Bitte die Konvertierungen abschließen, Forma schließen (Symbol neben der Uhr > Beenden) und erneut versuchen.
fr.StillRunning=Forma est encore actif. Terminez les conversions, fermez-le (icône près de l’horloge > Quitter) et réessayez.
ja.StillRunning=Forma はまだ実行中です。変換を終えて Forma を終了し（時計の横のアイコン > 終了）、もう一度お試しください。
ko.StillRunning=Forma가 아직 실행 중입니다. 변환을 마치고 Forma를 종료한 뒤(시계 옆 아이콘 > 종료) 다시 시도하세요.
en.RemoveData=Also delete your Forma settings, log and the downloaded FFmpeg?%n%nYour converted files are not touched.
zh.RemoveData=是否同时删除 Forma 的设置、日志和下载的 FFmpeg？%n%n已转换的文件不受影响。
es.RemoveData=¿Eliminar también los ajustes de Forma, el registro y el FFmpeg descargado?%n%nTus archivos convertidos no se tocan.
pt.RemoveData=Excluir também as configurações do Forma, o registro e o FFmpeg baixado?%n%nSeus arquivos convertidos não são alterados.
ru.RemoveData=Удалить также настройки Forma, журнал и скачанный FFmpeg?%n%nВаши сконвертированные файлы не затрагиваются.
de.RemoveData=Auch Formas Einstellungen, Protokoll und das heruntergeladene FFmpeg löschen?%n%nIhre konvertierten Dateien bleiben unberührt.
fr.RemoveData=Supprimer aussi les paramètres de Forma, le journal et FFmpeg téléchargé ?%n%nVos fichiers convertis ne sont pas touchés.
ja.RemoveData=Forma の設定、ログ、ダウンロードした FFmpeg も削除しますか？%n%n変換したファイルには影響しません。
ko.RemoveData=Forma 설정, 로그, 내려받은 FFmpeg도 삭제할까요?%n%n변환한 파일은 그대로 유지됩니다.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked
; Only offered the first time. Later the switch in Forma's settings decides.
Name: "autostart"; Description: "{cm:Autostart}"; Check: not IsUpgrade

[InstallDelete]
; Libraries of an older version must not stay next to the new ones.
Type: filesandordirs; Name: "{app}\_internal"; Check: IsUpgrade
Type: filesandordirs; Name: "{app}\licenses"; Check: IsUpgrade

[Files]
Source: "..\dist\Forma\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Forma"; Filename: "{app}\Forma.exe"
Name: "{autodesktop}\Forma"; Filename: "{app}\Forma.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "{#RunKey}"; ValueType: string; ValueName: "{#RunValue}"; ValueData: """{app}\Forma.exe"" --background"; Tasks: autostart; Check: not IsUpgrade

[Run]
Filename: "{app}\Forma.exe"; Description: "{cm:LaunchProgram,Forma}"; Flags: nowait postinstall skipifsilent

[Code]
var
  Upgrade, UpgradeKnown: Boolean;

{ Looked up once, before anything is copied. }
function IsUpgrade: Boolean;
begin
  if not UpgradeKnown then begin
    Upgrade := RegKeyExists(HKCU,
      'Software\Microsoft\Windows\CurrentVersion\Uninstall\{6E0E2E5B-4B0C-4C55-9E0B-3C1B7B0F5A11}_is1');
    UpgradeKnown := True;
  end;
  Result := Upgrade;
end;

{ Asks a running Forma to close. It refuses while it is converting, and is never killed. }
function CloseForma: Boolean;
var
  Code, I: Integer;
begin
  Result := not CheckForMutexes('{#Mutex}');
  if Result then
    Exit;
  if FileExists(ExpandConstant('{app}\Forma.exe')) then
    Exec(ExpandConstant('{app}\Forma.exe'), '--quit', '', SW_HIDE, ewWaitUntilTerminated, Code);
  for I := 1 to 100 do begin
    if not CheckForMutexes('{#Mutex}') then begin
      Sleep(500);  { the process ends shortly after its mutex }
      Result := True;
      Exit;
    end;
    Sleep(100);
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  IsUpgrade;
  if not CloseForma then
    Result := CustomMessage('StillRunning');
end;

function InitializeUninstall: Boolean;
begin
  Result := CloseForma;
  if not Result then
    SuppressibleMsgBox(CustomMessage('StillRunning'), mbError, MB_OK, IDOK);
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
var
  Value: String;
begin
  if Step = usUninstall then begin
    { Only our own entry: another copy of Forma may be the one that starts with Windows. }
    if RegQueryStringValue(HKCU, '{#RunKey}', '{#RunValue}', Value) and
       (Pos(Lowercase(ExpandConstant('{app}\Forma.exe')), Lowercase(Value)) > 0) then
      RegDeleteValue(HKCU, '{#RunKey}', '{#RunValue}');
  end;
  if Step = usPostUninstall then
    if SuppressibleMsgBox(CustomMessage('RemoveData'), mbConfirmation,
         MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then begin
      DelTree(ExpandConstant('{userappdata}\FileConverter'), True, True, True);
      DelTree(ExpandConstant('{localappdata}\FileConverter'), True, True, True);
    end;
end;
