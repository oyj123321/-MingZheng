const $=id=>document.getElementById(id)
const value=id=>$(id).value.trim()
const show=(id,text)=>$(id).textContent=text
const empty=id=>{const n=$(id);n.replaceChildren();return n}
function add(n,tag,text='',cls=''){
 const x=document.createElement(tag);x.textContent=text;x.className=cls;n.append(x);return x
}
function line(n,k,v){const d=add(n,'div','','line');add(d,'b',k);add(d,'small',v)}
function detail(n,text){const d=add(n,'details');add(d,'summary',text);return d}
function msg(text='',err=false){show('msg',text);$('msg').className=err?'error':''}
function ratio(x){return x.n?x.hits+' / '+x.n+'　'+(100*x.hits/x.n).toFixed(1)+'%':'待评测'}
const titles={image:'去舌图',text:'去问诊',student:'去学生理由'}
const target=(k,p)=>titles[k]||'去'+p.labels[k]
const dt=t=>new Date(t*1000).toLocaleString('zh-CN',{hour12:false})
const short=x=>x.slice(0,14)
const query=new URLSearchParams(location.search)
let rec,selected,page='origin',summary,busy=false
async function api(path='',body){
 const res=await fetch('/api/attribution'+path,body?{method:'POST',headers:{'Content-Type':'application/json','X-MZ':'local'},body:JSON.stringify(body)}:{})
 const d=await res.json().catch(()=>({}))
 if(!res.ok)throw Error(d.error||'无法读取，请刷新重试')
 return d
}
async function task(fn){
 if(busy)return
 busy=true;msg('读取中…')
 for(const el of document.querySelectorAll('section,nav,#runs,#export'))el.inert=true
 try{await fn()}catch(e){msg(e.message,true)}
 finally{busy=false;for(const el of document.querySelectorAll('section,nav,#runs,#export'))el.inert=false}
}
function download(obj,name){
 const url=URL.createObjectURL(new Blob([JSON.stringify(obj,null,2)],{type:'application/json'}))
 const a=document.createElement('a');a.href=url;a.download='MZ-18-'+name+'.json';a.click()
 setTimeout(()=>URL.revokeObjectURL(url),1200)
}
function route(){
 if(rec)history.replaceState(null,'','?run='+rec.run+'&item='+selected+'&tab='+page)
}
async function tab(id){
 page=id
 for(const b of document.querySelectorAll('[data-tab]')){
  const k=b.dataset.tab;b.classList.toggle('active',k===id);$(k).hidden=k!==id||!rec&&k!=='summary'
 }
 $('start').hidden=!!rec||page==='summary'
 route()
 if(id==='summary'){summary=await api('/summary');renderSummary()}
 msg()
}
function focusItem(id){
 const p=rec.plan,e=rec.source.find(x=>x.id===id)
 selected=e?id:'rule';route()
 document.querySelectorAll('[data-key]').forEach(b=>b.classList.toggle('active',b.dataset.key===selected))
 const orig=empty('original'),loc=empty('locator'),chain=empty('chain')
 $('photo').hidden=true
 let valid=false
 if(e){
  const ref=e.locator
  valid=e.located
  show('heading',e.id+'　'+p.labels[e.field])
  if(ref?.kind==='image'){
   $('photo').hidden=false
   $('photo').querySelector('img').src='/api/photo/'+rec.case
   const [x,y,r,b]=ref.roi
   $('roi').style.cssText='left:'+x/10+'%;top:'+y/10+'%;width:'+(r-x)/10+'%;height:'+(b-y)/10+'%'
   line(loc,'像素框',ref.box.join(' · ')+'　/　'+ref.size.join(' × '))
   line(loc,'千分比',ref.roi.join(' · '))
  }else if(ref?.kind==='text'){
   const t=Array.from(rec.text)
   orig.append(t.slice(0,ref.start).join(''));add(orig,'mark',ref.quote);orig.append(t.slice(ref.end).join(''))
   line(loc,'原句范围','['+ref.start+', '+ref.end+') · 字符位置')
  }else add(orig,'p','没有可验证的原始位置。缺失或无效的来源不计命中。','info warn')
  if(ref)add(loc,'small','输入 SHA-256　'+ref.sha256)
  line(chain,'字段',e.field+'　/　items['+e.index+']')
  const s=rec.steps[e.step]
  line(chain,'工具步骤',s?'第 '+(e.step+1)+' 步 · '+s.title:'步骤缺失')
  if(e.provider)line(chain,'提供者',e.provider)
  if(e.weights)line(chain,'权重摘要',e.weights)
  line(chain,'原始候选',e.candidate)
  for(const h of e.history)line(chain,'复核 #'+h.id,h.who+' · '+h.decision+' '+(h.value||'')+'　'+h.note)
  line(chain,'复核值',e.value||'待核')
  line(chain,'规则',p.rule+' · '+p.name)
  show('hint','对照原始位置与证据记录。定位吻合只说明原句或选区可回查。')
 }else{
  const rev=p.review
  show('heading',p.rule+'　'+p.name)
  valid=rec.valid_rule
  if(rev){
   add(orig,'blockquote',rev.excerpt)
   line(loc,'依据',rev.source);line(loc,'位置',rev.location)
   line(loc,'审定版本','#'+rev.id+' · '+rev.author+' · '+dt(rev.stamp))
   add(loc,'small','审定摘要 '+rev.hash)
  }else add(orig,'p','本次为模拟演示，没有教师审定的引文。','info')
  line(chain,'完成条件',p.required);line(chain,'排除条件',p.exclude)
  line(chain,'条件字段',p.fields.join(' / '));line(chain,'规则版本',p.version)
  line(chain,'本体摘要',p.fingerprint)
  show('hint','请查阅实际依据，逐字比对摘录、版本与页码或条款。系统只校验存档。')
 }
 show('badge',valid?(e?'已定位':'存档一致'):valid===null?'模拟规则':'未核实')
 $('badge').className='push pill '+(valid?'ok':'bad')
 $('check').hidden=!e&&!p.review
 $('verdict').options[1].disabled=!valid
 $('verdict').value='';$('reason').value=''
 const checks=empty('checks')
 for(const c of rec.checks.filter(x=>x.target===selected).reverse())
  add(checks,'div',c.verdict+' · '+c.author+'　'+dt(c.stamp)+'\n'+c.reason,'info')
}
function current(){return rec.experiments.find(x=>x.packet.snapshot===rec.snapshot)}
function render(){
 const p=rec.plan
 $('back').href=$('review').href='flow.html?case='+rec.case+'&goal='+p.goal+'&run='+rec.run
 show('rule',p.rule+'　'+p.name)
 show('baseline',rec.baseline.result+'　/　病例 v'+rec.rev)
 show('coverage','结构定位 '+rec.locations.hits+' / '+rec.locations.n+' · 人工核验另计')
 show('finger','快照 '+short(rec.snapshot))
 const list=empty('list')
 for(const s of rec.source){
  const b=add(list,'button',s.id+'　'+p.labels[s.field])
  b.dataset.key=s.id
  const check=rec.checks.filter(x=>x.target===s.id).at(-1)
  add(b,'small',(s.value||'待核')+' · '+(check?.verdict||(s.located?'未核验':'缺少定位')))
  b.onclick=()=>focusItem(s.id)
 }
 $('citation').dataset.key='rule'
 $('citation').onclick=()=>focusItem('rule')
 focusItem(selected||rec.source[0]?.id)
 renderExperiment()
}
function desc(s,p){
 const fields=s.missing.map(f=>p.labels[f]).join('、')
 return s.result+(fields?' · 缺'+fields:'')+(s.conflict?' · 有分歧':'')
}
function drawReport(n,r,p){
 add(n,'p','预期一致 '+ratio(r.summary.all),'scoreline')
 for(const arm of r.arms){
  const box=add(n,'div','',arm.hit?'info':'info warn')
  line(box,target(arm.target,p),arm.hit?'符合预期':'与预期不同')
  add(box,'div','预期 '+arm.expected+'　→　实测 '+arm.actual)
  add(box,'div',desc(arm.state,p))
  add(box,'small','移除 '+(arm.removed.join('、')||'无对应证据')+'　保留 '+(Object.values(arm.state.values).join('、')||'无已采用值'))
 }
 add(n,'small','报告摘要 '+r.hash)
}
function renderExperiment(){
 const x=current(),p=rec.plan,form=empty('choices'),full=empty('full')
 add(full,'p',desc(rec.baseline,p),'info')
 for(const f of p.fields)line(full,p.labels[f],rec.baseline.values[f]||'待核')
 add(full,'small',p.rule+'　'+(p.review?'已审 #'+p.review.id:'模拟规则')+'　'+short(rec.snapshot))
 const block=empty('blocked')
 if(rec.flags.length)add(block,'p',rec.flags.join('。'),'info warn')
 $('declare').hidden=!!x||!!rec.flags.length
 $('score').hidden=!x||!!x.report||!!rec.flags.length
 const locked=empty('locked')
 show('step',x?(x.report?'移除结果':'预期已锁定'):'预先声明变化')
 if(!x){
  if(rec.flags.length)add(locked,'p','请先处理左侧提示，再锁定预期。')
  else for(const k of Object.keys(rec.targets)){
   const row=add(form,'label',target(k,p),'line')
   const s=add(row,'select')
   s.dataset.arm=k
   s.required=!!titles[k]
   s.add(new Option(s.required?'请选择':'选测',''))
   for(const v of rec.kinds)s.add(new Option(v,v))
  }
 }else{
  const a=x.packet
  add(locked,'p',a.author+' · '+dt(a.stamp)+'　'+a.reason)
  if(x.report)drawReport(locked,x.report,p)
  else for(const [k,v] of Object.entries(a.expected))line(locked,target(k,p),v)
 }
 const archive=empty('archive')
 for(const old of rec.experiments.filter(y=>y!==x)){
  const a=old.packet,box=detail(archive,'历史快照 '+short(a.snapshot)+' · '+dt(a.stamp))
  add(box,'p',a.author+' · '+a.reason+'　基线 '+desc(a.baseline,a.plan))
  if(old.report)drawReport(box,old.report,a.plan)
  else add(box,'p','复核记录已变化。原预期仅供回放。')
 }
}
function renderSummary(){
 const n=empty('stats'),m=empty('comparison'),b=empty('bench')
 line(n,'位置吻合',ratio(summary.locations))
 line(n,'引文吻合',ratio(summary.references))
 add(n,'p','按运行倒序取最近 100 条，现缺 '+summary.gap+' 条。引文按全部已审运行统计。未核或缺失均不计命中。')
 for(const [name,group] of [['定位',summary.locations],['引文',summary.references]]){
  const box=detail(n,name+'逐条核验 · 待核 '+group.pending)
  for(const x of group.rows){
   const btn=add(box,'button','#'+x.run+'　'+(x.id||'规则')+' · '+(x.verdict||'待核'))
   btn.onclick=()=>task(()=>load(String(x.run),x.id||'rule','origin'))
  }
 }
 for(const [name,g] of Object.entries(summary.groups)){
  add(m,'h3',name+' · 当前有效快照')
  line(m,'证据移除一致',ratio(g.key));line(m,'未用来源对照',ratio(g.absent));line(m,'学生理由对照',ratio(g.control))
  add(m,'p',Object.entries(g.all.counts).map(([k,v])=>k+' '+v).join('　'))
 }
 const t=summary.benchmark
 add(b,'p','几何示意图与预设字段，仅检验坐标、跨度和移除逻辑。未计入上方教师核验与引文统计。')
 line(b,'结构定位','图区 '+t.locations.image.join(' / ')+'　原句 '+t.locations.text.join(' / '))
 line(b,'移除一致',ratio(t.summary.key)+'　未用来源 '+ratio(t.summary.absent)+'　学生理由 '+ratio(t.summary.control))
 add(b,'p',Object.entries(t.summary.all.counts).map(([k,v])=>k+' '+v).join('　'))
}
async function post(payload,text){
 rec=await api('/'+rec.run,{...payload,snapshot:rec.snapshot})
 render();msg(text)
}
async function load(id,item,next){
 const result=await api('/'+id)
 rec=result;selected=item
 $('runs').value=String(id)
 $('why').value=''
 render();await tab(next)
}
$('runs').onchange=()=>task(()=>load(value('runs'),null,'origin'))
$('check').onsubmit=e=>{
 e.preventDefault()
 task(()=>post({op:'audit',author:value('who'),reason:value('reason'),verdict:value('verdict'),target:selected,sequence:rec.checks.length},'核验已保存'))
}
$('declare').onsubmit=e=>{
 e.preventDefault()
 const expected={}
 for(const s of document.querySelectorAll('[data-arm]'))if(s.value)expected[s.dataset.arm]=s.value
 if(confirm('锁定本次快照的预期？锁定后不能修改。'))task(()=>post({op:'declare',author:value('author'),reason:value('why'),expected},'已锁定，尚未运行移除实验'))
}
$('score').onclick=()=>task(()=>post({op:'score',lock:current().packet.hash},'移除实验完成，原始记录未修改'))
$('export').onclick=()=>download(rec,'run-'+rec.run)
$('download').onclick=()=>download(summary,'summary')
for(const b of document.querySelectorAll('[data-tab]'))b.onclick=()=>task(()=>tab(b.dataset.tab))
task(async()=>{
 const d=await api()
 for(const r of d.runs)$('runs').add(new Option('#'+r.id+' · '+r.goal+' · '+r.name+' · v'+r.rev+(r.reviewed?' · 已审':' · 模拟'),r.id))
 $('export').disabled=!d.runs.length
 const next=['experiment','summary'].includes(query.get('tab'))?query.get('tab'):'origin'
 const id=query.get('run')
 if(!d.runs.length)return tab(next)
 if(id&&!d.runs.some(r=>String(r.id)===id)){await load(value('runs'),null,'origin');return msg('所选记录不存在，已打开最近一次运行。',true)}
 await load(id||value('runs'),query.get('item'),next)
})
