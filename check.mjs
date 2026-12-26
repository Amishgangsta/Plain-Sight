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
import puppeteer from 'puppeteer-core'
import {spawn} from 'node:child_process'
import {once} from 'node:events'
import assert from 'node:assert/strict'
import {mkdtempSync,rmSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
// A separate settings folder: the checks expect English and must not change the user's language choice.
const settings=mkdtempSync(join(tmpdir(),'plainsight-check-'))
const server=spawn('./plainsight',['--serve',...(process.argv[2]?[process.argv[2]]:[])],{env:{...process.env,XDG_CONFIG_HOME:settings}})
server.stderr.pipe(process.stderr)
const url=String((await once(server.stdout,'data'))[0]).trim()
let b
try{
 b=await puppeteer.launch({executablePath:process.env.CHROME_BIN||'/usr/bin/google-chrome',args:['--disable-gpu','--disable-background-networking']})
 const p=await b.newPage()
 const errors=[]; p.on('pageerror',e=>errors.push(e.message))
 await p.setViewport({width:1400,height:850})
 await p.goto(url)
 await p.waitForSelector('article .row',{timeout:30000})
 if(process.argv[2]?.endsWith('everyday.cpp')){
  await p.click('[data-mode=ask]')
  await p.type('#question','Why is this function here?')
  await p.click('article .primary')
  await p.waitForSelector('.purpose')
  assert.match(await p.$eval('.purpose',e=>e.textContent),/starts here|entry point/)
  await p.click('[data-mode=classes]')
  await p.waitForSelector('article .jump')
  assert.match(await p.$eval('article',e=>e.textContent),/History.*Referenced by deposit, withdraw/)
  await p.hover('[data-mode=split]')
  assert.deepEqual(await p.$$eval('nav button[aria-pressed=true]',items=>items.map(b=>b.dataset.mode)),['classes'])
  assert.equal(await p.$eval('[data-mode=split]',b=>getComputedStyle(b).backgroundColor),'rgba(0, 0, 0, 0)')
  await p.screenshot({path:'classes.png'})
  await p.click('article .field-link')
  assert.equal(await p.$eval('#lines .lit i',e=>e.textContent),'37')
  assert.deepEqual(errors,[])
  console.log('PASS • class fields, member usage and source links')
 }else if(process.argv[2]?.endsWith('unknown.cpp')){
  await p.click('#functions button')
  await p.click('[data-mode=manual]')
  await p.waitForSelector('.purpose')
  assert.match(await p.$eval('.purpose',e=>e.textContent),/Purpose · Unknown/)
  const ask=await p.$$eval('.purpose button',items=>items.map(b=>b.textContent))
  assert.ok(ask.includes('Ask Claude or Codex what it is for'))
  await p.$$eval('.purpose button',items=>items.find(b=>b.textContent.startsWith('Ask Claude')).click())
  await p.waitForSelector('#question')
  assert.match(await p.$eval('#question',e=>e.value),/What is this function for/)
  assert.equal(await p.$eval('article select',e=>e.value),'Claude')
  assert.equal(await p.$eval('article .primary',e=>e.textContent),'Review what will be sent')
  assert.deepEqual(await p.$$eval('nav button[aria-pressed=true]',items=>items.map(b=>b.dataset.mode)),['ask'])
  assert.deepEqual(errors,[])
  console.log('PASS • unexplained function links to the optional assistant, nothing sent')
 }else if(process.argv[2]){
  await p.click('[data-mode=map]')
  await p.click('#scan')
  await p.waitForFunction(()=>document.querySelector('#state').textContent.includes('3 / 3 files indexed'))
  await p.waitForSelector('.graph .jump')
  await p.screenshot({path:'graph.png'})
  await p.click('.graph .jump')
  await p.waitForFunction(()=>document.querySelector('h1').textContent==='Too loud')
  assert.match(await p.$eval('#path',e=>e.textContent),/meter.cpp/)
  await p.click('[data-mode=report]')
  await p.waitForSelector('.report')
  assert.match(await p.$eval('.report',e=>e.textContent),/can call tooLoud in meter.cpp/)
  await p.select('.report-controls select','file')
  assert.match(await p.$eval('.report',e=>e.textContent),/level is greater than 90/)
  const pdf=await p.pdf({format:'A4',displayHeaderFooter:false})
  assert.ok(pdf.length>5000)
  assert.deepEqual(errors,[])
  console.log('PASS • report scopes and printable PDF')
  console.log('PASS • project map resolves main to meter.cpp')
 }else{
 await p.click('#functions button')
 await p.screenshot({path:'screen.png'})
 await p.click('[data-mode=manual]')
 await p.screenshot({path:'manual.png'})
 await p.click('article .row')
 assert.equal(await p.$eval('#lines .lit i',e=>e.textContent),'20')
 await p.click('[data-mode=english]')
 await p.click('article .row')
 assert.equal(await p.$eval('#lines .lit i',e=>e.textContent),'16')
 await p.click('[data-mode=code]')
 assert(await p.$eval('article',e=>e.hidden))
 await p.click('#reload')
 await p.waitForSelector('#reload:enabled')
 assert.equal(await p.$eval('h1',e=>e.textContent),'Save recording')
 await p.click('[data-mode=map]')
 await p.waitForSelector('.branch .Return')
 await p.click('[data-mode=ask]')
 await p.type('#question','Who calls saveRecording?')
 await p.click('article .primary')
 assert.match(await p.$eval('article',e=>e.textContent),/Program start/)
 await p.click('[data-mode=edit]')
 await p.type('#question','Change "sampleCount <= 0" to "sampleCount < 1"')
 await p.click('article .primary')
 await p.waitForSelector('#diff')
 assert.match(await p.$eval('#diff',e=>e.textContent),/sampleCount < 1/)
 await p.screenshot({path:'edit.png'})
 assert.deepEqual(errors,[])
 console.log('PASS • reading modes, source navigation, reload, decisions, questions, edits')
 const text=s=>p.$eval(s,e=>e.textContent)
 const code=await p.$$eval('#lines button',items=>items.map(e=>e.textContent))
 await p.select('[data-choice=report]','fr')
 await p.waitForFunction(()=>document.querySelector('[data-choice=report]').value==='fr')
 await p.select('[data-choice=ui]','de')
 await p.waitForFunction(()=>document.documentElement.lang==='de')
 assert.equal(await text('#file'),'Datei öffnen')
 assert.equal(await p.$eval('#question',e=>e.value),'Change "sampleCount <= 0" to "sampleCount < 1"')
 assert.deepEqual(await p.$$eval('#lines button',items=>items.map(e=>e.textContent)),code)
 await p.click('[data-mode=report]')
 assert.match(await text('.report'),/Comment les parties sont reliées/)
 assert.equal(await text('h1'),'Lesebericht')
 await p.waitForNetworkIdle()
 await p.reload()
 await p.waitForSelector('article .row')
 assert.equal(await p.$eval('html',e=>e.lang),'de')
 assert.equal(await p.$eval('[data-choice=report]',e=>e.value),'fr')
 assert.match(await text('article'),/Schritt für Schritt/)
 await p.screenshot({path:'german.png'})
 assert.deepEqual(errors,[])
 console.log('PASS • languages: separate choices, kept question, source untouched, saved across a reload')
 }
}finally{server.kill();await b?.close();rmSync(settings,{recursive:true,force:true})}
