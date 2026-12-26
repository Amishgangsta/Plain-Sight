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
// Connects the calls found by the shared reader (analyze_code.py) to the functions they mean, in all files read so
// far. A call says which names it may stand for ("Shop.add"), how many values it hands over, and where an imported
// name comes from. A link is made only when exactly one function fits; anything else stays unresolved.
const LINKS=(()=>{
 const bare=s=>s.replace(/\\/g,'/').replace(/^(?:\.{1,2}\/)+|^\.+/,'').replace(/\.(?:\w{1,4}|d\.ts)$/,'')
 // catalog: Map of file number -> report; files: their names
 function connect(catalog,files){
  const groups=new Map()
  for(const [file,report] of catalog){
   if(!report.build?.syntax)continue
   const language=report.build.standard
   if(!groups.has(language))groups.set(language,{functions:new Map(),bases:new Map(),reports:[],same:report.build.syntax.anycase?s=>s.toLowerCase():s=>s})
   const group=groups.get(language)
   group.reports.push([file,report])
   for(const f of report.functions)if(f.usr){
    const name=group.same(f.name)
    if(!group.functions.has(name))group.functions.set(name,[])
    group.functions.get(name).push({file,usr:f.usr,takes:f.params.length,local:f.local})
   }
   for(const c of report.classes||[])if(c.bases?.length)group.bases.set(group.same(c.name),c.bases)
  }
  const one=(found,call)=>{
   if(found.length>1)found=found.filter(f=>f.takes===call.args)
   return found.length===1?found[0].usr:null
  }
  for(const {functions,bases,reports,same} of groups.values())for(const [file,report] of reports)for(const f of report.functions)for(const call of f.calls){
   if(!call.wanted)continue
   call.usr=null
   const names=[...call.wanted],seen=new Set()
   while(names.length){
    const name=same(names.shift())
    if(seen.has(name))continue
    seen.add(name)
    // A function marked local can only be called from its own file.
    const all=(functions.get(name)||[]).filter(x=>x.file===file||!x.local),here=all.filter(x=>x.file===file)
    let found=here
    if(!here.length&&!call.near){
     const from=call.from&&bare(call.from).replace(/\.(?=\w)/g,'/')
     const named=from?all.filter(x=>('/'+files[x.file].replace(/\.\w+$/,'').replace(/\/(?:index|__init__)$/,'')).endsWith('/'+from)):[]
     found=named.length?named:all
    }
    if(found.length){call.usr=one(found,call);break}
    // Not there: it may come from what the class builds on.
    const [owner,own]=name.split('.')
    if(own)for(const base of bases.get(owner)||[])names.push(base+'.'+(own===owner?base:own))
   }
  }
 }
 return {connect}
})()
