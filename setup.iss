; =============================================================================
;  DIVIX BIOMETRIC — INSTALLATEUR WINDOWS (Inno Setup 6)
; =============================================================================
;  1. pyinstaller --noconfirm app.spec      -> dist\Divix\Divix.exe
;  2. ISCC.exe setup.iss                    -> dist\installer\Setup-Divix-Biometric-<version>.exe
;
;  Visuels (charte graphique Divix) : installer\images\, régénérables avec
;  installer\generer_images.py si le logo change.
; =============================================================================

#define AppName      "Divix Biometric"
#define AppVersion   "1.0.0"
#define AppPublisher "Divix"
#define AppExeName   "Divix.exe"
#define BuildDir     "dist\Divix"
#define Images       "installer\images"

#if !FileExists(AddBackslash(SourcePath) + BuildDir + "\" + AppExeName)
  #error "dist\Divix\Divix.exe introuvable : lancez d'abord « pyinstaller --noconfirm app.spec »."
#endif

; Chaque visuel existe à toutes les tailles (100 % à 250 %) : Inno Setup prend
; celle qui correspond à l'échelle d'affichage de Windows.
#define ImagesAssistant Images + "\assistant-164x314.bmp," + Images + "\assistant-192x386.bmp," + Images + "\assistant-246x459.bmp," + Images + "\assistant-273x556.bmp," + Images + "\assistant-328x604.bmp," + Images + "\assistant-355x700.bmp," + Images + "\assistant-410x797.bmp"
#define ImagesEntete Images + "\entete-55x55.bmp," + Images + "\entete-64x68.bmp," + Images + "\entete-83x80.bmp," + Images + "\entete-92x97.bmp," + Images + "\entete-110x106.bmp," + Images + "\entete-119x123.bmp," + Images + "\entete-138x140.bmp"

[Setup]
; Ne jamais changer AppId : c'est lui qui permet les mises à jour par-dessus
; une version déjà installée.
AppId={{66E9C0E1-5D78-4D47-91E8-3126CFF2E07F}}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppCopyright=© 2026 Divix

; Fiche « Propriétés » de l'installateur dans l'Explorateur
VersionInfoVersion={#AppVersion}
VersionInfoProductName={#AppName}
VersionInfoProductVersion={#AppVersion}
VersionInfoCompany={#AppPublisher}
VersionInfoDescription=Installateur de {#AppName}
VersionInfoCopyright=© 2026 Divix

; Installation pour l'utilisateur courant : aucun droit administrateur requis
; et le dossier reste accessible en écriture (rapports PDF, configuration).
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0

; Apparence
WizardStyle=modern
DisableWelcomePage=no
WizardImageFile={#ImagesAssistant}
WizardSmallImageFile={#ImagesEntete}
SetupIconFile={#Images}\divix.ico
ShowLanguageDialog=no

; Désinstallation (Paramètres > Applications)
UninstallDisplayName={#AppName}
UninstallDisplayIcon={app}\{#AppExeName}

; Ferme Divix s'il tourne pendant une mise à jour.
CloseApplications=yes
RestartApplications=no

OutputDir=dist\installer
OutputBaseFilename=Setup-Divix-Biometric-{#AppVersion}
Compression=lzma2/ultra64
SolidCompression=yes

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Messages]
WelcomeLabel1=Bienvenue dans l'installation de [name]
WelcomeLabel2=Cet assistant va installer [name/ver] sur votre ordinateur.%n%n[name] centralise les pointages de vos pointeuses biométriques, les emplois du temps et les rapports de présence.%n%nIl est recommandé de fermer les autres applications avant de continuer.
FinishedHeadingLabel=Installation de [name] terminée
FinishedLabelNoIcons=[name] est installé sur votre ordinateur.
FinishedLabel=[name] est installé sur votre ordinateur. Vous pouvez le lancer depuis le menu Démarrer.
ClickFinish=Cliquez sur Terminer pour quitter l'assistant.

[Tasks]
Name: "desktopicon"; Description: "Créer un raccourci sur le Bureau"; GroupDescription: "Raccourcis :"
Name: "demarrage"; Description: "Lancer {#AppName} au démarrage de Windows (fenêtre masquée)"; GroupDescription: "Démarrage :"

[Registry]
; Démarrage à l'ouverture de session, sans droits administrateur. Avec
; --demarrage, la fenêtre est créée masquée : le serveur et la synchronisation
; des pointeuses tournent ; un clic sur l'icône Divix l'affiche. Retiré à la
; désinstallation.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "{#AppName}"; ValueData: """{app}\{#AppExeName}"" --demarrage"; Flags: uninsdeletevalue; Tasks: demarrage

[Dirs]
Name: "{app}\uploads"

[Files]
Source: "{#BuildDir}\*"; DestDir: "{app}"; Excludes: ".env"; Flags: ignoreversion recursesubdirs createallsubdirs
; Configuration (base de données) : installée une seule fois, jamais écrasée
; par une mise à jour ni supprimée à la désinstallation.
Source: "{#BuildDir}\.env"; DestDir: "{app}"; Flags: onlyifdoesntexist uninsneveruninstall skipifsourcedoesntexist

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; Comment: "Gestion des présences biométriques"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; Comment: "Gestion des présences biométriques"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; Description: "Lancer {#AppName}"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
; Fichiers créés après l'installation (rapports PDF, caches) : sans cela, le
; dossier de l'application resterait après la désinstallation.
Type: filesandordirs; Name: "{app}\uploads"
Type: filesandordirs; Name: "{app}\_internal\uploads"
Type: filesandordirs; Name: "{app}\_internal\programme\uploads"
Type: filesandordirs; Name: "{app}\_internal\__pycache__"

[Code]
// Divix tourne sans fenêtre : on l'arrête avant de remplacer ou de
// supprimer ses fichiers (mise à jour, désinstallation).
procedure ArreterDivix;
var
  Code: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM {#AppExeName}', '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  ArreterDivix;
  Result := '';
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    ArreterDivix;
end;
