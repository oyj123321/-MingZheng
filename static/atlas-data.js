const {sources,tools,checks}=typeof module!=='undefined'?require('./ontology.json'):window.MZ_ONTOLOGY
const examples=[
 {title:'证据齐备',claim:'两路记录支持同一方向。',quote:'最近觉得热，喜欢喝凉水。',values:['选区甲 · 人工标为热向','觉得热 · 热向','喜欢喝凉水 · 热向'],marks:['甲','甲','甲']},
 {title:'缺项补核',claim:'两路信息已经完整。',quote:'最近觉得冷。',values:['选区乙 · 人工标为寒向','觉得冷 · 寒向','补录原句「喜欢喝热水」· 寒向'],marks:['乙','乙','乙'],missing:15},
 {title:'冲突转交',claim:'只根据舌图就能确定方向。',quote:'这几天怕冷，喜欢喝热水。',values:['选区丙 · 人工标为热向','怕冷 · 寒向','喜欢喝热水 · 寒向'],marks:['甲','乙','乙']}
]
// Direction labels come from the synthetic fixture, never inferred from symptoms.
function replay(c,step){
 const missing=c.missing!==undefined&&step===0
 const conflict=new Set(c.marks).size>1
 const result=missing?'缺项 · 暂停':conflict?(step?'已复看 · 转人工':'方向冲突'):'记录同向'
 const actions=missing?['补录饮水原句']:conflict?(step?['交教师复核']:['复看两路依据']):['核对来源']
 return {missing,conflict,result,actions}
}

if(typeof module!=='undefined')module.exports={sources,tools,checks,examples,replay}
