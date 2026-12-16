const $=s=>document.querySelector(s)
const parts=['证据要求','适用条件','排除条件','补核动作']
const grades=['待审核','通过','需修改','不适用']
const version='mz-atlas-'+window.MZ_ONTOLOGY.version
$('progress').max=checks.length
const key=i=>'A'+String(i+1).padStart(2,'0')
const blank=()=>({grades:[0,0,0,0],note:'',who:''})
function validate(obj){
 const legacy=obj?.version==='mz-atlas-1.3.0'
 if(!obj||(!legacy&&obj.version!==version)||!Array.isArray(obj.items)||obj.items.length!==(legacy?8:checks.length)) throw Error('审核版本或条目数量不符')
 const rows=obj.items.map((x,i)=>{
  if(!x||x.id!==key(i)||!Array.isArray(x.grades)||x.grades.length!==4||
    !x.grades.every(n=>Number.isInteger(n)&&n>=0&&n<grades.length)||
    typeof x.note!=='string'||x.note.length>1200||typeof x.who!=='string'||x.who.length>32)
    throw Error('审核项格式无效 '+key(i))
  return {id:key(i),grades:x.grades,note:x.note,who:x.who}
 })
 return rows.concat(checks.slice(rows.length).map((_,i)=>({...blank(),id:key(rows.length+i)})))
}
let records=checks.map((_,i)=>({...blank(),id:key(i)}))
let current=5,mode=0,example=0,step=0,selected='R06',saved=true
const status=i=>records[i].grades.includes(2)?2:records[i].grades.includes(0)||!records[i].who.trim()?0:1
const packed=()=>JSON.stringify({version,items:records},null,2)
try{
 let data=localStorage.getItem(version)
 if(data)records=validate(JSON.parse(data))
}catch{saved=false}
function save(){
 try{localStorage.setItem(version,packed());saved=true}catch{saved=false}
 $('article [role=status]').textContent=''
 renderStatus()
 nav()
}
function renderStatus(){
 $('#state').textContent=['待审核','已审核','需修改'][status(current)]
 $('#save').textContent=saved?'浏览器自动保存 · 完成审核需填写代号':'本地存储不可用，请导出备份'
}
function nav(){
 let n=checks.filter((_,i)=>status(i)===1).length
 $('#count').textContent=n+' / '+checks.length
 $('progress').value=n
 $('nav').replaceChildren()
 checks.forEach(([name],i)=>{
  if(!(key(i)+name).toLowerCase().includes($('#search').value.trim().toLowerCase()))return
  const b=document.createElement('button')
  b.innerHTML='<small>'+key(i)+'</small>　'+name+'<i>'+['○','✓','!'][status(i)]+'</i>'
  b.className=(i===current?'on ':'')+(status(i)===2?'warn':'')
  b.onclick=()=>{current=i;mode=0;selected='R'+key(i).slice(1);render()}
  $('nav').append(b)
 })
 if(!$('nav').childElementCount)$('nav').textContent='未找到审核项'
}
function review(){
 const entry=records[current]
 const [,ids,rule,exclude,action]=checks[current]
 const facts=[ids.map(j=>tools[Math.floor(j/2)][2][j%2]).join('、'),rule,exclude,action]
 $('#scope').textContent=key(current)+' · '+checks[current][0]+'　/　规则草案'
 $('#form').replaceChildren()
 parts.forEach((label,i)=>{
  const row=document.createElement('div')
  row.className='line'
  row.textContent=label
  const select=document.createElement('select')
  select.ariaLabel=label
  grades.forEach((g,j)=>select.add(new Option(g,j)))
  select.value=entry.grades[i]
  select.onchange=()=>{entry.grades[i]=Number(select.value);save()}
  const hint=document.createElement('small')
  hint.textContent=facts[i]
  row.append(select,hint);$('#form').append(row)
 })
 for(const [id,k] of [['textarea','note'],['#who','who']]){
  $(id).value=entry[k]
  $(id).oninput=()=>{entry[k]=$(id).value;save()}
 }
 renderStatus()
}
function build(){
 const nodes=new Map(),edges=[]
 const add=(id,name,col,info,cls='',owner=current)=>{
  nodes.set(id,{id,name,col,info,cls,owner})
  return id
 }
 const link=(a,b)=>{if(!edges.some(([x,y])=>a===x&&b===y))edges.push([a,b])}
 const c=examples[example],run=replay(c,step),live=mode===2
 checks.forEach(([title,inputs,required,exclude,action],i)=>{
  if(mode!==1&&i!==current)return
  const code=key(i).slice(1)
  const r=add('R'+code,live?run.result:'核查前提',3,
    '适用　'+required+'　｜　排除　'+exclude+'　｜　动作　'+action+'。来源：明证模拟规则 1.6.5，未获医学审核。',
    live&&(run.conflict||run.missing)?'warn':'rule',i)
  link(r,add(key(i),title,4,live?'学生理由　'+c.claim+'　可选操作　'+run.actions.join('、'):'审核问题　'+title+'。点击相连规则核对前提，点击左侧同名项查看局部图。','goal',i))
  for(const j of inputs){
   const t=Math.floor(j/2),[src,name,fields]=tools[t]
   const missing=live&&run.missing&&j===c.missing
   const s=add('S'+(src+1),sources[src],0,live?(src===1?c.quote+(c.missing&&step?' 补录：喜欢喝热水。':''):'教学选区 '+['甲','乙','丙'][example]+'，人工方向标记，无真实影像。'):'输入来源　'+sources[src]+'。同一来源重复提取不增加独立证据数。')
   const tool=add('T'+(t+1),name,1,'能力　'+name+'。输入为'+sources[src]+'，可记录'+fields.join('、')+'。当前仅展示能力清单，未发起推理。','tool')
   const observed=live?c.values[inputs.indexOf(j)].split('·').pop().trim().replace('人工标为',''):''
   const e=add('E'+String(j+1).padStart(2,'0'),missing?'缺饮水原句':live?fields[j%2].slice(0,2)+' · '+observed:fields[j%2],2,missing?'缺失前提。补核前不能归并。':live?c.values[inputs.indexOf(j)]:'来源　'+sources[src]+' → '+name+'。确认后才可用于核查。',missing?'warn':'')
   link(s,tool);link(tool,e);link(e,r)
  }
 })
 return {nodes,edges}
}
function graph(){
 const {nodes,edges}=build()
 if(!nodes.has(selected))selected='R'+key(current).slice(1)
 const canvas=$('#canvas'),plane=$('#plane')
 const w=Math.max(610,canvas.clientWidth-2),h=Math.max(mode===1?1260:295,canvas.clientHeight-2)
 const gap=w/5,box=Math.min(137,gap-22)
 plane.style.width=w+'px';plane.style.height=h+'px'
 $('#nodes').replaceChildren()
 const columns=['输入','工具能力','证据','规则','审核项']
 columns.forEach((title,i)=>{
  let items=[...nodes.values()].filter(n=>n.col===i)
  const label=document.createElement('label')
  label.style.cssText='left:'+i*gap+'px;top:12px;width:'+gap+'px'
  label.textContent=title+'  ·  '+items.length;$('#nodes').append(label)
  items.forEach((n,k)=>{
   n.x=gap*(i+.5);n.y=38+(h-42)*(k+.5)/items.length
  })
 })
 // Traverse upstream and downstream independently to avoid lighting unrelated siblings.
 const lit=new Set([selected])
 for(const d of [0,1]){
  const queue=[selected]
  for(const id of queue)for(const edge of edges)if(edge[d]===id&&!lit.has(edge[1-d])){
   lit.add(edge[1-d]);queue.push(edge[1-d])
  }
 }
 $('svg').innerHTML=edges.map(([a,b])=>{
  const u=nodes.get(a),v=nodes.get(b),on=lit.has(a)&&lit.has(b)
  const start=u.x+box/2,end=v.x-box/2,mid=(start+end)/2
  return '<path d="M'+start+' '+u.y+' C'+mid+' '+u.y+' '+mid+' '+v.y+' '+end+' '+v.y+'" fill="none" stroke="'+(on?'#247d70':'#ccd9d5')+'" stroke-width="'+(on?2:1)+'"/>'
 }).join('')
 nodes.forEach(n=>{
  const el=document.createElement('button')
  el.dataset.node=n.id
  el.className=n.cls+(n.id===selected?' active':'')
  el.innerHTML='<small>'+n.id+'</small>'+n.name
  el.style.cssText='left:'+(n.x-box/2)+'px;top:'+(n.y-23)+'px;width:'+box+'px;height:46px'
  if(!lit.has(n.id)&&mode===1)el.style.opacity='.65'
  el.onclick=()=>{
   selected=n.id
   if(n.col>=3&&mode===1){current=n.owner;review();nav();heading()}
   graph()
   $('#nodes .active').focus({preventScroll:true})
  }
  $('#nodes').append(el)
 })
 const node=nodes.get(selected)
 $('#detail').innerHTML='<b>'+selected+'　'+node.name+'</b><p>'+node.info+'</p><small>直接相连　'+edges.filter(e=>e.includes(selected)).map(e=>e.find(id=>id!==selected)).join(' · ')+'</small>'
}
function heading(){
 const runLink=window.MZ_ONTOLOGY.active.includes(key(current))?'<a href="flow.html?goal='+key(current)+'">按此审核项运行 →</a>':'仅设计草案'
 const c=examples[example]
 if(mode!==2){
  $('#top').innerHTML='<small>规则设计　 /　'+key(current)+'</small>　'+runLink+'<h2>'+(mode?'全部证据依赖':checks[current][0])+'</h2><p>选择节点查看上下游 · 琥珀色为核查规则，深绿为审核项</p>'
  return
 }
 $('#top').innerHTML='<div id="cases">'+examples.map((x,i)=>'<button class="'+(i===example?'on':'')+'">0'+(i+1)+' '+x.title+'</button>').join('')+'</div><p>学生理由　'+c.claim+'　｜　原句　'+c.quote+'</p><div class="line"><b>离线模拟　'+replay(c,step).result+'</b><button id="step">'+(step?'回到初始记录':replay(c,0).actions[0])+'</button></div>'
 $('#cases').querySelectorAll('button').forEach((b,i)=>b.onclick=()=>{example=i;step=0;selected='R06';render()})
 $('#step').onclick=()=>{step=1-step;selected=step?(example===1?'E16':'A06'):'R06';render()}
 if(step&&example===1)$('#top p').textContent+=' 补录「喜欢喝热水」'
 if(step&&!example)$('#top b').textContent='已核对来源 · 两路同向'
}
function render(){
 $('article [role=status]').textContent=''
 document.querySelectorAll('#tabs button').forEach((b,i)=>b.className=i===mode?'on':'')
 nav();review();heading();graph()
 $('#canvas').scrollTop=0
}
document.querySelectorAll('#tabs button').forEach((b,i)=>b.onclick=()=>{
 mode=i;if(mode===2){current=5;step=0}
 selected='R'+key(current).slice(1);render()
})
$('#search').oninput=nav
$('#export').onclick=()=>{
 const a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([packed()],{type:'application/json'}))
 a.download=version+'-review.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
}
$('#import').onclick=()=>$('#file').click()
$('#file').onchange=async e=>{
 const file=e.target.files[0];e.target.value=''
 if(!file)return
 const msg=$('article [role=status]')
 try{
  if(file.size>150000)throw Error('文件过大')
  const raw=JSON.parse(await file.text())
  const incoming=validate(raw)
  if(!confirm((raw.version===version?'':'导入旧版将把 A09 和 A10 设为待审核。')+'将替换此浏览器的 '+checks.length+' 项审核记录。请先导出备份。确认导入？'))return
  records=incoming;save();render();msg.textContent='已导入 '+raw.items.length+' 项审核记录'
 }catch{msg.textContent='导入失败，请检查版本与格式。原记录未变。'}
}
document.querySelectorAll('.grip').forEach((bar,i)=>{
 bar.onpointerdown=e=>bar.setPointerCapture(e.pointerId)
 bar.onpointermove=e=>{
  if(!bar.hasPointerCapture(e.pointerId))return
  document.body.style.setProperty(i?'--r':'--l',Math.max(i?250:170,Math.min(i?465:325,i?innerWidth-e.clientX:e.clientX))+'px')
 }
})
new ResizeObserver(graph).observe($('#canvas'))
render()
