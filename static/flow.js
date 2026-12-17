const $=s=>document.querySelector(s)
const labels={fixed:'固定顺序',forced:'单一动作',model:'模型选择',fallback:'固定回退'}
let cases=[],record,selected,configured=false,busy=false
const when=t=>new Date(t*1000).toLocaleString('zh-CN',{hour12:false})
const ontology=window.MZ_ONTOLOGY
options('#goal',ontology.active.map(k=>[k,k+' · '+ontology.checks[Number(k.slice(1))-1][0]]).concat([['legacy','1.6 旧版对照']]))
const wanted=new URLSearchParams(location.search).get('goal')
if(ontology.active.includes(wanted))$('#goal').value=wanted
let firstRun=new URLSearchParams(location.search).get('run')
let reviews={}
function policies(){
 const v=reviews[$('#goal').value]
 options('#policy',v?[[v,'教师审核 #'+v],['','模拟演示']]:[['',$('#goal').value==='legacy'?'旧版演示':'模拟演示 · 无已审版']])
}
$('#goal').onchange=policies
const current=()=>cases.find(c=>c.id===Number($('#cases').value))
const tell=text=>$('#status').textContent=text
function el(tag,text,parent,cls){
 const x=document.createElement(tag)
 x.textContent=text
 if(cls)x.className=cls
 parent.append(x);return x
}
function options(sel,list){
 $(sel).replaceChildren(...list.map(([id,label])=>new Option(label,id)))
}
async function api(path,body){
 const res=await fetch('/api/'+path,body?{method:'POST',headers:{'X-MZ':'local'},body:new URLSearchParams(body)}:{})
 if(!res.ok)throw Error((await res.json().catch(()=>({}))).error||'读取失败，请刷新页面')
 return res.json()
}
async function task(fn){
 if(busy)return
 busy=true
 const controls=Array.from(document.querySelectorAll('button,select,textarea,input'))
 const enabled=controls.filter(b=>!b.disabled)
 enabled.forEach(b=>b.disabled=true)
 try{await fn()}catch(e){tell(e.message)}finally{
  busy=false;enabled.forEach(b=>b.disabled=false)
  $('#run').disabled=!current()
 }
}
async function load(id){
 cases=(await api('data')).cases
 options('#cases',cases.map(c=>[c.id,'#'+c.id+'　'+c.name+' · v'+c.rev]))
 if(cases.some(c=>c.id===id))$('#cases').value=id
 await historyFor()
}
async function historyFor(){
 record=null;selected=null
 draw()
 const c=current()
 if(!c)return
 history.replaceState(null,'','?case='+c.id+'&goal='+$('#goal').value)
 const data=await api('agent/'+c.id)
 configured=data.configured
 reviews=data.reviews||{};policies()
 options('#runs',data.runs.length?data.runs.map(r=>[r.id,'#'+r.id+' · v'+r.rev+' · '+when(r.stamp)]):[['','暂无记录']])
 if(firstRun&&data.runs.some(r=>String(r.id)===firstRun))$('#runs').value=firstRun
 firstRun=null
 if(data.runs.length)await openRun()
 else tell('仅限虚构资料。'+(configured?'27B 按需加载，首次启动可能需要数分钟。':'当前未配置 27B，可运行固定清单。'))
}
async function openRun(){
 record=await api('trace/'+$('#runs').value)
 history.replaceState(null,'','?case='+record.cid+'&goal='+(record.plan?.goal||'legacy')+'&run='+record.id)
 const first=record.items.find(e=>e.kind==='首项补核')
 selected=(record.plan?record.items.find(e=>e.id===first?.refs?.[0]):first)||record.items[0]
 if(record.plan)record.loop=await api('follow19/'+record.id)
 draw()
}
function addRow(parent,name,value){
 const box=el('div','',parent)
 el('small',name,box);el('span',value,box)
}
function focusItem(item){
 selected=item
 const r=record,s=r.steps.find(x=>x.action===item.action)
 const d=$('#details')
 d.replaceChildren()
 el('small',item.id+'　/　'+item.source,d)
 el('strong',item.kind+' · '+item.value,d)
 if(item.field){
  addRow(d,'字段与当前采用值',item.field+' · '+(r.effective[item.id]||'未采用'))
  const link=el('a','追溯本条证据 ↗',d)
  link.href='attribution.html?run='+r.id+'&item='+item.id
  if(item.method)addRow(d,'结构化抽取',({model:'模型选项',lexical:'词表',fallback:'词表回退'})[item.method])
 }
 if(item.flags)addRow(d,'问诊语境',item.flags.join(' · '))
 if(item.version)addRow(d,'抽取器',item.field==='E05'?item.version.split(' / ')[0]:item.version)
 if(item.score!==undefined)addRow(d,'候选分数（非可靠度）',item.score.toFixed(4))
 if(item.digest)addRow(d,'权重 SHA-256',item.digest)
 if(item.roi)addRow(d,'选区 · 千分比坐标',item.roi.join(' / '))
 addRow(d,'动作依据',labels[s.method]+' · '+s.title)
 if(s.meta.model)addRow(d,'规划模型',s.meta.model+' · '+s.meta.tokens+' tokens')
 if(s.meta.reason)addRow(d,'回退原因',s.meta.reason)
 addRow(d,'当步允许动作',s.options.map(k=>r.tools[k]).join(' / '))
 $('#photo').classList.toggle('active',!!item.roi)
 const text=r.origin.text, node=$('#text')
 node.textContent=text
 $('#loc').textContent=''
 const last=r.notes.filter(n=>n.eid===item.id&&n.source_start!=null).at(-1)
 if(last&&item.missing)item={...item,start:last.source_start,end:last.source_end}
 if(item.start!==undefined){
  const a=Array.from(text)
  node.textContent=a.slice(0,item.start).join('')
  el('mark',a.slice(item.start,item.end).join(''),node)
  node.append(a.slice(item.end).join(''))
  $('#loc').textContent='原文区间 ['+item.start+', '+item.end+')'
 }
 for(const b of document.querySelectorAll('.item'))b.classList.toggle('active',b.dataset.id===item.id)
 for(const ref of item.refs||[]){
  const b=el('button','查 '+ref,d)
  b.onclick=()=>focusItem(r.items.find(x=>x.id===ref))
 }
 $('form').hidden=r.stale||!!(r.plan&&!item.field)
 const decisions=!r.plan?['确认','纠正','存疑']:item.missing?['补录','存疑']:['确认','纠正','存疑','排除']
 options('#decision',decisions.map(k=>[k,k]))
 options('#value',item.field?Object.values(r.plan.groups[item.field]).flat().map(v=>[v,v]):[])
 $('#quote').value=''
 $('#decision').onchange=()=>{
  $('#replace').hidden=!item.field||!['补录','纠正'].includes($('#decision').value)
  $('#sourceQuote').hidden=$('#decision').value!=='补录'||item.source!=='问诊'
 }
 $('#decision').onchange()
 $('textarea').value=''

 $('#notes').replaceChildren()
 for(const n of r.notes.filter(n=>n.eid===item.id))
  addRow($('#notes'),when(n.stamp)+' · '+n.who,n.decision+' '+(n.value||'')+' '+n.note)
}
function renderPlan(r){
 const node=$('#assessment'),plan=r.plan,state=r.state
 node.hidden=false;node.replaceChildren()
 el('small',plan.goal+'  /  '+plan.name+'　·　'+plan.rule+'　'+plan.version,node)
 const rev=plan.review
 el('small',rev?'已审教学规则 #'+rev.id+' · '+rev.author+' · '+state.disposition:'模拟演示 · 未使用教师审定规则',node)
 if(r.retired)el('p','此审核版已失效，仅供回放。',node)
 el('strong',state.result+(state.conflict&&state.missing.length?' · 已有分歧':''),node)
 for(const f of plan.fields){
  const btn=el('button',f+' '+plan.labels[f]+'　'+(state.groups[f]||'待核'),node,state.groups[f]?'checked':'')
  btn.onclick=()=>{
   const item=r.items.find(e=>e.field===f&&!r.effective[e.id])||r.items.find(e=>e.field===f)
   focusItem(item)
   if(innerWidth<1000)$('article').scrollIntoView()
  }
 }
 const progress='已满足 '+(plan.fields.length-state.missing.length)+' / '+plan.fields.length+' 项'
 el('p',progress+'。'+(state.missing.length||state.conflict?plan.action+'。':'')+'甲乙为模拟分组，非医学结论。',node)
 const experiment=el('a','锁定预期与移除实验 →',node)
 experiment.href='attribution.html?run='+r.id+'&tab=experiment'
 const more=el('details','',node)
 el('summary','分组依据及重算记录（'+r.notes.length+'）',more)
 if(rev){
  el('div','出处 · '+rev.source+' · '+rev.location,more)
  el('div','摘录 · '+rev.excerpt,more)
  el('div','分歧兼缺项 · '+rev.priority+'　审核意见 · '+rev.reason,more)
  el('small','审核摘要 '+rev.hash,more)
 }
 el('div','完成条件 · '+plan.required,more)
 for(const f of plan.fields){
  el('div',f+'　'+Object.entries(plan.groups[f]).map(([k,v])=>k+'＝'+v.join('、')).join('　'),more)
 }
 el('div','排除条件 · '+plan.exclude,more)
 el('small','本体摘要 '+plan.fingerprint.slice(0,16),more)
 for(const n of r.notes)el('div',n.eid+' · '+n.who+' '+n.decision+' '+(n.value||'')+'　'+n.before_state.result+' → '+n.after_state.result,more)
}
function draw(){
 $('#follow').hidden=true
 $('#photo').hidden=true
 $('#assessment').hidden=true
 const r=record,c=current()
 $('#provenance').href=r?.plan?'attribution.html?run='+r.id:'attribution.html'
 for(const id of ['plot','details','alerts','notes','stats','loc'])$('#'+id).replaceChildren()
 $('form').hidden=true
 if(!c)return
 const o=r?r.origin:c
 $('#identity').textContent=o.name+' · v'+(r?r.rev:c.rev)+(o.demo?'（虚构示例）':'')
 $('#claim').textContent=o.student;$('#text').textContent=o.text
 $('#photo').hidden=!(o.roi&&c.photo)
 if(!$('#photo').hidden){
  $('#photo img').src='/api/photo/'+c.id
  const [x,y,right,bottom]=o.roi
  $('#box').style.cssText='left:'+x/10+'%;top:'+y/10+'%;width:'+(right-x)/10+'%;height:'+(bottom-y)/10+'%'
  $('#photo').classList.remove('active')
 }
 if(!r){
  $('#stats').textContent='核对左侧资料后点击「开始核查」，或新建带图的合成示例。'
  return
 }
 const choices=r.steps.filter(s=>s.method==='model')
 const classification=r.steps.flatMap(s=>s.meta.extractions||[]).filter(t=>t.method==='model').length
 const fallback=r.steps.some(s=>s.method==='fallback')
 tell((r.stale?'历史版本只读 · ':'')+'记录 #'+r.id+'　'+when(r.stamp)+'　'+(fallback?'发生固定回退':choices.length||classification?'模型规划 '+choices.length+' 次 · 字段抽取 '+classification+' 次':'固定清单')+'　/　'+r.result)
 $('#stats').textContent=r.steps.length+' 步　·　'+r.items.length+' 条记录　·　'+(r.steps.reduce((v,s)=>v+s.ms,0)/1000).toFixed(2)+' 秒（含加载）　·　保存后回放不调用模型'
 for(const a of r.alerts)el('div',a,$('#alerts'))
 r.steps.forEach((s,i)=>{
  const line=el('div','',$('#plot'),'step')
  const action=el('div','',line,'action '+s.method)
  el('small','0'+(i+1)+'　'+labels[s.method]+' · '+s.ms+' ms',action)
  el('b',s.title,action)
  const branch=el('div','',line,'branch')
  for(const id of s.evidence){
   const e=r.items.find(x=>x.id===id)
   const b=el('button','',el('div','',branch),'item')
   b.dataset.id=id
   if(r.plan&&r.effective[id])b.classList.add('accepted')
   el('i',id,b);el('b',e.kind,b);el('span',e.value,b)
   b.onclick=()=>{if(busy)return;focusItem(e);if(innerWidth<1000)$('article').scrollIntoView()}
  }
 })
 if(r.plan){renderPlan(r);renderFollow(r)}
 focusItem(selected)
}
$('#cases').onchange=()=>task(historyFor)
$('#runs').onchange=()=>task(openRun)
$('#sample').onclick=()=>task(async()=>load((await api('sandbox',{})).id))
$('#run').onclick=()=>task(async()=>{
 const c=current(),mode=$('#mode').value
 if(record?.stale&&!confirm('当前查看的是历史记录。是否加载最新资料供核查？'))return
 if(record?.stale){await load(c.id);record=null;draw();tell('已载入当前资料，请核对后再点击开始核查');return}
 if(!confirm('确认本次只使用虚构教学素材，已核对当前资料及可用选区？'+(mode==='model'?(configured?'将按需加载本机 27B。':'未配置模型，将使用固定回退。'):'')))return
 tell('正在运行，请勿重复提交。首次加载模型可能需要数分钟。')
 await api('agent/'+c.id,{mode,goal:$('#goal').value,...($('#policy').value?{review:$('#policy').value}:{}),rev:c.rev,confirm:'yes'})
 await historyFor()
})
$('form').onsubmit=e=>{
 e.preventDefault()
 task(async()=>{
  const id=selected.id
  record=await api('trace/'+record.id,{eid:id,sequence:record.notes.length,value:$('#value').value,quote:$('#quote').value,who:$('#who').value,decision:$('#decision').value,note:$('textarea').value})
  if(record.plan)record.loop=await api('follow19/'+record.id)
  selected=record.items.find(x=>x.id===id);draw()
  if(!record.plan)tell('复核已追加到记录 #'+record.id+' · '+id+'，原始输出保留。')
 })
}
task(()=>load(Number(new URLSearchParams(location.search).get('case'))))
