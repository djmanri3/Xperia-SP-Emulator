const assert=require('node:assert/strict')
let Player
global.AudioWorkletProcessor=class {port={postMessage(){}}}
global.registerProcessor=(_,processor)=>{Player=processor}
require('../src/pcm-worklet.js')
function packet(id){
  const block=new ArrayBuffer(4100)
  new Uint16Array(block).set([id,4096])
  return block
}
const p=new Player()
let arrival=0
const out=[[new Float32Array(128),new Float32Array(128)]]
for(let t=0;t<44100*45;t+=128){
  if(t%44100<39000 || t%44100>42600){
    while(t>=arrival){
      p.port.onmessage({data:packet(1)})
      if(t%88200<22050)p.port.onmessage({data:packet(2)})
      arrival+=1024
    }
  }
  p.process([],out)
}
assert.equal(p.gaps,0)
const main=p.lanes.get(1)
assert.ok(main.write-main.pos<44100*.35)
assert.ok(main.pos>44100*44.6)
const short=new Player()
short.port.onmessage({data:packet(1)})
for(let t=0;t<100;t++)short.process([],out)
assert.equal(short.lanes.get(1).pos,1024)
console.log('Fixed-rate PCM and concurrent streams OK')
