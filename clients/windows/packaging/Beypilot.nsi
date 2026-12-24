; Beypilot for Windows: the installer and its uninstaller, for the current user
; only and without administrator rights. build.py compiles it with NSIS 3 and
; passes VERSION, ARCH (x64 or arm64), STAGE (the finished files), OUTFILE,
; ICON, PYTHON and BUILD (for signing the uninstaller, see below).
;
; SoluxHub runs it with /S /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER,
; and /UPDATE for an update. NSIS knows /S and ignores the others. It then shows
; no window, asks nothing, does not start Beypilot, and ends with 0 only when
; everything is in place.
;
; The files are unpacked next to the installed ones first. Only then the folders
; change places, so a failed or interrupted installation leaves the old version
; as it was.

Unicode true
!include MUI2.nsh
!include LogicLib.nsh
!include WinMessages.nsh
!include WinVer.nsh
!include x64.nsh

!define APP_ID "com.devsolux.beypilot"
!define FOLDER "$LOCALAPPDATA\Programs\Beypilot"
; SoluxHub finds the installed app only through this key.
!define HUB_KEY "Software\SoluxHub\Apps\${APP_ID}"
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_ID}"
!define SHORTCUT "$SMPROGRAMS\Beypilot.lnk"

Name "Beypilot"
OutFile "${OUTFILE}"
InstallDir "${FOLDER}"
RequestExecutionLevel user
SetCompressor /SOLID lzma
SetCompressorDictSize 32
AllowSkipFiles off
BrandingText "Beypilot ${VERSION}"
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "Beypilot"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "FileDescription" "Beypilot Setup"
VIAddVersionKey "CompanyName" "DevSolux"
VIAddVersionKey "LegalCopyright" "Copyright (c) DevSolux (www.devsolux.com)"

; Signing the uninstaller takes two runs. The first one hands it out, then it is
; signed, and the second run packs the signed copy.
!ifdef EXPORT_UNINSTALLER
  !uninstfinalize '"${PYTHON}" -I "${BUILD}" copy "%1" "${EXPORT_UNINSTALLER}"' = 0
!endif
!ifdef SIGNED_UNINSTALLER
  !uninstfinalize '"${PYTHON}" -I "${BUILD}" copy "${SIGNED_UNINSTALLER}" "%1"' = 0
!endif

!define MUI_ICON "${ICON}"
!define MUI_UNICON "${ICON}"
!define MUI_ABORTWARNING
!insertmacro MUI_PAGE_LICENSE "${STAGE}\LICENSE.txt"
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "Beypilot is installed"
!define MUI_FINISHPAGE_TEXT "Start it from the Start menu: Beypilot.$\r$\n$\r$\nIt is installed in $INSTDIR."
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

; Say why and end with an exit code other than 0.
!macro Fail Text
  DetailPrint "${Text}"
  MessageBox MB_OK|MB_ICONSTOP "${Text}" /SD IDOK
  SetErrorLevel 1
  Quit
!macroend
!define Fail "!insertmacro Fail"

; $3 becomes 1 if the program runs: Windows then lets nobody write to its file.
; (Asking for the error flag clears it, so it cannot carry the answer.)
!macro CheckClosed File
  ${If} ${FileExists} "${File}"
    ClearErrors
    FileOpen $2 "${File}" a
    ${If} ${Errors}
      StrCpy $3 1
    ${Else}
      FileClose $2
    ${EndIf}
  ${EndIf}
!macroend

; Move the installed folder to Beypilot.old once nothing in it runs. A virus
; scanner may hold a file for a moment, so it is tried for five seconds before a
; person is asked to close Beypilot.
!macro MoveAway Un
  Function ${Un}MoveAway
    ${Do}
      StrCpy $1 0
      ${Do}
        StrCpy $3 0
        !insertmacro CheckClosed "$INSTDIR\bin\beypilot-windows.exe"
        !insertmacro CheckClosed "$INSTDIR\brain\python\python.exe"
        ${If} $3 = 0
          ClearErrors
          Rename "$INSTDIR" "$INSTDIR.old"
          ${IfNot} ${Errors}
            Return
          ${EndIf}
        ${EndIf}
        Sleep 250
        IntOp $1 $1 + 1
      ${LoopUntil} $1 >= 20
      MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "Beypilot is still running. Close its windows, also $\"Beypilot brain$\" on the taskbar, then click Retry." /SD IDCANCEL IDRETRY again
      RMDir /r "$INSTDIR.new"
      SetErrorLevel 1
      Quit
      again:
    ${Loop}
  FunctionEnd
!macroend
!insertmacro MoveAway ""
!insertmacro MoveAway "un."

Function .onInit
  SetShellVarContext current
  StrCpy $INSTDIR "${FOLDER}" ; always the same folder, whatever /D says
  ${IfNot} ${AtLeastWin10}
    ${Fail} "Beypilot needs Windows 10 or newer."
  ${EndIf}
!if "${ARCH}" == "arm64"
  ${IfNot} ${IsNativeARM64}
    ${Fail} "This is Beypilot for Windows on Arm. This computer needs the file that ends in windows-x64.exe."
  ${EndIf}
!else
  ${IfNot} ${IsNativeAMD64}
  ${AndIfNot} ${IsNativeARM64}
    ${Fail} "Beypilot needs a 64-bit Windows."
  ${EndIf}
!endif
  System::Call 'kernel32::CreateMutexW(p 0, i 1, w "${APP_ID}.setup") p .r0 ?e'
  Pop $0
  ${If} $0 = 183 ; ERROR_ALREADY_EXISTS
    ${Fail} "Another Beypilot installation is running. Wait until it is finished."
  ${EndIf}
FunctionEnd

Section "Beypilot"
  ; What an interrupted run left: the old version if it stood aside, else rubbish.
  ${If} ${FileExists} "$INSTDIR.old\*.*"
  ${AndIfNot} ${FileExists} "$INSTDIR\*.*"
    Rename "$INSTDIR.old" "$INSTDIR"
  ${EndIf}
  RMDir /r "$INSTDIR.old"
  RMDir /r "$INSTDIR.new"

  ClearErrors
  SetOutPath "$INSTDIR.new"
  File /r "${STAGE}\*.*"
  File "/oname=beypilot.ico" "${ICON}"
  WriteUninstaller "$INSTDIR.new\uninstall.exe"
  ${If} ${Errors}
    SetOutPath "$TEMP"
    RMDir /r "$INSTDIR.new"
    ${Fail} "Beypilot could not be unpacked to $INSTDIR.new. Is there enough free space?"
  ${EndIf}

  SetOutPath "$TEMP" ; the installer itself must not hold a folder that moves
  ${If} ${FileExists} "$INSTDIR\*.*"
    Call MoveAway
  ${EndIf}
  ClearErrors
  Rename "$INSTDIR.new" "$INSTDIR"
  ${If} ${Errors}
    Rename "$INSTDIR.old" "$INSTDIR"
    ${Fail} "Beypilot could not be moved to $INSTDIR."
  ${EndIf}
  RMDir /r "$INSTDIR.old"

  ; bin\ on the user's PATH: beypilot-windows and beypilot-brain.cmd by name.
  ; NSIS cuts long texts off, a PATH too, so Python changes it.
  nsExec::ExecToLog '"$INSTDIR\brain\python\python.exe" -I -B "$INSTDIR\brain\user_path.py" add "$INSTDIR\bin"'
  Pop $0
  ${If} $0 != 0
    ${Fail} "Beypilot is unpacked, but its commands could not be added to PATH ($0). Run this installer again."
  ${EndIf}
  SendMessage ${HWND_BROADCAST} ${WM_SETTINGCHANGE} 0 "STR:Environment" /TIMEOUT=5000

  ClearErrors
  SetOutPath "$INSTDIR" ; the shortcut starts there
  CreateShortcut "${SHORTCUT}" "$INSTDIR\beypilot.cmd" "" "$INSTDIR\beypilot.ico" 0 SW_SHOWNORMAL "" "Start the Beypilot brain and give it tasks"
  SetOutPath "$TEMP"

  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayName" "Beypilot"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\beypilot.ico"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "Publisher" "DevSolux"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKCU "${UNINSTALL_KEY}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegStr HKCU "${UNINSTALL_KEY}" "URLInfoAbout" "https://github.com/devsolux/beypilot"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "HelpLink" "https://github.com/devsolux/beypilot/issues"
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoRepair" 1
  SectionGetSize 0 $0
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "EstimatedSize" $0

  ; Last: from here on SoluxHub takes this version for installed.
  WriteRegStr HKCU "${HUB_KEY}" "Program" "$INSTDIR\beypilot.cmd"
  WriteRegStr HKCU "${HUB_KEY}" "Version" "${VERSION}"
  ${If} ${Errors}
    ${Fail} "Beypilot is unpacked, but Windows did not register it. Run this installer again."
  ${EndIf}
SectionEnd

Function un.onInit
  SetShellVarContext current
  StrCpy $INSTDIR "${FOLDER}" ; never another folder, wherever this file was copied to
FunctionEnd

Section "Uninstall"
  SetOutPath "$TEMP"
  ${If} ${FileExists} "$INSTDIR\*.*"
    RMDir /r "$INSTDIR.old"
    Call un.MoveAway
  ${EndIf}
  DeleteRegKey HKCU "${HUB_KEY}"
  DeleteRegKey HKCU "${UNINSTALL_KEY}"
  Delete "${SHORTCUT}"
  nsExec::ExecToLog '"$INSTDIR.old\brain\python\python.exe" -I -B "$INSTDIR.old\brain\user_path.py" remove "$INSTDIR\bin"'
  Pop $0
  SendMessage ${HWND_BROADCAST} ${WM_SETTINGCHANGE} 0 "STR:Environment" /TIMEOUT=5000
  RMDir /r "$INSTDIR.new"
  RMDir /r "$INSTDIR.old"
  ${If} $0 != 0
    ${Fail} "Beypilot is removed, but $INSTDIR\bin may still be in your PATH ($0)."
  ${EndIf}
SectionEnd
