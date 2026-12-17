const get=s=>document.querySelector(s)
function append(parent,tag,text){
 const node=document.createElement(tag);node.textContent=text;parent.append(node);return node
}
const fields={E15:'寒热自述',E16:'饮水自述'}
function render({report,keys,inputs,geometry}){
 const {A,B,D}=report.totals
 get('#lead').textContent=A.n+' 条虚构问诊中，固定词表有 '+A.wrong_cases+' 条需要修改，27B 有 '+B.wrong_cases+' 条。8B 检出 '+D.detected[0]+' 个错误字段。这里按开发者预设值计分，仅用于工程对照。'
 const label=['固定词表','27B 抽取','加动态排序','加独立 8B 核查']
 for(const [i,k] of Array.from('ABCD').entries()){
  const s=report.totals[k],tr=append(get('tbody'),'tr','')
  const name=append(tr,'td',k+'　'+label[i])
  const bar=append(name,'div','');bar.className='bar'
  for(const num of [s.miss,s.extra])append(bar,'i','').style.width=(100*num/(A.miss+A.extra))+'%'
  for(const x of [s.wrong_cases+' / '+s.n,s.miss,s.extra,s.first_hit.join(' / '),s.calls,(s.ms/1000).toFixed(2)+' s'])append(tr,'td',x)
 }
 get('#warning').textContent='独立核查检出 '+D.detected.join(' / ')+' 个错误字段，在正确字段中提示 '+D.false_alarms.join(' / ')+' 个疑点。字段值正确时，部分引句仍可能有误。独立核查默认关闭。'
 function rows(){
  const dest=get('#rows');dest.replaceChildren()
  for(const r of report.rows){
   const gold=keys[r.id], main=r.main.values
   const errors=Object.keys(fields).filter(f=>main[f].join('、')!==(gold[f]||''))
   const alerts=r.audit.rows.filter(a=>a.issue)
   if((get('#filter').value==='main'&&!errors.length)||(get('#filter').value==='audit'&&!alerts.length))continue
   const item=append(dest,'details','')
   item.open=get('#filter').value==='main'
   append(item,'summary',r.id+'　'+inputs.find(x=>x.id===r.id).text)
   for(const f of Object.keys(fields)){
    append(item,'p',fields[f]+'　参考 '+(gold[f]||'无')+'　/　词表 '+(r.fixed.values[f].join('、')||'无')+'　/　27B '+(main[f].join('、')||'无'))
   }
   append(item,'p','优先核对 '+fields[r.rank.field]+'　·　8B '+(alerts.map(a=>'「'+a.source.quote+'」'+fields[a.field]+' '+a.issue).join('，')||'未提示疑点'))
  }
 }
 get('#filter').onchange=rows;rows()
 get('#g').textContent='已记录 '+geometry.length+' 组工程对照，覆盖前提齐全、缺项、冲突与来源失效。使用同一张几何图的不同选区和预设复核值，仅测路由与转交。'
}
fetch('/api/lab19').then(res=>{if(!res.ok)throw Error();return res.json()}).then(render).catch(()=>get('#lead').textContent='无法核对评测记录，请检查版本。')
