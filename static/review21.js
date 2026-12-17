'use strict'
const $=id=>document.getElementById(id)
const esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
const options=o=>Object.entries(o).map(([k,v])=>`<option value="${esc(k)}">${esc(v)}</option>`).join('')
const seats={A:'评审甲',B:'评审乙',C:'仲裁席'}
const dispositions={accept:'结束核对',check:'继续补核',refer:'转交教师'}
let info,auth,view,busy=false
function say(t=''){$('notice').textContent=t}
function claim(){
  $('claim').hidden=info.seats.includes($('role').value)
  $('bind').required=!$('claim').hidden
  $('bind').checked=false
  $('code').value=''
}
async function home(){
  auth=view=null
  $('stage').replaceChildren()
  $('work').hidden=true
  $('home').hidden=true
  $('intro').hidden=false
  try{
    info=await (await fetch('/api/review21')).json()
    $('meta').innerHTML=[(info.dev?'开发试标':'盲测批次')+' · '+info.n+' 例',info.locked?'参考已锁定':'参考待锁定','版本 '+info.cohort.slice(0,10)].map(x=>'<span>'+esc(x)+'</span>').join('')
    $('role').innerHTML=options(seats)
    claim()
    $('plan').innerHTML=Object.entries(info.design.strata).map(([k,v])=>`<div>${esc(k)}　${v} 例</div>`).join('')
    let s=info.stats
    const names={O0:'基本字段',O1:'增加语境',O2:'增加依赖',fixed:'完整约束 · 固定',model:'完整约束 · 27B'}
    $('stats').innerHTML=s?`<p>${s.complete?'运行完成':'部分运行'} · ${s.processed} / ${s.total}　失败 ${s.failed}</p>
      <div class="scroll"><table><thead><tr><th>方法</th><th>例数</th><th>调取</th><th>模型调用</th><th>回退</th><th>中位 ms</th></tr></thead>
      <tbody>${Object.entries(s.methods).map(([k,q])=>'<tr>'+[names[k],q.n,q.tools,q.calls,q.fallback,q.median_ms].map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')}</tbody></table></div>
      <p class="muted">调取为预写材料的回放次数，耗时含调用等待。表中只展示执行情况。教师参考锁定后另行离线评分。</p>`:'<p class="box">此批次尚未载入执行摘要。独立标注可先进行。</p>'
    $('home').hidden=false
    say()
  }catch(e){say('暂时无法读取批次，请检查连接或材料配置后刷新。')}
}
async function send(op,fields={}){
  if(busy)return
  busy=true
  say()
  try{
    let r=await fetch('/api/review21',{method:'POST',headers:{'X-MZ':'local','Content-Type':'application/json'},
      body:JSON.stringify({...auth,op,cohort:info.cohort,token:view?.token,...fields})})
    let data=await r.json()
    if(!r.ok)throw Error(data.error||'请求未完成')
    if(op==='export'){
      const url=URL.createObjectURL(new Blob([JSON.stringify(data)],{type:'application/json'}))
      let a=document.createElement('a')
      a.href=url
      a.download='reference-'+data.sha256.slice(0,10)+'.json'
      a.click()
      setTimeout(()=>URL.revokeObjectURL(url),5000)
      say('已导出锁定参考，仅供受控研究使用。')
    }else{
      view=data
      auth.bind=false
      $('code').value=''
      render()
      window.scrollTo(0,0)
    }
  }catch(e){say(e.message);$('notice').scrollIntoView()}
  finally{busy=false}
}
function render(){
  $('intro').hidden=$('home').hidden=true
  $('work').hidden=false
  const v=view,stage=$('stage')
  $('progress').textContent=seats[v.role]+'　·　'+(v.role==='C'?'已仲裁 ':'已完成 ')+v.done+' / '+v.size
  if(!v.sample){
    stage.innerHTML='<section><h2>'+(v.locked?'参考已锁定':v.canLock?'分歧已处理':'本席评审已完成')+'</h2><p>'+(v.locked?'版本 '+esc(v.hash):v.canLock?'锁定后不可修改，请确认本批次审核完毕。':'请退出席位，待全体完成后由仲裁席锁定。')+'</p></section>'
    if(v.role==='C'){
      const b=document.createElement('button')
      b.textContent=v.locked?'导出参考及原始意见':'锁定整批参考'
      b.onclick=()=>v.locked?send('export'):confirm('确认锁定？此操作不可撤销。')&&send('lock',{confirm:true})
      stage.firstChild.append(b)
    }
    return
  }
  const m=v.material, revealed=!!v.revealed
  const names=f=>f.map(k=>v.actions[k]).join('、')
  const merged=(v.opinions||[]).map((q,i)=>`<div class="box"><b>意见 ${i+1} · ${esc(q.issue)}</b><br>${esc(names(q.first))} · ${esc(dispositions[q.decision])}<br>${esc(q.reason)}<br>位置　${esc(q.source)}<br>前提　${esc(q.condition)}</div>`).join('')
  const inputs=v.own?`<p class="box">首步已锁定 · ${esc(names(v.own.first))}<br>${esc(v.own.reason)}</p>`:
    Object.entries(v.actions).map(([k,t])=>`<label><input type="checkbox" name="first" value="${esc(k)}"> ${esc(t)}</label>`).join('')+
    '<label>选择理由<textarea name="reason" maxlength="400" required></textarea></label>'
  const last=`<label>首要教学问题<select required name="issue"><option value="">请选择</option>${options(Object.fromEntries(v.issues.map(s=>[s,s])))}</select></label>
    <label>后续处置<select required name="decision"><option value="">请选择</option>${options(dispositions)}</select></label>
    <label>支持判断的原句或材料位置<textarea required maxlength="400" name="source"></textarea></label>
    <label>必查前提与停止条件<textarea required maxlength="400" name="condition"></textarea></label>`
  stage.innerHTML=`<div class="layout"><section><small>虚构材料 · ${esc(v.sample)}　/　${esc(m.goal)}</small>
    <h3>原始记录</h3><blockquote>${esc(m.text)}</blockquote>
    <h3>学生理由</h3><blockquote class="warm">${esc(m.student)}</blockquote>
    <p>质量记录　${esc(m.quality)}　 ·　 来源　${esc(m.sources)}</p>
    ${revealed?'<h3>补充材料 · 所有可调取项</h3>'+(Object.entries(v.revealed).map(([k,t])=>'<p><b>'+esc(v.actions[k])+'</b><br>'+esc(t)+'</p>').join('')||'无可调取项'):'<p class="muted">锁定首步后才能读取补充材料。</p>'}
    ${merged}</section><section><small>${revealed?'02　/　复核':'01　/　初始判断'}</small>
    <h2>${v.role==='C'?'仲裁本例':revealed?'记录核对结果':'哪些首步可接受？'}</h2>
    <form id="vote">${inputs}${revealed?last:'<p class="muted">可以多选。提交后不能回改。</p>'}
    <button>${revealed?'提交并继续 →':'锁定首步并查看材料 →'}</button></form></section></div>`
  $('vote').onsubmit=e=>{
    e.preventDefault()
    let f=new FormData(e.target)
    if(!v.own&&!f.getAll('first').length){say('请选择至少一项。');return}
    if(confirm(revealed?'提交本例后不能修改，确认继续？':'锁定后不能更改首步，确认继续？'))
      send(revealed?'final':'first',{...Object.fromEntries(f),first:f.getAll('first')})
  }
}
$('login').onsubmit=e=>{
  e.preventDefault()
  if(busy)return
  auth={role:$('role').value,code:$('code').value,bind:$('bind').checked}
  send('open')
}
$('leave').onclick=()=>{if(!busy)home()}
$('role').onchange=claim
home()
