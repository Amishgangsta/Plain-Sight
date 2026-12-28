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
// Run with node --test test_updates.cjs. Use an isolated feed, in-memory settings and no network.
const { test } = require('node:test')
const assert = require('node:assert/strict')
const { generateKeyPairSync, sign } = require('node:crypto')
const { readFileSync } = require('node:fs')
const { join } = require('node:path')
const vm = require('node:vm')
const { publicKey, privateKey } = generateKeyPairSync('ed25519')
const key = publicKey.export({ format: 'der', type: 'spki' }).toString('base64')
const tick = () => new Promise(resolve => setImmediate(resolve))

function feed(version) {
  const linux = { name: 'PlainSight-update.run', from: ['1.4.0'], size: 1 }
  const list = JSON.stringify({ program: 'PlainSight', version, updates: { linux } })
  return JSON.stringify({ list, signature: sign(null, Buffer.from(list), privateKey).toString('base64') })
}

function start() {
  let settings = { list: feed('1.5.0') }, receive
  const states = [], requests = []
  const electron = {
    app: { isPackaged: true, getVersion: () => '1.4.0' },
    ipcMain: { on: (_, handler) => { receive = handler } },
    net: { fetch: url => new Promise(resolve => requests.push({ url, resolve })) },
  }
  const fs = {
    existsSync: () => true, readFileSync: () => JSON.stringify(settings),
    writeFileSync: (_, text) => { settings = JSON.parse(text) },
    mkdirSync() {}, renameSync() {}, rmSync() {}, mkdtempSync: () => '/mock/temp',
    createWriteStream: () => ({ on() {}, destroy() {} }),
  }
  const modules = { electron, 'node:fs': fs, './package.json': { homepage: 'https://example.invalid', updateKey: key } }
  const context = {
    exports: {}, require: name => modules[name] || require(name),
    process: { platform: 'linux', execPath: '/mock/app', env: { APPDIR: '/mock', APPIMAGE: '/mock/image' } },
    setTimeout: () => ({ unref() {} }), clearTimeout() {}, AbortController, AbortSignal, Buffer, URL,
  }
  vm.runInNewContext(readFileSync(join(__dirname, 'updates.cjs'), 'utf8'), context)
  const url = 'https://example.invalid'
  context.exports.start({ origin: () => url })
  const sender = { isDestroyed: () => false, send: (_, data) => states.push(data.state) }
  const click = (action, version = '1.5.0') => receive({ senderFrame: { url }, sender }, action, version)
  click('hello')
  const answer = async (version = '1.5.0') => {
    requests[0].resolve({ ok: !!version, text: async () => feed(version) })
    await tick()
  }
  return { click, answer, requests, states, settings: () => settings }
}

test('accepting a cached update owns the notification until installation ends', async () => {
  const { click, answer, states, requests, settings } = start()
  click('install')
  await answer()
  assert.equal(requests.length, 2)
  assert.deepEqual(states, ['none', 'available', 'downloading'])
  click('hello')
  click('later')
  assert.equal(states.at(-1), 'downloading')
  assert.equal(settings().later, undefined)
  requests[1].resolve({ ok: false, status: 503 })
  await tick()
  assert.equal(states.at(-1), 'available')
})

test('Later suppresses the same release but permits a new release', async () => {
  // Also when "Check now" was pressed first: the last answer of the person counts.
  for (const first of [[], ['check', 'hello']]) {
    for (const version of ['1.5.0', '1.5.1']) {
      const { click, answer, states } = start()
      for (const action of first) click(action)
      click('later')
      await answer(version)
      assert.equal(states.at(-1), version === '1.5.0' ? 'none' : 'available')
    }
  }
})

test('Check now joins the outstanding request and gets a result', async () => {
  for (const [version, result] of [['1.5.0', 'available'], ['1.4.0', 'current'], [null, 'offline']]) {
    const { click, answer, states, requests } = start()
    click('check')
    await answer(version)
    assert.equal(requests.length, 1)
    assert.deepEqual(states.slice(-2), ['checking', result])
  }
})

test('a different release needs its own acceptance', async () => {
  for (const [version, state] of [['1.5.1', 'available'], ['1.4.0', 'current']]) {
    const { click, answer, states, requests } = start()
    click('install')
    await answer(version)
    assert.equal(requests.length, 1)
    assert.equal(states.at(-1), state)
  }
})

test('a click on an older notice is not used for a newer release', async () => {
  for (const action of ['install', 'later']) {
    const { click, answer, states, requests, settings } = start()
    await answer('1.5.1')
    click(action, '1.5.0')
    await tick()
    assert.equal(requests.length, 1)
    assert.equal(settings().later, undefined)
    assert.equal(states.at(-1), 'available')
    click(action, '1.5.1')
    await tick()
    assert.equal(requests.length, action === 'install' ? 2 : 1)
    assert.equal(settings().later?.version, action === 'later' ? '1.5.1' : undefined)
    assert.equal(states.at(-1), action === 'install' ? 'downloading' : 'none')
  }
})

test('an offline refresh does not interrupt an accepted cached update', async () => {
  const { click, answer, states, requests } = start()
  click('install')
  await answer(null)
  assert.equal(requests.length, 2)
  assert.equal(states.at(-1), 'downloading')
  requests[1].resolve({ ok: false, status: 503 })
  await tick()
  assert.equal(states.at(-1), 'available')
})
