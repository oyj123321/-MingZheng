function renderFollow(r){
 const root=$('#follow'), v=r.loop
 root.hidden=false;root.replaceChildren()
 const head=el('div','',root,'loopHead')
 el('b','优先核查　·　'+v.owner,head)
 el('small','追加 '+v.used+' / '+v.limit,head)
 if(r.edition!=='1.9'){
  el('p','历史记录保留当时的判断。点击「开始核查」生成 1.9 记录。',root)
  return
 }
 const focus=id=>{
  const item=r.items.find(i=>i.id===id)
  if(item)focusItem(item)
 }
 el('div',v.status,root,'loopTitle')
 const recent=v.events.filter(e=>e.op==='next').at(-1)
 const active=recent?.snapshot===v.snapshot
 const pick=active?recent.selection:v.actions[0]
 if(pick){
  const open=el('button',(active?'本步 · ':r.requested==='model'&&v.actions.length>1?'候选 · ':'建议 · ')+pick.title,root,'loopPick')
  open.onclick=()=>focus(pick.eid)
  el('p',pick.reason,root)
  if(active&&recent.output.context)el('blockquote',recent.output.context,root)
  if(active&&recent.output.box)el('p','原图像素框　'+recent.output.box.join(' / '),root)
 }
 const ask=v.events.filter(e=>e.op==='next'&&e.snapshot===v.snapshot&&e.output.question&&v.baseline.missing.includes(e.selection.field)).at(-1)
 if(ask&&!v.readonly){
  const reply=el('input','',root);reply.placeholder='只填虚构回答，留空不会自动回答';reply.maxLength=240
  reply.setAttribute('aria-label',ask.output.question)
  const save=el('button','保存回答并重新核查',root)
  save.onclick=()=>task(async()=>{
   if(!reply.value.trim())return tell('请先填写模拟回答')
   if(!confirm('将回答追加到问诊原文并创建新修订。旧版及其复核保留，新版需重新核对。'))return
   const next=await api('follow19/'+r.id+'/answer',{token:v.token,reply:reply.value})
   tell('回答已保存，正在核查新修订…')
   try{
    const run=await api('agent/'+next.cid,{rev:next.rev,mode:next.mode,goal:next.goal,confirm:'yes',...(next.rule?{review:next.rule}:{})})
    firstRun=String(run.id)
   }finally{await load(next.cid)}
  })
 }
 const controls=el('div','',root,'loopControls')
 function action(text,op){
  const b=el('button',text,controls,op==='next'?'primary':'')
  b.onclick=()=>task(async()=>{
   tell(op==='audit'?'8B 正在独立核对原始候选，首次加载需要一些时间…':'正在选择合法动作并回查来源…')
   const fresh=await api('follow19/'+r.id,{token:v.token,op})
   r.loop=fresh
   const e=fresh.events.at(-1)
   if(op==='next')selected=r.items.find(i=>i.id===e.selection.eid)
   draw()
   tell(op==='next'?e.selection.title+' → 返回 '+e.resume+' · '+labels[e.method]:'独立核查 · '+e.audit.status+'，原始候选和教师记录均已保留。')
  })
 }
 if(v.actions.length&&!ask)action('执行下一步 →','next')
 const audit=v.events.filter(e=>e.op==='audit').at(-1)?.audit
 if(v.configured&&!v.readonly&&audit?.status!=='已完成'){
  action('8B 独立核查 · 实验','audit')
  el('small','仅供研究，可能漏报或误报。核查不会更改采纳值。',root)
 }
 if(!v.configured&&!audit)el('small','未配置独立模型',root)
 if(audit){
  const issues=audit.rows.filter(i=>i.issue)
  el('p','独立核查 · '+audit.status+'　'+(audit.status==='已完成'?issues.length+' 条疑点 · 仅对照原始候选':'未作为核验结果'),root)
  if(audit.status==='已完成')for(const row of issues){
   const b=el('button',r.plan.labels[row.field]+' · '+row.issue+'　'+(row.source.quote||'原图选区')+' → '+(row.suggested||'无法确认'),root,'auditIssue')
   b.onclick=()=>{
    const item=r.items.find(i=>i.field===row.field&&i.start===row.source.start)||r.items.find(i=>i.field===row.field)
    focus(item.id)
    if(row.source.quote){
     const letters=Array.from(r.origin.text), node=$('#text')
     node.textContent=letters.slice(0,row.source.start).join('')
     el('mark',row.source.quote,node)
     node.append(letters.slice(row.source.end).join(''))
     $('#loc').textContent='独立核查引句 · 仅供回读，未替换右侧候选'
    }
   }
  }
 }
 const flags=v.quality.filter(i=>i.flags.length)
 const details=el('details','',root)
 el('summary','查看字段质量与补核记录（'+flags.length+' 项提示）',details)
 for(const q of v.quality){
  const b=el('button',q.id+' · '+r.plan.labels[q.field]+' · '+q.status+'　'+(q.flags.join('、')||'来源可定位'),details)
  b.onclick=()=>focus(q.id)
 }
 for(const e of v.events){
  el('p',when(e.stamp)+'　'+(e.op==='next'?e.owner+' → '+e.selection.title+' → '+e.resume+' · '+labels[e.method]:'独立核查 · '+e.audit.status)+' · '+e.ms+' ms'+(e.snapshot!==v.snapshot?' · 复核前':''),details)
 }
 el('small',v.calibration,root)
 const download=el('a','导出本轮记录 ↓',details)
 download.href='/api/follow19/'+r.id
 download.download='follow-'+r.id+'.json'
}
