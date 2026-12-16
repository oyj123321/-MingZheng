let reviewTask='coat'
const coatStates={new:'待初评',second:'待第二人',third:'需第三人',locked:'已锁定',excluded:'无共识'}
const coatId=id=>'图 '+String(id).padStart(3,'0')
const coatLabel=v=>v==='?'?'无法判断':v
async function coatPage(selected,filter='all',notice=''){
 const query='?task='+reviewTask
 const host=document.createElement('div')
 host.id='coatDesk'
 root.replaceChildren(host)
 host.textContent='正在读取本机训练图…'
 try{
  const r=await fetch('/api/coat-review'+query)
  if(!r.ok)throw Error('无法加载复核库。')
  const data=await r.json()
  if(!host.isConnected)return
  const {counts,queue,task,tasks,pairs}=data
  const n=pairs.reduce((a,v)=>a+v.n,0),same=pairs.reduce((a,v)=>a+v.same,0)
  const grouped=pairs.map((v,i)=>['组合 '+(i+1),v.n+' / '+v.total,pct(v.rate),dec(v.kappa)])
  const total=queue.length,locked=counts.locked||0,closed=locked+(counts.excluded||0)
  host.innerHTML=`<div class="between bar"><div><div class="activecase">TRAIN　/　公开训练集　·　独立复核</div><h1>舌象复核</h1></div>
  <div class="rSwitch">${btn('注册评审账号','registerRater(()=>{})','action')}${closed?`<a href="/api/coat-review/closed.csv${query}">导出已结束记录 ↓</a>`:''}</div></div>
  <div class="rTabs" id="attributes">${Object.entries(tasks).map(([k,name])=>`<button type="button" class="${task===k?'selected':''}" data-task="${k}">${name}</button>`).join('')}</div>
  <div class="rStats"><div><span>已结束 / 训练图</span><strong>${closed} / ${total}</strong><small>${counts.excluded||0} 张无共识</small></div>
  <div><span>需第三人复核</span><strong>${counts.third||0}</strong><small>前两票未形成共识</small></div>
  <div><span>共识锁定</span><strong>${locked}</strong><small>${task==='coat'?'可用于四类训练 '+data.usable+' 张':tasks[task]+' · 单独计票'}</small></div>
  <div><span>首两票一致率</span><strong>${n?pct(same/n):'—'}</strong><small>${same} / ${n} 有效双评</small></div></div>
  <details id="reviewStats"><summary>${tasks[task]} · 教师一致性与共识分布　${task==='coat'?'与原标签不同 '+data.changed+' 张':''}</summary>
  <p>${Object.entries(data.distribution).map(([name,count])=>name+' '+count+' 张').join('　')||'尚未形成共识。'}</p>
  ${pairs.length?rTable(['教师组合','有效 / 已结束','一致率','Cohen κ'],grouped):''}
  <p>按教师组合统计已结束图片的首两票，剔除无法判断的配对，第三票仅用于复核。无法计算显示横线。不同任务分别锁定。</p></details>
  ${notice?`<p class="coatNotice" role="status">${esc(notice)}</p>`:''}
  ${total?'<div id="coatBody"></div>':'<p class="box">本机没有训练图。请按 RESEARCH.md 运行 prepare_reviews.py 准备复核库。无需上传病例。</p>'}
  <p class="mut">来源　<a href="https://doi.org/10.5281/zenodo.20970467" target="_blank" rel="noopener">jack chen · tongue · Zenodo 20970467</a>　CC BY 4.0　/　仅 train 分区，图像已去除文件名与元数据。抽样比例不代表实际分布。复核结果不会自动更改模型。</p>`
  for(const el of host.querySelectorAll('[data-task]'))el.onclick=()=>{
   if(el.dataset.task===task)return
   const form=$('coatVote')
   if(form&&(form.querySelector(':checked[type=radio]')||form.elements.reason.value||form.elements.quality.value||host.querySelector('.coatPoint'))&&!confirm('未提交的本项标注将丢失，确定切换吗？'))return
   reviewTask=el.dataset.task
   coatPage(Number(host.querySelector(".coatQueue [aria-pressed=true]")?.dataset.id)||undefined)
  }
  if(!total)return
  const list=queue.filter(q=>filter==='all'||q.state===filter)
  const active=list.find(q=>q.id===selected)||list.find(q=>!['locked','excluded'].includes(q.state))||list[0]
  $('coatBody').innerHTML=`<aside class="panel pad"><div class="between"><h2>队列</h2><small>${list.length} 张</small></div>
  <select id="coatFilter" aria-label="按复核进度筛选">${Object.entries({all:'全部进度',...coatStates}).map(([k,v])=>`<option value="${k}" ${filter===k?'selected':''}>${v} (${k==='all'?total:counts[k]||0})</option>`).join('')}</select>
  <div class="coatQueue">${list.map(q=>`<button type="button" data-id="${q.id}" aria-pressed="${q===active}"><b>${coatId(q.id)}</b><span>${coatStates[q.state]}</span></button>`).join('')||'<p>此进度暂无图片</p>'}</div></aside>
  <section id="coatWork" class="panel pad"></section>`
  $('coatFilter').onchange=e=>coatPage(null,e.target.value)
  const box=host.querySelector('.coatQueue')
  for(const el of box.children)if(el.dataset.id)el.onclick=()=>coatPage(+el.dataset.id,filter)
  if(!active){$('coatWork').textContent='可以切换进度查看其他图片。';return}
  const currentButton=box.querySelector('[aria-pressed=true]')
  box.scrollTop=currentButton.offsetTop-60
  box.scrollLeft=currentButton.offsetLeft-30
  const i=list.indexOf(active)
  const next=list.slice(i+1).find(q=>!['locked','excluded'].includes(q.state))||list.find(q=>q!==active&&!['locked','excluded'].includes(q.state))
  await drawCoat($('coatWork'),active,data,next,filter)
 }catch(err){if(host.isConnected)host.textContent=err.message}
}
async function drawCoat(host,q,data,next,filter){
 const query='?task='+data.task
 const title=data.tasks[data.task]
 const done=['locked','excluded'].includes(q.state)
 const path='/api/coat-review/'+q.id
 host.innerHTML=`<div class="between"><h2>${coatId(q.id)}　<span class="pill">${coatStates[q.state]}</span></h2>
 ${next?btn('下一张 →',`coatPage(${next.id},'${filter}')`):''}</div>
 <div class="coatSplit"><div><div class="coatPhoto"><img id="coatImage" alt="待复核的公开训练图" src="${path}/photo"></div>
 <p id="coatHint">${done?'数字标记对应各次提交的观察点。':'点击判断依据所在位置，可重新点选。无、无苔或无法判断时可不标点。'}</p>
 <p class="mut">请独立判断${title}。${data.task==='coat'?'灰与黑分别标注。混合色单独记录，不覆盖原训练标签。':'看不清时请选择无法判断。'}前两人意见不一致或无法判断时，由第三人独立复核。两份相同的明确标签才能锁定。</p></div>
 <div id="coatRight"></div></div>`
 const side=host.querySelector('#coatRight'),photo=host.querySelector('.coatPhoto')
 function mark(x,y,text){
  const dot=document.createElement('span')
  dot.className='coatPoint'
  dot.textContent=text
  dot.style.left=x/10+'%'
  dot.style.top=y/10+'%'
  photo.append(dot)
 }
 if(done){
  const res=await fetch(path+'/result'+query)
  if(!res.ok)throw Error('请刷新队列。')
  const result=await res.json()
  side.innerHTML=`<div class="box">${result.original?'来源标签　'+esc(result.original)+'<br>':''}<b>教师共识　${esc(result.gold||'无共识，排除')}</b></div>`
  result.votes.forEach((v,i)=>{
   if(v.x!==null)mark(v.x,v.y,i+1)
   side.insertAdjacentHTML('beforeend',`<div class="rule"><b>${i+1}　${esc(v.teacher)}　·　${esc(coatLabel(v.label))}</b>　${esc(v.quality)}<p class="log">${esc(v.reason)}</p><small>${date(v.stamp)}</small></div>`)
  })
  return
 }
 side.innerHTML=`<form autocomplete="off" id="coatVote"><fieldset><legend>${title}</legend><div class="coatChoices">${data.labels.map(v=>`<label><input required type="radio" name="label" value="${v}"><span>${coatLabel(v)}</span></label>`).join('')}</div></fieldset>
 <label>画面质量<select name="quality" required><option value="">请选择最主要的一项</option>${data.quality.map(v=>`<option>${v}</option>`).join('')}</select></label>
 <label>判断依据<textarea rows="2" name="reason" maxlength="400" placeholder="描述位置与颜色，或说明无法判断的原因" required></textarea></label>
 <div class="wrap"><label>教师代号<input name="who" maxlength="24" required placeholder="已注册代号"></label>
 <label>评审密码<input type="password" name="password" autocomplete="off" minlength="8" maxlength="128" required></label></div>
 <p class="mut">沿用颜色盲评账号。提交后不可修改。同一图片每人每项只能提交一次。</p>
 <p class="err" role="alert"></p><button class="primary wide" type="submit">提交独立标注</button></form>`
 const form=side.querySelector('form')
 let point
 const image=photo.querySelector('img')
 image.style.cursor='crosshair'
 image.onclick=e=>{
  const r=image.getBoundingClientRect()
  point=[Math.round(1000*(e.clientX-r.left)/r.width),Math.round(1000*(e.clientY-r.top)/r.height)]
  photo.querySelector('.coatPoint')?.remove()
  mark(...point,'')
  $('coatHint').textContent='观察点已记录 · 点击图片可调整位置'
 }
 form.onsubmit=async e=>{
  e.preventDefault()
  const f=new FormData(form),submit=form.querySelector('button'),err=form.querySelector('.err')
  if(!image.naturalWidth){err.textContent='请等待图片加载。';return}
  if(!point&&!['?','无','无苔'].includes(f.get('label'))){err.textContent='请先点击图中判断的依据位置。';return}
  f.set('count',q.count)
  if(point){f.set('x',point[0]);f.set('y',point[1])}
  submit.disabled=true
  try{
   await post(path+'/vote'+query,f)
   if(host.isConnected)await coatPage(next?.id,filter,coatId(q.id)+' 已提交。')
  }catch(error){err.textContent=error.message;submit.disabled=false}
 }
}
