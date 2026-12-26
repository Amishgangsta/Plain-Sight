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
// electron-builder afterPack hook: on Windows builds, sets the program icon and version details
// in PlainSight.exe with resedit (plain JavaScript), so a Windows installer can be built on Linux
// without Wine. electron-builder's own editing step (which needs Wine) is turned off with
// win.signAndEditExecutable = false.
const { readFileSync, readdirSync, writeFileSync } = require('node:fs');
const { join } = require('node:path');

/** A .ico file holding the PNG icons (PNG entries are valid in .ico since Windows Vista). */
function makeIco(root) {
  const sizes = [16, 32, 64, 128, 256];
  const pngs = sizes.map((s) => readFileSync(join(root, 'build', 'icons', `${s}x${s}.png`)));
  const header = Buffer.alloc(6 + 16 * pngs.length);
  header.writeUInt16LE(0, 0); header.writeUInt16LE(1, 2); header.writeUInt16LE(pngs.length, 4);
  let offset = header.length;
  pngs.forEach((png, i) => {
    const e = 6 + 16 * i, s = sizes[i] === 256 ? 0 : sizes[i];
    header.writeUInt8(s, e); header.writeUInt8(s, e + 1); header.writeUInt8(0, e + 2); header.writeUInt8(0, e + 3);
    header.writeUInt16LE(1, e + 4); header.writeUInt16LE(32, e + 6);
    header.writeUInt32LE(png.length, e + 8); header.writeUInt32LE(offset, e + 12);
    offset += png.length;
  });
  return Buffer.concat([header, ...pngs]);
}

/** Stop the build when the Python and the parsers inside are not this platform's own. */
function checkContents(context) {
  const { Arch } = require('electron-builder');
  const name = context.electronPlatformName, arm = context.arch === Arch.arm64;
  const res = name === 'darwin' ? join(context.appOutDir, `${context.packager.appInfo.productFilename}.app`, 'Contents', 'Resources') : join(context.appOutDir, 'resources');
  const site = name === 'win32' ? 'python/Lib/site-packages' : 'python/lib/python3.12/site-packages';
  const files = { win32: ['python/python.exe', 'libclang.dll'], darwin: ['python/bin/python3.12', 'libclang.dylib'], linux: ['python/bin/python3.12', 'libclang.so'] }[name];
  const kind = (b) => b.readUInt32BE(0) === 0x7f454c46 && b.readUInt16LE(18) === 62 ? 'linux'
    : b.readUInt16BE(0) === 0x4d5a && b.readUInt16LE(b.readUInt32LE(60) + 4) === 0x8664 ? 'win32'
    : b.readUInt32LE(0) === 0xfeedfacf ? (b.readUInt32LE(4) === 0x0100000c ? 'darwin arm64' : 'darwin x64') : 'unknown';
  const wanted = name === 'darwin' ? `darwin ${arm ? 'arm64' : 'x64'}` : name;
  const grammars = readdirSync(join(res, site, 'plainsight_grammars')).map((f) => `${site}/plainsight_grammars/${f}`);
  if (grammars.length !== 30) throw new Error(`30 language parsers expected, ${grammars.length} found`);
  for (const f of [files[0], `${site}/clang/native/${files[1]}`, ...grammars]) {
    const found = kind(readFileSync(join(res, f)));
    if (found !== wanted) throw new Error(`${f} is for ${found}, not ${wanted}`);
  }
  console.log(`  • contents checked  platform=${wanted}`);
}

exports.default = async function afterPack(context) {
  checkContents(context);
  if (context.electronPlatformName !== 'win32') return;
  const ResEdit = await import('resedit');
  const info = context.packager.appInfo;
  const exe = join(context.appOutDir, `${info.productFilename}.exe`);
  const root = context.packager.projectDir;
  const pe = ResEdit.NtExecutable.from(readFileSync(exe), { ignoreCert: true });
  const res = ResEdit.NtExecutableResource.from(pe);
  const ico = ResEdit.Data.IconFile.from(makeIco(root));
  const groups = ResEdit.Resource.IconGroupEntry.fromEntries(res.entries);
  const groupId = groups[0]?.id ?? 1, lang = groups[0]?.lang ?? 1033;
  ResEdit.Resource.IconGroupEntry.replaceIconsForResource(res.entries, groupId, lang, ico.icons.map((i) => i.data));
  const versions = ResEdit.Resource.VersionInfo.fromEntries(res.entries);
  const v = versions[0] ?? ResEdit.Resource.VersionInfo.createEmpty();
  const [ma, mi, pa] = info.version.split('.').map((n) => parseInt(n, 10) || 0);
  v.setFileVersion(ma, mi, pa, 0, 1033);
  v.setProductVersion(ma, mi, pa, 0, 1033);
  const strings = { FileDescription: info.productName, ProductName: info.productName, InternalName: info.productName, OriginalFilename: `${info.productFilename}.exe`, CompanyName: info.companyName || info.productName, LegalCopyright: info.copyright, FileVersion: info.version, ProductVersion: info.version };
  for (const lang of v.getAllLanguagesForStringValues()) v.setStringValues(lang, strings);
  if (!v.getAllLanguagesForStringValues().length) v.setStringValues({ lang: 1033, codepage: 1200 }, strings);
  v.outputToResourceEntries(res.entries);
  res.outputResource(pe);
  writeFileSync(exe, Buffer.from(pe.generate()));
  console.log(`  • set icon and version details  file=${exe}`);
};
