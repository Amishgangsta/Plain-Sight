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
// The one thing the page may reach outside its reader: the notice about a new version. It passes words, never files.
const { contextBridge, ipcRenderer } = require('electron')
contextBridge.exposeInMainWorld('updates', {
  listen: (hear) => { ipcRenderer.on('update', (_e, news) => hear(news)) },
  ask: (what, value) => ipcRenderer.send('update', what, value),
})
