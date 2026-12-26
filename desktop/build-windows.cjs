// ============================================================
// ORIGINAL SOFTWARE
//
// Creator: Randy Vickers
// Software Architect: Randy Vickers
// Copyright (c) 2026 Randy Vickers
//
// License: MIT (see the LICENSE file)
// PlainSight is distributed under the MIT License, permitting use,
// modification, redistribution, and commercial application, subject to
// preservation of the original copyright and license notices.
// ============================================================
// Builds the Windows installer (NSIS) on Linux without 32-bit Wine.
//
// electron-builder makes the NSIS uninstaller by running the installer stub under Wine (32-bit),
// except on macOS 10.15+, where it extracts the uninstaller with its own JavaScript reader
// (UninstallerReader). This script makes electron-builder take that JavaScript path here too.
// The program's icon and version details are set by scripts/after-pack.cjs (also without Wine).
const macos = require('app-builder-lib/out/util/macosVersion');
macos.isMacOsCatalina = () => true;
const { build, Platform } = require('electron-builder');

build({ targets: Platform.WINDOWS.createTarget(), publish: 'never' })
  .then((files) => { for (const f of files) console.log(`built ${f}`); })
  .catch((e) => { console.error(e); process.exit(1); });
