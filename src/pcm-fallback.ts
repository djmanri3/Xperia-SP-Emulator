// ScriptProcessorNode mirror of pcm-worklet.js for contexts where AudioWorklet
// is unavailable: browsers only expose it in secure contexts (HTTPS or
// localhost), so the LAN http:// deployment needs this path. Same packet
// format, lane mixing and reporting as the worklet.
const MASK=65535,TARGET=11264
type Lane={pcm:Int16Array,write:number,pos:number,playing:boolean,last:number}
export type PcmReport={peak:number,gaps:number,ms:number,speed:number}
export function pcmFallback(audio:AudioContext,report:(r:PcmReport)=>void,out?:AudioNode){
 const lanes=new Map<number,Lane>()
 let time=0,gaps=0,peak=0,reported=0
 const node=audio.createScriptProcessor(2048,0,2)
 node.onaudioprocess=e=>{
  const out=e.outputBuffer,left=out.getChannelData(0),right=out.getChannelData(1)
  left.fill(0);right.fill(0)
  time+=left.length
  let level=0
  for(const [id,lane] of lanes){
   const available=lane.write-lane.pos, idle=time-lane.last
   if(!available && idle>44100){lanes.delete(id);continue}
   if(!lane.playing){
    if(!available || (available<TARGET && idle<4410))continue
    lane.playing=true
   }
   const n=Math.min(available,left.length)
   for(let i=0;i<n;i++){
    const p=(lane.pos++ & MASK)*2
    left[i]+=lane.pcm[p]/32768
    right[i]+=lane.pcm[p+1]/32768
   }
   if(n<left.length){
    if(idle<4410)gaps++
    lane.playing=false
   }
   level=Math.max(level,lane.write-lane.pos)
  }
  for(let i=0;i<left.length;i++){
   left[i]=Math.max(-1,Math.min(1,left[i]))
   right[i]=Math.max(-1,Math.min(1,right[i]))
   peak=Math.max(peak,Math.abs(left[i]),Math.abs(right[i]))
  }
  if(time-reported>=11025){
   report({peak,gaps,ms:Math.round(level/44.1),speed:1})
   reported=time
   peak=0
  }
 }
 node.connect(out||audio.destination)
 return {
  feed(data:ArrayBuffer){
   const packet=new DataView(data)
   for(let offset=0;offset+4<=data.byteLength;){
    const id=packet.getUint16(offset,true), bytes=packet.getUint16(offset+2,true)
    offset+=4
    if(!bytes || bytes%4 || offset+bytes>data.byteLength)return
    let lane=lanes.get(id)
    if(!lane){
     if(lanes.size>=8)return
     lane={pcm:new Int16Array(131072),write:0,pos:0,playing:false,last:time}
     lanes.set(id,lane)
    }
    lane.last=time
    const src=new Int16Array(data,offset,bytes/2)
    for(let i=0;i<src.length;i+=2){
     const p=(lane.write++ & MASK)*2
     lane.pcm[p]=src[i]
     lane.pcm[p+1]=src[i+1]
    }
    offset+=bytes
    // Discard stale audio only after a suspended browser resumes.
    if(lane.write-lane.pos>MASK){lane.pos=lane.write-TARGET;gaps++}
   }
  },
  close(){node.onaudioprocess=null;node.disconnect()}
 }
}
