const byId=id=>document.getElementById(id)
const labels={TonguePale:'舌色淡',TipSideRed:'舌尖边红',Spot:'点刺',Ecchymosis:'瘀斑',Crack:'裂纹',Toothmark:'齿痕',FurThick:'厚苔',FurYellow:'黄苔'}
let data
function show(){
  const split=byId('split').value,part=byId('part').value
  const rows=data.scores[split][part],m=rows.macro
  byId('metrics').innerHTML=[['图像数',rows.Crack.n],['宏 AUROC',m.auc.toFixed(4)],['宏 AP',m.ap.toFixed(4)],['宏平衡准确率',m.ba.toFixed(4)]].map(([k,v])=>`<div>${k}<b>${v}</b></div>`).join('')
  const csv=['实验数据须人工复核，不可用于诊疗','划分,范围,属性,阳性,阴性,AUROC,AP,敏感度,特异度,平衡准确率']
  document.querySelector('tbody').innerHTML=Object.entries(labels).map(([k,name])=>{
    const r=rows[k],scores=[r.auc,r.ap,r.sensitivity,r.specificity,r.ba]
    csv.push([split,part,name,r.positive,r.n-r.positive,...scores].join(','))
    return `<tr><td>${name}</td><td>${r.positive} / ${r.n-r.positive}</td>`+
      scores.map((v,i)=>`<td>${v.toFixed(3)}${i===0?'<i><span style="width:'+100*v+'%"></span></i>':''}</td>`).join('')+'</tr>'
  }).join('')
  byId('caution').textContent='本组厚苔阴性样本只有 '+(rows.FurThick.n-rows.FurThick.positive)+' 张，解读特异度时请注意样本不平衡。'
  byId('export').onclick=()=>{
    const a=document.createElement('a')
    a.href=URL.createObjectURL(new Blob(['\ufeff'+csv.join('\r\n')],{type:'text/csv;charset=utf-8'}))
    a.download='DX10-'+split+'-'+part+'.csv'
    a.click()
    setTimeout(()=>URL.revokeObjectURL(a.href),2000)
  }
}
async function load(){
  try{
    data=await (await fetch('/api/dx213')).json()
    if(!data.ready)throw Error()
    show()
    byId('report').hidden=false
    byId('status').textContent='原有基线已接入　·　'+(data.archive_verified?'原图包已核验':'服务器原图包待核验')
    byId('split').onchange=byId('part').onchange=show
  }catch{byId('status').textContent='暂无可核验的本地基线摘要'}
}
load()
