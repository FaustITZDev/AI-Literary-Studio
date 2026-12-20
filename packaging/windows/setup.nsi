Unicode True
!include "MUI2.nsh"
!include "x64.nsh"
!include "WinVer.nsh"

Name "AI Literary Studio ${VERSION}"
BrandingText "AI Literary Studio • ${VERSION} • FaustITZDev"
OutFile "${OUTPUT}"
RequestExecutionLevel user
SetCompressor /SOLID lzma
InstallDir "$LOCALAPPDATA\Programs\AI Literary Studio"
ShowInstDetails show
ShowUninstDetails show
VIProductVersion "${VERSION}.0"
VIAddVersionKey /LANG=1033 "ProductName" "AI Literary Studio"
VIAddVersionKey /LANG=1033 "FileDescription" "AI Literary Studio per-user installer"
VIAddVersionKey /LANG=1033 "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=1033 "ProductVersion" "${VERSION}"
VIAddVersionKey /LANG=1033 "LegalCopyright" "FaustITZDev & AI Literary Studio contributors (MIT)"

!define MUI_ICON "${STAGE}/AI Literary Studio.ico"
!define MUI_UNICON "${STAGE}/AI Literary Studio.ico"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN "$INSTDIR\Studio\AI Literary Studio.exe"
!define MUI_FINISHPAGE_RUN_FUNCTION LaunchStudio
!define MUI_FINISHPAGE_RUN_NOTCHECKED
!define MUI_LANGDLL_REGISTRY_ROOT HKCU
!define MUI_LANGDLL_REGISTRY_KEY "Software\AI Literary Studio\Installer"
!define MUI_LANGDLL_REGISTRY_VALUENAME "Language"
!define MUI_WELCOMEPAGE_TEXT "Installs this version for the current Windows user. It does not move your projects or keys.$\r$\nУстановка для текущего пользователя Windows. Проекты и ключи остаются в папке данных."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "${STAGE}/LICENSE"
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Russian"
!insertmacro MUI_LANGUAGE "English"

LangString NeedOS ${LANG_RUSSIAN} "Нужна Windows 10 или 11, x64 (AMD64)."
LangString NeedOS ${LANG_ENGLISH} "Windows 10 or 11 x64 (AMD64) is required."
LangString Busy ${LANG_RUSSIAN} "Сохраните рукопись и закройте все окна Студии. После паузы повторите действие. В версии 1.1 можно выбрать «Закрыть студию» в разделе диагностики. Проекты не изменены."
LangString Busy ${LANG_ENGLISH} "Save and close every Studio window, wait briefly, and try again. In 1.1 use Quit Studio in Diagnostics. Projects were not changed."
LangString DataConflict ${LANG_RUSSIAN} "Папка данных совпадает с папкой программы или находится внутри неё. Установка не меняла эту папку. Выберите отдельную папку данных или используйте portable-версию."
LangString DataConflict ${LANG_ENGLISH} "Your data folder is inside the program folder. Setup left it untouched. Use a separate data folder or the portable edition."
LangString Failed ${LANG_RUSSIAN} "Не удалось установить файлы программы. Проверьте свободное место и права записи, затем повторите. Папка книг не затронута."
LangString Failed ${LANG_ENGLISH} "Program files could not be installed. Check free space and write permissions, then try again. The books folder was not modified."
LangString MissingOwner ${LANG_RUSSIAN} "Структура установки не распознана. Неизвестные файлы оставлены на месте."
LangString MissingOwner ${LANG_ENGLISH} "This installation layout could not be verified. Unknown files were left untouched."

Var StudioGuard
Var ProgramGuard
Var StudioData
Var Candidate
Var Previous
!include "${STAGE}/../uninstall-files.nsh"
!include "${STAGE}/../legacy-files.nsh"

!macro Guard PREFIX
Function ${PREFIX}AcquireGuard
  StrCpy $StudioGuard -1
  StrCpy $ProgramGuard -1
  ReadEnvStr $StudioData "AI_LITERARY_STUDIO_HOME"
  ${If} $StudioData == ""
    ReadEnvStr $StudioData "ALS_HOME"
  ${EndIf}
  ${If} $StudioData == ""
    StrCpy $StudioData "$LOCALAPPDATA\AI Literary Studio"
  ${EndIf}
  GetFullPathName $StudioData "$StudioData"
  !if "${PREFIX}" == "un."
    GetFullPathName $0 "$INSTDIR\.."
  !else
    GetFullPathName $0 "$INSTDIR"
  !endif
  StrCpy $0 "$0\"
  StrCpy $1 "$StudioData\"
  StrLen $2 $0
  StrCpy $1 $1 $2
  StrCmp $0 $1 overlap
  CreateDirectory "$StudioData"
  System::Call 'kernel32::CreateFileW(t "$StudioData\.desktop.lock", i 0xC0000000, i 3, p 0, i 4, i 0x80, p 0) p .r0'
  StrCmp $0 -1 occupied
  StrCpy $StudioGuard $0
  System::Call 'kernel32::LockFile(p $StudioGuard, i 0, i 0, i 1, i 0) i .r1'
  StrCmp $1 0 occupied
  !if "${PREFIX}" == "un."
    GetFullPathName $2 "$INSTDIR\.."
  !else
    GetFullPathName $2 "$INSTDIR"
  !endif
  ClearErrors
  CreateDirectory "$2"
  IfErrors occupied
  System::Call 'kernel32::CreateFileW(t "$2\.studio-program.lock", i 0xC0000000, i 3, p 0, i 4, i 0x80, p 0) p .r0'
  StrCmp $0 -1 occupied
  StrCpy $ProgramGuard $0
  System::Call 'kernel32::LockFile(p $ProgramGuard, i 0, i 0, i 1, i 0) i .r1'
  StrCmp $1 0 occupied
  Return
  occupied:
    Call ${PREFIX}ReleaseGuard
    MessageBox MB_ICONEXCLAMATION|MB_OK "$(Busy)" /SD IDOK
    SetErrorLevel 32
    Quit
  overlap:
    MessageBox MB_ICONEXCLAMATION|MB_OK "$(DataConflict)" /SD IDOK
    SetErrorLevel 87
    Quit
FunctionEnd
Function ${PREFIX}ReleaseGuard
  ${If} $ProgramGuard != -1
    System::Call 'kernel32::CloseHandle(p $ProgramGuard)'
    StrCpy $ProgramGuard -1
  ${EndIf}
  ${If} $StudioGuard != -1
    System::Call 'kernel32::CloseHandle(p $StudioGuard)'
    StrCpy $StudioGuard -1
  ${EndIf}
FunctionEnd
!macroend
!insertmacro Guard ""
!insertmacro Guard "un."

Function .onInit
  SetShellVarContext current
  ${IfNot} ${IsNativeAMD64}
  ${OrIfNot} ${AtLeastWin10}
    MessageBox MB_ICONSTOP|MB_OK "$(NeedOS)" /SD IDOK
    SetErrorLevel 1633
    Quit
  ${EndIf}
  StrCpy $INSTDIR "$LOCALAPPDATA\Programs\AI Literary Studio"
  !insertmacro MUI_LANGDLL_DISPLAY
  Call AcquireGuard
FunctionEnd

Function LaunchStudio
  Call ReleaseGuard
  Exec '"$INSTDIR\Studio\AI Literary Studio.exe"'
FunctionEnd

Section
  SetShellVarContext current
  ClearErrors
  CreateDirectory "$INSTDIR"
  IfErrors failed
  GetTempFileName $Candidate "$INSTDIR"
  IfErrors failed
  Delete "$Candidate"
  CreateDirectory "$Candidate"
  IfErrors failed
  SetOutPath "$Candidate"
  SetOverwrite on
  ClearErrors
  File /r "${STAGE}/*"
  IfErrors clearCandidate
  WriteUninstaller "$Candidate\Uninstall.exe"
  IfErrors clearCandidate
  IfFileExists "$Candidate\AI Literary Studio.exe" 0 clearCandidate
  IfFileExists "$Candidate\runtime\pythonw.exe" 0 clearCandidate
  IfFileExists "$Candidate\app\ui\index.html" 0 clearCandidate
  IfFileExists "$Candidate\Studio-package.txt" 0 clearCandidate
  IfFileExists "$Candidate\Installed workspace policy.txt" 0 clearCandidate
  SetOutPath "$INSTDIR"
  StrCpy $Previous ""
  IfFileExists "$INSTDIR\Studio\*.*" 0 switch
  IfFileExists "$INSTDIR\Studio\Studio-package.txt" 0 ownership
  System::Call 'kernel32::GetFileAttributesW(t "$INSTDIR\Studio") i .r0'
  IntOp $0 $0 & 0x400
  StrCmp $0 0 +2
  Goto ownership
  ClearErrors
  GetTempFileName $Previous "$INSTDIR"
  IfErrors clearCandidate
  Delete "$Previous"
  ClearErrors
  Rename "$INSTDIR\Studio" "$Previous"
  IfErrors clearCandidate
  switch:
    ClearErrors
    Rename "$Candidate" "$INSTDIR\Studio"
    IfErrors rollBack
    SetOutPath "$INSTDIR\Studio"
    CreateShortcut "$DESKTOP\AI Literary Studio.lnk" "$INSTDIR\Studio\AI Literary Studio.exe" "" "$INSTDIR\Studio\AI Literary Studio.ico"
    CreateDirectory "$SMPROGRAMS\AI Literary Studio"
    CreateShortcut "$SMPROGRAMS\AI Literary Studio\AI Literary Studio.lnk" "$INSTDIR\Studio\AI Literary Studio.exe" "" "$INSTDIR\Studio\AI Literary Studio.ico"
    CreateShortcut "$SMPROGRAMS\AI Literary Studio\Uninstall.lnk" "$INSTDIR\Studio\Uninstall.exe"
    ReadRegStr $0 HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\AI Literary Studio" "DisplayVersion"
    ReadRegStr $1 HKCU "Software\AI Literary Studio\Installer" "InstallPath"
    ${If} $0 == "1.0.0"
    ${AndIf} $1 == $INSTDIR
    ${AndIf} ${FileExists} "$INSTDIR\runtime\python314._pth"
    ${AndIf} ${FileExists} "$INSTDIR\AI Literary Studio.exe"
      !insertmacro CleanLegacy "$INSTDIR"
      Delete "$INSTDIR\Uninstall.exe"
    ${EndIf}
    WriteRegStr HKCU "Software\AI Literary Studio\Installer" "InstallPath" "$INSTDIR"
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\AI Literary Studio" "DisplayName" "AI Literary Studio"
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\AI Literary Studio" "DisplayVersion" "${VERSION}"
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\AI Literary Studio" "Publisher" "FaustITZDev"
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\AI Literary Studio" "DisplayIcon" '"$INSTDIR\Studio\AI Literary Studio.ico"'
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\AI Literary Studio" "InstallLocation" "$INSTDIR\Studio"
    WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\AI Literary Studio" "UninstallString" '"$INSTDIR\Studio\Uninstall.exe"'
    WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\AI Literary Studio" "NoModify" 1
    WriteRegDWORD HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\AI Literary Studio" "NoRepair" 1
    ${If} $Previous != ""
      !insertmacro CleanKnown "$Previous"
      RMDir "$Previous"
    ${EndIf}
    SetErrorLevel 0
    Goto done
  rollBack:
    ${If} $Previous != ""
      Rename "$Previous" "$INSTDIR\Studio"
    ${EndIf}
    Goto clearCandidate
  ownership:
    MessageBox MB_ICONEXCLAMATION|MB_OK "$(MissingOwner)" /SD IDOK
  clearCandidate:
    SetOutPath "$INSTDIR"
    !insertmacro CleanKnown "$Candidate"
    RMDir "$Candidate"
  failed:
    MessageBox MB_ICONSTOP|MB_OK "$(Failed)" /SD IDOK
    SetErrorLevel 1
    Quit
  done:
SectionEnd

Function un.onInit
  SetShellVarContext current
  !insertmacro MUI_UNGETLANGUAGE
  IfFileExists "$INSTDIR\Studio-package.txt" 0 invalid
  Call un.AcquireGuard
  Return
  invalid:
    MessageBox MB_ICONEXCLAMATION|MB_OK "$(MissingOwner)" /SD IDOK
    SetErrorLevel 1
    Quit
FunctionEnd

Section "Uninstall"
  SetShellVarContext current
  Delete "$DESKTOP\AI Literary Studio.lnk"
  Delete "$SMPROGRAMS\AI Literary Studio\AI Literary Studio.lnk"
  Delete "$SMPROGRAMS\AI Literary Studio\Uninstall.lnk"
  RMDir "$SMPROGRAMS\AI Literary Studio"
  !insertmacro CleanKnown "$INSTDIR"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "Software\AI Literary Studio\Installer"
  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\AI Literary Studio"
  Call un.ReleaseGuard
  GetFullPathName $0 "$INSTDIR\.."
  Delete "$0\.studio-program.lock"
  RMDir "$0"
  SetErrorLevel 0
SectionEnd
