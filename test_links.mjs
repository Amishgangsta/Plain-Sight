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
// Links between files: a call is connected only when exactly one function fits.
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {join} from 'node:path'
import vm from 'node:vm'

const LINKS = vm.runInNewContext(readFileSync(join(import.meta.dirname ?? '.', 'links.js'), 'utf8') + '\n;LINKS')
const f = (name, params = [], calls = [], more = {}) => ({name, usr: 'x:' + name + (more.id ?? ''), params, calls: calls.map(c => ({name: c.wanted[0], args: 0, ...c})), ...more})
const file = (standard, functions, classes = [], syntax = {}) => ({build: {standard, syntax}, functions, classes})
const connect = files => {
  const catalog = new Map(files.map(([, report], i) => [i, report]))
  LINKS.connect(catalog, files.map(([name]) => name))
  return files.map(([, report]) => report.functions.map(g => g.calls.map(c => c.usr ?? null)))
}
const same = (a, b, about) => assert.equal(JSON.stringify(a), JSON.stringify(b), about)

same(connect([['a.py', file('Python', [f('go', [], [{wanted: ['add']}]), f('add')])]]), [[['x:add'], []]], 'inside a file')
same(connect([['a.py', file('Python', [f('go', [], [{wanted: ['add'], from: '.shop'}])])], ['shop.py', file('Python', [f('add')])], ['old.py', file('Python', [f('add', [], [], {id: '#2'})])]])[0], [['x:add']], 'the imported file is meant')
same(connect([['a.py', file('Python', [f('go', [], [{wanted: ['add']}])])], ['b.py', file('Python', [f('add')])], ['c.py', file('Python', [f('add')])]])[0], [[null]], 'two fit: no link')
same(connect([['A.java', file('Java', [f('A.go', [], [{wanted: ['Shop.add'], args: 2}])])], ['Shop.java', file('Java', [f('Shop.add', ['x']), f('Shop.add', ['x', 'y'], [], {id: '#2'})])]])[0], [['x:Shop.add#2']], 'chosen by the number of values')
same(connect([['A.cs', file('C#', [f('B.go', [], [{wanted: ['B.save']}])], [{name: 'B', bases: ['Base']}])], ['Base.cs', file('C#', [f('Base.save')])]])[0], [['x:Base.save']], 'from the class it builds on')
same(connect([['a.c', file('C', [f('main', [], [{wanted: ['help']}])])], ['b.c', file('C', [f('help', [], [], {local: true})])]])[0], [[null]], 'a static function belongs to its own file')
same(connect([['a.sql', file('SQL', [f('pay', [], [{wanted: ['NOTIFY']}])], [], {anycase: true})], ['b.sql', file('SQL', [f('Notify')])]].map(([n, r]) => [n, {...r, build: {...r.build, syntax: {anycase: true}}}]))[0], [['x:Notify']], 'SQL does not tell capitals apart')
same(connect([['a.py', file('Python', [f('go', [], [{wanted: ['add']}])])], ['b.java', file('Java', [f('add')])]])[0], [[null]], 'never across languages')
const cpp = {build: {standard: 'C++20'}, functions: [f('main', [], [{wanted: ['x'], usr: 'c:x'}])], classes: []}
same(connect([['a.cpp', cpp]]), [[['c:x']]], 'reports of the other readers stay as they are')
const loop = file('Java', [f('A.go', [], [{wanted: ['A.none']}])], [{name: 'A', bases: ['B']}, {name: 'B', bases: ['A']}])
same(connect([['A.java', loop]]), [[[null]]], 'classes that name each other come to an end')
console.log('PASS • links between files')
