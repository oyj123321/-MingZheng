async function json20(path,body){
 const res=await fetch('/api/'+path,body?{method:'POST',headers:{'X-MZ':'local','Content-Type':'application/json'},body:JSON.stringify(body)}:{})
 const data=await res.json().catch(()=>({}))
 if(!res.ok)throw Error(data.error||'请求失败，请刷新')
 return data
}
async function enrich20(r){
 const [loop,desk]=await Promise.all([api('follow19/'+r.id),api('desk20/'+r.id)])
 r.loop=loop;r.desk=desk
}
function button20(node,label,fn,cls){
 const b=el('button',label,node,cls)
 b.type='button';b.onclick=fn;return b
}
function entry20(parent,label,limit=500,big=false){
 const x=el(big?'textarea':'input','',el('label',label,parent))
 x.maxLength=limit;x.setAttribute('aria-label',label)
 return x
}
function open20(title){
 const dialog=$('#panel20')
 dialog.replaceChildren()
 dialog.onclose=()=>dialog.replaceChildren()
 const top=el('div','',dialog,'bar20')
 el('h3',title,top)
 button20(top,'关闭',()=>dialog.close())
 dialog.showModal()
 return dialog
}
function send20(node,label,fn){
 const warning=el('p','',node,'error20')
 const b=button20(node,label,async()=>{
  if(busy)return
  busy=true;b.disabled=true
  try{await fn()}catch(err){warning.textContent=err.message}
  finally{busy=false;b.disabled=false}
 },'primary')
}
function reset20(){
 $('#strip').replaceChildren()
 $('#worktabs').hidden=true
 for(const id of ['checks20','feedback20','remove20']){
  $('#'+id).replaceChildren();$('#'+id).hidden=true
 }
 $('#path').hidden=false
 $('#exercise20').onclick=()=>task(async()=>{
  if(!confirm('新建一份虚构语境练习，使用固定清单核查两项自述？'))return
  const sample=await api('sandbox',{exercise:'context20'})
  $('#goal').value='A10';$('#mode').value='fixed'
  const run=await api('agent/'+sample.id,{rev:1,confirm:'yes',mode:'fixed',goal:'A10'})
  firstRun=String(run.id);await load(sample.id);show20('feedback20')
 })
 $('#create20').onclick=()=>{
  const box=open20('新建虚构教学病例')
  el('p','可先做纯文本问诊。带图病例使用锐利、无身份信息的教学示意图。',box)
  button20(box,'载入语境练习 · 谁在怕冷',()=>task(async()=>{
   box.close()
   $('#goal').value='A10'
   await load((await api('sandbox',{exercise:'context20'})).id)
  }))
  const name=entry20(box,'病例代号',48),text=entry20(box,'问诊原文',4000,true),student=entry20(box,'学生理由',1500,true)
  const a=el('a','需要选区？前往图文录入 ↗',box);a.href='/'
  send20(box,'保存并载入',async()=>{
   const created=await api('case',{name:name.value,text:text.value,student:student.value})
   box.close();$('#goal').value='A10';await load(created.id)
  })
 }
}
function show20(name){
 for(const b of document.querySelectorAll('#worktabs button')){
  $('#'+b.dataset.view).hidden=b.dataset.view!==name
  b.classList.toggle('current',b.dataset.view===name)
 }
}
function locate20(r,s){
 if(s.eid)focusItem(r.items.find(x=>x.id===s.eid))
 if(s.kind==='text'){
  const chars=Array.from(r.origin.text),node=$('#text')
  node.textContent=chars.slice(0,s.start).join('')
  el('mark',chars.slice(s.start,s.end).join(''),node)
  node.append(chars.slice(s.end).join(''))
  $('#loc').textContent='回查原句 · ['+s.start+', '+s.end+')'
 }
 const anchor=$(s.kind==='image'?'#photo':s.kind==='student'?'#claim':'#text')
 anchor.scrollIntoView({block:'nearest'})
 anchor.animate([{background:'#ffd185'},{background:'transparent'}],900)
}
function cite20(root,r,source){
 const label=source.kind==='image'?source.eid+' 原图选区':source.kind==='student'?'学生理由':'「'+source.label.slice(0,24)+(source.label.length>24?'…':'')+'」'
 button20(root,label,()=>locate20(r,source),'ref20')
}
function review20(r,q){
 const d=r.desk,prev=d.reviews[q.id],box=open20(q.id+'　'+q.title)
 el('p','仅审核这项教学检查的依据。通过后保留审核快照，不能用于发布医学裁决。',box)
 el('b',q.ask,box)
 if(prev)el('p','上次 · '+prev.status+'　'+prev.author+'　'+prev.reason+'　'+(prev.source||'')+' '+(prev.location||''),box)
 const status=el('select','',box)
 for(const s of ['退修','通过',...(prev?.status==='通过'?['撤回']:[])])status.add(new Option(s,s))
 const fields={}
 for(const [k,v] of Object.entries({author:'审核代号',reason:'审核意见',source:'通过时填写依据和版次',location:'页码或条款',excerpt:'原文摘录'}))
  fields[k]=entry20(box,v,k==='author'?32:500,k==='excerpt')
 send20(box,'保存审核版本',async()=>{
  await json20('protocol20',{name:q.id,version:d.version,seq:prev?.seq||0,status:status.value,
   ...Object.fromEntries(Object.entries(fields).map(([k,x])=>[k,x.value]))})
  box.close();await openRun();show20('checks20')
 })
}
function checks20(r){
 const root=$('#checks20'),d=r.desk
 el('p','以下检查读取本次快照。“可回查”只说明所需线索存在。未审检查仅作提示，不参与分组裁决。',root)
 for(const q of d.checks){
  const row=el('details','',root,'card20')
  const summary=el('summary',q.id+'　'+q.title,row)
  el('span',q.state,summary,q.state==='可回查'?'ok20':'warn20')
  const names=keys=>(keys||[]).map(k=>d.labels[k]).join('、')
  const prev=d.reviews[q.id]
  el('p',q.ask,row)
  for(const [label,value] of [['必需',names(q.all)],['满足其一',names(q.any)],['可选',names(q.optional)],['排除线索',names(q.exclude)],
   ['依赖',q.depends?.join('、')],['仍缺',q.missing.concat(q.blocked).join('、')],['已调用',q.providers.join('、')]]){
   if(value)el('div',label+'　'+value,row)
  }
  for(const k of q.risks.concat(q.found)){
   const line=el('div',d.labels[k]+'　',row)
   for(const s of d.facts[k].slice(0,3))cite20(line,r,s)
  }
  el('p','教学检查 · '+(prev?prev.status+' #'+prev.seq+'　'+(prev.source||'')+' '+(prev.location||''):'待审核'),row)
  if(prev?.excerpt)el('blockquote',prev.excerpt,row)
  button20(row,'审核检查依据',()=>review20(r,q))
 }
 const a=el('a','A06、A09、A10 分组规则与盲评 ↗',root);a.href='teaching.html'
 const history=el('a','查看历次审核记录 ↗',root);history.href='/api/protocol20';history.target='_blank'
}
function feedback20(r){
 const root=$('#feedback20'),d=r.desk
 root.replaceChildren()
 el('p','27B 可从有来源的语句中挑选首条反馈。其余条目由系统按固定顺序补齐，老师签注后保留各版。',root)
 const action=el('div','',root,'bar20')
 async function post(data){
  tell('正在处理教学反馈…')
  r.desk=await json20('desk20/'+r.id,{...data,token:d.token})
  feedback20(r);timeline20(r);tell('已保存到记录 #'+r.id+'，未修改证据与规则。')
 }
 if(!d.readonly){
  button20(action,'生成草稿',()=>task(()=>post({op:'draft',mode:'fixed'})),'primary')
  if(configured)button20(action,'27B 选择反馈',()=>task(()=>post({op:'draft',mode:'model'})))
 }else el('p','历史记录只读。请开始新核查后生成反馈。',root)
 const last=d.history.at(-1)
 function lines(parent,rows,edit=false){
  for(const row of rows){
   const card=el('div','',parent,'card20')
   el('small',row.id+'　/　'+row.owner,card)
   el('div',row.body,card)
   for(const s of row.refs)cite20(card,r,s)
   if(edit)button20(card,'修改此句',()=>{
    const box=open20('修改教学反馈')
    const x=entry20(box,'反馈正文',500,true);x.value=edit[row.id]
    send20(box,'保留修改',async()=>{
     if(!x.value.trim())throw Error('请保留反馈正文')
     edit[row.id]=x.value.trim();card.querySelector('div').textContent=edit[row.id];box.close()
    })
   })
  }
 }
 if(!last||last.snapshot!==d.snapshot){
  el('h3','本轮可引用的线索',root);lines(root,d.suggestions)
 }else{
  const editing=last.op==='draft'&&!d.readonly
  el('h3',last.op==='sign'?'教师签注 · '+last.author:'未签注草稿 · '+labels[last.method],root)
  if(last.method==='fallback')el('p','模型未能选出有效引用，已使用固定顺序。',root,'warn20')
  const edits=editing&&Object.fromEntries(last.lines.map(x=>[x.id,x.body]))
  lines(root,last.lines,edits)
  if(editing){
   const author=entry20(root,'签注代号',32)
   button20(root,'确认并签注',()=>task(()=>post({op:'sign',edits,author:author.value,parent:last.id})),'primary')
  }
 }
 const history=el('details','',root,'card20')
 el('summary','历次反馈（'+d.history.length+'）',history)
 for(const old of [...d.history].reverse()){
  el('p',when(old.stamp)+' · '+(old.author||'草稿')+(old.snapshot!==d.snapshot?' · 历史依据':''),history)
  lines(history,old.lines)
 }
 const a=el('a','导出本轮反馈与引用 ↓',root);a.href='/api/desk20/'+r.id;a.download='desk-'+r.id+'.json'
}
async function experiment20(r,body){
 const root=$('#remove20')
 const v=await json20('attribution/'+r.id,body)
 root.replaceChildren()
 el('p','在同一复核快照上移除来源，不重跑模型。预期只能锁定一次，实验不会写回原案。',root)
 const match=v.experiments.find(e=>e.packet.snapshot===v.snapshot)
 if(match?.report){
  for(const a of match.report.arms)el('div',({image:'去舌图',text:'去问诊',student:'去学生理由'})[a.target]||a.target,el('div',a.expected+' → '+a.actual+' · '+(a.hit?'吻合':'不符'),root,'card20'))
 }else if(v.flags.length)el('p',v.flags.join(' · '),root,'warn20')
 else if(match){
  el('p','已锁定 · '+match.packet.author+'　'+match.packet.reason,root)
  button20(root,'运行并计分',()=>task(()=>experiment20(r,{snapshot:v.snapshot,op:'score',lock:match.packet.hash})),'primary')
 }else{
  const fields={}
  for(const [k,label] of Object.entries({image:'去舌图',text:'去问诊',student:'去学生理由'})){
   const select=el('select','',el('label',label+'　',root))
   select.add(new Option('选择预期',''));for(const opt of v.kinds)select.add(new Option(opt,opt))
   fields[k]=select
  }
  const author=entry20(root,'代号',32),reason=entry20(root,'预期理由')
  button20(root,'锁定三项预期',()=>task(async()=>{
   if(confirm('确认锁定本轮预期？锁定后不能重填。'))await experiment20(r,{snapshot:v.snapshot,op:'declare',author:author.value,
    reason:reason.value,expected:Object.fromEntries(Object.entries(fields).map(([k,s])=>[k,s.value]))})
  }),'primary')
 }
 const link=el('a','完整报告与单字段实验 ↗',root);link.href='attribution.html?run='+r.id+'&tab=experiment'
}
function timeline20(r){
 const strip=$('#strip');strip.replaceChildren()
 const latest=r.desk.history.at(-1)
 const caption=latest?.snapshot===r.desk.snapshot?(latest.op==='sign'?'已签注':'草稿'):'待复盘'
 for(const [label,target] of [['取证　'+r.steps.length+' 步','path'],['检查　'+r.desk.checks.length+' 项','checks20'],
  ['补核　'+r.loop.used+' 次','path'],['教学反馈　'+caption,'feedback20'],['移除对照','remove20']]){
  button20(strip,label,()=>$('#worktabs [data-view="'+target+'"]').click())
 }
}
function render20(r){
 $('#worktabs').hidden=false
 timeline20(r);checks20(r);feedback20(r);show20('path')
 for(const b of document.querySelectorAll('#worktabs button')){
  b.onclick=()=>task(async()=>{
   show20(b.dataset.view)
   if(b.dataset.view==='remove20')await experiment20(r)
  })
 }
}
