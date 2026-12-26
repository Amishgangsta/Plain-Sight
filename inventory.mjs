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
import {importSourceFolder} from './FileLens/agent/sourceImport.ts';
const data = importSourceFolder(process.argv[2], {maxFiles: 15000,hash:false});
const endings = process.argv[3].split(',').map(e => '.' + e);
const files = data.files.filter(f => endings.some(e => f.path.toLowerCase().endsWith(e)));
console.log(JSON.stringify({files:files.map(f=>f.path),cut:data.cut,total:data.totals.files}));
