// Fixed 44.1 kHz stereo. Consume one source frame per output frame. Android
// notifications and music have separate clocks, so mix them concurrently.
const MASK=65535, TARGET=11264
class XperiaPCM extends AudioWorkletProcessor {
  constructor(){
    super()
    this.lanes=new Map()
    this.time=this.gaps=this.peak=this.report=0
    this.port.onmessage=({data})=>{
      const packet=new DataView(data)
      for(let offset=0;offset+4<=data.byteLength;){
        const id=packet.getUint16(offset,true), bytes=packet.getUint16(offset+2,true)
        offset+=4
        if(!bytes || bytes%4 || offset+bytes>data.byteLength)return
        let lane=this.lanes.get(id)
        if(!lane){
          if(this.lanes.size>=8)return
          lane={pcm:new Int16Array(131072),write:0,pos:0,playing:false,last:this.time}
          this.lanes.set(id,lane)
        }
        lane.last=this.time
        const src=new Int16Array(data,offset,bytes/2)
        for(let i=0;i<src.length;i+=2){
          const p=(lane.write++ & MASK)*2
          lane.pcm[p]=src[i]
          lane.pcm[p+1]=src[i+1]
        }
        offset+=bytes
        // Discard stale audio only after a suspended browser resumes.
        if(lane.write-lane.pos>MASK){lane.pos=lane.write-TARGET;this.gaps++}
      }
    }
  }

  process(_,outputs){
    const [left,right]=outputs[0]
    left.fill(0);right.fill(0)
    this.time+=left.length
    let level=0
    for(const [id,lane] of this.lanes){
      const available=lane.write-lane.pos, idle=this.time-lane.last
      if(!available && idle>44100){this.lanes.delete(id);continue}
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
        if(idle<4410)this.gaps++
        lane.playing=false
      }
      level=Math.max(level,lane.write-lane.pos)
    }
    for(let i=0;i<left.length;i++){
      left[i]=Math.max(-1,Math.min(1,left[i]))
      right[i]=Math.max(-1,Math.min(1,right[i]))
      this.peak=Math.max(this.peak,Math.abs(left[i]),Math.abs(right[i]))
    }
    if(this.time-this.report>=11025){
      this.port.postMessage({peak:this.peak,gaps:this.gaps,ms:Math.round(level/44.1),speed:1})
      this.report=this.time
      this.peak=0
    }
    return true
  }
}
registerProcessor('xperia-pcm',XperiaPCM)
