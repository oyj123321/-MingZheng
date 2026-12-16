// Offline release audit. No external services or model weights required.
const assert=require('assert').strict
const {sources,tools,checks,examples,replay}=require('./static/atlas-data.js')
assert.equal(checks.length,10)
assert.equal(new Set(checks.map(x=>x[0])).size,checks.length)
const fields=tools.flatMap(([source,cap,labels])=>{
 assert(sources[source]&&cap&&labels.length===2)
 return labels
})
assert.equal(new Set(fields).size,20)
const used=new Set()
for(const [name,inputs,requires,excludes,action] of checks){
 assert(name&&requires&&excludes&&action)
 assert.equal(inputs.length,new Set(inputs).size)
 for(const id of inputs){assert(fields[id]);used.add(id)}
}
assert.equal(used.size,fields.length)
const runs=examples.map(c=>[replay(c,0),replay(c,1)])
assert.equal(runs[0][0].result,'记录同向')
assert.equal(runs[1][0].missing,true)
assert.equal(runs[1][1].missing,false)
assert.equal(runs[1][1].result,'记录同向')
assert.equal(runs[2][0].conflict,true)
assert.equal(runs[2][1].result,'已复看 · 转人工')
console.log(JSON.stringify({mode:'synthetic',assessments:checks.length,fields:fields.length,runs},null,2))
