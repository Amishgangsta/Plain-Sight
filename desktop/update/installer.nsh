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
; Installers before 1.5.0 left a hidden copy of themselves on the disk. Nothing uses it.
!macro customInstall
  ${if} $installMode == "all"
    SetShellVarContext current
  ${endif}
  Delete "$LOCALAPPDATA\plainsight-updater\installer.exe"
  RMDir "$LOCALAPPDATA\plainsight-updater"
  ${if} $installMode == "all"
    SetShellVarContext all
  ${endif}
!macroend
