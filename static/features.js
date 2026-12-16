function featureOverlay(d,m){
 const [x,y,r,b]=d.vision.roi
 const line=m.outline
 const polygon=pts=>pts.map(pt=>pt.join(',')).join(' ')
 return `<div class="anatomy" style="aspect-ratio:${d.vision.box[2]-d.vision.box[0]}/${d.vision.box[3]-d.vision.box[1]}">
 <img alt="当前分析区域" src="/api/photo/${d.id}" style="width:${100000/(r-x)}%;height:${100000/(b-y)}%;left:${-100*x/(r-x)}%;top:${-100*y/(b-y)}%">
 <svg viewBox="0 0 1000 1000" preserveAspectRatio="none" aria-label="轮廓、侧缘凹陷与暗线候选">
 ${line?`<polygon fill="none" points="${polygon(line.border)}" stroke="#57ffe7" stroke-width="7"/>
 ${line.notches.map(([cx,cy])=>`<circle cx="${cx}" cy="${cy}" r="25" stroke="#412a0e" stroke-width="4" fill="#ffcf5d"/>`).join('')}`:''}
 ${m.paths.map(pts=>`<polygon fill="none" points="${polygon(pts)}" stroke="white" stroke-width="5"/>`).join('')}</svg></div>`
}
function featureView(){
 const d=current(),v=d.vision,m=v.morphology,f=d.feature_review,o=m?.outline
 const labels={shape:'舌形',notch:'齿痕',crack:'裂纹',thickness:'苔厚薄'}
 const choose=(k,values)=>`<label>${labels[k]}<select name="${k}" required><option value="">请核对</option>${[...values,'无法判断'].map(x=>`<option>${x}</option>`).join('')}</select></label>`
 const thickness=v.thickness?.[0]
 pop('形态与苔厚薄 · 教学复核',`
 <p>${esc(d.name)}　/　v${d.rev}　·　${v.segment?'自动分割区域':'人工选区'}</p>
 <div class="featGrid">
 <div>${m?featureOverlay(d,m):`<div class="box">${esc(v.morph_error||'请用新版重新分析图片。')}</div>`}
 ${m?`<label class="ack"><input type="checkbox" checked onchange="modal.querySelector('.anatomy svg').style.visibility=this.checked?'visible':'hidden'">叠加标记</label><p class="mut">青色轮廓　黄色侧缘凹陷　白色暗线</p>`:''}</div>
 <div class="featList">
 <div><small>舌形 · 宽高比</small><b>${o?o.shape+'　'+o.ratio.toFixed(2):'需先确认自动分割'}</b></div>
 <div><small>齿痕候选 · 侧缘凹陷</small><b>${o?o.notches.length+' 处待核对':'缺少完整轮廓'}</b></div>
 <div><small>裂纹候选 · 暗线区域</small><b>${m?m.paths.length+' 处待核对':'尚未计算'}</b>
 ${m?.crack?`<p class="mut" id="crackGroup">核对为「有」后可查看轻重分组。</p>`:''}</div>
 <div><small>苔厚薄 · 实验模型</small><b>${thickness?esc(thickness.label)+'　'+(100*thickness.score).toFixed(1)+'%':esc(v.thickness_error||'未配置厚薄模型')}</b></div>
 </div></div>
 <div class="box">轮廓和暗线仅提示核对位置，分割误差、阴影或反光可能造成误判。零处不能排除特征。上游仅标为薄或厚，尚未确认指舌苔还是舌体。分数未经验证，不能作医学判断。</div>
 ${f?`<div class="box log"><b>${esc(f.who)} · 上次核对</b><p>${Object.entries(f.values).map(([k,x])=>labels[k]+' '+esc(x)).join('　')}</p>${esc(f.reason)}</div>`:''}
 <form><input name="rev" type="hidden" value="${d.rev}">
 <div class="featGrid">${choose('shape',['偏宽','适中','偏长'])}${choose('notch',['有','无'])}${choose('crack',['有','无'])}${choose('thickness',['薄','厚'])}</div>
 <label>教师代号<input required name="who" maxlength="24"></label>
 <label>核对依据<textarea required name="reason" maxlength="500" rows="2"></textarea></label>
 <button type="submit" class="primary wide">保存形态核对</button></form>${btn('返回图像分析','modelView()','wide')}`)
 if(m?.crack){
  const input=modal.querySelector('[name=crack]')
  input.onchange=()=>{
   $('crackGroup').textContent=input.value==='有'?'DSCT 对照倾向'+m.crack+'，仅供教学。':'核对为「有」后可查看轻重分组。'
  }
 }
 bind('/api/case/'+d.id+'/features',async r=>{await load(r.id);modelView()})
}
