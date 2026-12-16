// Local experiment views. Preview and acceptance are separate actions.
async function tryMask(button){
 const d=current(), f=new FormData()
 f.set('rev',d.rev)
 const slot=$('maskSlot')
 button.disabled=true
 slot.textContent='正在本机定位前景，初次加载需要一些时间…'
 try{
  const r=await post('/api/segment/'+d.id,f)
  if(!slot.isConnected||!modal.open)return
  slot.innerHTML=`<img class="sample" alt="分割预览，高亮部分保留" src="data:image/jpeg;base64,${r.preview}">
   <p>${esc(r.method)}　·　保留 ${(r.fraction*100).toFixed(1)}% 画面</p>
   <div class="box">${r.refined?'已放大局部并复核两次定位。':''}${r.short<64?'选区短边不足 64 像素，建议换用清晰图或重新画框。':''}只分析明亮区域。色块或背景也可能被选中，请逐一核对。重新分析将清空本版图像核对意见，历史保留。</div>
   <form id="maskForm"><input type="hidden" name="rev" value="${d.rev}">
   <input type="hidden" name="digest" value="${r.digest}">
   <label class="ack"><input name="confirmed" type="checkbox" value="yes" required>已核对分割范围，仅限虚构素材</label>
   <button type="submit" class="wide primary">按分割区域分析</button></form>
   ${btn('放弃分割，返回原图','modelView()','wide')}`
  $('manualArea').hidden=true
  button.hidden=true
  bind('/api/vision/'+d.id,async result=>{await load(result.id);modelView()})
  slot.scrollIntoView({block:'nearest'})
 }catch(err){slot.textContent=err.message}
 finally{button.disabled=false}
}

async function topicView(){
 const d=current(), f=new FormData()
 f.set('text',d.text);f.set('mode','llm')
 pop('问诊分句 · 本机模型','<div id="topicView"><p>正在逐句比对，首次载入约需半分钟…</p></div>')
 const slot=$('topicView')
 try{
  const result=await post('/api/extract',f)
  if(!slot.isConnected)return
  slot.innerHTML=`<p>${esc(result.version)}　·　每句仅建议一个话题，可能漏掉并列描述。点击原句查看出处。</p>
  <div id="topicContext" class="box log">${esc(d.text)}</div>`
  result.mentions.forEach(m=>{
   const el=document.createElement('button')
   el.className='mention'
   el.innerHTML=`<div class="between"><b>${esc(m.hit)}</b><small>#${m.start}–${m.end}</small></div>
    <span class="pill">模型 · ${esc(m.category)}</span>　词表 · ${esc(m.lexicon.join(' / ')||'未命中')}
    <div class="mut">${esc(m.flags.join(' · '))}</div>`
   el.onclick=()=>{
    const s=[...d.text],box=$('topicContext')
    box.innerHTML=esc(s.slice(0,m.start).join(''))+'<mark>'+esc(m.hit)+'</mark>'+esc(s.slice(m.end).join(''))
    box.scrollIntoView({block:'nearest'})
   }
   slot.append(el)
  })
 }catch(err){slot.textContent=err.message}
}

const blindState={new:'待初评',one:'待第二人',dispute:'需第三人',excluded:'无共识 · 排除',ready:'共识已锁定',done:'已计入'}
let blindLabels
async function blindPage(){
 const host=document.createElement('div')
 root.replaceChildren(host)
 host.textContent='正在载入独立样本…'
 try{
  const r=await fetch('/api/blind')
  if(!r.ok)throw Error('无法读取盲评库，请重新载入。')
  const {queue,reports,labels}=await r.json()
  if(!host.isConnected)return
  blindLabels=labels
  const count=test=>queue.filter(test).length
  const done=queue.filter(x=>x.state==='done')
  const tasks=[['tongue_color','舌色'],['tongue_coat_color','苔色']]
  host.innerHTML=`<div class="between bar"><div><div class="activecase">独立教学素材　/　双人标注</div><h1>颜色盲评</h1></div>
    ${btn('＋ 添加独立样本','enroll()','primary')}</div>
    <div class="lab"><div><b>先标注，再运行模型</b><div class="mut">两位老师分开看图。意见不同时请第三人独立判断。仅保留两人完全一致的标签组合。</div></div><span class="pill">全图分类　·　不使用病例框选</span></div>
    <div class="cases">${[['样本总数',queue.length],['待第三人复核',count(x=>x.state==='dispute')],['已排除',count(x=>x.state==='excluded')]].map(([label,n])=>`<div class="case">${label}<b class="kpi">${n}</b></div>`).join('')}</div>
    <div class="blindGrid"><section class="panel pad"><div class="between"><h2>标注队列</h2><button onclick="registerRater()">注册评审账号</button></div>
    ${queue.map(x=>`<div class="between rule"><b>图 ${String(x.id).padStart(3,'0')}</b>
    <span class="pill ${x.state==='dispute'?'amber':''}">${blindState[x.state]}</span>
    ${x.state==='ready'?btn(x.prior?'按新版重算':'运行分类','scoreSample('+x.id+')','action'):['done','excluded'].includes(x.state)?'<small>已结束</small>':btn('独立标注','vote('+x.id+','+x.count+')')} </div>`).join('')||'<p class="box">还没有独立图片。请添加已裁好的虚构教学图，试跑病例不会计入。</p>'}</section>
    <section class="panel pad"><h2>留出集评测</h2><p>已计入　校准组 ${done.filter(x=>x.split==='cal').length}　/　留出组 ${done.filter(x=>x.split==='test').length}</p>
    ${tasks.map(([k,label])=>{
      const r=reports[k]
      return `<div class="rule"><div class="between"><b>${label}</b>${done.length?`<a href="/api/blind/${k}.csv">导出 CSV ↓</a>`:''}</div>
      ${!r?'<p>两组均有结果后可计算覆盖率。</p>':r.small_calibration?'<p>校准组不足 9 张，算法会保留全部类别，暂不展示覆盖率。</p>':`<p>候选集包含参考颜色　${r.hits} / ${r.test_n}（${(r.observed_coverage*100).toFixed(1)}%）<br>平均候选数 ${r.mean_size.toFixed(2)}　空集 ${r.empty}　全集 ${r.all_labels}</p>`}</div>`
    }).join('')}
    <p class="mut">目标覆盖率 90%。结果仅描述已完成且形成共识的样本，不能代表诊断准确率。账号只在本机核对，教师资质须由组织者确认。</p></section></div>`
 }catch(err){host.textContent=err.message}
}
function enroll(){
 pop('加入独立样本',`<form><p>每组一张已经裁好的虚构教学图。组别提交后锁定，来自同一素材的变体请勿再次录入。</p>
  <label>独立组代号<input name="group" required maxlength="24" placeholder="如 G001，以英文字母开头"></label>
  <label>预先分组<select name="split" required><option value="">请选择</option><option value="cal">校准组</option><option value="test">留出组</option></select></label>
  <label>教学图<input type="file" name="photo" required accept="image/jpeg,image/png,image/webp"></label>
  <label class="ack"><input required type="checkbox" name="independent" value="yes">已确认素材独立、未用于训练或试跑，不含真实患者信息</label>
  <button type="submit" class="wide primary">确认入库</button></form>`)
 bind('/api/blind',blindPage)
}
function vote(sid,n){
 pop('独立标注 · 图 '+sid,`<img class="sample" src="/api/blind/${sid}/photo" alt="待标注图片"><form>
  <input type="hidden" name="count" value="${n}"><label>教师代号<input name="who" required maxlength="24" placeholder="如 T01"></label><label>本机评审密码<input type="password" name="password" autocomplete="off" minlength="8" maxlength="128" required></label>
  <div class="wrap">${blindLabels.map((ls,i)=>`<label>${i?'苔色':'舌色'}<select required name="${i?'tongue_coat_color':'tongue_color'}"><option value="">请选择</option>${ls.map(x=>'<option>'+x+'</option>').join('')}<option value="?">无法判断</option></select></label>`).join('')}</div>
  <p>请独立完成。提交后不可改签。</p><button type="submit" class="primary wide">提交标注</button></form>`)
 bind('/api/blind/'+sid+'/vote',blindPage)
}
function scoreSample(sid){
 pop('全图分类 · 图 '+sid,'<form><p>参考标签已锁定。使用全图运行两项颜色分类，成功后计入对应分组。旧模型的结果将单独保留。</p><button type="submit" class="wide primary">确认运行</button></form>')
 bind('/api/blind/'+sid+'/score',blindPage)
}

function registerRater(after=blindPage){
 pop('注册本机评审账号','<form><p>每位老师注册一个代号，投票时单独验证。请使用此练习专用密码。</p><label>教师代号<input name="who" required maxlength="24" placeholder="如 T01"></label><label>评审密码<input type="password" required minlength="8" maxlength="128" name="password" autocomplete="new-password"></label><label>重复密码<input type="password" required minlength="8" maxlength="128" name="repeat" autocomplete="new-password"></label><button class="primary wide" type="submit">注册账号</button></form>')
 bind('/api/blind/register',after)
}
