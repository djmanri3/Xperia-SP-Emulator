const assert=require('node:assert/strict')
const {test}=require('node:test')
const ts=require('typescript')
const source=require('node:fs').readFileSync('src/wheel.ts','utf8')
const wheelModule={}
require('node:vm').runInNewContext(ts.transpile(source,{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2022}),
 {exports:wheelModule,window:{setTimeout},clearTimeout})

function setup(rotated=false){
 const screen=new EventTarget()
 screen.getBoundingClientRect=()=>({left:10,top:20,width:rotated?640:360,height:rotated?360:640})
 const events=[]
 const socket={readyState:1,send:data=>events.push(JSON.parse(data))}
 const close=wheelModule.bindWheel(screen,rotated,()=>socket)
 function wheel(deltaY,options={}){
  const event=Object.assign(new Event('wheel',{cancelable:true}),{clientX:110,clientY:200,deltaY,deltaMode:0},options)
  screen.dispatchEvent(event)
  return event.defaultPrevented
 }
 return {screen,events,wheel,close,socket}
}

test('wheel burst drags under the cursor and releases after inactivity',async()=>{
 const {wheel,events,close}=setup()
 assert.ok(wheel(50))
 wheel(-1,{deltaMode:1})
 await new Promise(resolve=>setTimeout(resolve,150))
 assert.deepEqual(events.map(({phase,x,y})=>[phase,x,y]),[
  ['down',200,360],['move',200,325],['move',200,339],['move',200,340],['up',200,340]])
 close()
 assert.equal(wheel(50),false)
})

test('rotated screen stays in bounds and yields to a real pointer',()=>{
 const {screen,wheel,events,close}=setup(true)
 wheel(-1,{deltaMode:2,clientY:379})
 wheel(-1,{deltaMode:2,clientY:379})
 screen.dispatchEvent(new Event('pointerdown'))
 close()
 assert.deepEqual(events.map(e=>e.phase),['down','move','move','up','down','move','move','up'])
 assert.ok(events.every(e=>e.y===200 && e.x>0 && e.x<720))
 assert.equal(events[0].x-events[1].x,100)
})

test('ignores zoom, disconnected input and tiny movements',()=>{
 const {socket,wheel,events,close}=setup()
 assert.equal(wheel(100,{ctrlKey:true}),false)
 wheel(1)
 socket.readyState=3
 assert.equal(wheel(100),false)
 close()
 assert.deepEqual(events,[])
})

test('logical Android corners map to the centered physical viewport',()=>{
 const {physicalPoint}=wheelModule
 assert.deepEqual({...physicalPoint([1280,720],0,0)},{x:0,y:438})
 assert.deepEqual({...physicalPoint([1280,720],1,1)},{x:720,y:843})
 assert.deepEqual({...physicalPoint([640,1600],0,0)},{x:104,y:0})
 assert.deepEqual({...physicalPoint([1440,810],.5,.5)},{x:360,y:640})
})
