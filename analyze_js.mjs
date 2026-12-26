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
// Plain-English reader for JavaScript. Prints the same report shape as analyze.py: every function (and the code
// that runs when the file loads) becomes a list of steps tied to its lines in the source.
import {parse} from './vendor/acorn/acorn.mjs'
import {readFileSync} from 'node:fs'
import {createHash} from 'node:crypto'
import {basename} from 'node:path'

const MAX = 220 // longest phrase before it is shortened
const clip = s => s.length > MAX ? s.slice(0, MAX - 1) + '…' : s
const q = s => '"' + (s.length > 80 ? s.slice(0, 79) + '…' : s) + '"'
const list = xs => xs.length < 2 ? xs.join('') : xs.slice(0, -1).join(', ') + ' and ' + xs.at(-1)

const BIN = {'===': 'equals', '==': 'equals', '!==': 'is not equal to', '!=': 'is not equal to', '>': 'is greater than',
  '<': 'is less than', '>=': 'is at least', '<=': 'is at most', '+': 'plus', '-': 'minus', '*': 'times', '/': 'divided by',
  '%': 'remainder after dividing by', '**': 'to the power of', '&&': 'and', '||': 'or', '??': 'or, if that is missing,',
  'instanceof': 'is a kind of', 'in': 'is a key in', '&': 'bitwise and', '|': 'bitwise or', '^': 'bitwise xor', '<<': 'shifted left by', '>>': 'shifted right by', '>>>': 'shifted right by'}

function name(n) {
  if (!n) return 'it'
  if (n.type === 'Identifier') return n.name
  if (n.type === 'ThisExpression') return 'this object'
  if (n.type === 'MemberExpression') return member(n)
  return say(n)
}
function member(n) {
  const obj = n.object.type === 'ThisExpression' ? 'this object' : name(n.object)
  if (n.computed) {
    if (n.property.type === 'Literal' && typeof n.property.value === 'number') return `item ${n.property.value} of ${obj}`
    return `the entry at ${say(n.property)} in ${obj}`
  }
  const p = n.property.name
  if (p === 'length') return `the number of items in ${obj}`
  if (n.object.type === 'Identifier' && ['Math', 'JSON', 'Object', 'Array', 'Number', 'String', 'console', 'document', 'window', 'process'].includes(n.object.name)) return `${n.object.name}.${p}`
  return `${obj}’s ${p}`
}
const args = a => list(a.map(say))

function callText(n) {
  const c = n.callee, a = n.arguments
  if (c.type === 'MemberExpression' && !c.computed) {
    const o = c.object, m = c.property.name, on = name(o)
    const g = o.type === 'Identifier' ? o.name + '.' + m : ''
    const known = {
      'console.log': () => `Print ${a.length ? list(a.map(say)) : 'an empty line'}`, 'console.error': () => `Print the error ${args(a)}`,
      'console.warn': () => `Print the warning ${args(a)}`, 'JSON.parse': () => `the data read from the JSON text ${args(a)}`,
      'JSON.stringify': () => `${args(a.slice(0, 1))} written out as JSON text`, 'Object.keys': () => `the keys of ${args(a)}`,
      'Object.values': () => `the values in ${args(a)}`, 'Object.entries': () => `the key and value pairs in ${args(a)}`,
      'Object.assign': () => `${say(a[0])} with the settings of ${list(a.slice(1).map(say))} copied in`, 'Math.max': () => `the largest of ${args(a)}`,
      'Math.min': () => `the smallest of ${args(a)}`, 'Math.round': () => `${args(a)} rounded to a whole number`, 'Math.floor': () => `${args(a)} rounded down`,
      'Math.ceil': () => `${args(a)} rounded up`, 'Math.abs': () => `the size of ${args(a)} without its sign`, 'Math.random': () => 'a random number from 0 up to 1',
      'Array.isArray': () => `whether ${args(a)} is a list`, 'Array.from': () => `a list made from ${args(a)}`, 'Number.isNaN': () => `whether ${args(a)} is not a number`,
      'Promise.all': () => `the results once all of ${args(a)} finish`, 'document.querySelector': () => `the first page element matching ${args(a)}`,
      'document.querySelectorAll': () => `every page element matching ${args(a)}`, 'document.getElementById': () => `the page element with id ${args(a)}`,
      'document.createElement': () => `a new ${args(a)} page element`,
    }[g]
    if (known) return known()
    const methods = {
      push: () => `Add ${args(a)} to the end of ${on}`, pop: () => `the last item taken off ${on}`, shift: () => `the first item taken off ${on}`,
      unshift: () => `Add ${args(a)} to the start of ${on}`, includes: () => `${on} contains ${args(a)}`, indexOf: () => `the position of ${args(a)} in ${on}`,
      join: () => `the items of ${on} joined with ${a.length ? args(a) : 'commas'}`, split: () => `${on} split at ${args(a)}`, trim: () => `${on} without spaces at the ends`,
      toLowerCase: () => `${on} in lower case`, toUpperCase: () => `${on} in capitals`, startsWith: () => `${on} starts with ${args(a)}`, endsWith: () => `${on} ends with ${args(a)}`,
      slice: () => `part of ${on}${a.length ? ' from ' + args(a.slice(0, 1)) + (a[1] ? ' up to ' + say(a[1]) : '') : ''}`, replace: () => `${on} with ${say(a[0])} replaced by ${say(a[1])}`,
      map: () => `${on} with each item changed by ${say(a[0])}`, filter: () => `the items of ${on} that pass ${say(a[0])}`, find: () => `the first item of ${on} that passes ${say(a[0])}`,
      some: () => `whether any item of ${on} passes ${say(a[0])}`, every: () => `whether every item of ${on} passes ${say(a[0])}`, reduce: () => `${on} combined into one value by ${say(a[0])}`,
      sort: () => `${on} sorted${a.length ? ' by ' + say(a[0]) : ''}`, forEach: () => `For each item of ${on}, run ${say(a[0])}`, get: () => `the value stored under ${args(a)} in ${on}`,
      set: () => `Store ${say(a[1])} under ${say(a[0])} in ${on}`, has: () => `${on} has ${args(a)}`, delete: () => `Remove ${args(a)} from ${on}`, then: () => `${on}, then ${say(a[0])}`,
      catch: () => `${on}, and if it fails, ${say(a[0])}`, toString: () => `${on} as text`, toFixed: () => `${on} with ${args(a)} decimal places`,
      addEventListener: () => `When ${on} gets a ${say(a[0])} event, run ${say(a[1])}`, removeEventListener: () => `Stop running ${say(a[1])} on ${say(a[0])} events of ${on}`,
      appendChild: () => `Put ${args(a)} inside ${on}`, append: () => `Put ${args(a)} inside ${on}`, remove: () => `Remove ${on} from the page`,
    }[m]
    if (methods) return methods()
    return `the result of calling ${m} on ${on}${a.length ? ' with ' + args(a) : ''}`
  }
  const f = name(c)
  const glob = {parseInt: () => `the whole number in ${say(a[0])}`, parseFloat: () => `the number in ${say(a[0])}`, String: () => `${args(a)} as text`,
    Number: () => `${args(a)} as a number`, Boolean: () => `whether ${args(a)} is set`, fetch: () => `the answer from the web address ${say(a[0])}`,
    setTimeout: () => `After ${a[1] ? say(a[1]) + ' milliseconds' : 'a moment'}, run ${say(a[0])}`, setInterval: () => `Every ${say(a[1])} milliseconds, run ${say(a[0])}`,
    require: () => `the module ${say(a[0])}`, alert: () => `Show the message ${args(a)}`}[f]
  if (glob) return glob()
  return `the result of calling ${f}${a.length ? ' with ' + args(a) : ''}`
}

function say(n) {
  if (!n) return 'nothing'
  switch (n.type) {
    case 'Identifier': return n.name === 'undefined' ? 'undefined' : n.name
    case 'Literal':
      if (n.regex) return `the pattern /${n.regex.pattern}/`
      if (n.value === null) return 'nothing (null)'
      if (typeof n.value === 'string') return q(n.value)
      if (typeof n.value === 'number' && n.value < 0) return 'negative ' + -n.value
      return String(n.value)
    case 'TemplateLiteral': {
      const parts = []
      n.quasis.forEach((t, i) => { if (t.value.cooked) parts.push(q(t.value.cooked)); if (n.expressions[i]) parts.push(say(n.expressions[i])) })
      return parts.length === 1 ? parts[0] : 'the text ' + parts.join(' then ')
    }
    case 'ThisExpression': return 'this object'
    case 'MemberExpression': return member(n)
    case 'ChainExpression': return say(n.expression)
    case 'CallExpression': { const t = callText(n); return /^[A-Z]/.test(t) ? 'the result of: ' + t[0].toLowerCase() + t.slice(1) : t }
    case 'NewExpression': return `a new ${name(n.callee)}${n.arguments.length ? ' using ' + args(n.arguments) : ''}`
    case 'AwaitExpression': return `the result of waiting for ${say(n.argument)}`
    case 'UnaryExpression':
      if (n.operator === '!') return `not (${say(n.argument)})`
      if (n.operator === '-') return `negative ${say(n.argument)}`
      if (n.operator === 'typeof') return `the type of ${say(n.argument)}`
      if (n.operator === 'void') return 'nothing'
      if (n.operator === 'delete') return `removing ${say(n.argument)}`
      return n.operator + say(n.argument)
    case 'BinaryExpression': case 'LogicalExpression': {
      if ((n.operator === '===' || n.operator === '==') && n.right.type === 'Literal' && n.right.value === null) return `${say(n.left)} is empty`
      if ((n.operator === '!==' || n.operator === '!=') && n.right.type === 'Literal' && n.right.value === null) return `${say(n.left)} is set`
      return `${say(n.left)} ${BIN[n.operator] || n.operator} ${say(n.right)}`
    }
    case 'ConditionalExpression': return `${say(n.consequent)} if ${say(n.test)}, otherwise ${say(n.alternate)}`
    case 'AssignmentExpression': return assign(n).replace(/^./, c => c.toLowerCase())
    case 'UpdateExpression': return `${say(n.argument)} ${n.operator === '++' ? 'increased' : 'decreased'} by one`
    case 'ArrayExpression': return n.elements.length ? `the list ${list(n.elements.slice(0, 6).map(say))}${n.elements.length > 6 ? ` and ${n.elements.length - 6} more` : ''}` : 'an empty list'
    case 'ObjectExpression': {
      const keys = n.properties.map(p => p.type === 'SpreadElement' ? 'everything in ' + say(p.argument) : p.computed ? say(p.key) : (p.key.name ?? String(p.key.value)))
      return keys.length ? `a group with ${list(keys.slice(0, 6))}${keys.length > 6 ? ` and ${keys.length - 6} more` : ''}` : 'an empty group'
    }
    case 'ArrowFunctionExpression': case 'FunctionExpression': {
      const ps = n.params.map(param)
      if (n.body.type !== 'BlockStatement') return `a small function that ${ps.length ? 'takes ' + list(ps) + ' and ' : ''}gives ${say(n.body)}`
      return n.id ? `the function ${n.id.name}` : `a function${ps.length ? ' taking ' + list(ps) : ''}`
    }
    case 'SpreadElement': return `everything in ${say(n.argument)}`
    case 'SequenceExpression': return list(n.expressions.map(say))
    case 'ClassExpression': return `the class ${n.id?.name || '(unnamed)'}`
    case 'TaggedTemplateExpression': return `${name(n.tag)} applied to ${say(n.quasi)}`
    case 'YieldExpression': return `hand out ${say(n.argument)}`
    default: return n.type
  }
}
function param(p) {
  if (p.type === 'Identifier') return p.name
  if (p.type === 'AssignmentPattern') return `${param(p.left)} (default ${say(p.right)})`
  if (p.type === 'RestElement') return `any further ${param(p.argument)}`
  if (p.type === 'ObjectPattern') return `the ${list(p.properties.map(x => x.type === 'RestElement' ? 'rest' : x.key.name ?? '?'))} settings`
  if (p.type === 'ArrayPattern') return `the items ${list(p.elements.filter(Boolean).map(param))}`
  return '?'
}
function assign(n) {
  const t = name(n.left), v = say(n.right)
  switch (n.operator) {
    case '=': return `Set ${t} to ${v}`
    case '+=': return `Add ${v} to ${t}`
    case '-=': return `Subtract ${v} from ${t}`
    case '*=': return `Multiply ${t} by ${v}`
    case '/=': return `Divide ${t} by ${v}`
    case '||=': return `If ${t} is not set, set it to ${v}`
    case '??=': return `If ${t} is missing, set it to ${v}`
    case '&&=': return `If ${t} is set, set it to ${v}`
    default: return `Set ${t} to ${t} ${n.operator.slice(0, -1)} ${v}`
  }
}

export function analyze(text, file) {
  const comments = []
  let ast
  const opts = {ecmaVersion: 'latest', locations: true, allowHashBang: true, onComment: comments, allowAwaitOutsideFunction: true}
  try { ast = parse(text, {...opts, sourceType: 'module'}) } catch (first) {
    comments.length = 0
    try { ast = parse(text, {...opts, sourceType: 'script'}) } catch { throw first }
  }
  const functions = []
  const defined = new Map()
  const comment = node => {
    const c = comments.filter(c => c.end <= node.start && text.slice(c.end, node.start).trim().replace(/^export\s+(default\s+)?/, '') === '').at(-1)
    if (!c) return null
    const t = c.value.replace(/^\*+/, '').split('\n').map(l => l.replace(/^\s*\*?\s?/, '')).filter(l => !/^@/.test(l.trim())).join(' ').trim()
    return t && !/ORIGINAL SOFTWARE|Copyright/i.test(t) ? t : null
  }

  function body(stmts, depth, when, ctx, rows) {
    for (const s of stmts) stmt(s, depth, when, ctx, rows)
  }
  function stmt(s, depth, when, ctx, rows) {
    const row = (tag, text, n = s) => rows.push({line: n.loc.start.line, end: n.loc.end.line, tag, body: clip(text), depth, when})
    const inner = (n, label) => { const w = when + label + ' →  '; if (n.type === 'BlockStatement') body(n.body, depth + 1, w, ctx, rows); else stmt(n, depth + 1, w, ctx, rows) }
    switch (s.type) {
      case 'VariableDeclaration':
        for (const d of s.declarations) {
          const t = d.id.type === 'Identifier' ? d.id.name : param(d.id)
          if (d.init && /Function/.test(d.init.type) && d.init.body.type === 'BlockStatement') { row('Prepare', `Define the function ${t}`, d); fn(d.init, t, ctx.owner, d); continue }
          row('Prepare', d.init ? `Set ${t} to ${say(d.init)}` : `Create ${t}, empty for now`, d)
        }
        return
      case 'FunctionDeclaration': row('Prepare', `Define the function ${s.id?.name}`); fn(s, s.id?.name || 'default', ctx.owner, s); return
      case 'ClassDeclaration': row('Prepare', `Define the class ${s.id?.name}`); cls(s); return
      case 'ExportNamedDeclaration': case 'ExportDefaultDeclaration':
        if (s.declaration) { stmt(s.declaration, depth, when, ctx, rows); if (s.declaration.type !== 'VariableDeclaration' && !/Function|Class/.test(s.declaration.type)) row('Action', `Share ${say(s.declaration)} with other files`); else rows.at(-1).body += ' and share it with other files' } else row('Action', `Share ${list(s.specifiers.map(x => x.exported.name ?? x.exported.value))} with other files`)
        return
      case 'ImportDeclaration': row('Prepare', `Use ${s.specifiers.length ? list(s.specifiers.map(x => x.local.name)) + ' from' : ''} the module ${q(s.source.value)}`); return
      case 'ExpressionStatement': {
        const e = s.expression.type === 'AwaitExpression' ? s.expression.argument : s.expression
        const wait = e !== s.expression ? 'Wait for: ' : ''
        if (e.type === 'Literal' && e.value === 'use strict') { row('Prepare', 'Use strict mode'); return }
        if (e.type === 'AssignmentExpression') { row('Action', wait + assign(e)); if (/Function/.test(e.right.type) && e.right.body.type === 'BlockStatement') fn(e.right, name(e.left), ctx.owner, s); return }
        if (e.type === 'UpdateExpression') { row('Action', `${e.operator === '++' ? 'Increase' : 'Decrease'} ${say(e.argument)} by one`); return }
        if (e.type === 'CallExpression' || e.type === 'ChainExpression') {
          const c = e.type === 'ChainExpression' ? e.expression : e
          const t = c.type === 'CallExpression' ? callText(c) : say(c)
          row('Action', wait + (/^[A-Z]/.test(t) ? t : 'Call ' + t.replace(/^the result of calling /, '')))
          for (const a of c.arguments || []) if (/Function/.test(a.type) && a.body.type === 'BlockStatement') fn(a, `${name(c.callee)} callback`, ctx.owner, a)
          return
        }
        row('Action', wait + 'Work out ' + say(e)); return
      }
      case 'IfStatement': {
        const t = 'If ' + say(s.test)
        row('Check', t)
        inner(s.consequent, t)
        if (s.alternate) {
          if (s.alternate.type === 'IfStatement') { const sub = []; stmt(s.alternate, depth, when, ctx, sub); sub[0].tag = 'Else'; sub[0].body = 'Otherwise, i' + sub[0].body.slice(1); rows.push(...sub) }
          else { rows.push({line: s.alternate.loc.start.line, end: s.alternate.loc.end.line, tag: 'Else', body: 'Otherwise', depth, when}); inner(s.alternate, 'Otherwise') }
        }
        return
      }
      case 'ForStatement': {
        const parts = []
        if (s.init) parts.push('Start with ' + (s.init.type === 'VariableDeclaration' ? list(s.init.declarations.map(d => `${name(d.id)} set to ${say(d.init)}`)) : say(s.init)))
        parts.push(s.test ? 'Repeat while ' + say(s.test) : 'Repeat forever')
        if (s.update) parts.push('After each round, ' + (s.update.type === 'UpdateExpression' ? `${s.update.operator === '++' ? 'increase' : 'decrease'} ${say(s.update.argument)} by one` : say(s.update)))
        const t = parts.join('. ')
        row('Loop', t); inner(s.body, t); return
      }
      case 'ForOfStatement': case 'ForInStatement': {
        const v = s.left.type === 'VariableDeclaration' ? param(s.left.declarations[0].id) : name(s.left)
        const t = s.type === 'ForInStatement' ? `For each key ${v} in ${say(s.right)}` : `For each ${v} in ${say(s.right)}${s.await ? ', waiting for each one' : ''}`
        row('Loop', t); inner(s.body, t); return
      }
      case 'WhileStatement': { const t = 'Repeat while ' + say(s.test); row('Loop', t); inner(s.body, t); return }
      case 'DoWhileStatement': { const t = 'Do the following, then repeat while ' + say(s.test); row('Loop', t); inner(s.body, t); return }
      case 'SwitchStatement':
        row('Branch', 'Choose a case using ' + say(s.discriminant))
        for (let i = 0; i < s.cases.length; i++) {
          const group = [s.cases[i]]
          while (!s.cases[i].consequent.length && i + 1 < s.cases.length) group.push(s.cases[++i])
          const tests = group.filter(c => c.test).map(c => say(c.test))
          const t = group.some(c => !c.test) ? 'If no case matches' : 'Case ' + tests.join(' or ')
          const c = group.at(-1)
          rows.push({line: group[0].loc.start.line, end: c.loc.end.line, tag: 'Case', body: clip(t), depth: depth + 1, when})
          body(c.consequent, depth + 2, when + t + ' →  ', ctx, rows)
        }
        return
      case 'TryStatement':
        row('Try', 'Try the following steps', s.block); body(s.block.body, depth + 1, when, ctx, rows)
        if (s.handler) { const t = `If the preceding steps raise an error${s.handler.param ? ' (called ' + param(s.handler.param) + ')' : ''}, handle it here`; rows.push({line: s.handler.loc.start.line, end: s.handler.loc.end.line, tag: 'Catch', body: t, depth, when}); body(s.handler.body.body, depth + 1, when + t + ' →  ', ctx, rows) }
        if (s.finalizer) { const t = 'Whatever happened above, finish with these steps'; rows.push({line: s.finalizer.loc.start.line, end: s.finalizer.loc.end.line, tag: 'Prepare', body: t, depth, when}); body(s.finalizer.body, depth + 1, when + t + ' →  ', ctx, rows) }
        return
      case 'ReturnStatement': row('Return', s.argument ? `Leave this function and return ${say(s.argument)}` : 'Leave this function'); return
      case 'ThrowStatement': {
        const a = s.argument, msg = a.type === 'NewExpression' && a.arguments[0] ? say(a.arguments[0]) : say(a)
        row('Exit', `Stop ${ctx.name} and raise the error ${msg}`); return
      }
      case 'BreakStatement': row('Exit', s.label ? `Leave the ${s.label.name} loop` : 'Leave the loop or case'); return
      case 'ContinueStatement': row('Exit', 'Skip to the next loop round'); return
      case 'BlockStatement': body(s.body, depth, when, ctx, rows); return
      case 'EmptyStatement': return
      case 'LabeledStatement': stmt(s.body, depth, when, ctx, rows); return
      default: row('Review', `A ${s.type} statement that PlainSight does not explain yet`)
    }
  }
  function fn(node, fname, owner, at) {
    const ctx = {name: fname, owner}
    const rows = []
    if (node.body.type === 'BlockStatement') body(node.body.body, 0, '', ctx, rows)
    else rows.push({line: node.body.loc.start.line, end: node.body.loc.end.line, tag: 'Return', body: clip('Leave this function and return ' + say(node.body)), depth: 0, when: ''})
    const params = node.params.map(param)
    const doc = comment(at)
    const f = {name: fname, title: fname, signature: `${node.async ? 'async ' : ''}${fname}(${params.join(', ')})`, usr: `js:${fname}@${node.loc.start.line}`,
      line: (at || node).loc.start.line, end: node.loc.end.line, offsets: [(at || node).start, node.end], params, rows, events: [], calls: [], owner: owner || null, fieldRefs: [],
      summary: doc, role: [], purpose: doc ? {text: doc, basis: 'Comment', line: (at || node).loc.start.line} : null, node}
    functions.push(f)
    if (!defined.has(fname.split('.').at(-1))) defined.set(fname.split('.').at(-1), f)
    return f
  }
  function cls(c) {
    for (const m of c.body.body) {
      if (m.type === 'MethodDefinition') fn(m.value, `${c.id?.name || 'class'}.${m.key.name ?? say(m.key)}`, c.id?.name, m)
      else if (m.type === 'PropertyDefinition' && m.value && /Function/.test(m.value.type)) fn(m.value, `${c.id?.name}.${m.key.name}`, c.id?.name, m)
    }
  }
  const top = {name: 'Top-level code', title: 'Top-level code', signature: 'runs when the file is loaded', usr: 'js:top', line: 1, end: ast.loc.end.line,
    offsets: [0, text.length], params: [], rows: [], events: [], calls: [], owner: null, fieldRefs: [], summary: null, role: [], purpose: null, node: ast}
  body(ast.body, 0, '', {name: 'the program', owner: null}, top.rows)
  // calls and event links, found by walking each function's own body (not the bodies of functions inside it)
  const all = [top, ...functions]
  for (const f of all) {
    const seen = new Set()
    const walk = (n, root) => {
      if (!n || typeof n.type !== 'string') return
      if (!root && /Function/.test(n.type) && functions.some(g => g.node === n)) return
      if (n.type === 'CallExpression') {
        const c = n.callee.type === 'MemberExpression' && !n.callee.computed ? n.callee.property.name : n.callee.type === 'Identifier' ? n.callee.name : null
        const g = c && defined.get(c)
        if (c && !seen.has(c + n.loc.start.line)) { seen.add(c + n.loc.start.line); f.calls.push({name: c, line: n.loc.start.line, usr: g?.usr || null}) }
        if (n.callee.type === 'MemberExpression' && n.callee.property.name === 'addEventListener' && n.arguments[0]?.type === 'Literal')
          f.events.push({line: n.loc.start.line, sender: name(n.callee.object), signal: n.arguments[0].value, handler: n.arguments[1]?.type === 'Identifier' ? n.arguments[1].name : name(n.callee.object) + ' callback'})
      }
      for (const k in n) if (k !== 'loc' && n[k] && typeof n[k] === 'object') (Array.isArray(n[k]) ? n[k] : [n[k]]).forEach(x => walk(x, false))
    }
    const start = f.node.type === 'Program' ? f.node.body : f.node.body
    ;(Array.isArray(start) ? start : [start]).forEach(x => walk(x, !Array.isArray(start)))
    delete f.node
  }
  return {functions: top.rows.length ? all : functions, classes: [], issues: [], build: {standard: 'JavaScript', source: null, macros: [], warnings: []}, inferredIncludes: [], deps: []}
}

if (process.argv[1] && import.meta.url.endsWith(basename(process.argv[1]))) {
  const file = process.argv[2]
  const data = process.argv.includes('--input') ? readFileSync(0) : readFileSync(file)
  const text = data.toString('utf8').replace(/^﻿/, '')
  const base = {code: text.split(/\r?\n/), hash: createHash('sha256').update(data).digest('hex')}
  let out
  try { out = {...analyze(text, file), ...base} } catch (e) {
    out = {functions: [], classes: [], build: {standard: 'JavaScript', source: null, macros: [], warnings: []}, inferredIncludes: [], deps: [], ...base,
      issues: [`This JavaScript could not be read (line ${e.loc?.line ?? '?'}, column ${(e.loc?.column ?? 0) + 1}): ${String(e.message).replace(/ \(\d+:\d+\)$/, '')}.`]}
  }
  process.stdout.write(JSON.stringify(out))
}
