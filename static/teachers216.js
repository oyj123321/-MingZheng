const get=id=>document.getElementById(id)
const label={qwen:'Qwen3-VL-8B',sz:'ShizhenGPT-7B-VL',none:'暂无达标教师'}
const pct=x=>(100*x).toFixed(1)+'%'
function table(id,heads,values){
  const table=document.createElement('table')
  for(const row of [['模型',...heads],...['qwen','sz'].map(k=>[label[k],...values(k)])]){
    const line=table.insertRow()
    for(const cell of row) line.insertCell().textContent=cell
  }
  get(id).replaceChildren(table)
}
function draw(d){
  const p=d.pairs
  get('size').textContent=d.total+' 张图中，'+d.n+' 张有黄苔参考'
  table('matrix',['覆盖率','两类召回均值','漏报','误报','阳性弃权','阴性弃权'],k=>{
    const m=d.metrics[k]
    return [pct(m.coverage),pct(m.balanced),m.fn,m.fp,m.a1,m.a0]
  })
  get('pairs').textContent='都答对 '+p.both_right+' 张　·　都答错 '+p.both_wrong+' 张　·　仅 Qwen 答对 '+p.qwen_only+' 张　·　仅 ShizhenGPT 答对 '+p.sz_only+' 张　·　至少一方弃权 '+p.abstain+' 张'
  get('route').hidden=!d.replay
  if(d.replay)table('actions',['可判图','纠正','误改','净纠正'],k=>{
    const r=d.replay[k]
    return [r.used,r.fixed,r.broken,r.fixed-r.broken]
  })
}
fetch('teachers216.json').then(r=>r.json()).then(d=>{
  get('choice').textContent='验证集筛选结果 · '+label[d.selected]
  get('split').onchange=e=>draw(d[e.target.value])
  draw(d.val)
  get('report').hidden=false
}).catch(()=>{get('choice').textContent='评测汇总暂不可用'})
