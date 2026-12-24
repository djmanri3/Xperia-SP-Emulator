// Chromium doesn't publish a MediaStream-backed player to system controls.
// Keep a looping, silent PCM WAV as the session clock only while WALKMAN
// plays. Guest audio always goes straight to the Web Audio destination.
function sessionClock(){
 const samples=8000*10
 const bytes=new Uint8Array(44+samples)
 const header=new DataView(bytes.buffer)
 const tag=(offset:number,text:string)=>bytes.set(new TextEncoder().encode(text),offset)
 tag(0,'RIFF')
 header.setUint32(4,36+samples,true)
 tag(8,'WAVEfmt ')
 header.setUint32(16,16,true)
 header.setUint16(20,1,true) // PCM
 header.setUint16(22,1,true) // mono
 header.setUint32(24,8000,true)
 header.setUint32(28,8000,true)
 header.setUint16(32,1,true)
 header.setUint16(34,8,true)
 tag(36,'data')
 header.setUint32(40,samples,true)
 bytes.fill(128,44) // unsigned 8-bit silence
 const clock=new Audio(URL.createObjectURL(new Blob([bytes],{type:'audio/wav'})))
 clock.loop=true
 return clock
}

export class WalkmanSession {
 private clock?:HTMLAudioElement
 private track=''
 private cover=''
 private playing=false
 private enabled=false
 private session=navigator.mediaSession

 update(track:string,playing:boolean,cover='',enabled=this.enabled){
  const ms=this.session
  if(!ms || (track===this.track && cover===this.cover && playing===this.playing && enabled===this.enabled))return
  this.cover=cover
  this.track=track
  this.playing=playing
  this.enabled=enabled
  if(!track || !enabled){
   if(this.clock){
    this.clock.pause()
    URL.revokeObjectURL(this.clock.src)
    this.clock.removeAttribute('src')
    this.clock.load()
    this.clock=undefined
   }
   ms.metadata=null
   ms.playbackState='none'
   return
  }
  const at=track.indexOf(' - ')
  if(typeof MediaMetadata!=='undefined')ms.metadata=new MediaMetadata({
   title:at>0?track.slice(at+3):track,artist:at>0?track.slice(0,at):'',album:'Walkman',
   artwork:cover?[{src:cover,type:'image/jpeg'}]:[]
  })
  ms.playbackState=playing?'playing':'paused'
  if(playing){
   this.clock??=sessionClock()
   this.resume()
  }else this.clock?.pause()
 }

 enable(on:boolean){this.update(this.track,this.playing,this.cover,on)}

 resume(){
  const clock=this.clock
  if(!clock?.paused || !this.playing)return
  clock.play().then(()=>{
   // The live stream has no seekable timeline.
   if(clock===this.clock)this.session.setPositionState?.({duration:Infinity,position:0})
  }).catch(()=>{}) // Retry on the next user gesture if autoplay was blocked.
 }
}
