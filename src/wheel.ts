// Android receives one continuous drag per burst of wheel events.
export function bindWheel(screen:HTMLElement, rotated:boolean, available:()=>WebSocket|null){
 const height=rotated?720:1280
 let socket:WebSocket|null=null
 let across=0, position=0, pending=0, timer=0
 function send(phase:'down'|'move'|'up'){
  if(socket?.readyState!==1)return
  const x=Math.round(rotated?720-position:across)
  const y=Math.round(rotated?across:position)
  socket.send(JSON.stringify({slot:0,x,y,phase}))
 }
 function release(){
  // Android estimates fling speed from moves, ignoring the pause before UP.
  // Change one pixel so Linux forwards a final, nearly stationary sample.
  if(socket){
   position+=1
   send('move')
   send('up')
  }
  socket=null
 }
 function finish(){
  clearTimeout(timer)
  release()
  pending=0
 }
 function wheel(e:WheelEvent){
  if(e.ctrlKey||e.metaKey||!e.deltaY)return
  const next=available()
  if(next?.readyState!==1)return
  e.preventDefault()
  if(socket && socket!==next)finish()
  const rect=screen.getBoundingClientRect()
  const unit=e.deltaMode===1?40:e.deltaMode===2?height:height/rect.height
  pending+=e.deltaY*unit
  clearTimeout(timer)
  timer=window.setTimeout(finish,110)
  // A tiny trackpad movement must never turn into a tap.
  if(!socket && Math.abs(pending)<36)return
  let distance=Math.sign(pending)*Math.min(Math.abs(pending)*0.35,100)
  pending=0
  if(socket && (position-distance<32 || position-distance>height-32)){
   release()
  }
  if(!socket){
   // Cross Android’s touch slop even on a single small wheel tick.
   distance=Math.sign(distance)*Math.max(32,Math.abs(distance))
   socket=next
   across=(e.clientX-rect.left)/rect.width*(rotated?1280:720)
   const start=(e.clientY-rect.top)/rect.height*height
   position=Math.max(32,32+distance,Math.min(start,height-32,height-32+distance))
   send('down')
  }
  position-=distance
  send('move')
 }
 screen.addEventListener('wheel',wheel,{passive:false})
 screen.addEventListener('pointerdown',finish,true)
 return ()=>{
  finish()
  screen.removeEventListener('wheel',wheel)
  screen.removeEventListener('pointerdown',finish,true)
 }
}
