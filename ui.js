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
const $=q=>document.querySelector(q)
let token=location.hash.slice(1)
// The desktop window gets its key once from the reader, so the key never appears on the Chrome command line.
const ready=token?Promise.resolve():fetch('/claim',{method:'POST'}).then(r=>r.json()).then(j=>{token=j.key||''})
let doc,fn,wanted='',mode='split',selected,busy=false,stale=false,pendingAsk=''
const put=(p,t,s,cls='')=>{let e=document.createElement(t);e.textContent=s;e.className=cls;p.append(e);return e}
const button=(p,t,run,cls='')=>{let e=put(p,'button',t,cls);e.onclick=run;return e}
const request=async(route,body)=>{await ready;return (await fetch('/'+route,{method:'POST',headers:{'X-Key':token},...(body?{body:JSON.stringify(body)}:{})})).json()}

// Languages: interface, reports and AI answers are chosen separately. "auto" follows the interface.
const prefs={ui:'en',report:'auto',ai:'auto'}
const langOf=kind=>prefs[kind]==='auto'?prefs.ui:prefs[kind]
const tx=(key,...values)=>I18N.t(prefs.ui,key,...values)
const told=(text,lang=prefs.ui,deep=false)=>I18N.tell(text,lang,{deep})
const errorText=(text,lang=prefs.ui)=>I18N.tell(text,lang,{strict:true})
const stepText=(r,lang)=>told(desc(r.body),lang,r.tag==='Action')
const whenText=(r,lang)=>told(r.when,lang)
// Text that came from a comment in the source is shown as written; only a sentence PlainSight added is translated.
function purposeText(p,f,lang=prefs.ui){
 if(!/^(Source comment|Comment)/.test(p.basis))return told(p.text,lang)
 const added=p.basis==='Source comment and pattern'&&f?.role?.find(r=>p.text.endsWith(' '+r.text))
 return added?p.text.slice(0,-added.text.length)+told(added.text,lang):p.text
}
// Status and notice are kept as functions so they can be shown again after a language change.
let stateText=()=>tx('Starting…'),noticeText=()=>''
const state=s=>{stateText=typeof s==='function'?s:()=>tx(s);$('#state').textContent=stateText()}
const notice=s=>{noticeText=s;$('#notice').textContent=noticeText()}

const cap=s=>s.slice(0,1).toUpperCase()+s.slice(1)
// Sections of data files (JSON and HAR) have no symbol identity.
const isData=f=>f.usr===null
// Names and descriptions made by the shared reader bring along how they were built.
const words=(f,part,lang)=>f.words?.[part]?I18N.say(f.words[part],lang):null
function generatedName(f,text,lang){
 if(f.words)return words(f,'name',lang)??(isData(f)?null:f.name)
 if(f.usr?.endsWith(':top'))return I18N.t(lang,text)
 if(!isData(f))return null
 if(['Whole file','Addresses in answers'].includes(f.name)&&f.signature.includes('   ·   '))return I18N.t(lang,text)
 const item=text.match(/^Item (\d+)$/)
 if(item&&f.signature.startsWith(text+' is '))return I18N.t(lang,'Item {0}',item[1])
 const entry=text.match(/^Entry ([\d,]+)(: .*)$/s)
 if(entry&&f.signature.includes('   ·   Entry '))return I18N.t(lang,'Entry {0}',entry[1])+entry[2]
 return null
}
const nameOf=f=>generatedName(f,f.name,prefs.ui)??f.name
// Where the program begins. The shared reader says so; elsewhere it is the function called main.
const isStart=f=>f.start??f.name==='main'
const nice=f=>isStart(f)&&!isData(f)&&!f.usr?.endsWith(':top')?tx('Program start'):generatedName(f,f.title,prefs.ui)??cap(f.title)
function signature(f,lang=prefs.ui){
 if(f.words)return (isData(f)?(generatedName(f,f.name,lang)??f.name)+'   ·   ':'')+(words(f,'signature',lang)??f.signature)
 if(f.usr?.endsWith(':top'))return told(f.signature,lang)
 if(!isData(f))return f.signature
 const at=f.signature.indexOf('   ·   ')
 return at<0?told(f.signature,lang):f.signature.slice(0,at+7)+told(f.signature.slice(at+7),lang)
}
// Layout and data files show sections, low-level code routines, everything else functions.
const viewOf=build=>build?.view||(['JSON','HAR'].includes(build?.standard)?'sections':'functions')
const isHar=()=>doc?.build?.standard==='HAR'
const desc=s=>s.replace(/^Leave this function and return /,'Return ').replace(' items of 1 byte(s)',' bytes')
const lockLanguages=on=>{for(const s of document.querySelectorAll('#languages select'))s.disabled=on}
// Code that File Lens worked out from a program is not its original source.
const recovered=()=>doc?.answered&&doc.files[doc.index].startsWith('code/')
function sourceTitle(){
 const kind={JSON:'JSON',JavaScript:'JavaScript',HAR:tx('HAR, answers decoded')}[doc?.build?.standard]||(doc?.build?.syntax?doc.build.standard:'C++')
 $('#source small').textContent=(doc?tx(recovered()?'Recovered {0}':'Original {0}',kind)+'　 /　 ':'')+tx('Read only')
}
function protectNames(){
 I18N.learn(doc.said)
 // Only the C++ reader writes names as separate words. The others keep them as they are in the source.
 const split=build=>viewOf(build)==='functions'&&build?.standard!=='JavaScript'&&!build?.syntax
 const names=[...catalog.values()].filter(x=>split(x.build)).flatMap(x=>x.functions).flatMap(f=>[f.name,...f.calls.map(c=>c.name)])
 I18N.protect([...(doc.code&&split(doc.build)?doc.code:[]),...names])
}
async function openDoc(route){
 if(busy)return
 busy=true
 $('progress').hidden=false
 for(let b of document.querySelectorAll('button'))b.disabled=true
 lockLanguages(true)
 state(['file','folder'].includes(route)?'Choose a source, then wait for analysis…':'Reading the file…')
 try{
  const r=await request(route)
  if(r.cancel){state('Selection cancelled');return}
  if(!r.files)throw Error(r.error||'Cannot read project')
  const prev=route==='reload'?fn?.usr:null
  if(doc?.version!==r.version)catalog.clear()
  remember(r);doc=r;stale=false;$('#find').value=''
  $('#path').textContent=r.answers?tx('From File Lens')+' / '+r.answers.path.replace(/^\/+/,''):r.root+' / '+r.files[r.index]
  $('#revision').textContent=r.hash?'SHA-256   '+(r.answers?r.answers.sha256:r.hash).slice(0,10):''
  if(r.error){r.functions=[];r.code=[];r.issues=[r.error]}
  protectNames()
  notice(()=>[
   r.issues.length?tx('Partial analysis')+' • '+r.issues.map(s=>errorText(s)).join('  /  '):'',
   r.build?.source?tx('Build settings from {0} · selected flags only · {1} macro settings',r.build.source,r.build.macros.length):'',
   ...(r.build?.warnings||[]).map(s=>errorText(s)),
   r.cut?tx('File inventory truncated.'):'',
   r.inferredIncludes?.length?tx('Inferred include folders: {0}',r.inferredIncludes.join(', ')):''
  ].filter(Boolean).join('  ·  '))
  // The answers from File Lens open on their own page. The files they are about open as before.
  if(r.answers)mode='answers'
  else if(mode==='answers')mode=wanted||'split'
  wanted=''
  $('[data-mode=answers]').hidden=!r.answered
  fn=r.functions.find(x=>x.usr===prev)||r.functions.find(isStart)||r.functions[0]
  selected=fn?.rows[0]
  sidebar();render()
  state(()=>r.error?tx('Could not analyze file'):r.answers?tx('Answers from {0}',r.answers.madeBy)+'  ·  '+tx(r.answers.kind==='program'?'Nothing was run':'Recorded earlier'):[tx('{0} lines',r.code.length),tx({sections:'{0} sections',routines:'{0} routines',functions:'{0} functions'}[viewOf(r.build)],r.functions.length),r.build?.standard||'C++20',tx('Source only')].join('  ·  '))
  sourceTitle()
 }catch(e){notice(()=>e.message==='Cannot read project'?tx(e.message):errorText(e.message));state('Could not open source')}
 finally{busy=false;$('progress').hidden=true;for(let b of document.querySelectorAll('button'))b.disabled=false;lockLanguages(false)}
}
function sidebar(){
 const query=$('#find').value.toLowerCase()
 $('#files').replaceChildren();$('#functions').replaceChildren()
 $('#count').textContent=doc.answered?tx('From File Lens'):tx('Files')+'  /  '+doc.files.length
 $('#fc').hidden=!!doc.answers
 $('#fc').textContent=tx({sections:'Sections',routines:'Routines',functions:'Functions'}[viewOf(doc.build)])+'  /  '+doc.functions.length
 let n=0
 doc.files.forEach((file,i)=>{
  const name=doc.answered&&!i?tx('Answers'):file
  if(!name.toLowerCase().includes(query)||++n>300)return
  button($('#files'),name,()=>openDoc('select/'+i),doc.index===i?'active':'').title=file
 })
 if(n>300)put($('#files'),'p',tx('Filter to see more files'),'muted')
 doc.functions.forEach(f=>{
  // In a network recording the filter also searches each entry's text (decoded answers included).
  if(!(f.signature+' '+f.title+' '+nice(f)).toLowerCase().includes(query)&&!(isHar()&&query.length>2&&(f.text??=(doc.code.slice(f.line-1,f.end).join('\n')+'\n'+f.rows.map(r=>r.body).join('\n')).toLowerCase()).includes(query)))return
  button($('#functions'),nameOf(f),()=>choose(f),'fn'+(f===fn?' active':'')).title=signature(f)+' • L'+f.line
 })
}
function choose(f){
 fn=f;selected=f.rows[0];sidebar();render()
}
function showRow(r){
 selected=r
 if(mode!=='split'&&mode!=='code'){mode='split';render();return}
 for(let b of document.querySelectorAll('.row'))b.classList.toggle('on',b.dataset.line==r.line)
 for(let b of document.querySelectorAll('#lines .lit'))b.classList.remove('lit')
 while($('#lines').children.length<r.line&&$('#lines').children.length<doc.code.length)$('#lines').draw()
 const start=$('#lines').children[r.line-1]
 for(let i=r.line;i<=Math.min(doc.code.length,r.end);i++)$('#lines').children[i-1]?.classList.add('lit')
 if(start)$('#source').scrollTop=start.offsetTop-$('#source').offsetTop-$('#source').clientHeight*.36
}
// The source pane shows files exactly as they are. Only a HAR has lines PlainSight wrote itself (headings and
// labels around the recorded data); those follow the interface language. Recorded answers are never touched.
function shownLine(s,n){
 if(prefs.ui==='en'||!isHar()||!s)return s
 const list=doc.functions[1]
 if(list&&n>list.line&&n<=list.end){
  const m=s.match(/^( {3}.* {4})(\(first in entry [\d,]+\))$/)
  if(m)return m[1]+told(m[2])
 }
 if(s.startsWith('   ')||s.length>500)return s
 const out=told(s)
 if(out===s)return s
 const f=doc.functions.find(x=>x.line<=n&&x.end>=n)
 return f?.rows.some(r=>r.tag==='Text'&&r.line<=n&&r.end>=n)?s:out
}
// Colours for a language of the shared reader: quoted text and comments (em) and the language's own words (b, group 1).
function colouring(syntax){
 if(!syntax)return null
 const esc=s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')
 const parts=[...syntax.quotes].map(c=>c+'(?:[^'+c+'\\\\]|\\\\.)*'+c)
 parts.push(...syntax.comments.map(c=>esc(c)+'.*'))
 if(syntax.words.length)parts.push('(?<![\\w$])('+syntax.words.map(esc).join('|')+')(?!\\w)')
 return parts.length?new RegExp(parts.join('|'),syntax.anycase?'gi':'g'):null
}
function source(){
 const colours=colouring(doc.build?.syntax)
 const lines=$('#lines')
 const shown=doc.hash?doc.hash+(isHar()?prefs.ui:''):''
 if(lines.dataset.hash===shown&&shown)return
 lines.dataset.hash=shown;lines.replaceChildren()
 const draw=()=>{
  const end=Math.min(doc.code.length,lines.children.length+700)
  for(let n=lines.children.length+1;n<=end;n++){
   const s=shownLine(doc.code[n-1],n)
   const b=button(lines,'',()=>{
    const f=doc.functions.find(x=>x.line<=n&&x.end>=n)
    const r=f?.rows.find(x=>x.line<=n&&x.end>=n)
    if(f&&f!==fn){fn=f;sidebar();selected=r;render()}
    showRow(r||{line:n,end:n})
    if(mode==='split')$('article .on')?.scrollIntoView({block:'nearest'})
   })
   put(b,'i',n)
   if(colours){
    let at=0
    for(const m of s.length>5000?[]:s.matchAll(colours)){
     if(m.index>at)put(b,'span',s.slice(at,m.index))
     put(b,m[1]?'b':'em',m[0]);at=m.index+m[0].length
    }
    if(at<s.length)put(b,'span',s.slice(at))
   }else for(const seg of s.split(/("[^"]*"|\/\/.*|\b(?:int|bool|auto|if|else|return|const|void|true|false|for|while|class|struct|char)\b)/g))
    if(seg)put(b,/^["/]/.test(seg)?'em':/^(int|bool|auto|if|else|return|const|void|true|false|for|while|class|struct|char)$/.test(seg)?'b':'span',seg)
  }
 }
 draw()
 lines.draw=draw
 $('#source').onscroll=()=>{let s=$('#source');if(s.scrollTop+s.clientHeight+200>s.scrollHeight)draw()}
}
function render(){
 const a=$('article');a.replaceChildren();a.scrollTop=0
 const manual=mode==='manual'
 for(const b of document.querySelectorAll('[data-mode]')){
  const active=mode===b.dataset.mode
  b.classList.toggle('active',active)
  b.setAttribute('aria-pressed',String(active))
 }
 $('#panes').classList.toggle('single',mode!=='split')
 a.hidden=mode==='code';$('#source').hidden=!['split','code'].includes(mode)&&!!fn
 if(mode==='answers'){answersPage(a);return}
 if(!fn){a.hidden=true;$('#panes').classList.add('single')}
 $('h1').textContent=fn?nice(fn):tx('Source file')
 $('#kind').textContent=tx(!fn?'No function bodies found':doc.issues.length?'Partial analysis':fn.rows.some(r=>r.tag==='Review')?'Includes unresolved logic':'Source analysis')
 if(!$('#source').hidden){
  source()
  while($('#lines').children.length<(selected?.line||0)&&$('#lines').children.length<doc.code.length)$('#lines').draw()
 }
 if(['map','ask','edit','classes','report'].includes(mode)){a.hidden=false;$('#source').hidden=true;$('#panes').classList.add('single');if(mode==='report')report(a);else if(mode==='map')diagram(a);else if(mode==='classes')classOverview(a);else assistantPanel(a);return}
 if(!fn)return
 const connections=doc.functions.flatMap(f=>f.events.map(e=>({...e,from:f})))
 const links=doc.functions.filter(f=>f.usr&&fn.calls.some(c=>c.usr===f.usr))
 const callers=doc.functions.filter(f=>fn.usr&&f.calls.some(c=>c.usr===fn.usr))
 const row=(r,t)=>{
  const b=button(a,'',()=>showRow(r),'row')
  b.dataset.line=r.line
  b.style.paddingLeft=(10+(manual?0:Math.min(r.depth,6)*17))+'px'
  put(b,'span','L'+r.line)
  if(!manual)put(b,'strong',tx(r.tag),r.tag)
  put(b,'div',t)
 }
 const jumps=(label,fs)=>{
  if(!fs.length)return
  put(a,'h4',label)
  for(let f of fs)button(a,nice(f)+'  ↗',()=>choose(f),'jump')
 }
 const heading=signature(fn)
 put(a,'p',heading+'   ·   '+tx('lines {0}–{1}',fn.line,fn.end),'muted')
 if(manual&&isData(fn)){
  put(a,'p',fn.words?cap(words(fn,'signature',prefs.ui)??fn.signature):heading.includes('   ·   ')?heading.split('   ·   ')[1]:heading,'intro')
  put(a,'h3',tx('What it contains'))
  for(let r of fn.rows)row(r,stepText(r))
  put(a,'p',tx('Select any entry to see it in the file.'),'muted')
 }else if(manual){
  const steps=fn.rows.filter(r=>['Action','Function'].includes(r.tag))
  const tests=fn.rows.filter(r=>['Guard','Check','Else','Loop','Branch','Case','Try','Catch'].includes(r.tag))
  const exits=fn.rows.filter(r=>['Exit','Return'].includes(r.tag))
  const review=fn.rows.filter(r=>r.tag==='Review')
  put(a,'p',doc.build.syntax&&fn.usr.endsWith(':top')?cap(heading):isStart(fn)?tx('This is the program’s starting function.'):fn.params.length?tx('This function takes {0}.',fn.params.join(', ')):tx('This function has no explicit input parameters.'),'intro')
  for(const e of connections.filter(e=>e.handler===fn.name||e.from===fn)){
   const target=doc.functions.find(f=>f.name===e.handler)
   button(a,'L'+e.line+'    '+e.sender+' · '+e.signal+' → '+e.handler,()=>target?choose(target):showRow({line:e.line,end:e.line}),'jump')
  }
  explainRole(a,fn)
  jumps(tx('Called by'),callers)
  if(steps.length){put(a,'h3',tx('What it does'));for(let r of steps)row(r,whenText(r)+stepText(r))}
  if(tests.length){put(a,'h3',tx('Decisions and repetition'));for(let r of tests)row(r,whenText(r)+stepText(r))}
  if(exits.length){put(a,'h3',tx('Ways it can finish'));for(let r of exits)row(r,whenText(r)+(!r.when&&tests.length?told('If execution reaches this point → '):'')+stepText(r))}
  if(review.length){put(a,'h3',tx('Needs a closer look'));for(let r of review)row(r,stepText(r))}
  if(fn.rows.some(r=>r.tag==='Prepare')){put(a,'h3',tx('Setup'));for(const r of fn.rows.filter(r=>r.tag==='Prepare'))row(r,whenText(r)+stepText(r))}
  put(a,'p',tx('Grouped by purpose. Select any step to inspect its place in the program.'),'muted')
 }else{
  purposeNote(a,fn)
  put(a,'h4',tx('Step by step'))
  for(let r of fn.rows)row(r,stepText(r))
  if(!fn.rows.length)put(a,'p',tx('No explicit statements found in this body.'))
 }
 if(manual)for(const g of [...linksFor(fn),...linksFor(fn,true)])if(g.file!==doc.index)symbolButton(a,g)
 jumps(tx('Calls defined in this file'),links)
 if(!manual)jumps(tx('Called by'),callers)
 if(selected&&!$('#source').hidden)showRow(selected)
}
for(const id of ['file','folder','demo','reload'])$('#'+id).onclick=()=>openDoc(id)
for(const b of document.querySelectorAll('[data-mode]'))b.onclick=()=>{
 if(!doc)return
 // From the answers, the other pages show the first of the files the answers are about.
 if(b.dataset.mode==='answers'&&!doc.answers)openDoc('select/0')
 else if(b.dataset.mode!=='answers'&&doc.answers)openUnderneath(b.dataset.mode)
 else{mode=b.dataset.mode;render()}
}
$('#find').oninput=()=>{if(doc)sidebar()}
let checking=false
setInterval(async()=>{
 if(checking||!doc?.hash||stale)return
 const current=doc
 checking=true
 try{
  const r=await request('check')
  if(current!==doc||r.version!==current.version||r.index!==current.index)return
  if(r.dirty?.some(i=>catalog.has(i))){
   for(const i of r.dirty)catalog.delete(i)
   if(mode==='map'&&!busy)render()
  }
  if(r.changed){
   stale=true
   notice(()=>tx('Source or included file changed. Reload to update this snapshot.'))
   state('Outdated snapshot')
  }
 }catch{state('Reader disconnected')}
 finally{checking=false}
},5000)
const catalog=new Map()
let scanning=false,cancelScan=false
function remember(r){
 if(!r.functions||!r.hash)return
 catalog.set(r.index,{hash:r.hash,issues:r.issues,classes:r.classes,build:r.build,functions:r.functions.map(({rows,...f})=>({...f,file:r.index}))})
 if(!scanning)LINKS.connect(catalog,r.files||doc.files)
}
function allSymbols(){return [...catalog.values()].flatMap(x=>x.functions)}
function linksFor(f,reverse=false){
 if(!f)return []
 return allSymbols().filter(g=>{
  const [a,b]=reverse?[g,f]:[f,g]
  return b.usr&&a.calls.some(c=>c.usr===b.usr)
 })
}
async function jumpTo(f){
 if(f.file!==doc.index){
  const expected=catalog.get(f.file)?.hash
  await openDoc('select/'+f.file)
  if(doc.index!==f.file||doc.hash!==expected){state('Source changed. Refresh the project map.');return}
 }
 const match=doc.functions.find(x=>x.line===f.line&&x.usr===f.usr)
 if(match)choose(match)
}
function symbolButton(p,f){
 const txt=nice(f)+'   ·   '+doc.files[f.file]+'  L'+f.line
 const b=button(p,txt,()=>jumpTo(f),'jump')
 b.title=signature(f)
 return b
}
async function scan(){
 if(scanning){cancelScan=true;state('Finishing current file…');return}
 if(busy)return
 scanning=true;busy=true;cancelScan=false
 lockLanguages(true)
 const bar=$('progress')
 bar.max=doc.files.length;bar.value=0;bar.hidden=false
 const btn=$('#scan');btn.textContent=tx('Stop after this file')
 let errors=0
 try{
  for(const [i,file] of doc.files.entries()){
   if(cancelScan)break
   state(()=>tx('Indexing {0} / {1}',i+1,doc.files.length)+'  ·  '+file)
   const r=await request('symbols/'+i)
   if(r.error){catalog.delete(i);errors++}else remember(r)
   bar.value=i+1
  }
 }catch(e){state(()=>errorText(e.message));errors++}
 finally{
  bar.hidden=true;bar.removeAttribute('value')
  LINKS.connect(catalog,doc.files)
  scanning=busy=false;btn.textContent=tx('Index project')
  lockLanguages(false)
  protectNames()
  if(['map','manual','classes','report'].includes(mode))render()
  const partial=[...catalog.values()].filter(x=>x.issues.length).length
  const done=catalog.size,all=doc.files.length,stopped=cancelScan
  state(()=>[...(stopped?[tx('Stopped')]:[]),tx('{0} / {1} files indexed',done,all),tx('{0} partial',partial),tx('{0} failed',errors)].join('  ·  '))
 }
}
function classOverview(a){
 const tables=doc.build?.standard==='SQL'
 $('h1').textContent=tables?tx('Tables in this file'):tx('Classes in this file')
 $('#kind').textContent=tx(doc.classes?.length===1?'{0} definition':'{0} definitions',doc.classes?.length||0)
 put(a,'p',tables?tx('Choose a column to see where it is declared.'):tx('Choose a field to see where it is declared. Select a method to read its steps. Only direct references in indexed definitions are shown.'),'muted')
 if(!doc.classes?.length)put(a,'p',tables?tx('This file makes no tables.'):doc.build?.syntax?tx('No class definitions found here.'):tx('No class definitions found here. Try opening a header file.'))
 const symbols=allSymbols()
 for(const cls of doc.classes||[]){
  const methods=symbols.filter(f=>cls.usr&&f.owner===cls.usr)
  put(a,'h3',cls.name+'   ·   L'+cls.line)
  purposeNote(a,cls)
  put(a,'h4',tables?tx('What each row stores'):tx('What each object stores'))
  for(const field of cls.fields){
   const group=put(a,'div')
   const b=button(group,cap(field.title)+'   ·   L'+field.line,()=>showRow({line:field.line,end:field.line}),'jump field-link')
   b.title=field.name+'  /  '+field.type
   if(tables)continue
   const uses=methods.filter(f=>f.fieldRefs?.includes(field.usr))
   put(group,'span',uses.length?tx('Referenced by {0}',uses.map(f=>f.name).join(', ')):tx('No direct references found'),'muted')
  }
  if(!cls.fields.length)put(a,'p',tx('No explicit instance fields found.'))
  if(tables)continue
  put(a,'h4',tx('Indexed methods'))
  for(const method of methods){
   const box=put(a,'div')
   button(box,method.signature+'  ↗',async()=>{mode='manual';await jumpTo(method)},'jump')
   if(method.summary)put(box,'span',method.purpose?.text===method.summary?purposeText(method.purpose,method):method.summary)
  }
  if(!methods.length)put(a,'p',tx('No method bodies indexed. Try Index project.'))
 }
}
let reportScope='project'
// The first page for a program or web recording that File Lens explains: its answers, each with a proof that opens below it.
const TAGS={fact:['Fact','read from the file'],says:['It says','its own words, not proven'],can:['It can','able to, not seen doing it'],did:['It did','seen in the recording'],none:['Not found','looked for, not there'],unknown:['Unknown','cannot be told from this file']}
function answersPage(a){
 const r=doc.answers
 $('h1').textContent=r.title
 $('#kind').textContent=r.label
 a.hidden=false;$('#source').hidden=true;$('#panes').classList.add('single')
 put(a,'p',r.intro,'intro')
 const key=put(a,'div','','key')
 for(const [id,[label,meaning]] of Object.entries(TAGS)){
  const item=put(key,'span','');put(item,'span',tx(label),'tag '+id);item.append(tx(meaning))
 }
 for(const q of r.questions){
  const box=put(a,'section','','q');put(box,'h3',q.title)
  const list=put(box,'ul','')
  for(const x of q.answers){
   const li=put(list,'li','');put(li,'span',tx(TAGS[x.tag][0]),'tag '+x.tag);put(li,'span',x.text)
   if(!x.proof.length)continue
   const link=x.tag==='none'?tx('Where it looked'):x.tag==='unknown'?tx('Why'):x.tag!=='did'?tx('See proof'):x.proof.length===1?tx('See request'):tx('See requests')
   const why=button(li,link,()=>{
    const open=li.querySelector('.shown')
    if(open)open.remove();else put(li,'div',x.proof.join('\n'),'shown')
    why.textContent=open?link:tx('Hide');why.setAttribute('aria-expanded',String(!open))
   },'proof')
   why.setAttribute('aria-expanded','false')
  }
 }
 const more=put(a,'div','','more')
 if(doc.files.length>1||doc.code_state)button(more,tx(r.kind==='program'?'See the recovered code':'See the whole recording'),()=>openUnderneath('split'),'primary')
 button(more,tx('Save these answers on this computer'),()=>{
  const text=[r.title+' ('+r.label+')',r.path,'SHA-256 '+r.sha256,'',r.intro,...r.questions.flatMap(q=>['',q.title,...q.answers.flatMap(x=>['- '+tx(TAGS[x.tag][0])+': '+x.text,...x.proof.map(p=>'      '+p)])]),'',tx('Answers from {0}',r.madeBy)].join('\n')+'\n'
  const url=URL.createObjectURL(new Blob([text],{type:'text/plain;charset=utf-8'}))
  const link=document.createElement('a')
  link.href=url;link.download=r.title.replace(/[^\w.-]+/g,'-')+'-answers.txt';link.click()
  setTimeout(()=>URL.revokeObjectURL(url),3000)
 },'jump')
}
async function openUnderneath(next){
 // File Lens recovers a program's code after it has written the answers, so look again.
 if(doc.files.length<2)await openDoc('select/0')
 if(doc.files.length<2){
  notice(()=>tx(doc.code_state==='working'?'File Lens is still recovering the code. Try again in a moment.':doc.code_state==='failed'?'File Lens could not recover the code of this program.':doc.code_state==='stopped'?'File Lens was closed before the code was ready. Choose Explain this again in File Lens.':'There are no other files to show.'))
  return
 }
 wanted=next
 // A program starts at its main function, when that one has a name.
 await openDoc('select/'+Math.max(1,doc.files.findIndex(f=>/_main\.c$/.test(f))))
}
function report(a){
 $('h1').textContent=tx('Reader report')
 $('#kind').textContent=tx('Snapshot')+' · '+tx('{0} / {1} files indexed',catalog.size,doc.files.length)
 const controls=put(a,'div','','report-controls')
 const scope=put(controls,'select')
 scope.setAttribute('aria-label',tx('Report scope'))
 for(const [value,label] of [['project','Indexed project'],['file','Current file with detailed steps']]){
  put(scope,'option',tx(label)).value=value
 }
 scope.value=reportScope
 scope.onchange=()=>{reportScope=scope.value;render()}
 const fileOnly=reportScope==='file'
 const entries=fileOnly?[[doc.index,catalog.get(doc.index)]]:[...catalog].sort((a,b)=>a[0]-b[0])
 if(!entries.length||entries.some(([,v])=>!v)){put(a,'p',tx('Reload before exporting this snapshot.'));return}
 const output=put(a,'section','','report')
 const check=async()=>{
  const result=await request('check')
  if(busy||stale||result.version!==doc.version||result.changed||result.error||result.dirty?.some(i=>catalog.has(i))){
   state('Refresh and re-index changed files before export.');return false
  }
  return true
 }
 button(controls,tx('Save text'),async()=>{
  if(!await check())return
  const url=URL.createObjectURL(new Blob([output.innerText],{type:'text/plain;charset=utf-8'}))
  const link=document.createElement('a')
  link.href=url;link.download='PlainSight-'+reportScope+'.txt';link.click()
  setTimeout(()=>URL.revokeObjectURL(url),3000)
 },'primary')
 button(controls,tx('Print / Save PDF'),async()=>{if(await check())window.print()},'jump')
 put(controls,'p',tx('Only indexed files are included. Review source details before sharing.'),'muted')
 // Everything below is the report itself, written in the report language.
 const lang=langOf('report')
 const rt=(key,...values)=>I18N.t(lang,key,...values)
 output.lang=lang
 const purpose=f=>f?.purpose?purposeText(f.purpose,f,lang):''
 put(output,'h2',fileOnly?doc.files[doc.index]:doc.root.split('/').pop()+' · '+rt('project overview'))
 put(output,'p','PlainSight   /   '+rt('{0} files in this report',entries.length)+'   /   '+rt('{0} files available',doc.files.length)+(doc.cut?' '+rt('(inventory truncated)'):''))
 const starts=allSymbols().filter(isStart)
 const declarations=new Map()
 for(const f of allSymbols()){
  if(!f.usr)continue
  if(!declarations.has(f.usr))declarations.set(f.usr,[])
  declarations.get(f.usr).push(f)
 }
 const targets=f=>[...new Set(f.calls.flatMap(c=>declarations.get(c.usr)||[]))]
 if(!fileOnly){
  put(output,'h3',rt('How the parts connect'))
  if(!starts.length)put(output,'p',rt('No main function was found in the index. This may be a library or an incomplete project.'))
  for(const f of starts){
   put(output,'p',rt('Execution can begin in {0} at line {1}.',doc.files[f.file],f.line)+' '+purpose(f))
   for(const callee of targets(f)){
    const call=f.calls.find(c=>c.usr===callee.usr)
    put(output,'p',rt('Line {0} can call {1} in {2}.',call.line,callee.name,doc.files[callee.file])+' '+purpose(callee)+' ['+rt(callee.purpose?.basis||'Source')+']')
   }
  }
 }
 put(output,'p',rt('This is a source reading. Names and comments can be misleading. Conditional and indirect calls may differ at runtime.'),'muted')
 for(const [i,item] of entries){
  put(output,'h3',doc.files[i])
  put(output,'p','SHA-256  '+item.hash,'muted')
  if(item.issues.length)put(output,'p',rt('Partial parse · {0} errors. Check the reader before relying on these statements.',item.issues.length))
  if(item.build)put(output,'p',rt('Language setting {0}',item.build.standard)+' · '+(item.build.source?rt('selected flags from {0}',item.build.source):rt('parser defaults'))+' '+item.build.warnings.map(s=>errorText(s,lang)).join(' '))
  for(const cls of item.classes||[])put(output,'p',cls.name+' · L'+cls.line+' · '+purpose(cls)+' ['+rt(cls.purpose.basis)+']')
  if(!item.functions.length&&!item.classes?.length)put(output,'p',rt('No class or function definitions recognized in this file.'))
  for(const f of item.functions){
   put(output,'h4',signature(f,lang)+'  /  L'+f.line+'–'+f.end)
   if(f.purpose)put(output,'p',purpose(f)+' ['+rt(f.purpose.basis)+', L'+f.purpose.line+']')
   for(const r of f.role||[])if(r.text!==f.purpose?.text)put(output,'p','L'+r.line+'  '+told(r.text,lang))
   const refs=targets(f)
   if(refs.length)put(output,'p',rt('Can call {0}.',refs.map(g=>g.name+' ('+doc.files[g.file]+' L'+g.line+')').join(', ')))
   if(fileOnly){
    const local=doc.functions.find(g=>g.line===f.line&&g.usr===f.usr)
    for(const r of local?.rows||[])put(output,'div','L'+r.line+'   '+whenText(r,lang)+stepText(r,lang))
   }
  }
 }
}

function diagram(a){
 put(a,'h4',tx('Project')+'  /  '+tx('{0} of {1} files indexed',catalog.size,doc.files.length))
 const list=allSymbols()
 const partial=[...catalog.values()].filter(r=>r.issues.length).length
 put(a,'p',tx('{0} function definitions',list.length)+'  ·  '+tx('{0} files with parser errors. Links show known source relationships. Indirect calls and runtime choices can be missing.',partial),'muted')
 const starts=list.filter(isStart)
 const eventsFound=list.reduce((n,f)=>n+f.events.length,0)
 const overview=put(a,'details')
 put(overview,'summary',tx('Project overview')+'  ·  '+tx('{0} main functions',starts.length)+'  ·  '+tx('{0} event links',eventsFound))
 if(!starts.length)put(overview,'p',tx('No main function identified. Index more files or choose a function below.'))
 for(const start of starts){
  put(overview,'h4',tx('Start here'))
  symbolButton(overview,start)
  const targets=linksFor(start)
  if(targets.length){
   put(overview,'p',tx('This entry point contains calls to the following indexed definitions. Some may be conditional.'))
   for(const g of targets)symbolButton(overview,g)
  }
 }
 const fileList=put(overview,'div','','fileList')
 for(const [i,entry] of catalog){
  const label=doc.files[i]+'  ·  '+tx('{0} definitions',entry.functions.length)+(entry.issues.length?'  ·  '+tx('partial'):'')
  button(fileList,label,()=>openDoc('select/'+i),'jump')
 }
 const filter=put(a,'input','','query');filter.placeholder=tx('Find a function across indexed files')
 filter.setAttribute('aria-label',filter.placeholder)
 const matches=put(a,'div')
 filter.oninput=()=>{
  matches.replaceChildren()
  const q=filter.value.toLowerCase().trim()
  for(const f of list.filter(f=>q&&(f.signature+' '+f.title+' '+nice(f)).toLowerCase().includes(q)).slice(0,40))symbolButton(matches,f)
 }
 if(!fn){for(const f of list.slice(0,25))symbolButton(matches,f);return}
 const graph=put(a,'div','','graph')
 const edges=(title,nodes)=>{
  const col=put(graph,'div')
  put(col,'h4',title)
  for(const f of nodes)symbolButton(col,f)
  if(!nodes.length)put(col,'p',tx('None resolved'),'muted')
 }
 edges(tx('Called by'),linksFor(fn,true));put(graph,'span','→')
 button(graph,nameOf(fn),()=>showRow({line:fn.line,end:fn.line}),'node root')
 put(graph,'span','→');edges(tx('Calls'),linksFor(fn))
 const events=list.flatMap(f=>f.events.map(e=>({...e,from:f}))).filter(e=>e.handler===fn.name||e.from.usr===fn.usr)
 for(const e of events){
  put(a,'h4',tx('Possible event link • matched by name'))
  button(a,e.sender+' · '+e.signal+' → '+e.handler+' · L'+e.line,async()=>{await jumpTo(e.from);showRow({line:e.line,end:e.line})},'jump')
 }
 put(a,'h4',tx('Decision map')+'   /   '+nameOf(fn))
 put(a,'p',tx('Select a step to read the corresponding source. A return ends its branch.'),'muted')
 let pos=0
 function branches(parent,depth,check){
  const branch=put(parent,'div','','branch')
  const yes=put(branch,'div');put(yes,'small',tx(check?'Yes':'Body'))
  build(yes,depth+1)
  if(!check)return
  const no=put(branch,'div');put(no,'small',tx('No'))
  const next=fn.rows[pos]
  if(next?.tag==='Else'&&next.depth===depth){
   pos++
   // "Otherwise, if …" is a check of its own, with its own yes and no.
   if(next.test){button(no,'L'+next.line+'   '+stepText(next),()=>showRow(next),'node Check');branches(no,depth,true)}
   else build(no,depth+1)
  }else put(no,'p',tx('Continue'),'muted')
 }
 function build(parent,depth){
  let terminal=false
  while(pos<fn.rows.length&&fn.rows[pos].depth>=depth){
   const r=fn.rows[pos++]
   if(r.depth!==depth||r.tag==='Else'){button(parent,'L'+r.line+'  '+stepText(r),()=>showRow(r),'node');continue}
   if(parent.children.length)put(parent,'div',terminal&&r.tag!=='Function'?tx('Other path'):'↓','arrow')
   button(parent,'L'+r.line+'   '+stepText(r),()=>showRow(r),'node '+r.tag)
   terminal=['Return','Exit'].includes(r.tag)||terminal&&r.tag==='Function'
   if(['Check','Loop','Branch','Try','Catch','Case','Function'].includes(r.tag)){
    branches(parent,depth,r.tag==='Check')
   }
  }
 }
 build(put(a,'div','','flow'),0)
}
function purposeNote(a,f){
 if(!f.purpose)return
 const p=f.purpose
 const note=put(a,'div','','purpose')
 put(note,'h4',tx('Purpose')+' · '+tx(p.basis))
 put(note,'p',purposeText(p,f))
 button(note,tx('See source')+' · L'+p.line,()=>showRow({line:p.line,end:p.line}),'jump')
 if(p.basis==='Unknown'&&f.rows)button(note,tx('Ask Claude or Codex what it is for'),()=>{
  // Name English only when the answer is meant to be in English.
  pendingAsk=prefs.ui==='en'&&langOf('ai')==='en'?'What is this function for, and why does it exist? Explain in everyday English for someone who does not program.':tx('What is this function for, and why does it exist?')+' '+tx('Explain in everyday language for someone who does not program.')
  mode='ask';render()
 },'jump')
}
function explainRole(a,f){
 purposeNote(a,f)
 put(a,'h3',tx('What this function does and why the checks matter'))
 if(doc.issues.length)put(a,'p',tx('The parse is incomplete. Verify the highlighted lines.'),'muted')
 if(!f.role?.length)put(a,'p',tx('Check the source and caller links for context.'))
 for(const entry of f.role||[]){
  const line=entry.line
  const b=button(a,'L'+line+'   '+told(entry.text),()=>showRow({line,end:line}),'jump evidence')
  if(entry.target)button(a,tx('See action')+' · L'+entry.target,()=>showRow({line:entry.target,end:entry.target}),'jump')
 }
 const callers=linksFor(f,true)
 if(callers.length){
  put(a,'h4',tx('Where the program uses it'))
  for(const caller of callers.slice(0,10)){
   const line=caller.calls.find(c=>c.usr===f.usr).line
   button(a,nameOf(caller)+'   ·   '+doc.files[caller.file]+' L'+line,async()=>{
    await jumpTo(caller)
    if(doc.index===caller.file&&fn?.usr===caller.usr)showRow({line,end:line})
   },'jump')
  }
 }
 put(a,'p',tx('These are source-based observations. The author’s motivation may be undocumented.'),'muted')
}
// Example questions and what each is about, so an example works in every language.
const EXAMPLES=[['Why is this function here?','why'],['Where does it start?','start'],['What calls this?','reverse'],['What can fail?','exits'],['Which buttons are connected?','event']]
function localAnswer(a,q){
 const names=allSymbols(),s=q.toLowerCase()
 const example=EXAMPLES.find(([text])=>tx(text)===q)?.[1]
 const about=topic=>example?example===topic:I18N.intent(topic,s,prefs.ui)
 const found=names.filter(f=>[f.name.toLowerCase(),f.title].some(n=>n&&s.includes(n)))
 const f=found.sort((a,b)=>b.name.length-a.name.length)[0]||fn
 put(a,'p',tx('Local lookup')+'  ·  '+tx('{0} of {1} files indexed',catalog.size,doc.files.length),'muted')
 if(about('start')){
  const functions=names.filter(isStart)
  if(!functions.length)put(a,'p',tx('No main function found in the indexed files.'))
  functions.forEach(x=>symbolButton(a,x));return
 }
 if(about('event')){
  let hits=0
  for(const x of names)for(const e of x.events){
   const b=button(a,e.sender+' • '+e.signal+' → '+e.handler+' (L'+e.line+')',async()=>{await jumpTo(x);showRow({line:e.line,end:e.line})},'jump')
   hits++
  }
  if(!hits)put(a,'p',tx('No supported Qt connections found in the indexed source.'))
  return
 }
 if(!f){put(a,'p',tx('Select a function or index the project first.'));return}
 if(about('why')){
  if(f.usr!==fn?.usr||f.file!==undefined&&f.file!==doc.index){
   put(a,'p',tx('Open the matching definition to see its source-linked explanation.'))
   symbolButton(a,f)
  }else explainRole(a,fn)
  return
 }
 const reverse=about('reverse')
 if(reverse||about('calls')){
  put(a,'h3',tx(reverse?'Callers of {0}':'Resolved calls from {0}',nameOf(f)))
  const fs=linksFor(f,reverse)
  for(const g of fs)symbolButton(a,g)
  if(!fs.length)put(a,'p',tx('None resolved in the current index. Other files or indirect calls may be involved.'))
  return
 }
 if(f.usr!==fn?.usr||f.file!==undefined&&f.file!==doc.index){
  put(a,'p',tx('Open the matching function for details.'));symbolButton(a,f);return
 }
 const exits=about('exits')
 const keys=s.match(prefs.ui==='en'?/[a-z0-9_]{4,}/g:/[\p{L}\p{N}_]{4,}/gu)?.filter(k=>!['does','what','that','this','where','when','which','with','from','happen'].includes(k))||[]
 const searched=r=>(prefs.ui==='en'?r.body:r.body+' '+stepText(r)).toLowerCase()
 const rows=fn.rows.filter(r=>exits?['Guard','Check','Exit','Return'].includes(r.tag):keys.some(k=>searched(r).includes(k)))
 put(a,'h3',tx(exits?'Conditions and exits in {0}':'Matching steps in {0}',nameOf(fn)))
 if(!rows.length)put(a,'p',tx('I couldn’t establish that from local rules. Try “What does this call?” or use the optional AI reader.'))
 for(const r of rows)button(a,'L'+r.line+'  '+whenText(r)+stepText(r),()=>showRow(r),'jump')
}
$('#scan').onclick=scan

// Local edits are written as a fixed sentence. Accept it in the interface language and pass on the English form.
function localEdit(question){
 if(prefs.ui==='en')return question
 const words=tx('Change "{0}" to "{1}"').split(/\{[01]\}/).map(s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&').replace(/\s+/g,'\\s*'))
 const m=question.match(new RegExp('^'+words[0]+'([^"\\n]+)'+words[1]+'([^"\\n]*)'+words[2]+'[.。]?$','i'))
 return m?'Change "'+m[1]+'" to "'+m[2]+'"':question
}
function assistantPanel(a){
 const editing=mode==='edit'
 if(!fn){put(a,'p',tx('Choose a function first.'));return}
 put(a,'h3',tx(editing?'Describe one change to {0}':'Ask about {0}',nameOf(fn)))
 put(a,'p',tx(editing?'Local mode replaces text once within this function. Review a diff and download a separate copy. The original stays untouched.':'Search function calls, conditions, exits and Qt events in the local index. Index the project for links across files.'))
 const sel=put(a,'select')
 sel.setAttribute('aria-label',tx('Assistant provider'))
 for(const id of ['Local','Claude','Codex'])put(sel,'option',id==='Local'?tx('Local • offline'):tx('{0} CLI • external request',id)).value=id
 const q=put(a,'textarea');q.rows=3;q.maxLength=2000;q.id='question'
 q.setAttribute('aria-label',tx('Your question or change'))
 if(pendingAsk&&!editing){q.value=pendingAsk;sel.value='Claude';pendingAsk=''}
 q.placeholder=editing?tx('Change "{0}" to "{1}"','Recording saved.','Your recording is ready.'):tx('Who calls {0}?','saveRecording')
 const go=button(a,'',()=>submit(),'primary')
 const choices=put(a,'div')
 const result=put(a,'div')
 function reset(){
  result.replaceChildren();choices.replaceChildren()
  go.textContent=tx(sel.value==='Local'?(editing?'Preview change':'Ask locally'):'Review what will be sent')
  if(sel.value==='Local'){
   const examples=editing?[tx('Change "{0}" to "{1}"',tx('old text'),tx('new text'))]:EXAMPLES.map(([text])=>tx(text))
   for(const example of examples)button(choices,example,()=>{q.value=example;if(!editing)submit();else q.focus()},'jump')
  }else put(choices,'p',tx('Only continue if this code can be shared. The selected CLI uses its own account, privacy settings and limits. Review for secrets. Automated screening is incomplete.'),'muted')
 }
 async function submit(confirmed){
  if(busy)return
  result.replaceChildren()
  const question=q.value.trim(),provider=sel.value
  if(!question){q.focus();return}
  if(stale){put(result,'p',tx('Reload this file first.'));return}
  if(!editing&&provider==='Local'){localAnswer(result,question);return}
  busy=true;go.disabled=q.disabled=sel.disabled=true
  lockLanguages(true)
  $('progress').hidden=false
  state(()=>confirmed?tx('Waiting for {0}…',provider):tx('Preparing preview…'))
  try{
   const payload={version:doc.version,index:doc.index,hash:doc.hash,line:fn.line,usr:fn.usr,task:editing?'edit':'ask',question:provider==='Local'?localEdit(question):question,provider,confirmed,language:langOf('ai')}
   await ready
   const r=await (await fetch('/assistant',{method:'POST',headers:{'X-Key':token,'Content-Type':'application/json'},body:JSON.stringify(payload)})).json()
   if(r.error)throw Error(r.error)
   if(r.prompt){
    put(result,'h3',tx('Review the full prompt for {0}',provider))
    put(result,'pre',r.prompt)
    button(result,tx('Send this prompt to {0}',provider),()=>submit(r.prompt),'primary')
    button(result,tx('Cancel'),reset)
   }else if(r.answer){
    put(result,'h3',tx('{0} interpretation • check against the source',provider))
    put(result,'pre',r.answer).lang=langOf('ai')
    button(result,tx('View original'),()=>showRow({line:fn.line,end:fn.end}),'jump')
   }else{
    put(result,'h3',tx(r.issues.length?'Clang found problems':'Parsed successfully • untested proposal'))
    put(result,'pre',r.diff).id='diff'
    if(r.issues.length)put(result,'pre',r.issues.map(s=>errorText(s)).join('\n'))
    if(r.copy)button(result,tx('Download proposed copy'),async()=>{
     const check=await request('check')
     if(stale||check.changed||check.error){state('Source changed. Start a new preview.');return}
     const url=URL.createObjectURL(new Blob([r.copy],{type:'text/plain'}))
     const link=document.createElement('a');link.href=url
     link.download='proposed-'+doc.files[doc.index].split('/').pop();link.click()
     setTimeout(()=>URL.revokeObjectURL(url),3000)
    },'primary')
   }
  }catch(e){put(result,'p',errorText(e.message))}
  finally{busy=false;go.disabled=q.disabled=sel.disabled=false;lockLanguages(false);$('progress').hidden=true;state(()=>tx('Ready')+'  ·  '+tx('Original unchanged'))}
 }
 q.oninput=()=>result.replaceChildren()
 sel.onchange=()=>reset();reset()
}

function applyLanguage(){
 document.documentElement.lang=prefs.ui
 for(const e of document.querySelectorAll('[data-text]'))e.textContent=tx(e.dataset.text)
 showUpdate()
 $('#find').placeholder=tx('Find files or functions')
 $('#find').setAttribute('aria-label',tx('Filter files and functions'))
 $('#version').title=tx('PlainSight version')
 $('#scan').textContent=tx(scanning?'Stop after this file':'Index project')
 for(const choice of document.querySelectorAll('#languages select')){
  const kind=choice.dataset.choice
  choice.replaceChildren()
  if(kind!=='ui')put(choice,'option',tx('Same as interface')).value='auto'
  for(const [code,name] of Object.entries(I18N.languages)){
   const option=put(choice,'option',name)
   option.value=option.lang=code
  }
  choice.value=prefs[kind]
 }
 $('#state').textContent=stateText()
 $('#notice').textContent=noticeText()
 sourceTitle()
 if(!doc){
  $('h1').textContent=tx('Reading…')
  $('#kind').textContent=tx('Local analysis')
  $('#count').textContent=tx('Files')
  $('#fc').textContent=tx('Functions')
  return
 }
 // Keep a question that is being written.
 const question=$('#question')?.value,provider=$('#question')&&$('article select').value
 sidebar();render()
 if(question!==undefined&&$('#question')){
  $('article select').value=provider
  $('article select').onchange()
  $('#question').value=question
 }
}
async function setLanguage(kind,value){
 prefs[kind]=value
 if(kind==='ui')applyLanguage()
 else if(doc&&kind==='report'&&mode==='report')render()
 try{
  const saved=await request('preferences',{[kind]:value})
  if(saved.error||!saved.ui)throw Error(saved.error||'Could not save the language choice.')
 }catch(e){state(()=>tx('Language choice applied for this session only. {0}',errorText(e.message)))}
}
for(const choice of document.querySelectorAll('#languages select'))choice.onchange=()=>setLanguage(choice.dataset.choice,choice.value)
// New versions. Only the desktop app brings window.updates.listen and .ask; this page never contacts anything itself.
// In a browser, window.updates is the element with id="updates", so the functions are what is asked for.
let news={state:'none'},steps=false
function showUpdate(){
 const bar=$('#update'),ask=window.updates?.ask,{state:at,version,now}=news
 $('#updates').hidden=!ask
 if(!ask)return
 $('#updates input').checked=news.auto!==false
 $('#updates button').disabled=['checking','downloading','installing'].includes(at)
 bar.textContent='';bar.hidden=at==='none'
 if(bar.hidden)return
 const said={checking:()=>tx('Looking for a new version…'),current:()=>tx('PlainSight is up to date.')+' ('+now+')',
  offline:()=>tx('Could not check for updates. PlainSight works as usual.'),available:()=>tx('PlainSight {0} is available. You have {1}.',version,now),
  downloading:()=>tx('Downloading the update… {0} %',news.percent),
  installing:()=>tx('Installing the update. PlainSight closes and opens again. Your computer may ask for permission or a password.'),
  updated:()=>tx('PlainSight was updated to {0}.',version)}[at]
 put(bar,'span',said()+(news.problem?' '+tx('The update was not installed.')+' '+tx(news.problem):''))
 if(at==='available'){
  // The page of the newest version holds the full packages and says what changed.
  if(news.small)button(bar,tx('Update now'),()=>ask('install',version),'main')
  button(bar,tx(news.small&&!news.problem?'What’s new':'Get the full version'),()=>ask('page'),news.small?'':'main')
  if(news.kind==='mac')button(bar,tx('How to update'),()=>{steps=!steps;showUpdate()})
  button(bar,tx('Later'),()=>ask('later',version))
  if(steps&&news.kind==='mac')put(bar,'p',tx('Close PlainSight. Open the file you downloaded, drag PlainSight into Applications and choose Replace. Your files and settings stay as they are.'))
 }else if(['current','offline','updated'].includes(at))button(bar,tx('Close'),()=>ask('close'))
}
// What is open now, to open it again after the update: a folder, or a file on its own or with answers from File Lens,
// and which of its files is shown. The example inside PlainSight is not kept.
const showing=()=>!doc?.root||!doc.files||/[\\/]resources[\\/]reader[\\/]demo$/.test(doc.root)?['','']:
 [doc.folder?doc.root:doc.root+'/'+doc.files[0],doc.files[doc.index]??'']
let again=''
function showAgain(){
 if(!again||busy||!doc?.files)return
 const i=doc.files.indexOf(again)
 again=''
 if(i>=0&&i!==doc.index)openDoc('select/'+i)
}
if(window.updates?.listen){
 window.updates.listen(({show,...n})=>{news=n;showUpdate();if(show){again=show;showAgain()}})
 $('#updates input').onchange=e=>window.updates.ask('auto',e.target.checked)
 $('#updates button').onclick=()=>window.updates.ask('check')
}
async function begin(){
 try{
  const saved=await request('preferences')
  if(saved.ui)Object.assign(prefs,{ui:saved.ui,report:saved.report,ai:saved.ai})
 }catch{}
 applyLanguage()
 window.updates?.ask?.('hello')
 await openDoc('start')
 showAgain()
}
begin()
