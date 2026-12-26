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
// Offline localization. The readers keep producing English. This file finds the bundled message each English
// sentence was built from and rebuilds it in the chosen language. Names, quoted text, code and data are carried over
// unchanged. A sentence with no bundled message stays in English instead of being guessed at.
//
// Catalogue rows (messages_*.js) hold one message in all languages, separated by |, in the order of `codes`.
// The English cell may use: {0} text kept as is, {e0} a phrase that is translated too, {n0} a number,
// {i0} a name (stops at "on" and "with"), {m0} a kind of HAR answer, {v0} a JSON value, <a/b> either spelling. Translations always write {0}, {1}…
// The final full stop is left out of the rows and added back for each language.
// grammar.js puts every phrase into the form its place in the sentence asks for.
const I18N=(()=>{
 const languages={en:'English',de:'Deutsch',es:'Español','pt-BR':'Português (Brasil)',fr:'Français',it:'Italiano',pl:'Polski','zh-CN':'简体中文',ja:'日本語',ru:'Русский'}
 const codes=Object.keys(languages)
 const rows=[],exact=new Map(),problems=[]
 const escape=s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')
 const kinds={e:'(.+?)',m:'(.+?)',v:'(.+?)',n:'(-?[\\d,.]*\\d)',i:'((?:(?! with | on )[^,()])+)','':'(.+?)'}
 function compile(key){
  const slots=[]
  const parts=key.split(/(\{[enimv]?\d\}|<[^<>]*\/[^<>]*>)/)
  const pattern=parts.map((part,at)=>{
   const slot=part.match(/^\{([enimv]?)(\d)\}$/)
   if(slot){slots.push([slot[1],Number(slot[2])]);return kinds[slot[1]]}
   if(/^<.*>$/.test(part))return '(?:'+part.slice(1,-1).split('/').map(escape).join('|')+')'
   if(!at&&/^[a-z]/i.test(part))return '['+part[0].toLowerCase()+part[0].toUpperCase()+']'+escape(part.slice(1))
   return escape(part)
  }).join('')
  return {slots,pattern:new RegExp('^'+pattern+'$','s')}
 }
 // Wordings by their plain form: slots without their kind and numbered as they appear, small first letter.
 const wordings=new Map()
 function plain(key){
  const order=[]
  const wording=(key.slice(0,1).toLowerCase()+key.slice(1)).replace(/\{[enimv]?(\d)\}/g,(_,i)=>'{'+(order.includes(i)?order.indexOf(i):order.push(i)-1)+'}')
  return [wording,order.map(Number)]
 }
 const spellings=key=>(key.match(/<([^<>]*\/[^<>]*)>/)?.[1].split('/').map(s=>key.replace(/<[^<>]*\/[^<>]*>/,s))||[key]).map(k=>plain(k)[0])
 // Kinds: ui (looked up by key), built (looked up by key; wordings of the shared reader), msg (errors and notices), step (generated sentences), term (parts of
 // sentences), logic and math (joining words between two parts), mime and value (used by {m0} and {v0}).
 function add(kind,block){
  for(const line of block.split('\n')){
   if(!line.trim())continue
   let cells=line.split('|').map(s=>s.trim())
   if(cells.length!==codes.length||cells.some(s=>!s)){problems.push(line);continue}
   const key=cells[0]
   const row={kind,key,cells}
   if(!exact.has(key))exact.set(key,cells)
   if(kind==='logic'||kind==='math')row.join=key.replace('{0}','').replace('{1}','')
   else if(kind!=='ui'&&kind!=='built')Object.assign(row,compile(key),{first:key.match(/^([A-Za-z]+)(?= |$)/)?.[1].toLowerCase()})
   rows.push(row)
   // Looked up by wording, slots count in the order they appear in the English: "Put {1} into {0}" is "Put {0} into {1}".
   const order=plain(key)[1]
   if(order.some((slot,i)=>slot!==i))cells=cells.map(c=>c.replace(/\{(\d)\}/g,(_,i)=>`{${order.indexOf(+i)}}`))
   for(const wording of spellings(key))if(!wordings.has(wording))wordings.set(wording,cells)
  }
 }
 const stop=lang=>['zh-CN','ja'].includes(lang)?'。':'.'
 const fill=(text,values)=>text.replace(/\{(\d)\}/g,(whole,i)=>i in values?String(values[i]):whole)
 function t(lang,key,...values){
  const at=codes.indexOf(lang)
  let text=key
  if(at>0){
   const cells=exact.get(key)
   const bare=!cells&&key.endsWith('.')&&exact.get(key.slice(0,-1))
   if(cells)text=cells[at]
   else if(bare)text=bare[at]+stop(lang)
  }
  return fill(text,values)
 }

 const chosen=new Map()
 function candidates(group,text){
  const word=text.match(/^[A-Za-z]+/)?.[0].toLowerCase()||''
  const id=group+' '+word
  if(!chosen.has(id)){
   const wanted=group.split('+')
   chosen.set(id,rows.filter(r=>r.pattern&&wanted.includes(r.kind)&&(!r.first||r.first===word)))
   if(chosen.size>4000)chosen.delete(chosen.keys().next().value)
  }
  return chosen.get(id)
 }
 function balanced(s){
  let depth=0
  for(const c of s){if(c==='(')depth++;if(c===')'&&--depth<0)return false}
  return !depth
 }
 const upper=s=>s.slice(0,1).toUpperCase()+s.slice(1)
 // A finished piece: its text, and whether it starts and ends with the source's own text, which never changes.
 const source=text=>({text,start:true,end:true,raw:true,words:/^[\p{L}\p{N}]+(?: [\p{L}\p{N}]+)+$/u.test(text)})
 // In brackets: a name keeps protecting itself, wording does not.
const bracketed=p=>({text:'('+p.text+')',start:p.start,end:false,raw:p.raw})
// Puts parts into a wording. part(i,form) gives the piece for slot i in the form its place asks for.
 function assemble(at,key,cell,form,part){
  const lang=codes[at]||'en'
  const {text,forms}=GRAMMAR.shape(lang,key,cell,form)
  const pieces=GRAMMAR.slots(text).map((i,k)=>part(i,forms[k]||''))
  return {text:GRAMMAR.join(lang,text,pieces,forms),start:/^\{\d\}/.test(text)&&!!pieces[0]?.start,words:/^\{\d\}/.test(text)&&!!pieces[0]?.words,end:/\{\d\}$/.test(text)&&!!pieces.at(-1)?.end}
 }
 function match(text,group,at,several=false,form=''){
  for(const row of candidates(group,text)){
   if(several&&!row.key.includes('. '))continue
   const m=text.match(row.pattern)
   if(!m||!m.slice(1).every(balanced))continue
   // "close equals 0" is about a variable named close, not an instruction to close something.
   if(/^[a-z]+ \{e0\}/i.test(row.key)&&/^(?:equals|is|does not|plus|minus|times|divided by) /.test(m[1]))continue
   const found=[]
   row.slots.forEach(([type,i],k)=>{found[i]=[type,m[k+1]]})
   const done=assemble(at,row.key,row.cells[at],form,(i,form)=>{
    const [type,part]=found[i]
    return type==='e'?phrase(part,at,form):type==='m'?match(part,'mime',at)??source(part):type==='v'?value(part,at):source(part)
   })
   // A name from the source keeps its own first letter: "level", never "Level". A name already spelled out in words,
   // such as "file name" for fileName, opens the sentence with a capital.
   return /^[A-Z]/.test(text)&&(!done.start||done.words&&!/^(?:zh|ja)/.test(codes[at]))?{...done,text:upper(done.text)}:done
  }
  return null
 }
 function value(text,at){
  const found=match(text,'value',at)
  if(found!==null)return found
  const parts=text.split(', ')
  return source(parts.length>1?parts.map(p=>value(p,at).text).join(', '):text)
 }
 function joined(text,kind,at,form){
  for(const row of rows){
   if(row.kind!==kind)continue
   let depth=0
   for(let i=0;i<text.length;i++){
    if(text[i]==='(')depth++
    if(text[i]===')')depth--
    if(depth||i===0||!text.startsWith(row.join,i))continue
    const left=text.slice(0,i),right=text.slice(i+row.join.length)
    // "the number of items s in scores for which s is greater than 80" is a number, not a comparison.
    if(/^the .* for which /.test(left))continue
    if(!right||left.endsWith(' is zero')&&right.startsWith('negative')||/^(above|below|more|less)\b/.test(right))continue
    return assemble(at,row.key,row.cells[at],form,(i,form)=>phrase(i?right:left,at,form))
   }
  }
  return null
 }
 function phrase(text,at,form=''){
  if(!text.includes(' ')&&!/’s/.test(text))return match(text,'term',at,false,form)??source(text)
  if(text.startsWith('(')&&text.endsWith(')')&&balanced(text.slice(1,-1)))return bracketed(phrase(text.slice(1,-1),at,form))
  const found=match(text,'step',at,false,form)??joined(text,'logic',at,form)??match(text,'term',at,false,form)??joined(text,'math',at,form)
  if(found!==null)return found
  let depth=0
  const parts=['']
  for(let i=0;i<text.length;i++){
   if(text[i]==='(')depth++
   if(text[i]===')')depth--
   if(!depth&&text.startsWith(', ',i)){parts.push('');i++}else parts[parts.length-1]+=text[i]
  }
  if(parts.length<2)return source(text)
  const done=parts.map(p=>p?phrase(p,at,form):source(p))
  return {text:done.map(d=>d.text).join(', '),start:done[0].start,end:done.at(-1).end}
 }

 // Names from the source that contain ordinary words (search_and_replace, read as "search and replace") are
 // protected, so a name is never translated in the middle.
 const ordinary=/^(?:and|or|if|is|in|to|from|with|on|of|by|than|then|at|equals|plus|minus|times|the|for|not|while|using|as|a|an|set|call|returns?|below|above|through|open|close|print|write|try|add|append|subtract|multiply|divide|increase|decrease|leave|skip|start|run|repeat|after|before|choose|case|visit|keep|stop|get|find|finds|report|reports|look|declare|create|initialize|store|free|raise|handle|check|checks|item|entry|new|negative|remainder|number|address|key|index|value|values|has|starts|ends|contains|define|share|remove|put|show|every|each|all|whose|otherwise|use|wait)$/
 let names=null
 const cache=new Map()
 function protect(source){
  const found=new Set()
  for(const text of source)for(const id of text.match(/[A-Za-z_]\w{4,79}/g)||[]){
   const words=id.replace(/([a-z0-9])([A-Z])/g,'$1 $2').replace(/_/g,' ').trim().toLowerCase()
   if(words.includes(' ')&&!/^is (?:empty|set|present)$/.test(words)&&words.split(/ +/).some(w=>ordinary.test(w)))found.add(words)
   if(found.size>=1500)break
  }
  const list=[...found].sort((a,b)=>b.length-a.length)
  names=list.length?new RegExp('(?<![\\w-])(?:'+list.map(escape).join('|')+')(?![\\w-])','g'):null
  cache.clear()
 }

 // Sentences of the shared reader come with how they were built: English text -> [wording, part, part…]. They are
 // said exactly, part by part. Parts that are plain text come from the source and stay as they are.
 let built=new Map()
 function learn(sentences){built=new Map(Object.entries(sentences||{}));cache.clear()}
 // Sentence openings a German phrase loses its capital from when it stands inside another sentence.
 const SMALL=/^(?:Alle|Aus|Beginnend|Bei|Dann|Das|Dem|Den|Der|Die|Dies|Ein|Eine|Einem|Einen|Einmal|Entfernen|Es|Für|Höchstens|Ihm|Im|In|Jede|Jeder|Jedes|Keine|Kombiniert|Mit|Nichts|Nur|Sonst|Sortiert|Verbunden|Von|Wenn|Zuerst|Zum|Zur|Zurückgegeben)(?!\p{L})/u
 function construct(tree,at,form=''){
  if(typeof tree==='string')return source(tree)
  const [key,...parts]=tree
  const [wording,order]=plain(key)
  let cell=wordings.get(wording)?.[at]
  // The row of a whole sentence, used inside another one. German keeps the capital of its nouns.
  if(cell&&/^[a-z]/.test(key)&&/^\p{Lu}(?!\p{Lu})/u.test(cell)&&(codes[at]!=='de'||SMALL.test(cell)))cell=cell.slice(0,1).toLowerCase()+cell.slice(1)
  const done=cell?assemble(at,wording,cell,form,(i,form)=>construct(parts[order[i]]??'',at,form))
   :assemble(0,key,key,'',i=>construct(parts[i]??'',at))
  return /^[A-Z]/.test(key)&&!done.start?{...done,text:upper(done.text)}:done
 }
 // The same for a single sentence that brings along how it was built, such as the name of a section.
 function say(tree,lang){
  const out=construct(tree,Math.max(0,codes.indexOf(lang))).text
  return out.length>550?out.slice(0,549)+'…':out
 }
 const said=(text,at)=>{
  const out=construct(built.get(text),at).text
  return /…["”]?$/.test(text)&&out.length>550?out.slice(0,549)+'…':out
 }

 // Translate generated text. strict: only complete known messages (for errors that may quote other tools).
 // deep: the text may also be a bare phrase, such as an action built from an expression.
 function tell(text,lang,{strict=false,deep=false}={}){
  const at=codes.indexOf(lang)
  if(at<1||!text)return text
  if(built.has(text))return said(text,at)
  if(built.size&&text.includes(' →  ')&&text.split(' →  ').every(s=>!s||built.has(s)))return text.split(' →  ').map(s=>s&&said(s,at)).join(' →  ')
  const id=at+(strict?'s':deep?'d':'n')+text
  if(cache.has(id))return cache.get(id)
  const kept=[]
  const keep=s=>{if(kept.length>6000)return s;kept.push(s);return String.fromCharCode(0xE000+kept.length-1)}
  let hidden=/[\uE000-\uF8FF]/.test(text)?null:text
  if(hidden!==null){
   // One value may itself contain quotation marks: keep everything between its outer marks together.
   const setting=hidden.match(/^(“[^”]*”|Item \d+) is set to ((?:the web address |the path |the network address |version )?)(“.*”)$/s)
   if(setting)hidden=(setting[1].startsWith('“')?keep(setting[1]):setting[1])+' is set to '+setting[2]+keep(setting[3])
   hidden=hidden.replace(/"(?:[^"\\]|\\.)*"|“[^”]*”/gs,keep)
   if(/["“”]/.test(hidden))hidden=null
  }
  let out=text
  if(hidden!==null){
   if(names&&!strict)hidden=hidden.replace(names,keep)
   const group=strict?'msg':'msg+step'
   const whole=(s,several)=>{
    // The version without the full stop first, so the stop never ends up inside a kept part.
    if(s.endsWith('.')){
     const bare=match(s.slice(0,-1),group,at,several)
     if(bare!==null)return bare.text+stop(lang)
    }
    return (match(s,group,at,several)??(deep&&!several?phrase(s,at):null))?.text??null
   }
   const piece=s=>{
    const sentences=s.split(/(?<=\.)\s+(?=[A-Z…\uE000-\uF8FF])/)
    if(sentences.length<2)return whole(s)??s
    const found=whole(s,true)
    if(found!==null)return found
    const done=sentences.map(x=>whole(x)??x)
    return done.reduce((all,x)=>all+(all.endsWith('。')?'':' ')+x)
   }
   out=hidden.split(/( →\s+)/).map((s,i)=>i%2||!s?s:piece(s)).join('')
   for(let i=0;i<3&&/[\uE000-\uF8FF]/.test(out);i++)out=out.replace(/[\uE000-\uF8FF]/g,c=>kept[c.charCodeAt(0)-0xE000]??c)
  }
  if(cache.size>20000)cache.clear()
  cache.set(id,out)
  return out
 }

 // Words that show what a typed question is about, for the local (offline) reader.
 const intents={
  en:{start:/start|entry point|where.*begin/,event:/click|button|event|signal/,why:/\bwhy\b|purpose|what does .* do\??$/,reverse:/who|what calls|called by|uses |invokes /,calls:/call|depend/,exits:/fail|error|return|exit|stop/},
  de:{start:/wo .*(beginn|start|anfang|fängt)|einstieg/,event:/klick|schaltfl|knopf|knöpfe|ereignis|signal/,why:/warum|wozu|wofür|zweck|was macht/,reverse:/wer ruft|was ruft|aufgerufen|aufrufer|wer verwendet|wer nutzt/,calls:/ruft|aufruf|abhäng/,exits:/fehl|schief|zurück|rückgabe|abbr|beend/},
  es:{start:/dónde.*(empieza|comienza|inicia)|donde.*(empieza|comienza|inicia)|punto de entrada/,event:/clic|botón|botones|evento|señal/,why:/por qué|para qué|propósito|qué hace/,reverse:/quién|qué llama a|llamada por|llamado por/,calls:/llama|depend/,exits:/fall|error|devuelv|retorn|termina|sale/},
  'pt-BR':{start:/onde.*(começa|inicia)|ponto de entrada/,event:/cliqu|botão|botões|evento|sinal/,why:/por que|para que|propósito|finalidade|o que .* faz/,reverse:/quem|o que chama|chamada por|chamado por/,calls:/chama|depend/,exits:/falh|erro|retorn|devolv|termina|sai/},
  fr:{start:/où.*(commence|démarre|début)|point d.entrée/,event:/clic|bouton|événement|évènement|signal/,why:/pourquoi|à quoi|que fait|utilité/,reverse:/qui appelle|appelée? par|qu.est-ce qui appelle|qui utilise/,calls:/appel|dépend/,exits:/échou|échec|erreur|renvoi|retour|termin|sort/},
  it:{start:/dove.*(inizia|comincia|parte)|punto di ingresso/,event:/clic|pulsant|evento|eventi|segnale/,why:/perché|a cosa serve|scopo|cosa fa/,reverse:/chi |cosa chiama questa|chiamata da|chiamato da/,calls:/chiam|dipend/,exits:/fall|errore|errori|restituisc|ritorn|termina|esce|storto/},
  pl:{start:/gdzie.*(zaczyna|rozpoczyna|start)|punkt wejścia/,event:/klik|przycisk|zdarze|sygnał/,why:/dlaczego|po co|do czego|co robi/,reverse:/kto |co wywołuje tę|wywoływan/,calls:/wywoł|zależ/,exits:/błąd|błęd|zawie|nie powie|zwrac|kończ|wyj/},
  'zh-CN':{start:/哪里.*(开始|启动)|从哪|入口/,event:/点击|按钮|事件|信号/,why:/为什么|为何|用途|目的|做什么|干什么/,reverse:/谁|什么调用|被.*调用/,calls:/调用|依赖/,exits:/失败|错误|出错|返回|退出|停止/},
  ja:{start:/どこ.*(始|開始)|開始位置|エントリ/,event:/クリック|ボタン|イベント|シグナル/,why:/なぜ|目的|何のため|何をする/,reverse:/誰|何がこれを|呼び出し元|呼ばれ/,calls:/呼|依存/,exits:/失敗|エラー|戻|返|終了|停止/},
  ru:{start:/где.*(начина|старт)|точка входа/,event:/клик|нажат|кнопк|событ|сигнал/,why:/почему|зачем|для чего|что делает/,reverse:/кто |что вызывает эту|вызывается/,calls:/вызыва|вызов|завис/,exits:/ошиб|сбо|не удаться|возвра|выход|останов|заверш/}
 }
 const intent=(name,text,lang)=>intents.en[name].test(text)||lang!=='en'&&!!intents[lang]?.[name].test(text)
 return {languages,codes,rows,problems,add,t,tell,learn,say,protect,intent,known:key=>wordings.has(plain(key)[0])}
})()
