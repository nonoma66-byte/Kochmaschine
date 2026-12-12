#define AppName "KochmaschinePY"
#ifndef AppVersion
  #define AppVersion "0.1.0.0"
#endif
#define AppExeName "KochmaschinePY.exe"

; Typst nutzt einen festen Dateinamen, daher zeigt /latest/download/ automatisch auf das aktuellste Release
#define TypstUrl "https://github.com/typst/typst/releases/latest/download/typst-x86_64-pc-windows-msvc.zip"

[Setup]
AppId={{C5454631-E882-40D7-8B58-9A419DBF9845}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
OutputDir=dist_installer
OutputBaseFilename=KochmaschinePY_Setup
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=assets\app.ico
UninstallDisplayIcon={app}\{#AppExeName}

; Komplett ohne Administratorrechte (installiert in %LOCALAPPDATA%\Programs\KochmaschinePY)
PrivilegesRequired=lowest
ChangesAssociations=yes
ChangesEnvironment=yes

; Lizenzseite (mit Pflicht-Haekchen)
LicenseFile=..\LICENSE

[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "assoc_cook"; Description: "Cooklang-Rezepte (.cook) mit {#AppName} verknuepfen"; GroupDescription: "Dateiverknuepfungen:"
Name: "assoc_menu"; Description: "Wochenplaene (.menu) mit {#AppName} verknuepfen"; GroupDescription: "Dateiverknuepfungen:"

; Optionaler Direkt-Download fuer den Alltagsdruck (erscheint nur, wenn Typst noch fehlt)
Name: "install_typst"; Description: "Typst (aktuell) direkt herunterladen && installieren (Empfohlen: Rezept-, Einkaufslisten- && Etikettendruck)"; GroupDescription: "Optionale Druck-Werkzeuge (Benutzerbereich, Internet erforderlich):"; Check: NeedsTypst

[Files]
Source: "build_nuitka\main.dist\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"; IconFilename: "{app}\assets\app.ico"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; IconFilename: "{app}\assets\app.ico"; Tasks: desktopicon

[Registry]
; Benutzer-Dateiverknuepfung fuer .cook (HKA = HKCU bei PrivilegesRequired=lowest, keine Admin-Rechte noetig)
Root: HKA; Subkey: "Software\Classes\.cook"; ValueType: string; ValueName: ""; ValueData: "KochmaschinePY.CookFile"; Flags: uninsdeletevalue; Tasks: assoc_cook
Root: HKA; Subkey: "Software\Classes\KochmaschinePY.CookFile"; ValueType: string; ValueName: ""; ValueData: "Cooklang-Rezept ({#AppName})"; Flags: uninsdeletekey; Tasks: assoc_cook
Root: HKA; Subkey: "Software\Classes\KochmaschinePY.CookFile\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\assets\app.ico,0"; Tasks: assoc_cook
Root: HKA; Subkey: "Software\Classes\KochmaschinePY.CookFile\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExeName}"" ""%1"""; Tasks: assoc_cook

; Benutzer-Dateiverknuepfung fuer .menu (Cooklang-Wochenplan)
Root: HKA; Subkey: "Software\Classes\.menu"; ValueType: string; ValueName: ""; ValueData: "KochmaschinePY.MenuFile"; Flags: uninsdeletevalue; Tasks: assoc_menu
Root: HKA; Subkey: "Software\Classes\KochmaschinePY.MenuFile"; ValueType: string; ValueName: ""; ValueData: "Cooklang-Wochenplan ({#AppName})"; Flags: uninsdeletekey; Tasks: assoc_menu
Root: HKA; Subkey: "Software\Classes\KochmaschinePY.MenuFile\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\assets\app.ico,0"; Tasks: assoc_menu
Root: HKA; Subkey: "Software\Classes\KochmaschinePY.MenuFile\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExeName}"" ""%1"""; Tasks: assoc_menu

[Run]
; 1. Heruntergeladenes Typst-ZIP nach %LOCALAPPDATA%\Typst entpacken
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -Command ""Expand-Archive -Path '{tmp}\typst.zip' -DestinationPath '{tmp}\typst_extract' -Force; New-Item -ItemType Directory -Force -Path '{localappdata}\Typst' | Out-Null; Get-ChildItem -Path '{tmp}\typst_extract' -Filter 'typst.exe' -Recurse | Select-Object -First 1 | Copy-Item -Destination '{localappdata}\Typst\typst.exe' -Force"""; StatusMsg: "Entpacke Typst nach %LOCALAPPDATA%\Typst..."; Tasks: install_typst; Check: HasTempFile('typst.zip'); Flags: runhidden waituntilterminated

; 2. Hauptprogramm am Ende optional starten
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[Code]
var
  DownloadPage: TDownloadWizardPage;

function HasExeInPath(const ExeName: string): Boolean;
begin
  Result := FileSearch(ExeName, GetEnv('PATH')) <> '';
end;

function NeedsTypst: Boolean;
begin
  Result := (not HasExeInPath('typst.exe')) and
            (not FileExists(ExpandConstant('{localappdata}\Typst\typst.exe')));
end;

function HasTempFile(const FileName: string): Boolean;
begin
  Result := FileExists(ExpandConstant('{tmp}\' + FileName));
end;

function OnDownloadProgress(const Url, FileName: String; const Progress, ProgressMax: Int64): Boolean;
begin
  if Progress = ProgressMax then
    Log(Format('Download abgeschlossen: %s', [FileName]));
  Result := True;
end;

procedure InitializeWizard;
begin
  DownloadPage := CreateDownloadPage(
    SetupMessage(msgWizardPreparing),
    SetupMessage(msgPreparingDesc),
    @OnDownloadProgress
  );
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  NeedDownload: Boolean;
begin
  Result := True;
  if CurPageID = wpReady then
  begin
    DownloadPage.Clear;
    NeedDownload := False;

    if WizardIsTaskSelected('install_typst') then
    begin
      DownloadPage.Add('{#TypstUrl}', 'typst.zip', '');
      NeedDownload := True;
    end;

    if NeedDownload then
    begin
      DownloadPage.Show;
      try
        try
          DownloadPage.Download;
          Result := True;
        except
          if DownloadPage.AbortedByUser then
            Log('Download vom Benutzer abgebrochen.')
          else
            SuppressibleMsgBox(
              'Der Download von Typst ist fehlgeschlagen:' + #13#10 +
              GetExceptionMessage + #13#10#13#10 +
              'Du kannst das Haekchen auf der vorherigen Seite abwaehlen und Typst spaeter nachinstallieren.',
              mbError, MB_OK, IDOK
            );
          Result := False;
        end;
      finally
        DownloadPage.Hide;
      end;
    end;
  end;
end;

procedure AddDirToUserPath(const DirPath: string);
var
  OrigPath, CheckPath: string;
begin
  if not RegQueryStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', OrigPath) then
    OrigPath := '';

  CheckPath := ';' + Lowercase(OrigPath) + ';';
  if Pos(';' + Lowercase(DirPath) + ';', CheckPath) > 0 then
    Exit;

  if (OrigPath <> '') and (OrigPath[Length(OrigPath)] <> ';') then
    OrigPath := OrigPath + ';';

  RegWriteExpandStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', OrigPath + DirPath);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    if WizardIsTaskSelected('install_typst') and HasTempFile('typst.zip') then
      AddDirToUserPath(ExpandConstant('{localappdata}\Typst'));
  end;
end;
