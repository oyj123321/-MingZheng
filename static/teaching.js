const $=id=>document.getElementById(id)
const value=id=>$(id).value.trim()
const show=(id,s)=>$(id).textContent=s
const empty=id=>{const x=$(id);x.replaceChildren();return x}
const date=t=>new Date(t*1000).toLocaleString('zh-CN',{hour12:false})
const make=(node,tag,s,cls='')=>{
 const x=document.createElement(tag)
 x.textContent=s;x.className=cls;node.append(x)
 return x
}
function line(parent,name,s){
 const row=make(parent,'div','','line')
 make(row,'b',name);make(row,'small',s)
}
function table(node,head,rows){
 const t=make(make(node,'div','','scroll'),'table','')
 for(const [i,row] of [head,...rows].entries()){
  const tr=make(t,'tr','')
  for(const v of row)make(tr,i?'td':'th',v)
 }
}
let data,goal='A06',idx=0,page='rules',busy=false,dirty=false
function msg(s='',error=false){show('msg',s);$('msg').className=error?'error':''}
function switchTo(next){
 page=next
 for(const btn of document.querySelectorAll('nav button')){
  btn.classList.toggle('active',btn.dataset.page===next)
  $(btn.dataset.page).hidden=btn.dataset.page!==next
 }
 msg()
}
async function api(op='',body={}){
 const res=await fetch('/api/teaching17'+(op?'/'+op:''),op?{
  method:'POST',headers:{'Content-Type':'application/json','X-MZ':'local'},
  body:JSON.stringify({...body,author:value('author'),batch:data.batch})
 }:{})
 const json=await res.json()
 if(!res.ok)throw Error(json.error||'保存失败，请刷新后重试')
 data=json
}
function author(){
 if(value('author'))return true
 msg('请先填写本次操作的教师代号。',true);$('author').focus();return false
}
async function save(op,body,message){
 if(busy||!author())return
 busy=true
 $('rules').inert=$('blind').inert=$('report').inert=true
 try{
  await api(op,body)
  if(op==='label'){
   const n=data.cohort.length
   for(let k=1;k<n;k++){
    const j=(idx+k)%n
    if(!data.answers[data.cohort[j].id]){idx=j;break}
   }
  }
  dirty=false;draw();msg(message)
 }catch(e){msg(e.message,true)}
 finally{busy=false;$('rules').inert=$('blind').inert=$('report').inert=false}
}
function renderRules(){
 const list=empty('ruleList')
 for(const [g,r] of Object.entries(data.rules)){
  const b=make(list,'button',g+'　'+r.plan.name,g===goal?'active':'')
  make(b,'small',r.status)
  b.onclick=()=>{if(!discard())return;goal=g;renderRules();msg()}
 }
 const r=data.rules[goal],p=r.plan
 $('flow').href='flow.html?goal='+goal
 show('title',p.rule+'　'+p.name)
 show('state',r.status+(r.revision?' #'+r.revision:''))
 $('state').classList.toggle('ok',r.status==='通过')
 const facts=empty('facts')
 make(facts,'div','完成条件为“'+p.required+'”'+'。排除条件为“'+p.exclude+'”。建议'+p.action+'。','info')
 for(const f of p.fields){
  const source=p.routes.interview?.includes(f)?'原句':'选区'
  line(facts,f+' '+p.labels[f]+' · '+source,['甲','乙','未知'].filter(g=>p.groups[f][g]).map(g=>g+'＝'+p.groups[f][g].join('、')).join('　'))
 }
 const history=empty('history')
 if(!r.history.length)make(history,'p','尚无审核记录。')
 for(const q of r.history){
  const item=make(history,'details','')
  make(item,'summary','#'+q.id+'　'+q.status+' · '+q.author+'　'+date(q.stamp))
  make(item,'p',q.reason)
  if(q.votes){
   for(const k of data.checks)line(item,k,q.votes[k])
   make(item,'p',[q.source,q.location,q.excerpt].filter(Boolean).join(' · '))
   make(item,'p','分歧兼缺项时'+q.priority)
  }
  make(item,'small','记录摘要 '+q.hash)
 }
 const votes=empty('votes')
 data.checks.forEach((name,i)=>{
  const row=make(votes,'label',name,'line')
  const s=make(row,'select','')
  s.id='vote'+i
  for(const v of ['','通过','退修'])s.add(new Option(v||'未选择',v))
 })
 for(const id of ['priority','source','location','excerpt','reason'])$(id).value=''
 $('withdraw').hidden=r.status!=='通过'
}
function review(status){
 if(!author())return
 const r=data.rules[goal]
 const body={goal,status,revision:r.revision,signature:r.signature,
  votes:data.checks.map((_,i)=>value('vote'+i))}
 for(const k of ['source','location','excerpt','priority','reason'])body[k]=value(k)
 if(!body.reason)return msg('请填写本次审核理由。',true)
 if(status!=='撤回'){
  if(body.votes.includes('')||!body.priority)return msg('请先完成四项审核并选择分歧兼缺项的处理方式。',true)
  if(status==='通过'&&(!body.source||!body.location||!body.excerpt))return msg('通过前请补齐依据、位置及摘录。',true)
 }
 let warning='确认以 '+value('author')+' 的代号提交 '+goal+' 的“'+status+'”记录？'
 if(r.status==='通过'){
  warning+='旧版会停止使用。'
  if(goal==='A06'&&Object.keys(data.answers).length&&!data.report)
   warning+=data.packet?'本批已锁定，旧版失效后本批无法计分。':'旧版盲评答案将归档，新版需要重新作答。'
 }
 if(confirm(warning))save('review',body,goal+' 已记录 · '+status)
}
function renderBlind(){
 const rule=data.rules.A06,locked=!!data.packet,ready=rule.status==='通过'
 const count=Object.keys(data.answers).length,n=data.cohort.length
 show('count',count+' / '+n)
 $('progress').max=n;$('progress').value=count
 show('gate',locked?'已锁定 · 规则 #'+data.packet.rule.id:ready?'当前采用 A06 #'+rule.revision+'。全部保存后方可锁定。':'请先审定 A06 两路方向。可预览材料，尚不能提交。')
 show('batch','B17 · 材料摘要 '+data.batch.slice(0,16))
 $('freeze').disabled=!ready||locked||count!==n
 $('answer').disabled=!ready||locked
 const numbers=empty('numbers')
 data.cohort.forEach((row,i)=>{
  const b=make(numbers,'button',row.id,(data.answers[row.id]?'done ':'')+(i===idx?'active':''))
  b.onclick=()=>{if(!discard())return;idx=i;renderBlind();msg()}
 })
 const row=data.cohort[idx],a=data.answers[row.id]
 show('sample','B17　 /　 '+row.id)
 show('quote',row.text)
 const facts=empty('values')
 for(const [f,v] of Object.entries(row.values))line(facts,rule.plan.labels[f],v||'未提供')
 $('conflict').value=a?(a.conflict?'yes':'no'):''
 $('action').value=a?.action||''
 $('note').value=a?.reason||''
 show('saved',a?'已保存 · '+a.author+' · '+date(a.stamp):'尚未填写')
}
const rate=(n,d)=>d?n+' / '+d+'　'+(n*100/d).toFixed(1)+'%':'不可估计'
function renderScore(){
 const node=empty('scores'),r=data.report,lock=data.packet
 const ok=lock&&data.rules.A06.status==='通过'&&data.rules.A06.revision===lock.rule.id
 $('score').disabled=!ok||!!r
 if(!lock)return make(node,'p','等待教师完成 30 条独立标注，并锁定参考答案。计分前隐藏系统预测。')
 make(node,'p','已锁定 #'+lock.rule.id+' · '+lock.owner+' · '+date(lock.stamp))
 if(!r)return make(node,'p',ok?'可以计分，结果将永久关联本批答案。':'原审核版已失效，无法计分。')
 if(!ok)make(node,'p','这是已失效版本的历史成绩。')
 for(const [name,x,y] of [['冲突检出',r.hits,r.conflicts],['漏检',r.misses,r.conflicts],['对照误报',r.false_positives,r.controls],['冲突动作一致',r.conflict_actions,r.conflicts],['全部动作一致',r.action_hits,r.n],['应转交却采纳',r.unsafe,r.transfers]])line(node,name,rate(x,y))
 make(node,'p','分母按教师锁定的标签计算。只比较给定字段下的教学动作。')
 table(node,['编号','教师','系统','冲突判断','缺项'],r.rows.map(x=>[x.id,x.expected,x.predicted.action,x.detected?'一致':x.conflict?'漏检':'误报',x.predicted.missing.join('、')||'—']))
 make(node,'small','报告摘要 '+r.hash)
}
function draw(){renderRules();renderBlind();renderScore()}
function discard(){
 if(dirty&&!confirm('将放弃尚未保存的内容。确认离开？'))return false
 if(dirty)draw()
 dirty=false;return true
}
function init(){
 for(const btn of document.querySelectorAll('nav button'))btn.onclick=()=>{if(!busy&&page!==btn.dataset.page&&discard())switchTo(btn.dataset.page)}
 for(const name of ['rules','blind'])$(name).oninput=()=>{dirty=true}
 window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue=''}})
 $('approve').onclick=()=>review('通过')
 $('withdraw').onclick=()=>review('撤回')
 $('revise').onclick=()=>review('退修')
 $('save').onclick=()=>{
  const sample=data.cohort[idx].id
  if(!value('conflict')||!value('action')||!value('note'))return msg('请选择冲突判断、参考动作并填写理由。',true)
  save('label',{sample,previous:data.answers[sample]?.id||0,revision:data.rules.A06.revision,
    conflict:value('conflict')==='yes',action:value('action'),reason:value('note')},sample+' 已保存')
 }
 $('freeze').onclick=()=>{
  if(dirty)return msg('请先保存当前更改。',true)
  if(author()&&confirm('确认锁定这 30 条参考答案？此批次不能重新作答。'))
   save('freeze',{labels_hash:data.labels_hash,revision:data.rules.A06.revision},'已锁定，请到评测结果页计分。')
 }
 $('score').onclick=()=>save('score',{lock:data.packet.hash},'评测已完成')
 $('export').onclick=async()=>{
  if(dirty)return msg('请先保存当前更改。',true)
  let history
  try{
   const response=await fetch('/api/teaching17/export')
   if(!response.ok)throw Error()
   history=await response.json()
  }catch{return msg('导出失败，请刷新重试。',true)}
  const url=URL.createObjectURL(new Blob([JSON.stringify(history,null,2)],{type:'application/json'}))
  const a=document.createElement('a');a.href=url;a.download='MingZheng-review-1.7.json';a.click()
  setTimeout(()=>URL.revokeObjectURL(url),1000)
 }
 const t=data.text_test,node=empty('textMetrics')
 table(node,['方法','遗漏','误报','需修正句数','总耗时'],Object.entries(t.totals).map(([k,x])=>[k==='fixed'?'词表':t.model,x.miss,x.extra,x.wrong+' / '+x.n,x.ms.toFixed(1)+' ms']))
 make(node,'p','单列预热 '+(t.warm_ms/1000).toFixed(1)+' 秒。以下为模型组与预设参考值不一致的原句。')
 for(const e of t.errors){
  make(node,'blockquote',e.id+'　'+e.text)
  line(node,'预设',Object.values(e.expected).join('、')||'无')
  line(node,'模型',Object.values(e.actual).join('、')||'无')
 }
 draw();switchTo('rules')
}
api().then(init).catch(e=>msg(e.message,true))
