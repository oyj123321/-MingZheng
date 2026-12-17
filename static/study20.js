const $=s=>document.querySelector(s),stage=$('#stage')
let current,interval,pending=false
function el(parent,tag,text='',cls=''){
 const n=document.createElement(tag);n.textContent=text;n.className=cls;parent.append(n);return n
}
function act(parent,title,op,cls='',fields=()=>({})){
 const b=el(parent,'button',title,cls)
 b.onclick=()=>{
  if(op==='finish'&&!confirm('锁定本例后不能修改，确定提交？'))return
  if(op==='skip'&&!confirm('本例将记为未完成，不能返回。确定跳过？'))return
  submit(op,fields())
 }
}
async function submit(op,more={}){
 if(pending)return
 pending=true;$('#notice').textContent='正在读取…'
 const controls=Array.from(document.querySelectorAll('button,input,textarea,select'))
 controls.forEach(x=>x.disabled=true)
 try{
  const author=op==='open'?$('#author').value.trim():current.author
  if(author!==$('#author').value.trim())throw Error('代号已变化，请先点“进入试验”再操作。')
  const response=await fetch('/api/study20',{method:'POST',headers:{'X-MZ':'local','Content-Type':'application/json'},
    body:JSON.stringify({author,token:current?.token,op,...more})})
  const v=await response.json()
  if(!response.ok)throw Error(v.error||'操作未完成')
  $('#notice').textContent=op==='save'?'草稿已保存，计时继续。':''
  if(op==='export'){
   const a=document.createElement('a')
   a.href=URL.createObjectURL(new Blob([JSON.stringify(v,null,2)],{type:'application/json'}))
   a.download='MingZheng-F20.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
  }else{
   current=v;render(v)
  }
 }catch(e){$('#notice').textContent=e.message;$('#notice').scrollIntoView({block:'nearest'})}
 finally{pending=false;controls.forEach(x=>x.disabled=false)}
}
$('#open').onclick=()=>submit('open')
function choices(node,name,items,saved){
 const group=el(node,'div','','choices')
 for(const [id,title] of Object.entries(items)){
  const label=el(group,'label')
  const x=el(label,'input');x.type='checkbox';x.value=id;x.name=name;x.checked=saved.includes(id)
  label.append(title)
 }
 return ()=>[...group.querySelectorAll(':checked')].map(x=>x.value)
}
function render(v){
 clearInterval(interval)
 stage.replaceChildren()
 const top=el(stage,'div','','bar20')
 el(top,'h3',v.author+'　·　'+({new:'新试验',manual:'第一轮 · 人工',assisted:'第二轮 · 辅助',wait:'两轮间隔',complete:'两轮结束'})[v.phase])
 if(v.phase==='new'){
  el(stage,'p','确认后锁定材料、检查清单、顺序及计分方法。按“开始本例”才会显示材料并启动计时。本人代号不验证身份。')
  act(stage,'锁定材料并创建试验','create','primary');return
 }
 const bar=el(stage,'progress');bar.max=24;bar.value=v.index
 el(stage,'small','已提交或跳过 '+v.index+' / 24　·　材料版本 '+v.version.slice(0,12))
 if(v.phase==='wait'){
  el(stage,'p','第二轮最早可在 '+new Date(v.unlock*1000).toLocaleString('zh-CN')+' 开始。届时用上方代号重新进入。');return
 }
 if(v.phase==='complete'){report(v.report);return}
 if(!v.material){
  el(stage,'h1','第 '+(v.index%12+1)+' / 12 例')
  el(stage,'p',v.phase==='manual'?'本轮仅提供原始材料，不展示提示。':'本轮提供已冻结的语境与来源提示，请独立判断。')
  act(stage,'开始本例 →','start','primary');return
 }
 const clock=el(top,'b');clock.id='clock20'
 const start=performance.now()
 function tick(){clock.textContent=Math.floor(v.now-v.started+(performance.now()-start)/1000)+' 秒'}
 tick();interval=setInterval(tick,1000)
 const cols=el(stage,'div','','cols'),left=el(cols,'div'),right=el(cols,'div')
 el(left,'h3',v.material.id+'　/　虚构材料')
 for(const [field,title] of [['text','问诊原文'],['obs','图像情况（文字描述）'],['student','学生理由']]){
  el(left,'h4',title);el(left,'blockquote',v.material[field])
 }
 if(v.tips){
  el(left,'h4','系统提示 · 待独立判断')
  for(const tip of v.tips)el(left,'p',tip.owner+'　「'+tip.quote+'」'+tip.body,'warn20')
 }
 el(right,'h4','学生理由中有哪些问题？')
 const issues=choices(right,'issues',v.issues,v.draft?.issues||[])
 el(right,'h4','本例已核对哪些前提？')
 const checks=choices(right,'checks',Object.fromEntries(v.checks.map(k=>[k,k])),v.draft?.checks||[])
 const reason=el(right,'textarea')
 reason.maxLength=800;reason.placeholder='写下复核依据，未发现问题也请说明。';reason.value=v.draft?.reason||''
 reason.setAttribute('aria-label','复核依据')
 const rating=el(el(right,'label','本轮流程易用性　'),'select')
 rating.add(new Option('请选择',''))
 for(let i=1;i<=5;i++)rating.add(new Option(i+(i===1?' · 难用':i===5?' · 易用':''),i))
 rating.value=v.draft?.rating||''
 const fields=()=>({reason:reason.value,rating:Number(rating.value),issues:issues(),checks:checks()})
 el(right,'p','已保存的修改 '+v.edits+' 次。初次保存不计修改。')
 const buttons=el(right,'div','','bar20')
 act(buttons,'跳过本例','skip');act(buttons,'保存草稿','save','',fields);act(buttons,'锁定提交','finish','primary',fields)
}
function report(r){
 el(stage,'h1',r.pairs.length+' 对有效记录')
 el(stage,'p','配对耗时差中位数（辅助减人工）　'+(r.median_delta==null?'不可估计':r.median_delta+' 秒'))
 el(stage,'p','未配对　'+(r.unpaired.join('、')||'无'))
 const grid=el(el(stage,'div','','scroll'),'table')
 for(const [idx,arr] of [['方式','中位秒','检出 / 预设','漏项','多报','自报前提核对','修改','易用性中位数'],...[r.manual,r.assisted].map((s,i)=>[i?'辅助':'人工',s.median_seconds??'—',s.hits+' / '+s.expected,s.omissions,s.extra,s.complete.join(' / '),s.edits,s.median_rating??'—'])].entries()){
  const tr=el(grid,'tr')
  for(const val of arr)el(tr,idx?'td':'th',val)
 }
 for(const row of r.pairs)el(stage,'p',row.id+'　人工 '+row.manual.seconds+' 秒 → 辅助 '+row.assisted.seconds+' 秒　·　漏项 '+row.manual.misses.length+' → '+row.assisted.misses.length)
 el(stage,'p','仅限单人可行性观察。计时包括离开页面的时间，存在顺序和练习效应。分母为零时无法估计。导出含教师代号及复盘原文，请妥善保管。')
 act(stage,'导出两轮记录与材料 ↓','export','primary')
}
