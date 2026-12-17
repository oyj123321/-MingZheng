const el = id => document.getElementById(id)
const pct = n => n == null ? '—' : (100*n).toFixed(1)+'%'
const pp = n => (n>0?'+':'')+(100*n).toFixed(2)
const names = {dx10:'DX10',coat02:'Coat-02',resnet:'苔色 ResNet',raw_dx10:'原图 · DX10',raw_coat02:'原图 · Coat-02',
  paired_coat02:'Coat-02',majority:'三小模型多数票',teacher:'视觉大模型',guided:'大模型协作',Crack:'裂纹',Toothmark:'齿痕'}
const groups = {base:['dx10','coat02','resnet','raw_dx10','raw_coat02'],paired:['paired_coat02','majority','teacher','guided'],shape:['Crack','Toothmark']}
let report, selected
function show(key) {
  selected = key
  const {scores,count:c,delta:d} = report[key]
  for (const b of document.querySelectorAll('[data-key]')) b.setAttribute('aria-pressed',String(key===b.dataset.key))
  el('metrics').innerHTML = [['留出图',c.total],['选区通过',pct(c.roi/c.total)],['黄苔有参考',c.eligible],['协作覆盖',pct(scores.guided.n/c.eligible)]].map(([label,n])=>'<div>'+label+'<b>'+n+'</b></div>').join('')
  el('note').textContent = key==='tmc'?'跨库探索 · 黄苔框对照明确的白苔或黑苔框。混合黄苔和缺少苔色标注的图不计分。':'库内留出 · DX10 在该库开发集上训练过。此处使用原图和 TOM-S 选区，与发布方分割图基线分开报告。'
  for (const [target,keys] of Object.entries(groups)) {
    const paired = target==='paired'
    el(target).innerHTML = '<table><thead><tr><th>项目</th><th>图数</th><th>阳性</th><th>'+(paired?'准确率':'AUROC')+'</th><th>平衡准确率</th></tr></thead><tbody>'+keys.map(k=>{
      const s=scores[k], v=paired?s.correct/s.n:s.auc
      return '<tr><td>'+names[k]+'</td><td>'+s.n+'</td><td>'+s.positive+'</td><td>'+(paired?pct(v):v?.toFixed(4)??'—')+'<i><span style="width:'+pct(v??0)+'"></span></i></td><td>'+pct(s.ba)+'</td></tr>'
    }).join('')+'</tbody></table>'
  }
  el('flow').innerHTML = [['意见一致',c.agree],['分歧调第三票',c.verify],['大模型弃权',c.abstain],['缺少选区',c.missing]].map(([k,n])=>'<div class="box">'+k+'<b>'+n+'</b></div>').join('')
  el('delta').textContent = '与三小模型多数票相比，纠正 '+d.improved+' 张，误改 '+d.worse+' 张。准确率变化 '+pp(d.change)+' 个百分点（95% 区间 '+pp(d.low)+' 至 '+pp(d.high)+'）。'
}
el('export').onclick = () => {
  const lines = ['cohort,task,model,n,positive,correct,auc,balanced_accuracy']
  for (const [g,list] of Object.entries(groups)) for (const k of list) {
    const s=report[selected].scores[k]
    lines.push([selected,g,k,s.n,s.positive,s.correct,s.auc,s.ba].join(','))
  }
  const a=document.createElement('a')
  a.href=URL.createObjectURL(new Blob([lines.join('\n')],{type:'text/csv'}))
  a.download=selected+'-215.csv'
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
fetch('/api/dual215').then(r=>r.json()).then(data=>{
  if (!data.ready) throw Error()
  report=data
  const c=data.clean
  el('clean').textContent='TMC 共 '+c.raw+' 条，按内容有 '+c.unique+' 张不同图。'+c.cross_split+' 组跨分区重复，'+c.conflicting_groups+' 组重复图标注不同。共隔离 '+c.excluded+' 条，保留训练 '+c.train+'、验证 '+c.val+'、测试 '+c.test+' 张。TongueDx2 严格测试 '+c.dx_test+' 张。两库已标注图完全重复 '+c.cross_db+' 组。'
  for (const b of document.querySelectorAll('[data-key]')) b.onclick=()=>show(b.dataset.key)
  show('tmc')
  el('notice').textContent='实验结果可能有误，须人工复核，不能用于临床诊断。'
  el('report').hidden=false
}).catch(()=>{el('notice').textContent='评测汇总不可用，请检查版本和配对计数。'})
