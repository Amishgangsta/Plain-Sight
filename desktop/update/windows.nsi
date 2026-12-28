; ============================================================
; ORIGINAL SOFTWARE
;
; Creator: Randy Vickers
; Software Architect: Randy Vickers
; Copyright (c) 2026 Randy Vickers
;
; License: MIT (see the LICENSE file)
; PlainSight is distributed under the MIT License, permitting use,
; modification, redistribution, and commercial application, subject to
; preservation of the original copyright and license notices.
; ============================================================
; The Windows update: finds the installed PlainSight and lets the Python inside it run the update program.
Unicode true
SetCompress off
!include LogicLib.nsh
!include FileFunc.nsh
!include MUI2.nsh
Name "PlainSight ${VERSION}"
OutFile "${OUT}"
RequestExecutionLevel user
ShowInstDetails nevershow
AutoCloseWindow true
VIProductVersion "${VERSION}.0"
VIAddVersionKey ProductName "PlainSight"
VIAddVersionKey FileDescription "PlainSight update"
VIAddVersionKey ProductVersion "${VERSION}"
VIAddVersionKey FileVersion "${VERSION}"
VIAddVersionKey LegalCopyright "Copyright (c) 2026 Randy Vickers. MIT License."
!define MUI_ICON "${ICON}"
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
Var Options   ; how it was started
Var Open      ; what PlainSight was showing, to open it again
Var Result    ; where PlainSight looks for the outcome
Var Words     ; the language PlainSight speaks
Var Asked     ; set in the copy that runs with permission: a number that marks its answer
Var Python
Var Code
Var Outcome   ; what stopped the update, or nothing
Var Shown     ; the outcome in the person's language

Function .onInit
  SetRegView 64
  InitPluginsDir
  ${GetParameters} $Options
  ${GetOptions} $Options "/LANGUAGE=" $Words
  ${GetOptions} $Options "/ASKED=" $Asked
  ${If} $Asked != ""
    ; With permission, only the copy that was installed for everybody is touched, where Windows itself says it is.
    ; Nothing the person who started this can choose is used, because the Python in that folder runs next.
    SetSilent silent
    StrCpy $INSTDIR ""
    ReadRegStr $INSTDIR HKLM "Software\${KEY}" "InstallLocation"
  ${Else}
    ${GetOptions} $Options "/DIR=" $INSTDIR
    ${GetOptions} $Options "/OPEN=" $Open
    ${GetOptions} $Options "/RESULT=" $Result
    ${If} $INSTDIR == ""
      ReadRegStr $INSTDIR HKCU "Software\${KEY}" "InstallLocation"
    ${EndIf}
    ${If} $INSTDIR == ""
      ReadRegStr $INSTDIR HKLM "Software\${KEY}" "InstallLocation"
    ${EndIf}
  ${EndIf}
  ${If} $INSTDIR == ""
  ${OrIfNot} ${FileExists} "$INSTDIR\PlainSight.exe"
    MessageBox MB_OK|MB_ICONEXCLAMATION "No PlainSight was found. Get the full version instead.$\r$\nhttps://github.com/Amishgangsta/Plain-Sight/releases/latest" /SD IDOK
    SetErrorLevel 1
    Quit
  ${EndIf}
FunctionEnd

Section
  ${If} $Asked == ""
    ClearErrors
    FileOpen $0 "$INSTDIR\.plainsight-write-test" w
    ${If} ${Errors}
      ; Installed for everybody: this program starts itself again with permission. The answer comes through a place
      ; in the registry that only a program with permission can write.
      System::Call 'kernel32::GetTickCount() i .r1'
      ClearErrors
      ExecShellWait "runas" "$EXEPATH" '/ASKED=$1 /LANGUAGE=$Words'
      ReadRegStr $2 HKLM "Software\${KEY}" "UpdateAsked"
      ${If} $2 == $1
        ReadRegStr $Outcome HKLM "Software\${KEY}" "UpdateOutcome"
        ReadRegStr $Shown HKLM "Software\${KEY}" "UpdateShown"
      ${Else}
        StrCpy $Outcome "Permission was not given."
        StrCpy $Shown $Outcome
      ${EndIf}
      Goto finished
    ${EndIf}
    FileClose $0
    Delete "$INSTDIR\.plainsight-write-test"
  ${EndIf}

  SetOutPath $PLUGINSDIR
  File "/oname=update.zip" "${PAYLOAD}"
  StrCpy $Python "$INSTDIR\resources\python"
  !ifdef COPY_PYTHON
    CopyFiles /SILENT "$Python" "$PLUGINSDIR"
    StrCpy $Python "$PLUGINSDIR\python"
  !endif
  System::Call 'kernel32::SetEnvironmentVariable(t "PLAINSIGHT_LANGUAGE", t "$Words")'
  ${Do}
    Delete "$PLUGINSDIR\result.ini"
    nsExec::Exec '"$Python\python.exe" -I -B -X utf8 "$PLUGINSDIR\update.zip" --kind windows --place "$INSTDIR" --wait 20 --result "$PLUGINSDIR\result.ini"'
    Pop $Code
    ; This maker of installers can't read or write Unicode text files, but Windows' own settings files work.
    ReadINIStr $Outcome "$PLUGINSDIR\result.ini" "update" "outcome"
    ReadINIStr $Shown "$PLUGINSDIR\result.ini" "update" "shown"
    ${If} $Shown == ""
      StrCpy $Outcome "The update could not be finished. Try again, or get the full version."
      StrCpy $Shown $Outcome
    ${EndIf}
    ${If} $Code != 3
      ${ExitDo}
    ${EndIf}
    MessageBox MB_RETRYCANCEL|MB_ICONINFORMATION "$Shown" /SD IDCANCEL IDRETRY +2
    ${ExitDo}
  ${Loop}
  SetOutPath $TEMP

  ${If} $Asked != ""
    WriteRegStr HKLM "Software\${KEY}" "UpdateOutcome" "$Outcome"
    WriteRegStr HKLM "Software\${KEY}" "UpdateShown" "$Shown"
    WriteRegStr HKLM "Software\${KEY}" "UpdateAsked" "$Asked"
    Return
  ${EndIf}

finished:
  ${If} $Result != ""
    ; The two first bytes make it a Unicode file.
    FileOpen $0 "$Result" w
    FileWriteByte $0 255
    FileWriteByte $0 254
    FileClose $0
    WriteINIStr "$Result" "update" "outcome" "$Outcome"
    WriteINIStr "$Result" "update" "shown" "$Shown"
  ${EndIf}
  ClearErrors
  ${GetOptions} $Options "/FROMAPP" $3
  ${IfNot} ${Errors}
    ; PlainSight opens again and tells the outcome itself.
    ${If} $Open == ""
      Exec '"$INSTDIR\PlainSight.exe"'
    ${Else}
      Exec '"$INSTDIR\PlainSight.exe" "$Open"'
    ${EndIf}
  ${ElseIf} $Outcome == ""
  ${OrIf} $Outcome == "PlainSight is up to date."
    MessageBox MB_OK|MB_ICONINFORMATION "$Shown" /SD IDOK
  ${Else}
    MessageBox MB_OK|MB_ICONEXCLAMATION "$Shown$\r$\nhttps://github.com/Amishgangsta/Plain-Sight/releases/latest" /SD IDOK
    SetErrorLevel 1
  ${EndIf}
SectionEnd
