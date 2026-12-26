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
// Checks the bundled language catalogues without a browser: node test_i18n.mjs [report.json …]
// Each optional argument is the output of one of the readers; every step in it must be translated.
import assert from 'node:assert/strict'
import {readFileSync, readdirSync} from 'node:fs'
import {join} from 'node:path'
import vm from 'node:vm'

const here = import.meta.dirname ?? '.'
const read = f => readFileSync(join(here, f), 'utf8')
const I18N = vm.runInNewContext(['grammar.js', 'i18n.js', 'messages_ui.js', 'messages_code.js', 'messages_data.js'].map(read).join('\n') + '\n;I18N')
const others = [...I18N.codes].filter(c => c !== 'en')
const tell = (text, lang, options) => I18N.tell(text, lang, options)

// Languages and complete rows
assert.deepEqual([...I18N.codes], ['en', 'de', 'es', 'pt-BR', 'fr', 'it', 'pl', 'zh-CN', 'ja', 'ru'])
assert.deepEqual([...I18N.problems], [], 'every row has all ten cells')
for (const row of I18N.rows) {
  const slots = new Set([...row.key.matchAll(/\{[enimv]?(\d)\}/g)].map(m => m[1]))
  for (const cell of row.cells.slice(1)) for (const m of cell.matchAll(/\{([^}]*)\}/g)) assert.ok(slots.has(m[1]), `${row.key} -> ${cell}`)
}

// Every fixed text in the page and the script has a row
const known = new Set(I18N.rows.map(r => r.key))
const html = read('index.html'), ui = read('ui.js')
const used = [...html.matchAll(/data-text="([^"]+)"/g), ...ui.matchAll(/\b(?:tx|rt|state)\('([^']+)'/g)].map(m => m[1])
assert.ok(used.length > 100)
for (const key of used) assert.ok(known.has(key) || known.has(key.replace(/\.$/, '')), 'no translation row: ' + key)

// Every wording of the shared reader has a row: P("…"), and the tables its sentences come from
const wordings = []
for (const f of ['phrases.py', 'analyze_code.py', ...readdirSync(join(here, 'rules')).filter(f => f.endsWith('.py')).map(f => 'rules/' + f)]) {
  const source = read(f).replace(/"""[\s\S]*?"""/g, '')
  assert.ok(!/\bP\(\s*f"/.test(source), f + ': a wording must not be an f-string')
  for (const m of source.matchAll(/"((?:[^"\\\n]|\\.)*)"/g)) {
    // Text in quotes that reads like a wording: it has a slot, or it is given straight to P( … ) or chosen inside it.
    const before = source.slice(source.lastIndexOf('\n', m.index) + 1, m.index)
    if (/\bf$/.test(before) || m[1].endsWith(' ')) continue // the start of a wording, used to recognize it
    if (/\b(r|rb|br)$/.test(before)) continue // a pattern, not a wording
    if (/\{\d\}/.test(m[1]) || /\bP\($/.test(before)) wordings.push([f, m[1]])
  }
  // Tables of fixed words, such as the names of types: every value in them is a wording too.
  for (const [, table] of source.matchAll(/^(?:TAGS|MORE_TAGS|SETTINGS|WHOLE|STATES|PARTS|FIELDS|EVENTS|TYPES|KNOWN|KNOWN_ON|BARE|VARS|KINDS|ORDERS) = \{\n?([\s\S]*?)\}\n/gm))
    for (const m of table.matchAll(/:\s*(\(?)"((?:[^"\\]|\\.)+)"(?:, "((?:[^"\\]|\\.)+)"\))?/g)) for (const w of [m[2], m[1] && m[3]]) if (w) wordings.push([f, w])
}
assert.ok(wordings.length > 80)
assert.deepEqual(wordings.filter(([, w]) => !I18N.known(w)).map(w => w.join(': ')), [], 'wordings without a translation row')

// English is returned untouched
assert.equal(I18N.t('en', '{0} / {1} files indexed', 3, 3), '3 / 3 files indexed')
assert.equal(tell('Set a to b', 'en'), 'Set a to b')
assert.equal(I18N.t('de', 'a key that does not exist'), 'a key that does not exist')
// Values are inserted as they are, including characters with a special meaning in replacements
assert.equal(I18N.t('de', 'Ask about {0}', '$& {1}'), 'Fragen zu $& {1}')

// Generated steps
const german = [
  ['Open file name for binary writing, replacing any existing contents. Store the result in output', 'File name zum binären Schreiben öffnen und vorhandenen Inhalt ersetzen. Das Ergebnis in output speichern'],
  ['If sample count is zero or negative', 'Wenn sample count null oder negativ ist'],
  ['Return true if written equals sample count and close status equals 0', 'Wahr zurückgeben, wenn written gleich sample count ist und close status gleich 0 ist, sonst falsch'],
]
I18N.protect(['int closeStatus = std::fclose(output);'])
assert.equal(tell(german[0][0], 'de'), german[0][1])
assert.equal(tell(german[1][0], 'de'), german[1][1])
assert.equal(tell(german[2][0] + ', otherwise return false', 'de'), german[2][1])
assert.equal(tell('If close equals 0', 'de'), 'Wenn close gleich 0 ist')
// One word for one thing: "false" is said the same way alone and after "otherwise". Two conditions are linked with 且
assert.equal(tell('Return false', 'de'), 'Falsch zurückgeben')
assert.equal(tell('Return true', 'pl'), 'Zwróć prawdę')
assert.match(tell(german[2][0] + ', otherwise return false', 'zh-CN'), /written 等于 sample count 且 close status 等于 0/)
assert.match(tell('Returns true if any value is greater than 80, stopping at the first one found. Otherwise it returns false.', 'it'), /\(value\) è maggiore di 80; .* Altrimenti restituisce falso\.$/)
assert.equal(tell('If n is greater than 5 → Case 10 or 9 → ', 'es'), 'Si n es mayor que 5 → Caso 10 o 9 → ')
assert.match(tell('Groups the count by range. It returns 0 below 13, 1 for 13 through 19, 3 for 65 and above.', 'fr'), /0 en dessous de 13, 1 de 13 à 19, 3 à partir de 65\.$/)

for (const lang of others) {
  // Quoted text, names, addresses and code are data
  for (const kept of ['"Print the error and stop"', '"if a or b"']) assert.ok(tell('Print ' + kept, lang).includes(kept), lang)
  assert.ok(tell('“and or” is set to the web address “https://x.test/a and b”', lang).includes('“https://x.test/a and b”'))
  const nested = '“note” is set to “he said ”stop” and left”'
  assert.ok(tell(nested, lang).includes('“he said ”stop” and left”'), lang)
  assert.equal(tell('https://example.com/a?b=c', lang), 'https://example.com/a?b=c')
  assert.equal(tell('text', lang, {deep: true}), 'text')
  // Messages from the compiler are quoted, not translated
  const clang = "a.cpp:3:1: expected ';' after return and before if"
  assert.equal(tell(clang, lang, {strict: true}), clang)
  assert.notEqual(tell('Select one function.', lang, {strict: true}), 'Select one function.')
  // HAR structure
  assert.ok(tell('━━━ Entry 1  (index 0) ━━━', lang).includes('1'))
  for (const s of ['━━━ Entry 1  (index 0) ━━━', 'Answer: 200 OK · a picture · 1,234 bytes', 'The server answered 200 with JSON, 12 bytes.', "The answer is exactly the same as entry 1's.",
    '6 entries (requests and their answers) to 3 servers.', '1 entry (requests and their answers) to 1 server.']) assert.notEqual(tell(s, lang), s, lang + ': ' + s)
  // The example questions are understood in their own language
  for (const [question, topic] of [['Why is this function here?', 'why'], ['Where does it start?', 'start'], ['What can fail?', 'exits'], ['Which buttons are connected?', 'event']])
    assert.ok(I18N.intent(topic, I18N.t(lang, question).toLowerCase(), lang), lang + ' ' + question)
}

// Names from the source that contain ordinary words stay whole
I18N.protect(['void search_and_replace(int set_to_zero);'])
assert.equal(tell('Call search and replace with set to zero', 'de', {deep: true}), 'Aufruf von search and replace mit set to zero')
I18N.protect([])

// A wording that names its second value first keeps both in their places, and a whole sentence inside another starts small
assert.equal(I18N.say(['When {1} happens on {0}, run {2}', 'button', '"click"', 'save'], 'es'), 'Cuando ocurra "click" en button, ejecutar save')
assert.equal(I18N.say(['Put {1} into {0}', 'box', 'tea'], 'fr'), 'Mettre tea dans box')
assert.equal(I18N.say(['Put {1} into {0}', 'box', 'tea'], 'en'), 'Put tea into box')
assert.equal(I18N.say(['{0}, {1}', ['Delete rows of {0}', 'orders'], ['only rows where {0}', 'x']], 'de'), 'Zeilen von orders löschen, nur Zeilen, für die gilt: x')

// Phrases take the form their place asks for: the German verb closes a clause, a Slavic noun takes its case, and a
// Japanese condition says が. Names from the source are never changed.
for (const [tree, said] of [
  [['If {0}', ['{0} is greater than {1}', 'count', '3']], {
    de: 'Wenn count größer als 3 ist',
    es: 'Si count es mayor que 3',
    pl: 'Jeśli count jest większe niż 3',
    ru: 'Если count больше 3',
    ja: 'count が 3 より大きい場合',
  }],
  [['If {0}', ['{0} and {1}', ['{0} equals {1}', 'count of stock', '0'], ['{0} is not set', 'name']]], {
    de: 'Wenn count of stock gleich 0 ist und name nicht gesetzt ist',
    'zh-CN': '如果 count of stock 等于 0 且 name 未设置',
    ja: 'count of stock が 0 と等しい、かつ name が設定されていない場合',
  }],
  [['Repeat while {0}', ['{0} is greater than {1}', 'count', '3']], {
    de: 'Wiederholen, solange count größer als 3 ist',
    ja: 'count が 3 より大きい間繰り返す',
    fr: 'Répéter tant que count est supérieur à 3',
  }],
  [['Return {0}', ['whether {0}', ['{0} equals {1}', 'count of stock', '0']]], {
    de: 'Wahr oder falsch (je nachdem, ob count of stock gleich 0 ist) zurückgeben',
    ja: 'count of stock が 0 と等しいかどうかを返す',
    pl: 'Zwróć prawdę lub fałsz (zależnie od tego, czy count of stock jest równe 0)',
  }],
  [['Return {0}', ['{0} if {1}, otherwise {2}', 'a', ['{0} is greater than {1}', 'count', '3'], 'b']], {
    de: 'a, wenn count größer als 3 ist, sonst b zurückgeben',
    'zh-CN': '返回 a（若 count 大于 3；否则为 b）',
    ja: 'count が 3 より大きいなら a、それ以外は b を返す',
  }],
  [['Set {0} to {1}', ['the entry at {0} in {1}', 'key', 'stock'], ['the number of items in {0}', 'names']], {
    de: 'Den Eintrag bei key in stock auf die Anzahl der Elemente in names setzen',
    es: 'Asignar a la entrada en key de stock la cantidad de elementos de names',
    'pt-BR': 'Atribuir à entrada em key de stock a quantidade de itens em names',
    fr: 'Donner à l’entrée à key dans stock le nombre d’éléments de names',
    it: 'Assegnare alla voce a key in stock il numero di elementi in names',
    pl: 'Ustaw wpis pod key w stock na liczbę elementów w names',
    ru: 'Присвоить записи по key в stock число элементов в names',
    'zh-CN': '将 stock 中位于 key 的条目设为 names 中的项数',
    ja: 'stock の key の項目を names の項目数に設定',
  }],
  [['Return {0}', ['the result of calling {0} with {1}', 'price', 'item']], {
    de: 'Das Ergebnis des Aufrufs von price mit item zurückgeben',
    pl: 'Zwróć wynik wywołania price z item',
    ru: 'Вернуть результат вызова price с item',
    ja: 'price を呼び出した結果（引数: item）を返す',
  }],
  [['Print {0}', ['the text {0}', ['{0}, then {1}', '"Total: "', 'total']]], {
    de: 'Den Text "Total: ", dann total ausgeben',
    ru: 'Вывести текст "Total: ", затем total',
    ja: '文字列 "Total: "、次に total を出力',
  }],
  [['Set {0} to {1}', 'double', ['a small function: given {0}, it gives {1}', 'n', ['{0} times {1}', 'n', '2']]], {
    de: 'double auf eine kleine Funktion (aus n ergibt sich n mal 2) setzen',
    'zh-CN': '将 double 设为一个小函数（给定 n，得到 n 乘以 2）',
    pl: 'Ustaw double na małą funkcję: z n daje n razy 2',
  }],
  [['Start with {0}', ['{0} set to {1}', 'i', '0']], {
    de: 'Mit i gleich 0 beginnen',
    es: 'Empezar con i (valor: 0)',
    fr: 'Commencer avec i valant 0',
    ja: 'i（値は 0）から始める',
    ru: 'Начать с i (значение: 0)',
  }],
  [['Set {0} to {1}', 'colours', ['{0}, which cannot be changed', ['the list {0}', '"green"']]], {
    de: 'colours auf die Liste "green" (unveränderlich) setzen',
    'pt-BR': 'Atribuir a colours a lista "green" (não pode mudar)',
    it: 'Assegnare a colours l’elenco "green" (non modificabile)',
    ja: 'colours をリスト "green"（変更できない）に設定',
  }],
  [['{0} equals {1}', 'count', '3'], {
    de: 'count ist gleich 3',
    ja: 'count が 3 と等しい',
  }],
  [['If {0}', ['{0} is less than {1}', ['the number of items in {0}', 'parts'], '2']], {
    pl: 'Jeśli liczba elementów w parts jest mniejsza niż 2',
    fr: 'Si le nombre d’éléments de parts est inférieur à 2',
    de: 'Wenn die Anzahl der Elemente in parts kleiner als 2 ist',
  }],
  [['Case {0}', ['the numbers from {0} to {1}', '1', '5']], {
    es: 'Caso: los números del 1 al 5',
    fr: 'Cas : les nombres de 1 à 5',
    it: 'Caso: i numeri da 1 a 5',
    pl: 'Przypadek: liczby od 1 do 5',
  }],
  [['Set {0} to {1}', ['item {0} of {1}', '1', 'sizes'], '"small"'], {
    es: 'Asignar al elemento 1 de sizes el valor "small"',
    'pt-BR': 'Atribuir ao item 1 de sizes o valor "small"',
    fr: 'Donner à l’élément 1 de sizes la valeur "small"',
    it: 'Assegnare all’elemento 1 di sizes il valore "small"',
  }],
  [['If {0}', ['the file {0} does not exist', 'path']], {
    ja: 'ファイル path が存在しない場合',
    es: 'Si el archivo path no existe',
  }],
]) for (const [lang, text] of Object.entries(said)) assert.equal(I18N.say(tree, lang), text)

// Real reports: every generated step, condition and purpose is translated in every language
for (const file of process.argv.slice(2)) {
  const report = JSON.parse(readFileSync(file, 'utf8'))
  const data = ['HAR', 'JSON'].includes(report.build.standard)
  if (report.said) {
    // Every step is said from how it was built. Its fixed words must all have rows; the rest is the source's own text.
    I18N.learn(report.said)
    const unknown = new Set()
    const visit = tree => { if (Array.isArray(tree)) { if (!I18N.known(tree[0])) unknown.add(tree[0]); tree.slice(1).forEach(visit) } }
    Object.values(report.said).forEach(visit)
    assert.deepEqual([...unknown], [], file)
    for (const f of report.functions) for (const r of f.rows) for (const text of [r.body, ...r.when.split(' →  ').filter(Boolean)]) assert.ok(text in report.said, file + ': ' + text)
    I18N.learn({})
    continue
  }
  I18N.protect(data ? [] : report.code)
  const missing = []
  for (const f of report.functions) {
    const texts = f.rows.filter(r => !(r.tag === 'Address' && !/, first in entry [\d,]+$/.test(r.body)))
      .flatMap(r => [[r.body.replace(/^Leave this function and return /, 'Return ').replace(' items of 1 byte(s)', ' bytes'), r.tag === 'Action'], ...(r.when ? [[r.when, false]] : [])])
    for (const r of f.role || []) texts.push([r.text, false])
    if (f.purpose && !/comment/i.test(f.purpose.basis)) texts.push([f.purpose.text, false])
    if (data) texts.push([f.signature.split('   ·   ').at(-1), false])
    for (const [text, deep] of texts) for (const lang of others) {
      const out = tell(text, lang, {deep})
      const plain = out.replace(/"[^"]*"|“[^”]*”/g, '')
      if (out === text || !data && /\b(?:the|returns?|function|otherwise|print|open|store|if|equals)\b/i.test(plain)) missing.push(`${lang}: ${text}  =>  ${out}`)
    }
  }
  assert.deepEqual(missing, [], file)
}
console.log(`PASS • ${I18N.rows.length} messages in ${I18N.codes.length} languages`)
