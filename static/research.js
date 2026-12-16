let report, reportTab='segmentation', reportMode='pred'
const titles={segmentation:'舌体分割',coating:'苔色分类',crack:'裂纹轻重',stability:'选区敏感性',text:'问诊话题',synthetic:'虚构对照',live:'本机盲评'}
const pct=x=>x==null?'—':(x*100).toFixed(1)+'%'
const dec=x=>x==null?'—':x.toFixed(3)
const cards=items=>'<div class="rStats">'+items.map(([title,value,sub])=>`<div><span>${title}</span><strong>${value}</strong><small>${sub}</small></div>`).join('')+'</div>'
function rBars(series){
 return series.map(([label,value,total])=>`<div class="rBar"><span>${esc(label)}</span><div><i style="width:${total?100*value/total:0}%"></i></div><b>${value}</b></div>`).join('')
}
function rTable(head,rows,cls=''){
 return `<div class="scrollR"><table class="${cls}"><thead><tr>${head.map(x=>'<th>'+esc(x)+'</th>').join('')}</tr></thead><tbody>${rows.map(r=>'<tr>'+r.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')}</tbody></table></div>`
}
function matrixView(m){
 if(!m.n)return '<p>暂无已完成的留出样本。</p>'
 const rows=m.cells.map((row,i)=>`<tr><th>${esc(m.labels[i])}</th>${row.map((v,j)=>{
   const p=v/(m.metrics[i].support||1)
   return `<td style="background:rgba(${i===j?'30,130,111':'205,109,56'},${v ? .12+.48*p : 0})" title="${esc(m.labels[i])} → ${esc(m.columns[j])}　${v} 项">${v||'·'}</td>`
 }).join('')}</tr>`).join('')
 return `<div class="rGrid"><section><h3>混淆矩阵</h3><p>行是参考标签，列是预测。颜色深浅按行内占比计算。</p><div class="scrollR"><table class="heat"><thead><tr><th>参考 ↓</th>${m.columns.map(x=>'<th>'+esc(x)+'</th>').join('')}</tr></thead><tbody>${rows}</tbody></table></div></section>
 <section><h3>分类明细</h3><p>宏平均只包含有参考样本的类别。分母为零时显示横线。</p>
 ${rTable(['类别','样本','精确率','召回率','F1'],m.metrics.filter(x=>x.support||x.predicted).map(x=>[x.label,x.support,pct(x.precision),pct(x.recall),dec(x.f1)]))}</section></div>`
}
function comparison(s,seg){
 if(!s.baseline)return ''
 const b=s.baseline
 const points=(x,y)=>{const v=(x-y)*100;return (v>=0?'+':'')+v.toFixed(1)+' 个百分点'}
 const rows=seg?[
  ['检出率 · IoU ≥ 0.5',pct(b.detected/b.n),pct(s.detected/s.n),points(s.detected/s.n,b.detected/b.n)],
  ['有输出的图片',b.accepted,s.accepted,'+'+(s.accepted-b.accepted)+' 张'],
  ['全量 Dice',dec(b.dice),dec(s.dice),dec(s.dice-b.dice)],
  ['全量 IoU',dec(b.iou),dec(s.iou),dec(s.iou-b.iou)]
 ]:[
  ['分类准确率',pct(b.accuracy),pct(s.accuracy),points(s.accuracy,b.accuracy)],
  ['宏平均 F1',dec(b.macro),dec(s.macro),dec(s.macro-b.macro)],
  ...s.metrics.map((m,i)=>[m.label+' · 召回率',pct(b.metrics[i].recall),pct(m.recall),points(m.recall,b.metrics[i].recall)])
 ]
 return `<section class="beforeAfter"><h3>同一测试集 · 逐图对比${seg?"（v0.6 复测）":""}</h3>${rTable(['指标',...(s.versions||['v0.5','v0.6']),'变化'],rows)}
 <p>${seg?'检出要求预测轮廓与参考轮廓的交并比至少为 0.5。':'按单目标图片比较苔色首选标签。'}新增达标 ${s.gained} 张，原达标而后者未达标 ${s.lost} 张。</p></section>`
}
function drawRun(key,r,mode){
 const s=r.summary
 if(key==='coating'&&s.gray_review){
  const g=s.gray_review,m=s.metrics[2],fine=s.fine
  const versions=[['默认 Coat-02',s.baseline],['候选 Coat-05',s.coat05],['辅助 Coat-06',s]]
  return cards([['灰黑召回率',pct(m.recall),s.cells[2][2]+' / '+m.support+' · Coat-06'],['灰黑精确率',pct(m.precision),s.cells[2][2]+' / '+m.predicted+' · Coat-06'],['灰黑 F1',dec(m.f1),'精确率与召回率的调和平均'],['三类准确率',pct(s.accuracy),s.correct+' / '+s.n+' · Coat-06']])+
  `<section class="candidates beforeAfter"><h3>同一批 ${s.n} 张整图 · 直接分类</h3>
  ${rTable(['模型','灰黑命中','误报','召回率','精确率','灰黑 F1','总体准确率'],versions.map(([name,v])=>[name,v.cells[2][2],v.metrics[2].predicted-v.cells[2][2],pct(v.metrics[2].recall),pct(v.metrics[2].precision),dec(v.metrics[2].f1),pct(v.accuracy)]))}
  <p>工作台保留 Coat-02。下表展示 Coat-06，原灰标签命中 ${fine['灰'].hits}/${fine['灰'].n}，黑标签命中 ${fine['黑'].hits}/${fine['黑'].n}。两者均按合并后的灰黑类计分。</p></section>
  <section><h3>灰黑复核提示 · 单独统计</h3>
  <p>阈值 ${g.threshold.toFixed(2)}，触发 ${g.count}/${s.n} 张，涵盖 ${g.hits}/${m.support} 张灰黑图（${pct(g.hits/m.support)}）。其中 ${g.count-g.hits} 张为其他颜色，漏提示 ${m.support-g.hits} 张。提示不计为判对。</p></section>
  <div class="box">测试目录 ${s.total} 张，排除 ${s.skipped.unmapped} 张无法映射和 ${s.skipped.multiple} 张多标注图。使用原始公开标签，未用教师复核改写测试答案。此测试集已多轮使用，仍需外部验证。</div>`+matrixView(s)
 }
 if(key==='crack'){
  return cards([['去重后图像',s.n,'已去除 '+s.duplicate+' 个重复项'],['折外正确',s.correct,'分层五折交叉验证'],['轻重分类准确率',pct(s.accuracy),'仅限已有裂纹的图像'],['宏平均 F1',dec(s.macro),'两组等权']])+
   `<div class="box">本组仅包含已有裂纹的样本。每张图用未见过它的模型预测一次，参考为 DSCT 轻重标签。此处不衡量有无裂纹、暗线定位或齿痕识别。工作台使用全量拟合的模型，未做外部验证。</div>`+matrixView(s)
 }
 if(key==='segmentation'){
  const groups=[0,0,0,0,0]
  r.rows.filter(x=>!x.error).forEach(x=>groups[Math.min(4,Math.floor(5*x.dice))]++)
  return cards([s.detected==null?['测试图',s.n,'按文件逐图平均']:['检出率',pct(s.detected/s.n),s.detected+' / '+s.n+'　IoU ≥ 0.5'],['通过筛选',s.accepted+' / '+s.n,pct(s.accepted/s.n)+' 有输出'],['全量 Dice',dec(s.dice),'拒绝计零'],['全量 IoU',dec(s.iou),'拒绝计零']])+comparison(s,true)+
  `<div class="rGrid"><section><h3>逐图 Dice 分布</h3><p>通过筛选的图片分为五档，拒绝单列。</p>
   ${rBars(['0 – 0.2','0.2 – 0.4','0.4 – 0.6','0.6 – 0.8','0.8 – 1'].map((x,i)=>[x,groups[i],s.n]).concat([['拒绝输出',s.n-s.accepted,s.n]]))}</section>
   <section><h3>筛选与定位</h3>${Object.keys(s.errors).length?rTable(['筛选条件','张数'],Object.entries(s.errors)):'<p>所有图片均有分割输出。'+(s.detected!=null?'其中 '+(s.n-s.detected)+' 张未达到检出标准。':'')+'</p>'}
   <div class="box">仅通过样本的平均 Dice 为 <b>${dec(s.accepted_dice)}</b>。全量中位数为 ${dec(s.median)}。检出率仅衡量有目标图片上的定位表现，不能反映无目标图片的误报率。</div>
   <p>${s.unique} 个不同图像文件。按公开测试目录配对，参考轮廓灰度阈值为 128。</p></section></div>`
 }
 if(key==='stability'){
  const field=k=>s.paired?pct(s.tasks[k]/s.paired):'—'
  return cards([['配对完成',s.paired+' / '+s.n,'仅统计两次均有输出'],['舌色一致',field('tongue_color'),'两种选区'],['苔色一致',field('tongue_coat_color'),'两种选区']])+
   `<section><h3>同一图像，分别使用公开轮廓和模型选区</h3><p>两次都把轮廓外置黑，比较得分最高的类别是否变化。此数据集没有颜色参考标签，无法得知哪个选区更准。</p>
   ${rTable(['任务','相同','改变','一致比例'],['tongue_color','tongue_coat_color'].map((k,i)=>[i?'苔色':'舌色',s.tasks[k],s.paired-s.tasks[k],field(k)]))}</section>`
 }
 const coat=key==='coating', m=coat?s:s[mode]
 const archived=['text','synthetic'].includes(key)&&r.model==='Qwen2.5-0.5B · 01 / SPAN-01'
 const trials=coat&&s.experiments?Object.entries(s.experiments):[]
 const detail=trials.length?`<section class="candidates"><h3>苔色候选对照 · 同一批 ${s.n} 张</h3>${rTable(['版本','正确','准确率','宏平均 F1'],[['默认 Coat-02',s],...trials].map(([name,t])=>[name,t.correct,pct(t.accuracy),dec(t.macro)]))}
 <p>候选仅用于对照。默认模型首选分数低于 ${s.threshold.toFixed(2)} 或未输出的 ${s.priority} 张优先复核，其中 ${s.priority_errors} 张判错。总准确率包含全部样本。</p></section>`:''
 const note=coat?`原始 ${s.total} 张。排除 ${s.skipped.unmapped} 张无法映射和 ${s.skipped.multiple} 张多标注图。映射白、黄，合并灰和黑。以检测标签近似整图标签，${s.rejected} 张未输出计为错误。若全部预测为白色，准确率为 ${pct(s.metrics[0].support/s.n)}。`:
   key==='text'?`从 ${s.records} 条公开记录中选出 ${s.selected_records} 条，${s.invalid} 条参考格式无法解析。只对原文里能逐字找到且规则可归为单一话题的症状短语测试。映射由项目自定，未评估整段问诊抽取。`:
   '每类 5 条自编短句，包含其他话题。仅用作功能对照。'
 return cards([['评测项',m.n,s.unique+' 个不同输入'],['正确',m.correct,'未定按错误计'],['准确率',pct(m.accuracy),'逐项统计'],['宏平均 F1',dec(m.macro),'各类别等权']])+
 (coat?comparison(m,false)+detail:'')+`<div class="box">${archived?'v0.5 历史结果（FP32） · 未复测本版 Windows 问诊。 ':''}${note}</div>`+
 (coat?'':`<div class="rSwitch">${['pred','rule'].map((k,i)=>btn((i?'词表单一命中':'本机 Qwen')+'　'+pct(s[k].accuracy),"renderResearch('"+key+"','"+k+"')",mode===k?'primary':'')).join('')}</div>`)+matrixView(m)
}
function localResults(live){
 return `<section><h3>前两位教师的一致性</h3><p>按教师组合分别计算，第三票不参与。每项剔除无法判断的配对，分母为零时不显示 κ。</p>${live.pairs.length?rTable(['组合','任务','有效 / 双评','一致率','Cohen κ'],live.pairs.flatMap(x=>x.tasks.map((m,i)=>[x.pair,i?'苔色':'舌色',m.n+' / '+x.n,pct(m.rate),dec(m.kappa)]))):'<p class="box">还没有双人标注。请在颜色盲评中添加独立样本。</p>'}
 ${btn('前往颜色盲评','go(4)','action')}</section>
 ${Object.entries(live.results).map(([k,m])=>`<section><h3>留出组 · ${k==='tongue_color'?'舌色':'苔色'}　${m.n} / ${live.total}　准确率 ${pct(m.accuracy)}　宏平均 F1 ${dec(m.macro)}</h3>${matrixView(m)}</section>`).join('')}`
}
function renderResearch(key,mode='pred'){
 reportTab=key;reportMode=mode
 const r=report.runs[key]
 const src=r?`<footer><b>${esc(r.source)}</b>　${r.reference&&r.reference.startsWith('https://doi.org/')?'<a target="_blank" rel="noopener" href="'+esc(r.reference)+'">数据来源 ↗</a>':''}
 <p>${esc(r.model)}　·　${esc(r.created)}　·　数据 SHA-256　${esc(r.sha256.slice(0,12))}…</p></footer>`:''
 const body=key==='live'?localResults(report.live):r?drawRun(key,r,mode):'<p class="box">本机还没有此项报告。请按 RESEARCH.md 准备数据和离线运行结果。</p>'
 $('research').innerHTML=`<div class="between bar"><div><div class="activecase">MINGZHENG　/　09　·　探索性分析</div><h1>科研评测</h1></div>
 <div class="rSwitch">${btn('导出全部 JSON','reportJSON()')}${r?btn('逐项 CSV ↓','reportCSV()','action'):''}${btn('打印全部报告','printResearch()','primary')}</div></div>
 <div class="rTabs">${Object.entries(titles).map(([k,name])=>btn(name,"renderResearch('"+k+"')",k===key?'selected':'')).join('')}</div>
 <div class="rPrint"><h2>明证 0.9　/　${titles[key]}</h2></div>
 ${report.errors.length?'<div class="box">部分结果文件不可读，请重新运行。</div>':''}${body}${src}
 <p class="mut">公开数据与虚构样本分开统计。不同样本是否来自同一对象尚未核实，结果仅供研究讨论，未经临床验证。</p>`
}
async function researchPage(){
 const host=document.createElement('div')
 host.id='research'
 root.replaceChildren(host)
 try{
  const r=await fetch('/api/research')
  if(!r.ok)throw Error()
  const payload=await r.json()
  if(!host.isConnected)return
  report=payload
  renderResearch(reportTab,reportMode)
 }catch(e){host.textContent='读取报告失败，请检查本机报告文件。'}
}
function reportJSON(){saveFile('明证-科研评测.json',JSON.stringify(report,null,2),'application/json')}
function reportCSV(){
 const r=report.runs[reportTab],rows=r.rows
 const keys=[...new Set(rows.flatMap(x=>Object.keys(x)))]
 const cell=x=>'"'+String(x??'').replace(/^\s*[=+@-]/,"'$&").replaceAll('"','""')+'"'
 saveFile('明证-'+titles[reportTab]+'.csv','\ufeff'+[keys,...rows.map(x=>keys.map(k=>x[k]))].map(row=>row.map(cell).join(',')).join('\r\n'),'text/csv;charset=utf-8')
}

function printResearch(){
 const host=$('research'),previous=[reportTab,reportMode],pages=[]
 for(const k of Object.keys(titles)){
  if(k!=='live'&&!report.runs[k])continue
  renderResearch(k)
  const page=document.createElement('article')
  page.innerHTML=host.innerHTML
  if(k==='text'||k==='synthetic'){
   const m=report.runs[k].summary
   page.querySelector('.rGrid').before(Object.assign(document.createElement('p'),{
    textContent:'Qwen 准确率 '+pct(m.pred.accuracy)+'　/　词表单一命中 '+pct(m.rule.accuracy)+'　·　下表为 Qwen 结果'
   }))
  }
  pages.push(page)
 }
 host.replaceChildren(...pages)
 window.addEventListener('afterprint',()=>renderResearch(...previous),{once:true})
 window.print()
}
