import {useEffect,useRef,useState, type RefObject} from 'react'
import {ws} from './stream'

export const nativeSize=[720,1280] as const
export type Size=readonly [number,number]

export function useResolution(stage:RefObject<HTMLElement|null>,device:string|null,rotated:boolean,fail:(s:string)=>void){
 const [size,setSize]=useState<Size>(nativeSize)
 const resize=useRef<()=>void>(()=>{})
 useEffect(()=>{
  const el=stage.current
  if(!device||!el)return
  const socket=ws('/ws/size')
  let timer=0,waiting=false,last=''
  const update=()=>{
   if(waiting||socket.readyState!==WebSocket.OPEN)return
   const {clientWidth:w,clientHeight:h}=el
   const [width,height]=el.classList.contains('land')?[h,w]:[w,h]
   const request=JSON.stringify({id:device,width,height})
   if(!w||!h||last===request)return
   socket.send(request)
   last=request
   waiting=true
  }
  const schedule=resize.current=()=>{
   clearTimeout(timer)
   timer=window.setTimeout(update,350)
  }
  const observer=new ResizeObserver(schedule)
  observer.observe(el)
  socket.onopen=update
  socket.onmessage=e=>{
   setSize(JSON.parse(e.data))
   waiting=false
   schedule()
  }
  socket.onclose=e=>fail(e.reason||'Se perdió la conexión con la pantalla de Android')
  return ()=>{
   resize.current=()=>{}
   observer.disconnect()
   clearTimeout(timer)
   socket.onclose=socket.onmessage=socket.onopen=null
   socket.close()
   setSize(nativeSize)
  }
 },[device,stage,fail])
 useEffect(()=>resize.current(),[rotated])
 return size
}
