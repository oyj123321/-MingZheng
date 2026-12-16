const $=id=>document.getElementById(id),root=$('root'),modal=$('modal'),esc=s=>String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
function drawTongue(big=false){
let hot=current().t==='热'
return `<svg viewBox="0 0 240 160" role="img" aria-label="模拟舌象示意图"><rect width="240" height="160" rx="13" fill="#efe3da"/><ellipse cx="120" cy="65" rx="92" ry="45" fill="#a57870"/><path d="M53 62 Q120 -4 187 62 L180 117 Q120 175 60 117Z" fill="${hot?'#c86560':'#dda5a2'}"/><ellipse cx="120" cy="76" rx="46" ry="34" fill="${hot?'#e9b864':'#fae6da'}"/><path d="M120 53V123" stroke="#b57c6e" opacity=".65" stroke-width="3"/><rect x="73" y="40" width="94" height="72" rx="5" fill="none" stroke="#15645b" stroke-width="4" stroke-dasharray="7 4"/>${big?'<text x="10" y="20" font-size="11" fill="#71432c">T01 · ROI</text>':''}</svg>`
}
function graph(a){
const {t,q,conflict,missing}=a,col=conflict?'#b64933':missing?'#996615':'#1c7163'
function node(x,y,w,name,sub,k,clr='#25675d'){
return `<g class="node" tabindex="0" role="button" aria-label="${name}" onclick="pick('${k}')" onkeydown="if(event.key==='Enter'||event.key===' '){event.preventDefault();pick('${k}')}"><rect x="${x}" y="${y}" width="${w}" height="62" rx="10" fill="${step===k?'#fff5de':'white'}" stroke="${clr}" stroke-width="${step===k?2.6:1.1}"/><text x="${x+w/2}" y="${y+26}" fill="${clr}" font-size="16" font-weight="bold">${name}</text><text x="${x+w/2}" y="${y+47}" font-size="12" fill="#516764">${sub}</text></g>`}
return `<svg viewBox="0 0 510 367" text-anchor="middle"><defs><marker id="arrow" markerWidth="7" markerHeight="7" refX="5" refY="3" orient="auto"><path d="M0 0L6 3L0 6" fill="${col}"/></marker></defs>
<g fill="#627873" font-size="13"><text x="103" y="35">原始证据</text><text x="356" y="35">方向标注</text></g>
<g stroke-width="2" stroke="${col}" fill="none" marker-end="url(#arrow)">
<path d="M193 92H299" opacity="${t?1:.3}"/><path d="M193 195H299" opacity="${q?1:.3}"/>
<path d="M451 92H481V243Q481 264 451 264H140Q118 264 118 284" stroke-dasharray="${t?'none':'5 5'}"/>
<path d="M380 226V248H119Q105 248 105 284" stroke-dasharray="${q?'none':'5 5'}"/><path d="M205 318H296"/></g>
<g font-size="12" fill="#647672"><text x="245" y="82">人工标注</text><text x="245" y="185">人工标注</text></g>
${node(14,61,179,'T01  舌象','查看标注','t')}${node(14,164,179,'Q01  问诊','定位引文','q')}
${node(304,61,147,t?t+'向':'待补录','舌象标签','tt',t?'#206b61':'#87928f')}
${node(304,164,147,q?q+'向':'待补录','问诊标签','qq',q?'#206b61':'#996615')}
${node(21,287,184,missing?'前提缺失':conflict?'方向冲突':'方向一致',rules[a.code][0]+' · 点击核对','rule',col)}
${node(299,287,189,missing?'暂不收窄':a.labels.join(' / '),missing?'等待补核':conflict?'需人工复核':'教学候选','out',col)}</svg>`
}
const rules=[['R01','前提缺失','未标注的证据不参与归并。暂时保留两个方向，补全后重算。'],['R02','方向一致','两路人工标签一致，只展示该方向供讨论。不代表病例已确诊。'],['R03','方向冲突','保留两路的不同方向，交老师核查。系统不自动舍弃任何一路。']]
let data,id,tab=0,step='rule',running=null,interval
const current=()=>data.cases.find(x=>x.id===id)
const date=t=>new Date(t*1000).toLocaleString()
const btn=(label,fn,cls='')=>`<button type="button" class="${cls}" onclick="${fn}">${label}</button>`
function pop(title,html){modal.innerHTML=`<div class="between"><h2>${title}</h2>${btn('×','modal.close()','close')}</div>${html}<p id="error" class="err" role="alert"></p>`;if(!modal.open)modal.showModal()}
async function post(path,f){
 const r=await fetch(path,{method:'POST',body:f,headers:{'X-MZ':'local'}})
 if(!r.ok)throw Error((await r.json().catch(()=>({}))).error||'保存失败，请刷新后重试')
 return r.json()
}
function bind(path,next){
 const form=modal.querySelector('form')
 form.onsubmit=async e=>{e.preventDefault();const b=form.querySelector('button[type=submit]');b.disabled=true
 try{const r=await post(path,new FormData(form));modal.close();await next(r)}
 catch(err){if($('error'))$('error').textContent=err.message;else alert(err.message)}
 finally{b.disabled=false}}
}
async function load(n){const r=await fetch('/api/data');if(!r.ok)throw Error('加载失败');data=await r.json();id=n||id||data.cases[0].id;if(!n&&location.hash==='#research')tab=5;if(!n&&location.hash==='#coat')tab=6;render()}
function go(n){history.replaceState(null,'',n===5?'#research':n===6?'#coat':location.pathname);tab=n;step='rule';render()}
function choose(n){id=Number(n);go(0)}
function picture(d){
 if(!d.photo)return d.demo?'<div style="max-width:185px;margin:auto">'+drawTongue()+'</div><center class="mut">模拟舌图 · 非照片</center>':'<p>仅文字标注，未附图</p>'
 const [x,y,w,h]=d.roi
 return `<div class="photo"><img alt="教学舌图" src="/api/photo/${d.id}"><div class="region" style="left:${x/10}%;top:${y/10}%;width:${(w-x)/10}%;height:${(h-y)/10}%"></div></div>`
}
function quote(d){
 if(!d.quote)return esc(d.text)
 const i=d.offset??d.text.indexOf(d.quote)
 const chars=[...d.text];return esc(chars.slice(0,i).join(''))+'<mark>'+esc(d.quote)+'</mark>'+esc(chars.slice(i+[...d.quote].length).join(''))
}
function pick(k){
 step=k;render();let d=current()
 if(k==='t'||k==='tt')pop('T01 · 舌象来源',picture(d)+'<div class="box log">'+esc(d.obs||'未标注')+'</div>'+(d.roi?'框选区域（千分坐标） '+d.roi.join(', '):''))
 if(k==='q'||k==='qq')pop('Q01 · 问诊原句','<blockquote class="log">'+quote(d)+'</blockquote>')
 if(k==='out')trace();if(k==='rule')pop('规则前提','<p>'+rules[Number(d.result[0].slice(1))-1][2]+'</p>')
}
function trace(dir){
 let d=current()
 pop('候选溯源 · '+(dir||d.result[1]),'<p>'+d.result[0]+'　'+rules[Number(d.result[0].slice(1))-1][2]+'</p>'+['t','q'].map(k=>btn((k==='t'?'T01 舌象':'Q01 问诊')+'　'+(d[k]?d[k]+'向'+(dir?(dir[0]===d[k]?' · 同向':' · 反向'):''):'待补核')+'　↗',"pick('"+k+"')",'candidate')).join(''))
}
function caseForm(edit=false){
 const d=edit?current():{}
 const opt=k=>`<select name="${k}"><option value="">暂不标注</option>${['寒','热'].map(v=>`<option value="${v}" ${d[k]===v?'selected':''}>${v}向</option>`).join('')}</select>`
 pop(edit?'补核证据':'新建教学病例',`<form><p class="box">${edit?'重新提交将保留历史版本，并清空本版教师意见。':'仅限虚构材料，不要上传真实患者图片或病历。'}</p>
 ${edit?'<input type="hidden" name="rev" value="'+d.rev+'">':`<label>病例代号<input name="name" required maxlength="48" placeholder="如 教学练习 04"></label><label>教学舌图（可选，拖动框选，或保留全图后自动定位）<input type="file" name="photo" id="file" accept="image/png,image/jpeg,image/webp"></label><canvas hidden id="draw"></canvas><input type="hidden" name="roi" id="roi">`}
 ${edit&&d.vision?.models?'<div class="box">模型颜色建议（请独立核对） · '+d.vision.models.tongue_color[0].label+' / '+d.vision.models.tongue_coat_color[0].label+'。不自动设定方向。</div>':''}
 <div class="wrap"><label style="flex:2">舌象观察项<input name="obs" maxlength="300" value="${esc(d.obs||'')}"></label><label>舌象方向${opt('t')}</label></div>
 <label>问诊原文<textarea id="raw" name="text" required rows="3" maxlength="4000">${esc(d.text||'')}</textarea></label>
 <div class="between">${btn('提取全部线索','extractAll()','action')}${btn('模型分句','extractAll(true)','action')}${btn('引用选中文字','cite()','link')}${btn('查找饮水关键词','hint()','link')}</div><p id="tip" class="mut">关键词只定位原文，方向由老师标注。</p>
 <div id="spanList"></div><input name="offset" id="offset" type="hidden" value="${d.offset??''}">
 <div class="wrap"><label style="flex:2">证据引文<input id="excerpt" name="quote" maxlength="500" value="${esc(d.quote||'')}"></label><label>问诊方向${opt('q')}</label></div>
 <label class="ack"><input type="checkbox" id="context" name="context" value="checked">已核对引文中的否定、时间与主体</label>
 ${edit?'':'<label>学生辨证理由<textarea name="student" required rows="2" maxlength="1500"></textarea></label>'}
 <button type="submit" class="primary wide">${edit?'保存并重算':'建立证据图'}</button></form>`)
 const raw=$('raw'), excerpt=$('excerpt')
 raw.oninput=()=>{ $('spanList').innerHTML='';$('offset').value='';$('context').checked=false }
 excerpt.oninput=()=>{ $('offset').value='';$('context').checked=false }
 if(!edit)setupCanvas()
 bind(edit?'/api/case/'+id+'/edit':'/api/case',r=>load(r.id))
}
function cite(){const t=$('raw');$('excerpt').value=t.value.slice(t.selectionStart,t.selectionEnd);$('offset').value=[...t.value.slice(0,t.selectionStart)].length;$('context').checked=false}
function hint(){
 const t=$('raw'),m=t.value.match(/[^，。！？；\n]*(?:饮|水|渴|喝)[^，。！？；\n]*/)
 if(!m){$('tip').textContent='未找到关键词，请手动选择。';return}
 t.focus();t.setSelectionRange(m.index,m.index+m[0].length);cite();$('tip').textContent='已提取首个相关短句，请检查上下文及否定词。'
}
function setupCanvas(src){
 let c=$('draw'),ctx=c.getContext('2d'),pic,start
 const xy=e=>{let r=c.getBoundingClientRect();return [(e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height].map(n=>Math.max(0,Math.min(1,n)))}
 if(src){
  pic=new Image()
  pic.onload=()=>{c.width=pic.width;c.height=pic.height;c.hidden=false;ctx.drawImage(pic,0,0)}
  pic.src=src
 }else $('file').onchange=async e=>{
  c.hidden=true;$('roi').value='';let f=e.target.files[0];if(!f)return
  try{pic=await createImageBitmap(f);c.width=pic.width;c.height=pic.height;c.hidden=false;$('roi').value='0,0,1000,1000';ctx.drawImage(pic,0,0)}catch{$('error').textContent='无法预览图片'}
 }
 c.onpointerdown=e=>{c.setPointerCapture(e.pointerId);start=xy(e)}
 c.onpointermove=e=>{if(!start)return;const [x,y]=xy(e),[a,b]=start
 ctx.drawImage(pic,0,0);ctx.strokeStyle='#ffcf38';ctx.lineWidth=c.width/180;ctx.strokeRect(x*c.width,y*c.height,(a-x)*c.width,(b-y)*c.height)
 $('roi').value=[Math.min(a,x),Math.min(b,y),Math.max(a,x),Math.max(b,y)].map(n=>Math.round(n*1000)).join(',')}
 c.onpointerup=e=>{c.onpointermove(e);start=null}
}
function review(){
 pop('教师复核',`<form><input type="hidden" name="rev" value="${current().rev}"><label>教师代号<input name="who" required maxlength="24"></label><label>教学意见<select name="decision"><option>退回补问</option><option>认可论证</option><option>修订论证</option><option>交第二位老师复核</option></select></label><label>理由与证据编号<textarea name="reason" rows="5" maxlength="1200" required></textarea></label><button type="submit" class="primary wide">保存意见并留档</button></form>`)
 bind('/api/case/'+id+'/review',r=>load(r.id))
}
function workspace(){
 const d=current(),[code,status,labels]=d.result,rule=rules[Number(code.slice(1))-1],a={t:d.t,q:d.q,missing:code==='R01',conflict:code==='R03',labels,code:rules.indexOf(rule)}
 return `<div class="between bar"><div><div class="activecase">病例档案　/　${d.demo?'模拟示例':'教学录入'}　·　版本 ${d.rev}</div><h1>${esc(d.name)}</h1></div><div class="row"><select id="pick" aria-label="切换病例" onchange="choose(this.value)">${data.cases.map(c=>`<option value="${c.id}" ${c.id===id?'selected':''}>#${c.id}　${esc(c.name)} · ${c.review?'已复核':c.result[1]}</option>`).join('')}</select>${btn('＋ 新建病例','caseForm()','primary')}</div></div>
 ${running?'':`<aside class="lab"><div><b>双路证据实验</b>　<small>${data.vision?esc(data.color_version):'图像模型未配置'}　·　分割预览 / 形态复核 / 中文分句</small><div class="mut">用合成色块与虚构问诊走一遍提取、溯源与人工核对。示例不计入对照结果。</div></div>${btn('打开试跑病例 →','sandbox()','action')}</aside>`}
 <div class="grid"><section class="panel"><div class="head between"><h2>原始资料</h2>${btn('补核记录','caseForm(true)','link')}</div>
 <div class="source"><div class="between"><b>望　舌象</b>${btn('T01 ↗',"pick('t')",'link')}</div>${picture(d)}<p>${esc(d.obs||'无标注')}</p>${modelEntry(d)}</div>
 <div class="source"><div class="between"><b>问　问诊</b>${btn('Q01 ↗',"pick('q')",'link')}</div><p>${quote(d)}</p>${mentionEntry(d)}</div>
 <div class="foot mut">闻 · 语声　/　切 · 脉象　均未接入</div></section>
 <section class="panel map"><div class="head between"><h2>证据图</h2><small>EDU-02　/　点击节点溯源</small></div><div class="chart">${graph(a)}</div><div class="desc"><b>${code}　${rule[1]}</b><p>${rule[2]}</p>
 <div class="row">${btn('移除舌象试算',"simulate('t')",'link')}${btn('移除问诊试算',"simulate('q')",'link')}</div></div></section>
 <section class="panel result"><div class="head between"><h2>带教复核</h2><span class="pill ${!d.review&&a.conflict?'red':''}">${d.review?'已复核':status}</span></div>
 <div class="pad"><b>学生陈述</b><p class="log">${esc(d.student)}</p><div class="box ${a.conflict?'warning':''}">${a.missing?'尚缺 '+(!d.t?'舌象标注 ':'')+(!d.q?'问诊标注':''):a.conflict?'两路方向相反，请核对引文和观察项。':'两路标注一致，请复查学生依据。'}</div>${flags(d)}<small>教学候选　/　非诊断</small>
 ${labels.map(l=>btn(l+'　查看依据 →',"trace('"+l+"')",'candidate')).join('')}
 ${d.review?`<div class="box log"><b>${esc(d.review.who)} · ${esc(d.review.decision)}</b><p>${esc(d.review.reason)}</p></div>`:''}
 ${btn(a.missing?'补核缺失前提 →':d.review?'追加意见 →':'教师复核 →',a.missing?'caseForm(true)':'review()','primary wide')}
 ${btn('查看本例历史','historyView()','wide')}</div></section></div>`
}
function simulate(k){let d=current(),r=d.without[k];pop('移除一路 · 对照试算',`<p>当前　${d.result.join(' · ')}</p><div class="box">移除${k==='t'?'舌象':'问诊'}后　${r[0]} · ${r[1]}<br>候选：${r[2].join("、")}。剩余标签：${d[k==='t'?'q':'t']||'无'}。</div><p>仅比较当前版本，原记录未改变。</p>`)}
function historyRows(rows){return rows.map(l=>`<details class="rule"><summary><small>${date(l.stamp)}　#${l.cid}　v${l.snapshot.rev}</small>　${esc(l.action)}　${esc(l.snapshot.result[1])}</summary><p>本次快照 · ${esc(l.snapshot.version)}</p><pre>${esc(JSON.stringify(l.snapshot.data,null,2))}</pre></details>`).join('')}
function historyView(){pop('本例历史',historyRows(data.events.filter(l=>l.cid===id)))}
function saveFile(name,text,type){const url=URL.createObjectURL(new Blob([text],{type}));let a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),2000)}
function csv(){
 const cell=v=>{let s=String(v??'');if(/^[\s]*[=+@-]/.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"'}
 const rows=data.trials.map(r=>[r.cid,r.rev,data.cases.find(c=>c.id===r.cid).demo?'示例':'录入',r.teacher,r.mode,date(r.started),r.ended?seconds(r):'',r.score,r.missed,r.checked])
 saveFile('明证-对照记录.csv','\ufeff'+[['病例','版本','类型','教师','方式','开始','秒','评分','遗漏项','核对百分比'],...rows].map(a=>a.map(cell).join(',')).join('\r\n'),'text/csv;charset=utf-8')
}
const seconds=r=>Number((r.ended-r.started).toFixed(2))
function metrics(){
 let groups=new Map()
 for(const r of data.trials){
  if(!r.ended||data.cases.find(c=>c.id===r.cid).demo)continue
  const k=JSON.stringify([r.cid,r.rev,r.teacher]),g=groups.get(k)||{}
  if(!g[r.mode])g[r.mode]=r
  groups.set(k,g)
 }
 const pairs=[...groups.values()].filter(g=>g['人工']&&g['辅助'])
 const mean=fn=>pairs.length?(pairs.reduce((s,g)=>s+fn(g),0)/pairs.length).toFixed(1)+' 秒':'—'
 return `<div class="wrap">${[['有效配对',pairs.length],['人工平均耗时',mean(g=>seconds(g['人工']))],['辅助平均耗时',mean(g=>seconds(g['辅助']))],['平均节省',mean(g=>seconds(g['人工'])-seconds(g['辅助']))]].map(([k,v])=>`<div class="metric">${k}<div class="kpi">${v}</div></div>`).join('')}</div>
 <p>同一病例、版本与教师各取最近一次完成的人工和辅助记录。示例不计入均值。未完成记录不计分。仅用于流程试测。</p>
 <section class="panel pad section"><div class="between bar"><h2>复盘计时</h2>${btn('导出 CSV','csv()')}</div>
 <form id="trial"><div class="wrap"><label>病例<select name="case">${data.cases.map(d=>`<option value="${d.id}" ${id===d.id?'selected':''}>#${d.id} ${esc(d.name)}</option>`).join('')}</select></label><label>教师代号<input name="teacher" required maxlength="24"></label><label>方式<select name="mode"><option>人工</option><option>辅助</option></select></label></div><button class="primary" type="submit">开始计时</button></form>
 <p>人工模式仅显示原始材料，辅助模式显示证据图。评分和遗漏项由观察者依据独立标准填写。</p></section>
 <div class="panel pad section scroll"><table><thead><tr>${['病例','版本','教师','方式','用时','评分','遗漏项','前提核对率'].map(s=>'<th>'+s+'</th>').join('')}</tr></thead><tbody>${data.trials.map(r=>`<tr><td>#${r.cid}</td><td>v${r.rev}</td><td>${esc(r.teacher)}</td><td>${r.mode}</td><td>${r.ended?seconds(r)+' 秒':'未完成'}</td><td>${r.score??'—'}</td><td>${r.missed??'—'}</td><td>${r.checked==null?'—':r.checked+'%'}</td></tr>`).join('')}</tbody></table></div>`
}
function sessionScreen(){
 const d=current(),assist=running.mode==='辅助'
 root.innerHTML=`<div class="between bar"><h2>${running.mode}复盘 · #${id}</h2><span id="clock">00:00</span>${btn('结束并评分','finish()','primary')}${btn('放弃本次','cancelTrial()')}</div>`+(assist?workspace():`<div class="panel pad"><h2>${esc(d.name)}</h2>${picture(d)}<h3>舌象观察</h3><p class="log">${esc(d.obs)}</p><h3>问诊记录</h3><p class="log">${esc(d.text)}</p><h3>学生陈述</h3><p class="log">${esc(d.student)}</p></div>`)
 if(assist){root.querySelectorAll('.bar:not(:first-child),.result .wide,.source .link:not(.choice),.grid .head button,.result .box.log').forEach(el=>el.style.display='none')}
 $('nav').hidden=true;$('nav').style.display='none'
 interval=setInterval(()=>{let n=Math.floor((Date.now()-running.start)/1000);$('clock').textContent=String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0')},250)
}
function cancelTrial(){if(!confirm('放弃本次计时？保留为未完成记录。'))return;clearInterval(interval);running=null;load()}
async function finish(){
 try{const f=new FormData();f.set('tid',running.tid);await post('/api/stop/'+id,f)}catch(e){alert(e.message);return}
 clearInterval(interval)
 pop('计时已结束 · 记录评分',`<form><input type="hidden" name="tid" value="${running.tid}"><label>可用性评分（1–5）<input type="number" name="score" min="1" max="5" required></label><label>关键证据遗漏项数<input type="number" name="missed" min="0" max="999" required></label><label>前提核对率（0–100%）<input type="number" name="checked" min="0" max="100" required></label><button type="submit" class="primary wide">保存评测</button></form>`)
 bind('/api/trial/'+id,async()=>{running=null;await load()})
}
function render(){
 if(running){clearInterval(interval);sessionScreen();return}
 $('nav').hidden=false;$('nav').style.display=''
 $('nav').innerHTML=['病例工作台','评测中心','规则库','审计记录','颜色盲评','科研评测','舌象复核'].map((s,i)=>btn(s,'go('+i+')',i===tab?'on':'')).join('')+btn('证据溯源 ↗',"location.href='/static/attribution.html'",'')+btn('教师审定 ↗',"location.href='/static/teaching.html'",'')+btn('证据图谱 ↗',"location.href='/static/atlas.html'",'')+btn('执行图 ↗',"location.href='/static/flow.html?case="+id+"'",'')
 if(tab===6){coatPage();return}
 if(tab===5){researchPage();return}
 if(tab===4){blindPage();return}
 if(!tab){root.innerHTML=workspace();return}
 root.innerHTML=`<div class="between bar"><h1>${['','评测中心','教学规则库','审计记录'][tab]}</h1>${btn('导出无图快照','exportAll()')}</div>`
 if(tab===1){
 root.innerHTML+=metrics()
 $('trial').onsubmit=async e=>{e.preventDefault();let f=new FormData(e.target);id=Number(f.get('case'))
 try{const r=await post('/api/trial/'+id,f);running={tid:r.tid,mode:f.get('mode'),start:Date.now()};sessionScreen()}catch(err){alert(err.message)}}
 }else root.innerHTML+='<div class="panel pad">'+(tab===2?'<p>EDU-02 · 仅用于教学演示。规则比较两个人工方向标签，不判断症状的医学含义。教师复核不会自动改写规则。</p>'+rules.map(r=>`<div class="rule"><h2>${r[0]}　${r[1]}</h2><p>${r[2]}</p></div>`).join(''):historyRows(data.events))+'</div>'
}
function exportAll(){saveFile('明证-无图快照.json',JSON.stringify(data,null,2),'application/json')}

function flags(d){
 const fs=d.mentions.filter(m=>m.flags[0]!=='原文提及')
 let hints=[]
 if(fs.length)hints.push('有 '+fs.length+' 处语境需检查，点击问诊线索查看。')
 if(d.vision?.models&&!d.vision_review)hints.push('图像输出尚未人工核对。')
 if(d.vision_review?.choice==='有异议')hints.push('老师标记了图像分类分歧。')
 if(d.review&&d.vision&&!d.vision_review)hints.push('既往复核未确认此次图像分析。')
 return hints.length?'<div class="box log">'+hints.join('\n')+'</div>':''
}
function mentionLines(ms,selectable){
 return ms.map((m,i)=>`<button type="button" class="mention" onclick="${selectable?'useLine':'seeLine'}(${i})">
 <div class="between"><b>${m.category}　${esc(m.hit)}</b><small>#${m.start}–${m.end}</small></div>
 <div class="mut">${m.lexicon?'词表 · '+esc(m.lexicon.join(' / ')||'未命中'):esc(m.clause)}</div><span class="pill ${m.flags[0]==='原文提及'?'':'amber'}">${m.flags.join(' · ')}</span>　${selectable?'引用本句':'回到原文'} ↗</button>`).join('')||'<p>词表未命中，可手动选取引文。</p>'
}
let suggestions=[],sourceText=''
async function extractAll(llm=false){
 const input=$('raw'),text=input.value,f=new FormData();f.set('text',text)
 try{
 if(llm){f.set('mode','llm');$('tip').textContent='正在本机分析，首次载入约需半分钟…'}
 $('error').textContent=''
 const r=await post('/api/extract',f)
 if($('raw')!==input||input.value!==text)return
 suggestions=r.mentions;sourceText=text
 $('spanList').innerHTML=mentionLines(suggestions,true)
 $('tip').textContent=r.version+' · '+suggestions.length+' 处线索 · 点击卡片选取原句，需自行确认方向。'
 }catch(e){if($('raw')===input)$('tip').textContent=e.message}
}
function useLine(i){
 if(sourceText!==$('raw').value)return
 const m=suggestions[i];$('excerpt').value=m.clause;$('offset').value=m.offset;$('context').checked=false
 $('tip').textContent='已引用第 '+(i+1)+' 条所在句。请核对语境。'
}
function seeLine(i){
 const d=current(),m=d.mentions[i],s=[...d.text]
 pop('Q01 · 第 '+(m.start+1)+' 至 '+m.end+' 字',`<blockquote class="log">${esc(s.slice(0,m.start).join(''))}<mark>${esc(m.hit)}</mark>${esc(s.slice(m.end).join(''))}</blockquote><div class="box">${m.category} · ${m.flags.join(' / ')}</div>${btn('返回线索','allLines()')}`)
}
function allLines(){
 const d=current()
 pop('问诊线索 · '+d.extractor,'<p>本地词表与分句规则，只提示文字线索。否定范围、家属描述和时间均需人工核对。</p>'+mentionLines(d.mentions,false))
}
function mentionEntry(d){
 return (running?'':btn('本机模型分句 ↗','topicView()','wide action'))+btn('问诊线索　'+d.mentions.length+' 项 ↗','allLines()','wide')
}
async function sandbox(){
 const found=data.cases.find(c=>c.demo&&c.photo)
 if(found){choose(found.id);modelView();return}
 try{const r=await post('/api/sandbox',new FormData());await load(r.id);modelView()}catch(e){alert(e.message)}
}
function modelEntry(d){
 if(!d.photo)return '<span class="mut">上传并框选教学图后可分析颜色</span>'
 return btn(d.vision?'查看图像分析 ↗':'分析舌色与苔色 →','modelView()','wide action')
}
function outputs(v){
 if(!v)return ''
 if(v.warning)return '<div class="box warning">'+esc(v.warning)+'</div>'
 return Object.entries(v.models).map(([k,rows])=>`<div class="models"><b>${k==='tongue_color'?'舌色':'苔色'} · ${rows[0].label}</b>${rows.map(r=>`<div class="dist"><span>${r.label}</span><div><i style="width:${r.score*100}%"></i></div><small>${(100*r.score).toFixed(1)}%</small></div>`).join('')}</div>`).join('')
}
function modelView(){
 const d=current(),v=d.vision,r=d.vision_review
 pop('图像证据 · '+(v?.models?'分类结果':'本机推理'),`<div class="box">${v?.segment?esc(v.segment.method)+" · 已按分割区域分析":"原始选区 · 可预览自动分割"} · 仅供教学<br>分数是模型在各颜色类别上的相对输出，不表示医学准确率。非舌图也可能得到高分。</div>
 <div class="wrap"><div>${picture(d)}</div><div><small>观察项 T01</small><p class="log">${esc(d.obs||'未标注')}</p><p>原始选区　${d.roi.join(' · ')}</p><small>${v?'本次模型 '+v.version:data.vision?esc(data.color_version):'本机未安装模型或权重'}</small></div></div>
 ${v?.segment?`<div class="box">本次分割框　${v.roi.join(' · ')}　/　保留 ${(v.segment.fraction*100).toFixed(1)}%</div>`:''}
 ${running?'':btn('预览自动分割','tryMask(this)','wide action')+btn('重新画框','redraw()','wide')}
 <div id="maskSlot"></div><div id="manualArea">
 ${v?.models&&!running?btn(d.feature_review?'形态核对已记录 ↗':'舌形、齿痕、裂纹与苔厚薄 ↗','featureView()','wide primary'):''}
 ${outputs(v)}
 ${v?.gray_review?`<div id="grayHint" class="box ${v.gray_review.flag?'warning':''}">${v.gray_review.flag?'请重点复核灰黑苔':'未触发灰黑复核提示，仍需核对'} · ${esc(v.gray_review.version)}<br>灰黑分数 ${v.gray_review.score.toFixed(3)}　提示阈值 ${v.gray_review.threshold.toFixed(2)}。仅作提醒，不改变上方分类。</div>`:esc(v?.gray_error||'')}
 ${v?.priority_review?'<div class="box warning">苔色优先复核 · 首选分数低于 0.80，请对照原图与选区。所有结果均需人工核对。</div>':''}
 ${r?'<div class="box log">'+esc(r.who)+' · '+esc(r.choice)+'<br>'+esc(r.reason)+'</div>':''}
 ${v?.models&&!running?btn('记录人工核对','checkColor()','wide primary'):''}
 ${!running&&(!v||v.warning||v.segment)?`<form><input name="rev" type="hidden" value="${d.rev}"><label class="ack"><input required name="confirmed" type="checkbox" value="yes">已核对原始选区，仅使用虚构教学素材</label><button type="submit" class="primary wide">${v?.segment?"改用原始选区分析":"运行本地模型"}</button><p class="mut">首次加载可能需要数秒。图片不会上传到第三方。</p></form>`:''}</div>`)
 if(!running&&(!v||v.warning||v.segment)){
 bind('/api/vision/'+id,async r=>{await load(r.id);modelView()})
 modal.querySelector('form').addEventListener('submit',e=>e.target.querySelector('[type=submit]').textContent='正在运行…')
 }
}
function redraw(){
 const d=current()
 pop('重新画框',`<form><p>在图上拖动选择新的区域。提交后清空当前教师意见与图像核对，历史版本保留。</p>
 <canvas id="draw" hidden></canvas><input type="hidden" id="roi" name="roi"><input name="rev" type="hidden" value="${d.rev}">
 <label class="ack"><input required name="confirmed" type="checkbox" value="yes">已核对新选区，仅限虚构素材</label>
 <button type="submit" class="wide primary">按新选区分析</button>${btn('取消','modelView()','wide')}</form>`)
 setupCanvas('/api/photo/'+d.id)
 bind('/api/vision/'+d.id,async r=>{await load(r.id);modelView()})
}
function checkColor(){
 pop('核对图像分类',`${outputs(current().vision)}<form><input name="rev" type="hidden" value="${current().rev}"><label>教师代号<input name="who" maxlength="24" required></label><label>与图像观察是否一致<select name="choice" required><option value="">请选取</option><option>一致</option><option>有异议</option><option>无法判断</option></select></label><label>核对说明<textarea required maxlength="500" name="reason"></textarea></label><button type="submit" class="primary wide">保存核对意见</button></form>`)
 bind('/api/case/'+id+'/check',r=>load(r.id))
}
load().catch(e=>root.textContent='无法连接本地服务，请从启动器打开。')
