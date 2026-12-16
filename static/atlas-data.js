/* Synthetic evidence checks only. Each tuple specifies a source, a capability and observed fields. */
const sources=['舌图选区','问诊原文','学生理由']
const tools=[
 [0,'图区定位',['选区坐标','原图版本']],
 [0,'质量复看',['清晰度记录','光照记录']],
 [0,'舌体观察',['舌体颜色记录','舌边形态记录']],
 [0,'舌苔观察',['苔色记录','覆盖范围记录']],
 [1,'原句定位',['原句跨度','原文版本']],
 [1,'语境核查',['否定标记','描述主体']],
 [1,'时间提取',['发生时间','当前状态']],
 [1,'主诉整理',['寒热自述','饮水自述']],
 [2,'引用检查',['学生引用','遗漏证据']],
 [2,'来源比对',['来源编号','重复记录']]
]
const checks=[
 ['舌图质量',[0,1,2,3],'图区与质量须可回查','原图已修改','重新选取清晰区域'],
 ['舌体描述',[0,4,5],'描述应绑定已确认图区','选区未确认','对照原图核对描述'],
 ['舌苔描述',[1,6,7],'苔色和范围应来自同版图像','图像版本不同','核对图像版本'],
 ['问诊语境',[8,9,10,11],'原句应明确主体和否定范围','引用无法定位','重选完整原句'],
 ['症状时序',[8,12,13],'区分既往与当前记录','时间不明','补问发生时间'],
 ['两路方向',[4,14,15],'图像观察及两项自述均已核对','方向冲突未解决','逐项复看两路依据'],
 ['学生引证',[8,16,17],'学生理由需保留原句与反证','原句被截断','补列原文与遗漏项'],
 ['来源独立性',[0,8,18,19],'同源提取只记一次','同源记录重复计入','合并同源记录']
]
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
