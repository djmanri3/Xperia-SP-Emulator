import {AlbumArt} from './artwork'
import {WalkmanSession} from './media'
import {pcmFallback,type PcmReport} from './pcm-fallback'
export const ws=(path:string)=>new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+path)
export async function request(url:string,body?:any){
 const r=await fetch(url,body===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-SP':'1'},body:JSON.stringify(body)})
 if(!r.ok)throw Error((await r.text()).slice(0,200))
 return r.json()
}
export class Stream {
 pc?:RTCPeerConnection
 frame?:WebSocket
 pcm?:WebSocket
 audio?:AudioContext
 bufferMs=0
 gaps=0
 speed=1
 count=0
 peak=0
 timer=0
 timeout=0
 stopped=false
 enabled=false
 media=new WalkmanSession()
 artwork=new AlbumArt()
 private fitted=false
 private wake=()=>{
   if(this.audio?.state==='suspended')this.audio.resume().catch(()=>{})
   this.media.resume()
 }
 constructor(public video:HTMLVideoElement,public canvas:HTMLCanvasElement,public report:(mode:string,fps:number,peak:number)=>void){
   this.timer=window.setInterval(()=>{
    this.report(this.frame?'WebSocket':this.pc?.connectionState==='connected'?'WebRTC':'Conectando',this.count,this.peak)
    this.count=this.peak=0
   },1000)
   // Show the current screen even if WebRTC is still negotiating or idle.
   this.connectFrames()
   this.startVideo()
 }
 private startVideo(){
   this.timeout=window.setTimeout(()=>this.fallback(),5000)
   const pending=this.rtc()
   const pc=this.pc
   pending.catch(()=>{if(this.pc===pc)this.fallback()})
 }
 // Fitted screens use the original JPEG, avoiding a second lossy video encode.
 setFitted(fit:boolean){
   this.fitted=fit
   if(fit)this.fallback()
   else if(!this.pc&&!this.stopped)this.startVideo()
 }
 async rtc(){
   const pc=this.pc=new RTCPeerConnection({iceServers:[],bundlePolicy:'max-bundle'})
   const media=new MediaStream()
   this.video.srcObject=media
   this.video.muted=true
   pc.ontrack=ev=>{
    media.addTrack(ev.track)
    this.video.play().catch(()=>{})
   }
   pc.addTransceiver('video',{direction:'recvonly'})
   pc.onconnectionstatechange=()=>{if(this.pc===pc&&['failed','disconnected'].includes(pc.connectionState))this.fallback()}
   await pc.setLocalDescription(await pc.createOffer())
   if(pc.iceGatheringState!=='complete')await new Promise<void>(ok=>{
     pc.onicegatheringstatechange=()=>{if(pc.iceGatheringState==='complete')ok()}
     setTimeout(ok,800)
   })
   if(this.stopped||this.pc!==pc)return
   const reply=await request('/rtc',pc.localDescription)
   if(this.stopped||this.pc!==pc)return
   await pc.setRemoteDescription(reply)
   const frame=()=>{
     if(this.stopped||this.pc!==pc)return
     clearTimeout(this.timeout)
     this.frame?.close()
     this.frame=undefined
     this.count++
     this.video.style.visibility='visible'
     this.video.requestVideoFrameCallback(frame)
   }
   this.video.requestVideoFrameCallback(frame)
 }
 fallback(){
   if(this.stopped)return
   clearTimeout(this.timeout)
   this.pc?.close()
   this.pc=undefined
   this.video.style.visibility='hidden'
   this.video.srcObject=null
   if(!this.frame)this.connectFrames()
 }
 private connectFrames(){
   const sock=this.frame=ws('/ws/frame')
   // Keep two requests in flight so capture can overlap decoding and painting.
   // Return each credit only after display, bounding the queue even in hidden tabs.
   let presentation=Promise.resolve()
   sock.onopen=()=>{sock.send('next');sock.send('next')}
   sock.onmessage=e=>{
     const next=()=>{if(!this.stopped&&sock.readyState===WebSocket.OPEN)sock.send('next')}
     if(!e.data.size){next();return}
     const decoded=createImageBitmap(e.data).catch(()=>null)
     // Decode in parallel, but never overwrite two frames in one display refresh.
     presentation=presentation.then(async()=>{
       const img=await decoded
       try{
         if(!img)return
         await new Promise<void>(resolve=>requestAnimationFrame(()=>resolve()))
         if(this.stopped||this.frame!==sock)return
         if(this.canvas.width!==img.width||this.canvas.height!==img.height){
           this.canvas.width=img.width
           this.canvas.height=img.height
         }
         const ctx=this.canvas.getContext('2d')!
         ctx.drawImage(img,0,0)
         if(this.fitted)this.artwork.draw(ctx,img,!!this.canvas.closest('.land'))
         this.count++
       }finally{
         img?.close()
         next()
       }
     }).catch(()=>sock.close())
   }
   sock.onclose=()=>{
     if(this.stopped||this.frame!==sock)return
     setTimeout(()=>{if(!this.stopped&&this.frame===sock)this.connectFrames()},1100)
   }
 }
 async sound(on:boolean){
   this.enabled=on
   this.pcm?.close()
   this.pcm=undefined
   this.audio?.close()
   this.audio=undefined
   window.removeEventListener('pointerdown',this.wake)
   window.removeEventListener('keydown',this.wake)
   this.media.enable(on)
   this.bufferMs=this.gaps=0
   if(!on)return
   const audio=this.audio=new AudioContext({sampleRate:44100,latencyHint:'playback'})
   // Autoplay policy: without a prior user gesture the context stays
   // suspended. Do not block the PCM setup on it; resume on the first
   // interaction instead. The ring buffers drop stale samples until then.
   audio.resume().catch(()=>{})
   window.addEventListener('pointerdown',this.wake)
   window.addEventListener('keydown',this.wake)
   const report=(r:PcmReport)=>{
     this.peak=Math.max(this.peak,r.peak)
     this.bufferMs=r.ms
     this.gaps=r.gaps
     this.speed=r.speed
   }
   let feed:(data:ArrayBuffer)=>void
   if(audio.audioWorklet){
     await audio.audioWorklet.addModule(new URL('./pcm-worklet.js',import.meta.url))
     if(this.audio!==audio || this.stopped)return
     const player=new AudioWorkletNode(audio,'xperia-pcm',{numberOfInputs:0,numberOfOutputs:1,outputChannelCount:[2]})
     player.connect(audio.destination)
     player.port.onmessage=({data})=>report(data)
     feed=data=>player.port.postMessage(data,[data])
   }else{
     // Browsers only expose AudioWorklet in secure contexts (HTTPS or
     // localhost). Over plain http on the LAN fall back to ScriptProcessorNode.
     const player=pcmFallback(audio,report)
     feed=data=>player.feed(data)
   }
   const connect=()=>{
     if(this.audio!==audio || this.stopped)return
     const socket=this.pcm=ws('/ws/audio')
     socket.binaryType='arraybuffer'
     socket.onmessage=e=>feed(e.data)
     socket.onclose=()=>{if(this.pcm===socket)setTimeout(connect,500)}
   }
   connect()
 }
 close(){
   this.stopped=true;clearInterval(this.timer);clearTimeout(this.timeout)
   this.sound(false);this.pc?.close();this.frame?.close()
   this.video.style.visibility='hidden';this.video.srcObject=null
   this.canvas.getContext('2d')!.clearRect(0,0,this.canvas.width,this.canvas.height)
 }
}
