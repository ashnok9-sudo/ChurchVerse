; Builds Output\ChurchVerse-Setup.exe from dist\ChurchVerse (run by GitHub Actions after the app is built)
#ifndef MyAppVersion
  #define MyAppVersion "2.0.0"
#endif

[Setup]
AppId={{B5B0C6B2-6A53-4B0B-9D0B-4C2C8F7C4F11}
AppName=ChurchVerse
AppVersion={#MyAppVersion}
AppPublisher=ChurchVerse
DefaultDirName={autopf}\ChurchVerse
DefaultGroupName=ChurchVerse
DisableProgramGroupPage=yes
OutputDir=Output
OutputBaseFilename=ChurchVerse-Setup
Compression=lzma2/fast
SolidCompression=no
ArchitecturesInstallIn64BitMode=x64
PrivilegesRequired=admin
UninstallDisplayName=ChurchVerse
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: checkedonce

[Files]
Source: "dist\ChurchVerse\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\ChurchVerse"; Filename: "{app}\ChurchVerse.exe"
Name: "{autodesktop}\ChurchVerse"; Filename: "{app}\ChurchVerse.exe"; Tasks: desktopicon

[Run]
; Lets the OBS / TV / Stage browser pages be opened from other devices on a private network without a firewall prompt.
Filename: "netsh"; Parameters: "advfirewall firewall add rule name=""ChurchVerse"" dir=in action=allow program=""{app}\ChurchVerse.exe"" profile=private enable=yes"; Flags: runhidden; StatusMsg: "Allowing ChurchVerse on your private network..."
Filename: "{app}\ChurchVerse.exe"; Description: "Start ChurchVerse now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "netsh"; Parameters: "advfirewall firewall delete rule name=""ChurchVerse"""; Flags: runhidden
