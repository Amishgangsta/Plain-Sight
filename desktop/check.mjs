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
// Checks a built desktop app by driving its own window: node desktop/check.mjs <program> [program arguments before the file]
// Works on Linux, Windows and macOS. Uses the samples in fixtures/ and demo/; sends nothing anywhere.
import puppeteer from 'puppeteer-core'
import { spawn, spawnSync } from 'node:child_process'
import { once } from 'node:events'
import assert from 'node:assert/strict'
import { closeSync, cpSync, mkdirSync, mkdtempSync, openSync, readFileSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { dirname, join } from 'node:path'
import { fileURLToPath, pathToFileURL } from 'node:url'

const root = join(dirname(fileURLToPath(import.meta.url)), '..')
const [program, ...before] = process.argv.slice(2)
const work = mkdtempSync(join(tmpdir(), 'plainsight check é 漢 '))
// How a path on this computer is written for the program (Wine sees this disk as Z:).
const forProgram = (p) => process.env.CHECK_WINE ? 'Z:' + p.replaceAll('/', '\\') : p
const env = { ...process.env, XDG_CONFIG_HOME: forProgram(join(work, 'settings')), PLAINSIGHT_QUIET: '1',
  // Electron cannot draw a window under Wine: everything but the drawing is checked there.
  ...(process.env.CHECK_WINE ? { PLAINSIGHT_HIDDEN: '1' } : {}) }
cpSync(join(root, 'fixtures'), join(work, 'Mixed Case Samples'), { recursive: true })
// These checks ask GitHub for nothing: the daily look for a new version is off, as a person can choose.
mkdirSync(join(work, 'settings', 'plainsight'), { recursive: true })
writeFileSync(join(work, 'settings', 'plainsight', 'updates.json'), JSON.stringify({ auto: false }))
const sample = (f) => join(work, 'Mixed Case Samples', f)

// The program's messages go to a file, as File Lens does it: under Wine the program did not end while its output was a pipe.
let file = null
const log = () => { if (file) closeSync(file); return file = openSync(join(work, 'messages.txt'), 'w') }
const said = () => readFileSync(join(work, 'messages.txt'), 'utf8')

/** Said when no line of a file appears: what the window shows, and whether a reader is working or only waiting. */
async function stuck(page, errors) {
  const shown = await page.evaluate(() => Object.fromEntries(['h1', '#state', '#notice', '#path'].map((s) => [s, document.querySelector(s)?.textContent])))
    .catch((e) => e.message)
  console.log('window shows: ' + JSON.stringify(shown))
  console.log('page errors: ' + JSON.stringify(errors))
  console.log('program messages: ' + JSON.stringify(said().slice(-2000)))
  const list = process.platform === 'win32'
    ? spawnSync('powershell', ['-NoProfile', '-Command', "Get-CimInstance Win32_Process | Where-Object { $_.Name -in 'python.exe', 'PlainSight.exe' } | " +
      "ForEach-Object { '{0} parent {1} cpu {2:n1} s: {3}' -f $_.ProcessId, $_.ParentProcessId, (($_.KernelModeTime + $_.UserModeTime) / 1e7), $_.CommandLine }"],
    { encoding: 'utf8', timeout: 30000 })
    : spawnSync('ps', ['-axww', '-o', 'pid=,ppid=,time=,args='], { encoding: 'utf8', timeout: 30000 })
  // Only the readers of a built app, not other programs of this computer.
  const readers = (list.stdout || '').split('\n').filter((l) => /[\\/]reader[\\/](app\.py|analyze\w*\.(py|mjs))/.test(l))
  console.log('readers running:\n' + (readers.join('\n') || 'none found ' + (list.error?.message ?? list.stderr ?? '')))
}

let port = 9400 + Math.floor(Math.random() * 400)
async function open(path, job) {
  port += 1
  const child = spawn(program, [...before, `--remote-debugging-port=${port}`, ...(path ? [forProgram(path)] : [])], { env, stdio: ['ignore', 'ignore', log()] })
  const ended = once(child, 'exit')
  let browser
  for (let i = 0; i < 240 && !browser && child.exitCode === null; i++) {
    browser = await puppeteer.connect({ browserURL: `http://127.0.0.1:${port}`, defaultViewport: null }).catch(() => null)
    if (!browser) await new Promise((r) => setTimeout(r, 250))
  }
  if (!browser) { child.kill(); throw Error('the window did not open: ' + said().slice(-600)) }
  try {
    const page = await (await browser.waitForTarget((t) => t.type() === 'page' && t.url().startsWith('http://127.0.0.1'), { timeout: 60000 })).page()
    const errors = []; page.on('pageerror', (e) => errors.push(e.message))
    await page.waitForSelector('article .row', { timeout: 90000 }).catch(async (e) => {
      await stuck(page, errors).catch((x) => console.log('no details: ' + x.message))
      throw e
    })
    const origin = new URL(page.url()).origin
    await job(page, (s) => page.$eval(s, (e) => e.textContent), origin)
    assert.deepEqual(errors, [])
    // Closing the window ends the whole program, the reader too.
    await page.evaluate(() => { setTimeout(() => window.close(), 1000) })
    await browser.disconnect()
    const code = await Promise.race([ended, new Promise((r) => setTimeout(() => r(null), 20000))])
    assert.ok(code, 'the program kept running after its window closed')
    assert.equal(code[0], 0, 'the program did not end cleanly: ' + said().slice(-600))
    await assert.rejects(fetch(origin + '/'), 'the reader kept running after the window closed')
  } finally { browser.disconnect(); child.kill() }
}
/** However the program ends, no reader stays behind. A paused process stands in for one that is stuck. */
async function endings() {
  const big = join(work, 'big.har')
  const entries = Array.from({ length: 80 }, (_, i) => ({ request: { method: 'GET', url: `https://a.example/${i}` },
    response: { status: 200, content: { mimeType: 'text/plain', text: `${i} word `.repeat(120000) } } }))
  writeFileSync(big, JSON.stringify({ log: { entries } }))
  // Without a language set, Linux's ps prints "?" for the other alphabets in the folder name, and nothing would be found.
  const letters = process.platform === 'linux' ? { ...process.env, LC_ALL: 'C.UTF-8' } : process.env
  const find = (name) => spawnSync('ps', ['-axww', '-o', 'pid=,args='], { encoding: 'utf8', env: letters }).stdout.split('\n')
    .filter((l) => l.includes(name) && l.includes(big) && l.includes('python')).map((l) => parseInt(l, 10))
  const until = async (what, test, ms) => {
    for (const end = Date.now() + ms; Date.now() < end; await new Promise((r) => setTimeout(r, 40))) { const v = await test(); if (v) return v }
    throw Error('waited too long for ' + what)
  }
  for (const [how, code] of [['closed while reading', 0], ['closed while stuck', 0], ['reader killed', 1]]) {
    port += 1
    const child = spawn(program, [...before, `--remote-debugging-port=${port}`, big], { env, stdio: ['ignore', 'ignore', log()] })
    const ended = once(child, 'exit')
    const [reader] = await until('the reader', () => { const f = find('analyze_har.py'); return f.length && f }, 30000)
    process.kill(reader, 'SIGSTOP')
    const [main] = find('app.py')
    if (how === 'reader killed') process.kill(main, 'SIGKILL')
    else {
      if (how === 'closed while stuck') process.kill(main, 'SIGSTOP')
      const browser = await puppeteer.connect({ browserURL: `http://127.0.0.1:${port}`, defaultViewport: null })
      const page = await (await browser.waitForTarget((t) => t.type() === 'page' && t.url().startsWith('http://127.0.0.1'))).page()
      await page.evaluate(() => { setTimeout(() => window.close(), 300) })
      await browser.disconnect()
    }
    const result = await Promise.race([ended, new Promise((r) => setTimeout(() => r(['still running']), 12000))])
    await new Promise((r) => setTimeout(r, 300))
    const left = [...find('analyze_har.py'), ...find('app.py')]
    for (const pid of left) process.kill(pid, 'SIGKILL')
    if (result[0] === 'still running') child.kill('SIGKILL')
    assert.deepEqual([how, result[0], left.length], [how, code, 0])
  }
  pass('closed while reading, closed while stuck, reader killed: nothing keeps running')
}
const pass = (what) => console.log('PASS • ' + what)
const click = (page, name) => page.$$eval('#functions button', (all, n) => all.find((b) => b.textContent.includes(n)).click(), name)

try {
  await open('', async (page, text, origin) => {
    await page.waitForFunction(() => !document.querySelector('#updates').hidden)
    assert.deepEqual(await page.evaluate(() => [document.querySelector('#update').hidden, document.querySelector('#updates input').checked, Object.keys(window.updates).join(), typeof window.require]),
      [true, false, 'listen,ask', 'undefined'], 'no notice, the check for updates off, and nothing more within reach of the page')
    assert.equal(await text('#notice').catch(() => ''), '', 'the example should have no parser errors')
    await page.click('#functions button')
    await page.waitForFunction(() => document.querySelector('article').textContent.includes('replacing any existing contents'))
    await page.screenshot({ path: process.env.CHECK_SHOT || join(work, 'shot.png') })
    await page.click('[data-mode=edit]')
    await page.type('#question', 'Change "sampleCount <= 0" to "sampleCount < 1"')
    await page.click('article .primary')
    await page.waitForSelector('#diff', { timeout: 60000 })
    assert.match(await text('#diff'), /sampleCount < 1/)
    pass('example: C library recognized, no parser errors, edit preview')
    const post = (path, headers) => fetch(origin + path, { method: 'POST', headers }).then((r) => r.status)
    assert.deepEqual([await post('/check', {}), await post('/check', { Origin: origin, 'X-Key': 'x' }), await post('/claim', { Origin: origin })], [403, 403, 403])
    assert.equal(await page.evaluate(() => typeof window.require + typeof window.process), 'undefinedundefined')
    assert.equal(await page.evaluate(() => fetch('https://example.com/').then(() => 'reached', () => 'blocked')), 'blocked')
    pass('security: no key, wrong key and a second claim refused; page cannot reach Node.js or the internet')
    await page.select('[data-choice=ui]', 'de')
    await page.waitForFunction(() => document.documentElement.lang === 'de')
  })
  await open(sample('everyday.cpp'), async (page, text) => {
    assert.equal(await page.$eval('html', (e) => e.lang), 'de')
    await page.select('[data-choice=ui]', 'en')
    await page.waitForFunction(() => document.documentElement.lang === 'en')
    assert.equal(await text('#notice').catch(() => ''), '')
    await page.click('[data-mode=classes]')
    await page.waitForSelector('article .jump')
    assert.match(await text('article'), /History.*Referenced by deposit, withdraw/)
    pass('C++ standard library, classes, a path with spaces and other alphabets, language kept after a restart')
  })
  await open(sample('project'), async (page, text) => {
    await page.click('[data-mode=map]')
    await page.click('#scan')
    await page.waitForFunction(() => document.querySelector('#state').textContent.includes('3 / 3 files indexed'), { timeout: 60000 })
    await page.waitForSelector('.graph .jump')
    await page.click('.graph .jump')
    await page.waitForFunction(() => document.querySelector('h1').textContent === 'Too loud')
    assert.match(await text('#path'), /meter\.cpp/)
    await page.click('[data-mode=report]')
    await page.waitForSelector('.report')
    assert.match(await text('.report h2'), /^project/)
    pass('folder: project index, flowchart across files, report')
  })
  // Open With in a Linux file manager passes the folder as a file:// address.
  if (process.platform === 'linux' && !process.env.CHECK_WINE) await open(pathToFileURL(sample('project')).href, async (page, text) => {
    await page.click('[data-mode=report]')
    await page.waitForSelector('.report')
    assert.match(await text('.report h2'), /^project/)
    pass('folder from Open With: a file:// address with spaces and other alphabets')
  })
  writeFileSync(sample('crlf.cpp'), readFileSync(join(root, 'demo/recording.cpp'), 'utf8').replaceAll('\n', '\r\n'))
  for (const [file, expected] of [['everyday.js', /./], ['settings.json', /setting/i], ['recording.har', /./], ['crlf.cpp', /./]]) {
    await open(sample(file), async (page, text) => {
      assert.equal(await text('#notice').catch(() => ''), '', file)
      assert.ok(await page.$$eval('#functions button', (b) => b.length) > 0)
      assert.match(await text('article'), expected)
    })
  }
  pass('JavaScript, JSON, HAR, and C++ with Windows line endings')
  // Each language of the shared reader: every section and view, and one sentence in another language.
  const shared = { py: ['de', /setzen|verwenden/], ts: ['es', /Definir/], java: ['pt-BR', /Definir|Retornar/], c: ['fr', /Donner|Utiliser/], cs: ['it', /Definire|Restituire/],
    html: ['pl', /Strona|Tytuł/], css: ['ja', /文字色/], sql: ['ru', /Создать таблицу/],
    rs: ['de', /zurückgeben|weitergereicht/], go: ['es', /Devolver|Cuando termine esta función/], kt: ['pt-BR', /Retornar|Atribuir/], swift: ['fr', /Renvoyer|Définir la fonction/], php: ['it', /Scrivere questa parte della pagina/], smali: ['pl', /Ustaw|Wypisz/], lua: ['ja', /に設定|を定義/],
    asm: ['ru', /продолжить с части/], s: ['zh-CN', /地址|调用/], '-x86.s': ['de', /aufrufen|Speicherbytes/], '-arm.s': ['fr', /appeler|continuer à la partie/],
    sh: ['de', /ausführt|Sonst/], ps1: ['es', /Necesita PowerShell/], rb: ['pt-BR', /Definir a classe/], dart: ['fr', /Définir la fonction/], r: ['it', /Usare il modulo/], m: ['pl', /Poniższa część nazywa się/],
    mm: ['ja', /が提供するものを使う/], vb: ['ru', /Постоянное значение/], bas: ['zh-CN', /此模块名为/], cob: ['de', /Es folgt der Name des Programms/], xml: ['es', /Este es un archivo XML/],
    yaml: ['pt-BR', /tem o valor/], toml: ['fr', /vaut/], wat: ['it', /I passi sotto formano/], ll: ['pl', /Poniższa część nazywa się/] }
  for (const [ending, [lang, expected]] of Object.entries(shared)) {
    const name = 'everyday' + (ending.startsWith('-') ? '' : '.') + ending
    await open(sample(name), async (page, text) => {
      await page.select('[data-choice=ui]', 'en')
      await page.waitForFunction(() => document.documentElement.lang === 'en')
      assert.equal(await text('#notice').catch(() => ''), '', ending)
      const read = async () => {
        let all = ''
        for (let i = 0, n = await page.$$eval('#functions button', (b) => b.length); i < n; i++) {
          await page.$$eval('#functions button', (b, i) => b[i].click(), i)
          all += await text('article')
        }
        return all
      }
      const english = await read()
      assert.doesNotMatch(english, /Not explained/, ending)
      if (process.env.CHECK_SHOTS) { await page.$eval('#functions button', (b) => b.click()); await page.screenshot({ path: join(process.env.CHECK_SHOTS, ending + '.png') }) }
      for (const mode of await page.$$eval('[data-mode]', (all) => all.filter((b) => b.offsetParent && !b.disabled).map((b) => b.dataset.mode))) {
        await page.click(`[data-mode=${mode}]`)
        assert.ok((await text('article')).trim(), ending + ' ' + mode)
        if (ending === 'sql' && mode === 'classes') assert.match(await text('article'), /Each row keeps id, name, joined\..*What each row stores/)
        if (process.env.CHECK_SHOTS) await page.screenshot({ path: join(process.env.CHECK_SHOTS, `${ending}-${mode}.png`) })
      }
      await page.click('[data-mode=english]').catch(() => {})
      await page.select('[data-choice=ui]', lang)
      await page.waitForFunction((l) => document.documentElement.lang === l, {}, lang)
      const other = await read()
      assert.match(other, expected, ending)
      assert.notEqual(other, english)
      if (process.env.CHECK_SHOTS) await page.screenshot({ path: join(process.env.CHECK_SHOTS, `${ending}-${lang}.png`) })
      await page.select('[data-choice=ui]', 'en')
      await page.waitForFunction(() => document.documentElement.lang === 'en')
    })
    pass(`${name}: every section, every view, and in ${lang}`)
  }
  const bad = spawn(program, [...before, forProgram(join(work, 'missing.cpp'))], { env, stdio: ['ignore', 'ignore', log()] })
  const [code] = await Promise.race([once(bad, 'exit'), new Promise((r) => setTimeout(() => { bad.kill(); r(['timeout']) }, 40000))])
  assert.equal(code, 1); assert.match(said(), /error: /)
  pass('a missing file ends with a message')
  if (process.platform !== 'win32' && !process.env.CHECK_WINE) await endings()
} finally { rmSync(work, { recursive: true, force: true, maxRetries: 5, retryDelay: 500 }) }
