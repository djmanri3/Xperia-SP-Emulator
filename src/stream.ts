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
 wake?:()=>void
 sink?:HTMLAudioElement
 constructor(public video:HTMLVideoElement,public canvas:HTMLCanvasElement,public report:(mode:string,fps:number,peak:number)=>void){
   this.timer=window.setInterval(()=>{
    this.report(this.frame?'WebSocket':this.pc?.connectionState==='connected'?'WebRTC':'Conectando',this.count,this.peak)
    this.count=this.peak=0
   },1000)
   this.rtc().catch(()=>this.fallback())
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
   pc.onconnectionstatechange=()=>{if(['failed','disconnected'].includes(pc.connectionState))this.fallback()}
   await pc.setLocalDescription(await pc.createOffer())
   if(pc.iceGatheringState!=='complete')await new Promise<void>(ok=>{
     pc.onicegatheringstatechange=()=>{if(pc.iceGatheringState==='complete')ok()}
     setTimeout(ok,800)
   })
   if(this.stopped)return
   const reply=await request('/rtc',pc.localDescription)
   await pc.setRemoteDescription(reply)
   this.timeout=window.setTimeout(()=>this.fallback(),5000)
   const frame=()=>{
     if(this.stopped||this.frame)return
     clearTimeout(this.timeout)
     this.count++
     this.video.style.visibility='visible'
     this.video.requestVideoFrameCallback(frame)
   }
   this.video.requestVideoFrameCallback(frame)
 }
 fallback(){
   if(this.stopped||this.frame)return
   clearTimeout(this.timeout)
   this.pc?.close()
   this.video.style.visibility='hidden'
   this.video.srcObject=null
   const sock=this.frame=ws('/ws/frame')
   sock.onopen=()=>sock.send('next')
   sock.onmessage=async e=>{
     if(e.data.size){
      const img=await createImageBitmap(e.data)
      this.canvas.getContext('2d')!.drawImage(img,0,0,450,800)
      img.close()
      this.count++
     }
     if(sock.readyState===1)sock.send('next')
   }
   sock.onclose=()=>{if(!this.stopped)setTimeout(()=>{this.frame=undefined;this.fallback()},1100)}
 }
 async sound(on:boolean){
   this.enabled=on
   this.pcm?.close()
   this.pcm=undefined
   this.audio?.close()
   this.audio=undefined
   this.wake?.();this.wake=undefined
   this.sink?.pause()
   if(this.sink)this.sink.srcObject=null
   this.bufferMs=this.gaps=0
   if(!on)return
   const audio=this.audio=new AudioContext({sampleRate:44100,latencyHint:'playback'})
   // Autoplay policy: without a prior user gesture the context stays
   // suspended. Do not block the PCM setup on it; resume on the first
   // interaction instead. The ring buffers drop stale samples until then.
   audio.resume().catch(()=>{})
   // Route the mixer through a MediaStreamDestination into a hidden <audio>
   // element instead of the context's destination: browsers only expose media
   // controls (media session, OS lock-screen/notification) for HTMLMediaElement
   // playback, never for a bare WebAudio graph.
   const dest=audio.createMediaStreamDestination()
   // Drop the context fallback once the element plays, so audio is never
   // doubled. Safe no-op while nothing is connected.
   const direct=()=>{if(this.audio===audio && !this.stopped)dest.disconnect(audio.destination)}
   if(audio.state==='suspended'){
     const wake=()=>{audio.resume().catch(()=>{});this.sink?.play().then(direct).catch(()=>{})}
     this.wake=wake
     window.addEventListener('pointerdown',wake,{once:true})
     window.addEventListener('keydown',wake,{once:true})
   }
   if(this.audio!==audio || this.stopped)return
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
     player.connect(dest)
     player.port.onmessage=({data})=>report(data)
     feed=data=>player.port.postMessage(data,[data])
   }else{
     // Browsers only expose AudioWorklet in secure contexts (HTTPS or
     // localhost). Over plain http on the LAN fall back to ScriptProcessorNode.
     const player=pcmFallback(audio,report,dest)
     feed=data=>player.feed(data)
   }
   if(!this.sink){
     const sink=this.sink=document.createElement('audio')
     sink.style.cssText='position:fixed;left:-9px;top:-9px;width:1px;height:1px;opacity:.01;pointer-events:none'
     document.body.appendChild(sink)
   }
   const sink=this.sink
   sink.srcObject=dest.stream
   // The element is the only output. If playback is refused (autoplay policy
   // or an old browser without srcObject support) fall back to the context's
   // destination so sound is never lost; the wake listener retries the element
   // and removes the fallback once it plays.
   sink.play().then(direct).catch(()=>{if(this.audio===audio && !this.stopped)dest.connect(audio.destination)})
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
   this.sound(false);this.sink?.remove();this.sink=undefined;this.pc?.close();this.frame?.close()
   this.video.style.visibility='hidden';this.video.srcObject=null
   this.canvas.getContext('2d')!.clearRect(0,0,450,800)
 }
}
