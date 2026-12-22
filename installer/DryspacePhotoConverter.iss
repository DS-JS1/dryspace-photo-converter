; Dryspace Photo Converter (friends edition) - Inno Setup script. Per-user install, no admin rights.
; Build with: iscc /DAppVersion=1.0.0 installer\DryspacePhotoConverter.iss   (Build.ps1 does this)
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
#define AppName "Dryspace Photo Converter"

[Setup]
AppId={{B7C4F0D2-5E1A-4C8B-9A63-D2F1E8A47C10}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Dryspace Solutions
AppPublisherURL=https://github.com/DS-JS1/dryspace-photo-converter
AppSupportURL=https://github.com/DS-JS1/dryspace-photo-converter
DefaultDirName={autopf}\Dryspace Photo Converter
DefaultGroupName=Dryspace Photo Converter
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=DryspacePhotoConverter_Setup_{#AppVersion}
SetupIconFile=..\icon.ico
UninstallDisplayIcon={app}\DryspacePhotoConverter.exe
LicenseFile=..\installer\terms.txt
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "Add an icon to the Desktop"; GroupDescription: "Shortcuts:"
Name: "sendto"; Description: "Add to the right-click ""Send to"" menu"; GroupDescription: "Shortcuts:"
Name: "contextmenu"; Description: "Add Dryspace Photos to the right-click menu for photos, folders, zips and PDFs"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\build\DryspacePhotoConverter.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\media\Dryspace_Photo_Converter_User_Guide.mp4"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD_PARTY_NOTICES.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Dryspace Photo Converter"; Filename: "{app}\DryspacePhotoConverter.exe"
Name: "{autodesktop}\Dryspace Photo Converter"; Filename: "{app}\DryspacePhotoConverter.exe"; Tasks: desktopicon
Name: "{usersendto}\Dryspace Photo Converter"; Filename: "{app}\DryspacePhotoConverter.exe"; Tasks: sendto

[Registry]
Root: HKCU; Subkey: "Software\Classes\Directory\shell\DryspacePhotoFriendsOpen"; ValueType: string; ValueName: ""; ValueData: "Dryspace Photos: sort, rename and convert"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\Directory\shell\DryspacePhotoFriendsOpen"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\DryspacePhotoConverter.exe"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\Directory\shell\DryspacePhotoFriendsOpen\command"; ValueType: string; ValueName: ""; ValueData: """{app}\DryspacePhotoConverter.exe"" ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\Directory\shell\DryspacePhotoFriendsNow"; ValueType: string; ValueName: ""; ValueData: "Dryspace Photos: convert to JPG now"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\Directory\shell\DryspacePhotoFriendsNow"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\DryspacePhotoConverter.exe"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\Directory\shell\DryspacePhotoFriendsNow\command"; ValueType: string; ValueName: ""; ValueData: """{app}\DryspacePhotoConverter.exe"" --auto ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\Directory\Background\shell\DryspacePhotoFriendsOpen"; ValueType: string; ValueName: ""; ValueData: "Dryspace Photos: sort, rename and convert"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\Directory\Background\shell\DryspacePhotoFriendsOpen"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\DryspacePhotoConverter.exe"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\Directory\Background\shell\DryspacePhotoFriendsOpen\command"; ValueType: string; ValueName: ""; ValueData: """{app}\DryspacePhotoConverter.exe"" ""%V"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\Directory\Background\shell\DryspacePhotoFriendsNow"; ValueType: string; ValueName: ""; ValueData: "Dryspace Photos: convert to JPG now"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\Directory\Background\shell\DryspacePhotoFriendsNow"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\DryspacePhotoConverter.exe"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\Directory\Background\shell\DryspacePhotoFriendsNow\command"; ValueType: string; ValueName: ""; ValueData: """{app}\DryspacePhotoConverter.exe"" --auto ""%V"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\DryspacePhotoFriendsOpen"; ValueType: string; ValueName: ""; ValueData: "Dryspace Photos: sort, rename and convert"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\DryspacePhotoFriendsOpen"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\DryspacePhotoConverter.exe"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\DryspacePhotoFriendsOpen\command"; ValueType: string; ValueName: ""; ValueData: """{app}\DryspacePhotoConverter.exe"" ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\DryspacePhotoFriendsNow"; ValueType: string; ValueName: ""; ValueData: "Dryspace Photos: convert to JPG now"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\DryspacePhotoFriendsNow"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\DryspacePhotoConverter.exe"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heic\shell\DryspacePhotoFriendsNow\command"; ValueType: string; ValueName: ""; ValueData: """{app}\DryspacePhotoConverter.exe"" --auto ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\DryspacePhotoFriendsOpen"; ValueType: string; ValueName: ""; ValueData: "Dryspace Photos: sort, rename and convert"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\DryspacePhotoFriendsOpen"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\DryspacePhotoConverter.exe"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\DryspacePhotoFriendsOpen\command"; ValueType: string; ValueName: ""; ValueData: """{app}\DryspacePhotoConverter.exe"" ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\DryspacePhotoFriendsNow"; ValueType: string; ValueName: ""; ValueData: "Dryspace Photos: convert to JPG now"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\DryspacePhotoFriendsNow"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\DryspacePhotoConverter.exe"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.heif\shell\DryspacePhotoFriendsNow\command"; ValueType: string; ValueName: ""; ValueData: """{app}\DryspacePhotoConverter.exe"" --auto ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\DryspacePhotoFriendsOpen"; ValueType: string; ValueName: ""; ValueData: "Dryspace Photos: sort, rename and convert"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\DryspacePhotoFriendsOpen"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\DryspacePhotoConverter.exe"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\DryspacePhotoFriendsOpen\command"; ValueType: string; ValueName: ""; ValueData: """{app}\DryspacePhotoConverter.exe"" ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\DryspacePhotoFriendsNow"; ValueType: string; ValueName: ""; ValueData: "Dryspace Photos: convert to JPG now"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\DryspacePhotoFriendsNow"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\DryspacePhotoConverter.exe"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpg\shell\DryspacePhotoFriendsNow\command"; ValueType: string; ValueName: ""; ValueData: """{app}\DryspacePhotoConverter.exe"" --auto ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\DryspacePhotoFriendsOpen"; ValueType: string; ValueName: ""; ValueData: "Dryspace Photos: sort, rename and convert"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\DryspacePhotoFriendsOpen"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\DryspacePhotoConverter.exe"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\DryspacePhotoFriendsOpen\command"; ValueType: string; ValueName: ""; ValueData: """{app}\DryspacePhotoConverter.exe"" ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\DryspacePhotoFriendsNow"; ValueType: string; ValueName: ""; ValueData: "Dryspace Photos: convert to JPG now"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\DryspacePhotoFriendsNow"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\DryspacePhotoConverter.exe"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.jpeg\shell\DryspacePhotoFriendsNow\command"; ValueType: string; ValueName: ""; ValueData: """{app}\DryspacePhotoConverter.exe"" --auto ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\DryspacePhotoFriendsOpen"; ValueType: string; ValueName: ""; ValueData: "Dryspace Photos: sort, rename and convert"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\DryspacePhotoFriendsOpen"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\DryspacePhotoConverter.exe"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\DryspacePhotoFriendsOpen\command"; ValueType: string; ValueName: ""; ValueData: """{app}\DryspacePhotoConverter.exe"" ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\DryspacePhotoFriendsNow"; ValueType: string; ValueName: ""; ValueData: "Dryspace Photos: convert to JPG now"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\DryspacePhotoFriendsNow"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\DryspacePhotoConverter.exe"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.png\shell\DryspacePhotoFriendsNow\command"; ValueType: string; ValueName: ""; ValueData: """{app}\DryspacePhotoConverter.exe"" --auto ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\DryspacePhotoFriendsOpen"; ValueType: string; ValueName: ""; ValueData: "Dryspace Photos: sort, rename and convert"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\DryspacePhotoFriendsOpen"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\DryspacePhotoConverter.exe"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\DryspacePhotoFriendsOpen\command"; ValueType: string; ValueName: ""; ValueData: """{app}\DryspacePhotoConverter.exe"" ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\DryspacePhotoFriendsNow"; ValueType: string; ValueName: ""; ValueData: "Dryspace Photos: convert to JPG now"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\DryspacePhotoFriendsNow"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\DryspacePhotoConverter.exe"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.webp\shell\DryspacePhotoFriendsNow\command"; ValueType: string; ValueName: ""; ValueData: """{app}\DryspacePhotoConverter.exe"" --auto ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\DryspacePhotoFriendsOpen"; ValueType: string; ValueName: ""; ValueData: "Dryspace Photos: sort, rename and convert"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\DryspacePhotoFriendsOpen"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\DryspacePhotoConverter.exe"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\DryspacePhotoFriendsOpen\command"; ValueType: string; ValueName: ""; ValueData: """{app}\DryspacePhotoConverter.exe"" ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\DryspacePhotoFriendsNow"; ValueType: string; ValueName: ""; ValueData: "Dryspace Photos: convert to JPG now"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\DryspacePhotoFriendsNow"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\DryspacePhotoConverter.exe"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.zip\shell\DryspacePhotoFriendsNow\command"; ValueType: string; ValueName: ""; ValueData: """{app}\DryspacePhotoConverter.exe"" --auto ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\DryspacePhotoFriendsOpen"; ValueType: string; ValueName: ""; ValueData: "Dryspace Photos: sort, rename and convert"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\DryspacePhotoFriendsOpen"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\DryspacePhotoConverter.exe"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\DryspacePhotoFriendsOpen\command"; ValueType: string; ValueName: ""; ValueData: """{app}\DryspacePhotoConverter.exe"" ""%1"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\DryspacePhotoFriendsNow"; ValueType: string; ValueName: ""; ValueData: "Dryspace Photos: convert to JPG now"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\DryspacePhotoFriendsNow"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\DryspacePhotoConverter.exe"""; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\DryspacePhotoFriendsNow\command"; ValueType: string; ValueName: ""; ValueData: """{app}\DryspacePhotoConverter.exe"" --auto ""%1"""; Tasks: contextmenu

[Run]
Filename: "{app}\DryspacePhotoConverter.exe"; Description: "Open the Dryspace Photo Converter now"; Flags: nowait postinstall skipifsilent
