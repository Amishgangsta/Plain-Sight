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
// New versions: asks GitHub for the signed list of the newest release, about once a day and only while the
// person leaves it on, and hands the small update to the update program. The request carries nothing about the
// person or their files. Nothing is used unless its signature and checksum are right.
const { app, ipcMain, net, shell } = require('electron')
const { spawn, spawnSync } = require('node:child_process')
const { createHash, createPublicKey, verify } = require('node:crypto')
const { createWriteStream, existsSync, mkdirSync, mkdtempSync, readFileSync, renameSync, rmSync, writeFileSync } = require('node:fs')
const { homedir, tmpdir } = require('node:os')
const { basename, dirname, isAbsolute, join, sep } = require('node:path')

const windows = process.platform === 'win32', mac = process.platform === 'darwin'
const { homepage, updateKey, updateFeed = homepage + '/releases/latest/download/update.json', updateFiles = homepage + '/releases/download/' } = require('./package.json')
// Says nothing about the person, not even their language.
const plain = { 'User-Agent': 'PlainSight', 'Accept-Language': 'en' }
const DAY = 24 * 60 * 60 * 1000
const version = app.getVersion()
const order = (v) => v.split('.').reduce((n, part) => n * 10000 + Number(part), 0)
const newer = (a, b) => order(a) > order(b)

/** The same folder the reader keeps its choices in (platforms.py). */
function folder() {
  if (process.env.XDG_CONFIG_HOME) return join(process.env.XDG_CONFIG_HOME, 'plainsight')
  if (windows && process.env.APPDATA) return join(process.env.APPDATA, 'PlainSight')
  return mac ? join(homedir(), 'Library', 'Application Support', 'PlainSight') : join(homedir(), '.config', 'plainsight')
}
const file = join(folder(), 'updates.json')

function saved() {
  try { const s = JSON.parse(readFileSync(file, 'utf8')); return s && typeof s === 'object' && !Array.isArray(s) ? s : {} } catch { return {} }
}
function save(changes) {
  try {
    mkdirSync(folder(), { recursive: true })
    const temp = `${file}.${process.pid}`
    writeFileSync(temp, JSON.stringify({ ...saved(), ...changes }, null, 1) + '\n')
    renameSync(temp, file)
  } catch (e) { console.error('updates: ' + e.message) }
}

/** Waits until this PlainSight has ended, then becomes the new one. Files this one had open are not passed on: they
 *  would keep the old AppImage in use. */
const RESTART = `
import os, sys, time
for _ in range(150):
    try:
        os.kill(int(sys.argv[1]), 0)
    except OSError:
        break
    time.sleep(0.2)
for name in os.listdir("/proc/self/fd"):
    if int(name) > 2:
        try:
            os.set_inheritable(int(name), False)
        except OSError:
            pass
os.execv(sys.argv[2], sys.argv[2:])
`

/** The release named in a signed list, or an error. */
function release(text) {
  const { list, signature } = JSON.parse(text)
  const key = createPublicKey({ key: Buffer.from(updateKey, 'base64'), format: 'der', type: 'spki' })
  if (typeof list !== 'string' || !verify(null, Buffer.from(list), key, Buffer.from(String(signature), 'base64'))) throw Error('the signature is not right')
  const found = JSON.parse(list)
  if (found.program !== 'PlainSight' || !/^\d+\.\d+\.\d+$/.test(found.version)) throw Error('this is not a PlainSight release')
  return found
}

/** How this copy was installed decides how it is updated. */
function kindOfCopy() {
  if (!app.isPackaged) return 'other'
  if (mac) return 'mac'
  if (windows) return existsSync(join(dirname(process.execPath), 'Uninstall PlainSight.exe')) ? 'windows' : 'other'
  const { APPIMAGE, APPDIR } = process.env
  // Another program's AppImage can leave these set: only the one this program runs from counts.
  if (APPIMAGE && APPDIR && process.execPath.startsWith(APPDIR + sep) && existsSync(APPIMAGE)) return 'appimage'
  if (process.execPath === '/opt/PlainSight/plainsight') {
    const r = spawnSync('dpkg-query', ['-W', '-f', '${Status}|${Version}', 'plainsight'], { encoding: 'utf8' })
    if (r.stdout === `install ok installed|${version}`) return 'deb'
  }
  return 'other'
}

/** `python` runs the update program; `leave()` closes PlainSight; `origin()` is the only page that may ask. */
exports.start = function start({ python, opened, origin, leave }) {
  const kind = kindOfCopy()
  let page, latest, checking, asked = false, updating = false
  let news = { state: 'none' }
  // `show`, the file to show again after an update, is said once and not kept.
  const tell = ({ show, ...change }) => {
    news = { ...change, kind, now: version, auto: saved().auto !== false }
    if (page && !page.isDestroyed()) page.send('update', show ? { ...news, show } : news)
  }
  const small = () => { const u = latest?.updates?.[windows ? 'windows' : 'linux']; return ['deb', 'appimage', 'windows'].includes(kind) && u?.from?.includes(version) && /^PlainSight-[\w.-]+$/.test(u.name) ? u : null }
  const offer = (more) => tell({ state: 'available', version: latest.version, small: !!small(), ...more })

  const postponed = () => { const { later } = saved(); return later?.version === latest.version && later.until > Date.now() }

  /** `byHand`: the person pressed "Check now" and gets an answer, also when an automatic check is already running. */
  function check(byHand) {
    if (updating) return
    if (byHand) { asked = true; tell({ state: 'checking' }) }
    if (!checking) checking = look().finally(() => { checking = null; asked = false })
  }
  async function look() {
    // Written down first, so that a day with failures or several windows still means one automatic request.
    const before = saved().checked
    save({ checked: Date.now() })
    try {
      const r = await net.fetch(updateFeed, { headers: plain, credentials: 'omit', cache: 'no-store', signal: AbortSignal.timeout(20000) })
      const text = r.ok ? await r.text() : ''
      if (!r.ok || text.length > 100000) throw Error('answer ' + r.status)
      latest = release(text)
      save({ list: text })
      // The installer is waiting for this result. It owns the progress bar.
      if (updating) return
      // "Later" may have been pressed while GitHub was answering.
      if (newer(latest.version, version) && (asked || !postponed())) offer()
      else tell({ state: asked ? 'current' : 'none' })
    } catch (e) {
      console.error('updates: ' + e.message)
      // Without a connection nothing was asked, so the next start may try again.
      if (/ERR_(INTERNET_DISCONNECTED|NAME_NOT_RESOLVED)/.test(e.message)) save({ checked: before })
      if (asked && !updating) tell({ state: 'offline' })
    }
  }

  async function download(update, to) {
    // A connection that says nothing for a minute has failed.
    const stop = new AbortController()
    let quiet = setTimeout(() => stop.abort(), 60000)
    const heard = () => { clearTimeout(quiet); quiet = setTimeout(() => stop.abort(), 60000) }
    const out = createWriteStream(to, { mode: 0o700 })
    const failed = new Promise((_, no) => out.on('error', no))
    failed.catch(() => {})
    try { await receive(update, out, failed, stop.signal, heard) } catch (e) { out.destroy(); throw e } finally { clearTimeout(quiet) }
  }
  async function receive(update, out, failed, signal, heard) {
    const r = await net.fetch(`${updateFiles}v${latest.version}/${update.name}`, { headers: plain, credentials: 'omit', cache: 'no-store', signal })
    if (!r.ok) throw Error('answer ' + r.status)
    const hash = createHash('sha256')
    let size = 0, shown = -1
    for await (const part of r.body) {
      heard()
      size += part.length
      if (size > update.size) break
      hash.update(part)
      if (!out.write(part)) await Promise.race([new Promise((ok) => out.once('drain', ok)), failed])
      const percent = Math.floor(size * 100 / update.size)
      if (percent !== shown) tell({ state: 'downloading', version: latest.version, percent: shown = percent })
    }
    await Promise.race([new Promise((ok) => out.end(ok)), failed])
    if (size !== update.size || hash.digest('hex') !== update.sha256) throw Object.assign(Error('the download is not right'), { reason: 'The update file is damaged. Download it again.' })
  }

  /** What the window shows just before it closes: [file or folder to open, the file shown in it, language]. */
  async function showing() {
    const [path, show, language] = await page.executeJavaScript('[...showing(),prefs.ui]').catch(() => ['', '', 'en'])
    const good = typeof path === 'string' && isAbsolute(path) && !(windows && path.includes('"'))
    return [good ? path : opened(), good && typeof show === 'string' ? show : '', /^[a-zA-Z-]{2,5}$/.test(language) ? language : 'en']
  }

  async function install() {
    if (updating || !latest || !small()) return
    const accepted = latest.version
    updating = true
    let temp
    try {
      tell({ state: 'downloading', version: latest.version, percent: 0 })
      await checking
      const update = small()
      if (!newer(latest.version, version)) return tell({ state: 'current' })
      if (!update || latest.version !== accepted) return offer()
      temp = mkdtempSync(join(tmpdir(), 'plainsight-update-'))
      const program = join(temp, update.name)
      await download(update, program)
      tell({ state: 'installing', version: latest.version })
      if (kind === 'windows') {
        const [open, show, language] = await showing()
        // Windows can't change a running program: the update waits until PlainSight has closed, then opens it again.
        const result = join(folder(), 'update-result.ini')
        rmSync(result, { force: true })
        const words = [`/FROMAPP`, `/DIR="${dirname(process.execPath)}"`, `/LANGUAGE="${language}"`, `/RESULT="${result}"`, ...(open ? [`/OPEN="${open}"`] : []), ...(process.env.PLAINSIGHT_HIDDEN ? ['/S'] : [])]
        const child = spawn(program, words, { detached: true, stdio: 'ignore', windowsVerbatimArguments: true })
        await new Promise((ok, no) => { child.once('spawn', ok); child.once('error', no) })
        child.unref()
        save({ expected: latest.version, show, temp })
        temp = null
        return leave()
      }
      const child = spawn(python, ['-I', '-B', program, '--kind', kind, ...(kind === 'appimage' ? ['--place', process.env.APPIMAGE] : [])], { stdio: ['ignore', 'pipe', 'inherit'] })
      let said = ''
      child.stdout.setEncoding('utf8').on('data', (d) => { said += d })
      await new Promise((ok, no) => { child.once('close', ok); child.once('error', no) })
      const last = JSON.parse(said.trim().split('\n').pop() || '{}')
      if (!last.done) throw Object.assign(Error(last.stop || 'the update program stopped'), { reason: last.stop })
      const [open, show] = await showing()
      save({ expected: latest.version, show })
      const env = { ...process.env }
      // Nothing of the old AppImage may stay in use: its folder disappears when this one ends.
      const old = kind === 'appimage' ? env.APPDIR : null
      for (const k of ['APPIMAGE', 'APPDIR', 'ARGV0', 'OWD', 'ELECTRON_RUN_AS_NODE']) delete env[k]
      if (old) for (const [k, v] of Object.entries(env)) if (v.includes(old)) env[k] = v.split(':').filter((part) => !part.startsWith(old)).join(':')
      for (const k of Object.keys(env)) if (!env[k]) delete env[k]
      const options = process.argv.slice(1).filter((a) => /^--(no-sandbox|ozone-|disable-gpu|remote-debugging-port)/.test(a))
      // It opens after this one has ended, so the two never run side by side.
      spawn(python, ['-I', '-B', '-c', RESTART, String(process.pid), last.done, ...options, ...(open ? [open] : [])], { detached: true, stdio: 'ignore', env, cwd: homedir() }).unref()
      leave()
    } catch (e) {
      console.error('updates: ' + e.message)
      offer({ problem: e.reason || 'The update could not be finished. Try again, or get the full version.' })
    } finally {
      updating = false
      if (temp) rmSync(temp, { recursive: true, force: true })
    }
  }

  /** What became of an update that closed PlainSight. Told once. */
  function outcome() {
    const { expected, show } = saved()
    if (!expected) return false
    save({ expected: undefined, show: undefined })
    if (expected === version) { tell({ state: 'updated', version, show }); return true }
    let problem = ''
    try { problem = readFileSync(join(folder(), 'update-result.ini'), 'utf16le').match(/^outcome=(.*?)\r?$/m)?.[1] ?? '' } catch { /* it left no message */ }
    if (latest && newer(latest.version, version)) { offer({ show, problem: problem || 'The update could not be finished. Try again, or get the full version.' }); return true }
    tell({ state: 'none', show })
    return false
  }

  /** The Windows update can't delete itself: its folder goes now, or the next time PlainSight opens. */
  function sweep() {
    const { temp } = saved()
    if (typeof temp !== 'string') return
    try {
      if (basename(temp).startsWith('plainsight-update-') && dirname(temp) === tmpdir()) rmSync(temp, { recursive: true, force: true })
      save({ temp: undefined })
    } catch { /* still in use: the next time */ }
  }
  setTimeout(sweep, 4000).unref()

  ipcMain.on('update', (e, what, value) => {
    if (!e.senderFrame || e.senderFrame.parent || new URL(e.senderFrame.url).origin !== origin()) return
    page = e.sender
    // A reload or a queued button press must not replace installation progress.
    if (updating && what !== 'auto') return tell(news)
    // A busy window can still show the notice before the newest one: a click counts only for the version it named.
    if ((what === 'install' || what === 'later') && value !== latest?.version) return tell(news)
    const { auto, checked, list } = saved()
    // A clock that was set back must not stop the check for good.
    const due = !(checked <= Date.now() && Date.now() - checked < DAY)
    if (what === 'hello') {
      tell(news)
      try { if (list) latest = release(list) } catch { /* asked again below */ }
      if (outcome() || auto === false) return
      if (latest && newer(latest.version, version) && !postponed()) offer()
      if (due) check(false)
    } else if (what === 'check') check(true)
    else if (what === 'auto') { save({ auto: value === true }); tell(news); if (value === true && due) check(false) }
    else if (what === 'later') { asked = false; if (latest) save({ later: { version: latest.version, until: Date.now() + DAY } }); tell({ state: 'none' }) }
    else if (what === 'close') tell({ state: 'none' })
    else if (what === 'install') void install()
    else if (what === 'page') void shell.openExternal(homepage + '/releases/latest')
  })
}
