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
// The PlainSight desktop app: a window around the local reader (app.py), with everything it needs inside.
// It starts the reader with the bundled Python, shows the reader's page and lends it the system's file dialog.
// The window gets no access to Node.js or to anything outside the reader's own address, except the notice about
// new versions (updates.cjs), which only passes a few words.
const { app, BrowserWindow, Menu, dialog, session } = require('electron')
const { spawn, spawnSync } = require('node:child_process')
const { randomBytes } = require('node:crypto')
const { mkdtempSync, rmSync } = require('node:fs')
const { tmpdir } = require('node:os')
const { join, resolve } = require('node:path')
const { fileURLToPath } = require('node:url')
const updates = require('./updates.cjs')

const windows = process.platform === 'win32', mac = process.platform === 'darwin'
const reader = app.isPackaged ? join(process.resourcesPath, 'reader') : join(__dirname, 'stage', `${windows ? 'win' : mac ? 'mac' : 'linux'}-${process.arch}`, 'reader')
const python = windows ? join(reader, '..', 'python', 'python.exe') : join(reader, '..', 'python', 'bin', 'python3')

/** The reader's environment: nothing inherited can point its Python, Node.js or C++ parser at other code. */
function environment() {
  const env = { ...process.env, PLAINSIGHT_NODE: process.execPath, PLAINSIGHT_ARCH: process.arch, PYTHONDONTWRITEBYTECODE: '1' }
  for (const k of ['PYTHONPATH', 'PYTHONHOME', 'PYTHONSTARTUP', 'NODE_OPTIONS', 'NODE_PATH', 'CPATH', 'CPLUS_INCLUDE_PATH', 'C_INCLUDE_PATH', 'LIBCLANG_PATH', 'ELECTRON_RUN_AS_NODE']) delete env[k]
  return env
}
const command = (...args) => ['-E', '-s', '-B', '-X', 'utf8', join(reader, 'app.py'), ...args]

const given = process.argv.slice(app.isPackaged ? 1 : 2).filter((a) => !/^--?(psn_|no-sandbox|disable-|enable-|ozone-|remote-debugging-|user-data-dir)/.test(a))

// Used from a terminal: `plainsight --json file`, `--version`, `--help`. No window opens.
if (given.some((a) => ['--json', '--serve', '--version', '--help', '-h'].includes(a))) {
  const r = spawnSync(python, command(...given), { env: environment(), stdio: 'inherit' })
  if (r.error) console.error(String(r.error.message))
  process.exit(r.status ?? 1)
}

// Like the browser window before it, nothing of a session is kept: the profile is temporary.
const profile = mkdtempSync(join(tmpdir(), 'plainsight-view-'))
app.setPath('userData', profile)
app.setName('PlainSight')

// Only this app's window gets the reader's key: it shows this, which no other program can see.
const secret = randomBytes(32).toString('hex')
let backend, window, origin, opened = '', first = '', failed = false, quitting = false, closing = false
const problems = []

function fail(message) {
  if (failed || quitting) return
  failed = true
  console.error('error: ' + message)
  // File Lens and terminals read the message above; a person who clicked the icon sees this one.
  if (!process.env.PLAINSIGHT_QUIET) dialog.showErrorBox('PlainSight', message)
  process.exitCode = 1
  app.exit(1)
}

/** Linux file managers hand over a file:// address (%U in the menu entry). Only this computer's own files are opened. */
function local(item) {
  if (!item || !/^[a-z][a-z\d+.-]+:\/\//i.test(item)) return item
  const url = new URL(item)
  if (url.protocol !== 'file:' || url.host) throw Error(`PlainSight opens only files and folders on this computer, not ${item}`)
  return fileURLToPath(url)
}

function start(path) {
  backend = spawn(python, command('--desktop', ...(path ? [resolve(path)] : [])), { env: environment(), stdio: ['pipe', 'pipe', 'pipe'], windowsHide: true })
  backend.on('error', (e) => fail(`PlainSight's reader could not start: ${e.message}`))
  backend.stderr.setEncoding('utf8').on('data', (d) => { problems.push(d); if (problems.length > 40) problems.shift() })
  // Whatever ended the reader, nothing it started stays behind. (On Windows its job object does this.)
  if (!windows) backend.on('exit', () => { try { process.kill(-backend.pid, 'SIGKILL') } catch { /* nothing was left */ } })
  backend.on('close', () => fail(problems.join('').trim().split('\n').pop()?.replace(/^.*?error:\s*/, '') || "PlainSight's reader stopped."))
  backend.stdin.on('error', () => {})
  backend.stdin.write(JSON.stringify({ window: secret }) + '\n')
  let rest = ''
  backend.stdout.setEncoding('utf8').on('data', (d) => {
    const lines = (rest + d).split('\n'); rest = lines.pop()
    for (const line of lines) if (line.trim()) void hear(JSON.parse(line))
  })
}

async function hear(message) {
  if (message.origin) { origin = message.origin; return show() }
  if (message.pick) {
    const chosen = dialog.showOpenDialog(window, {
      title: 'PlainSight • ' + message.title, message: message.title,
      properties: [message.pick === 'folder' ? 'openDirectory' : 'openFile'],
      ...(message.pick === 'folder' ? {} : { filters: [
        { name: 'PlainSight', extensions: message.endings }] }),
    })
    // The reader waits for an answer, so a dialog that fails counts as cancelled.
    const { canceled, filePaths } = await chosen.catch((e) => { console.error('dialog: ' + e.message); return { canceled: true, filePaths: [] } })
    backend.stdin.write(JSON.stringify({ path: canceled ? null : filePaths[0] ?? null }) + '\n')
  }
}

function show() {
  const view = session.fromPartition('plainsight') // not "persist:", so it lives in memory only
  view.setPermissionRequestHandler((_w, _p, answer) => answer(false))
  // The window talks to the reader and to nothing else.
  view.webRequest.onBeforeRequest((d, answer) => answer({ cancel: !(d.url.startsWith(origin + '/') || d.url.startsWith(`blob:${origin}/`) || d.url.startsWith('devtools:')) }))
  view.webRequest.onBeforeSendHeaders((d, answer) => answer({ requestHeaders: d.url === origin + '/claim' ? { ...d.requestHeaders, 'X-Window': secret } : d.requestHeaders }))
  window = new BrowserWindow({
    width: 1440, height: 920, title: 'PlainSight', backgroundColor: '#faf9f6',
    show: !process.env.PLAINSIGHT_HIDDEN, // set by desktop/check.mjs where no window can be drawn
    ...(mac ? {} : { icon: join(__dirname, 'build', 'icon.png') }),
    webPreferences: { session: view, preload: join(__dirname, 'preload.cjs'), sandbox: true, contextIsolation: true, nodeIntegration: false, webviewTag: false },
  })
  window.webContents.setWindowOpenHandler(() => ({ action: 'deny' }))
  window.webContents.on('will-navigate', (e, url) => { if (url !== origin + '/') e.preventDefault() })
  window.webContents.on('before-input-event', (e, k) => {
    if (k.type !== 'keyDown' || !(mac ? k.meta : k.control)) return
    const c = window.webContents, z = c.getZoomLevel()
    if (k.key === '+' || k.key === '=') c.setZoomLevel(Math.min(z + 0.5, 5))
    else if (k.key === '-') c.setZoomLevel(Math.max(z - 0.5, -4))
    else if (k.key === '0') c.setZoomLevel(0)
    else return
    e.preventDefault()
  })
  window.on('closed', () => { window = null; app.quit() })
  void window.loadURL(origin + '/')
}

// Finder hands over a file this way, before the app is ready when it was closed.
app.on('open-file', (e, path) => {
  e.preventDefault()
  if (!backend) { opened = path; return }
  spawn(process.execPath, [path], { detached: true, stdio: 'ignore' }).unref()
})
app.on('window-all-closed', () => app.quit())
// Closing: the reader ends itself and everything it started. One that is stuck gets 3 seconds, then is ended from here.
app.on('will-quit', (e) => {
  quitting = true
  if (!backend?.pid || backend.exitCode !== null || backend.signalCode) return
  e.preventDefault()
  if (closing) return
  closing = true
  backend.stdin.end()
  const slow = setTimeout(() => backend.kill('SIGKILL'), 3000)
  backend.once('exit', () => { clearTimeout(slow); app.exit(0) })
})
process.on('exit', () => { try { rmSync(profile, { recursive: true, force: true }) } catch { /* the system clears it */ } })

app.whenReady().then(() => {
  // The Mac needs a menu for Copy, Paste and Quit to work; elsewhere the window has none, as before.
  Menu.setApplicationMenu(mac ? Menu.buildFromTemplate([{ role: 'appMenu' }, { role: 'editMenu' }, { role: 'windowMenu' }]) : null)
  updates.start({ python, origin: () => origin, opened: () => first && resolve(first), leave: () => {
    // The new PlainSight waits for this one: closing that hangs is ended.
    setTimeout(() => app.exit(0), 10000)
    app.quit()
  } })
  try { start(first = opened || local(given.find((a) => !a.startsWith('-'))) || '') } catch (e) { fail(e.message) }
})
