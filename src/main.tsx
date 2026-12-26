import {useCallback,useEffect,useRef,useState,PointerEvent} from 'react'
import {createRoot} from 'react-dom/client'
import {SlidersHorizontal,Power,RotateCw,Camera,Volume2,VolumeX,Volume1,Maximize,RotateCcw,Scaling,Shrink,Terminal,Upload,ChevronDown,ChevronRight,Smartphone,Cpu,FolderUp,Settings2,Keyboard,HardDrive,ArrowLeft,House,PanelsTopLeft,X,Activity,Monitor,Save,ArchiveRestore,Trash2,Check,Command,Frame} from 'lucide-react'
import {Stream,request,ws} from './stream'
import {Waves} from './Waves'
import {bindWheel,physicalPoint} from './wheel'
import {useResolution,nativeSize} from './resolution'
import './style.css'

const gpuNames={auto:'Automático',vulkan:'Vulkan',opengl:'OpenGL',software:'Software (CPU)'}
type Gpu=keyof typeof gpuNames
type Renderer=Exclude<Gpu,'auto'>
type Item={variant?:string,gpu:Gpu,id:string,name:string,model:string,android:string,build:string,region:string,sha256:string,saved:boolean,compatible:boolean,blocks:Record<string,number>}
type Status={gpuModes?:Renderer[],activeGpu?:Renderer|null,state:string,engine:boolean,items:Item[],active:string|null,packets:number}
const colors=['Negro','Blanco','Rojo']
function sendFile(kind:string,file:File,onProgress?:(percent:number)=>void){
 return new Promise<string>((resolve,reject)=>{
  const xhr=new XMLHttpRequest()
  const query=new URLSearchParams({kind,name:file.name.replace(/[^\w.-]/g,'_')})
  xhr.open('POST','/api/upload?'+query)
  xhr.setRequestHeader('X-SP','1')
  if(onProgress){
   xhr.upload.onprogress=e=>{
    const total=e.lengthComputable?e.total:file.size
    if(total)onProgress(Math.floor(100*e.loaded/total))
   }
   xhr.upload.onload=()=>onProgress(100)
  }
  xhr.onload=()=>{
   if(xhr.status>=200&&xhr.status<300)resolve(xhr.responseText)
   else reject(Error(xhr.responseText||'Error de subida (HTTP '+xhr.status+')'))
  }
  xhr.onerror=()=>reject(Error('Se perdió la conexión durante la subida'))
  xhr.onabort=()=>reject(Error('Subida cancelada'))
  xhr.send(file)
 })
}

function App(){
 const [progress,setProgress]=useState<number|null>(null)
 const [status,setStatus]=useState<Status>({state:'Conectando',engine:false,items:[],active:null,packets:0})
 const [selected,select]=useState(''),[color,paint]=useState(localStorage.color||'Negro')
 const [modal,open]=useState(''),[busy,wait]=useState(''),[message,notify]=useState(''),[logs,log]=useState('')
 const [angle,turn]=useState(false),[ram,memory]=useState(1024),[sound,mute]=useState(true)
 const [menu,setMenu]=useState(localStorage.menu!=='0'),[bare,toggleBare]=useState(false)
 const [fit,setFit]=useState(false)
 const toggleMenu=()=>{localStorage.menu=menu?'0':'1';setMenu(!menu)}
 const [stats,report]=useState({mode:'',fps:0,peak:0}),[level,setLevel]=useState(50)
 const video=useRef<HTMLVideoElement>(null),canvas=useRef<HTMLCanvasElement>(null),stage=useRef<HTMLElement>(null)
 const stream=useRef<Stream|null>(null),touch=useRef<WebSocket|null>(null),control=useRef<WebSocket|null>(null)
 const led=useRef<HTMLDivElement>(null)
 const screen=useRef<HTMLDivElement>(null)
 const fingers=useRef(new Map<number,number>())
 const item=status.items.find(x=>x.id===(status.active||selected))||status.items[0]
 const on=!!status.active
 const fitError=useCallback((reason:string)=>{setFit(false);notify(reason)},[])
 const size=useResolution(stage,fit&&status.state==='En ejecución'?status.active:null,angle,fitError)
 const [width,height]=size
 const ratio=width/height
 const fitStyle=fit&&size!==nativeSize?{
  width:angle?`min(100cqh, ${100*ratio}cqw)`:`min(100cqw, ${100*ratio}cqh)`,
  aspectRatio:String(ratio)
 }:undefined
 const zoom=fitStyle?{transform:`scale(${Math.max(1,720/1280/ratio)},${Math.max(1,1280/720*ratio)})`}:undefined
 const nextGpu=item?.gpu==='auto'?status.gpuModes?.[0]:item?.gpu
 const pendingGpu=on&&nextGpu!==status.activeGpu?nextGpu:undefined
 const error=(e:any)=>notify(e.message||String(e))
 async function refresh(){try{setStatus(await request('/api/status'))}catch{setStatus(s=>({...s,state:'Sin conexión'}))}}
 useEffect(()=>{refresh();const id=setInterval(refresh,3500);return()=>clearInterval(id)},[])
 useEffect(()=>{if(!message)return;const t=setTimeout(()=>notify(''),5500);return()=>clearTimeout(t)},[message])
 useEffect(()=>{
  if(!on)return
  let done=false
  const connect=(ref:typeof touch,url:string)=>{
   if(done)return
   const socket=ref.current=ws(url)
   socket.onmessage=e=>notify(e.data)
   socket.onclose=()=>{if(!done)setTimeout(()=>connect(ref,url),850)}
  }
  let lights:WebSocket,flash:Animation|undefined,flashId:string|undefined
  const illuminate=()=>{
   if(done)return
   lights=ws('/ws/illumination')
   lights.onmessage=e=>{
    if(done||!led.current)return
    const [color,music,level,track,cover,pulse]=JSON.parse(e.data)
    const bar=led.current
    if(flashId!==pulse?.[2]){
     flash?.cancel()
     flashId=pulse?.[2]
     if(pulse){
      const [lit,dark]=pulse
      flash=bar.animate([{opacity:.85,easing:'steps(1,end)'},{opacity:.12,offset:lit/(lit+dark)},{opacity:.12}],
       {duration:lit+dark,iterations:Infinity})
     }
    }
    bar.style.color=color||'#006cff'
    bar.dataset.mode=music?'walkman':'theme'
    bar.style.opacity=String(music?.36+.64*level:.68)
    bar.style.filter='brightness('+(music?.65+level*1.6:1)+')'
    s.artwork.update(cover)
    s.media.update(track||'',music,cover)
   }
   lights.onclose=()=>{
    if(done)return
    flash?.cancel();flashId=undefined
    led.current?.removeAttribute('style')
    led.current?.removeAttribute('data-mode')
    setTimeout(illuminate,850)
   }
  }
  illuminate()
  // Route the browser/OS media controls to the guest Walkman transport keys.
  const mediaKeys={play:126,pause:127,previoustrack:88,nexttrack:87,stop:86} satisfies Partial<Record<MediaSessionAction,number>>
  const ms=navigator.mediaSession
  const setMediaKeys=(enabled:boolean)=>{
   if(!ms)return
   for(const action of Object.keys(mediaKeys) as (keyof typeof mediaKeys)[]){
    try{ms.setActionHandler(action,enabled?()=>key(mediaKeys[action]):null)}
    catch{/* Some browsers only support a subset of media actions. */}
   }
  }
  setMediaKeys(true)
  connect(touch,'/touch');connect(control,'/ws/control')
  const s=stream.current=new Stream(video.current!,canvas.current!,(mode,fps,peak)=>report({mode,fps,peak}))
  mute(true)
  s.sound(true).catch(()=>{s.sound(false);mute(false);notify('No se pudo iniciar el audio. Comprueba la configuración de audio del navegador.')})
  return()=>{done=true;flash?.cancel();lights.close();setMediaKeys(false);led.current?.removeAttribute("style");led.current?.removeAttribute("data-mode");touch.current?.close();control.current?.close();s.close();mute(false);report({mode:'',fps:0,peak:0})}
 },[status.active])
 useEffect(()=>{if(on)stream.current?.setFitted(fit)},[fit,status.active])
 function send(x:object){
  if(control.current?.readyState===1)control.current.send(JSON.stringify(x))
  else notify('Espera a que se conecte el dispositivo')
 }
 const key=(code:number)=>send({type:'key',code})
 useEffect(()=>{
  const handler=(e:KeyboardEvent)=>{
   if(e.key==='Escape'){
    if(modal)open('')
    else if(!document.fullscreenElement)setFit(false)
    return
   }
   if(modal||!on||e.altKey||e.ctrlKey||e.metaKey||/INPUT|SELECT|BUTTON/.test((e.target as HTMLElement).tagName))return
   const code:Record<string,number>={Home:3,Backspace:67,Enter:66,ArrowUp:19,ArrowDown:20,ArrowLeft:21,ArrowRight:22,PageUp:24,PageDown:25,F2:26,F3:4}
   if(code[e.key]){e.preventDefault();key(code[e.key])}
   else if(/^[a-zA-Z0-9 .@_-]$/.test(e.key))send({type:'text',text:e.key})
  }
  window.addEventListener('keydown',handler);return()=>window.removeEventListener('keydown',handler)
 },[on,modal])
 useEffect(()=>{
  if(on && screen.current)return bindWheel(screen.current,angle,()=>fingers.current.size?null:touch.current,size)
 },[status.active,angle,size])
 function pointer(e:PointerEvent<HTMLDivElement>,phase:string){
  if(!on)return
  e.preventDefault()
  const map=fingers.current
  if(phase==='down'){
   if(map.size>=10)return
   e.currentTarget.setPointerCapture(e.pointerId)
   let i=0;while([...map.values()].includes(i))i++
   map.set(e.pointerId,i)
  }
  if(!map.has(e.pointerId))return
  const r=e.currentTarget.getBoundingClientRect()
  const a=(e.clientX-r.left)/r.width,b=(e.clientY-r.top)/r.height
  const {x,y}=physicalPoint(size,angle?1-b:a,angle?a:b)
  if(touch.current?.readyState===1)touch.current.send(JSON.stringify({slot:map.get(e.pointerId),x,y,phase}))
  else if(phase==='down')notify('Reconectando el control táctil…')
  if(phase==='up')map.delete(e.pointerId)
 }
 async function run(label:string,fn:()=>Promise<any>){
  wait(label)
  try{await fn();await refresh()}catch(e){error(e)}finally{setProgress(null);wait('')}
 }
 function saveGpu(mode:string){
  run('Guardando motor gráfico…',async()=>{
   await request('/api/machine',{cmd:'graphics',id:item.id,mode})
   notify('Motor gráfico guardado')
  })
 }
 function machine(cmd:string){
  if(['restore','reset','save'].includes(cmd)&&!confirm(({restore:'¿Sustituir los discos actuales por la copia?',reset:'¿Borrar todos los datos de usuario y la tarjeta virtual?',save:'¿Guardar los discos actuales y sustituir la copia anterior?'} as Record<string,string>)[cmd]))return
  run('Procesando…',async()=>{await request('/api/machine',{cmd,id:item.id,ram});open('');if(!['start','stop','restart'].includes(cmd))notify('Operación completada')})
 }
 function upload(kind:string){
  const input=document.createElement('input')
  input.type='file';input.accept=kind==='firmware'?'.ftf,.sin,.img':'.apk,.mp3,.ogg,.wav,.m4a,.mp4,.flac,.png,.jpg,.jpeg,.3gp'
  input.onchange=()=>{
   const f=input.files?.[0]
   if(!f)return
   run(kind==='firmware'?f.name:'Importando '+f.name,async()=>{
    const firmware=kind==='firmware'
    if(firmware)setProgress(0)
    const response=await sendFile(kind,f,firmware?setProgress:undefined)
    const m=JSON.parse(response);if(m.id)select(m.id)
    notify(m.walkmanId?'Firmware importado · Perfil WALKMAN creado':m.id?'Firmware importado':f.name+' transferido')
   })
  }
  input.click()
 }
 useEffect(()=>{
  if(modal!=='Diagnóstico'||!item)return
  const update=()=>fetch('/api/logs?key='+item.id).then(r=>r.text()).then(log).catch(error)
  update();const t=setInterval(update,4000);return()=>clearInterval(t)
 },[modal,item?.id])
 const icon=(name:string,Icon:any,click:()=>void,disabled=false,active=false)=><button type="button" className={'icon '+(active?'active':'')} aria-label={name} title={name} onClick={click} disabled={disabled}><Icon size={19}/></button>
 const row=(Icon:any,title:string,click:()=>void,disabled=false)=><button className="row" onClick={click} disabled={disabled}><Icon size={18}/>{title}<ChevronRight size={16}/></button>
 function audio(){stream.current?.sound(!sound).catch(()=>{stream.current?.sound(false);mute(false);notify('No se pudo iniciar el audio. Comprueba la configuración de audio del navegador.')});mute(!sound)}
 return <>
 <header hidden={fit}><div className="brand">XPERIA <span>SP</span></div><i/> <span className="subtitle">Emulador</span>
 <div className={'status '+(on?'on':'')}><b/>{status.state}</div>
 <button className="console" onClick={()=>open('Diagnóstico')}><Terminal size={17}/><span>Consola</span></button></header>
 <main className={fit?'fit':menu?'':'wide'}>
 <section className={'stage '+(angle?'land ':'')+(bare||fit?'bare':'')} ref={stage}>
 <Waves/>
 <div className="toptools">
 {!fit&&<span><Activity size={15}/>{stats.fps} FPS</span>}
 {icon('Girar dispositivo',RotateCcw,()=>{turn(!angle);if(on)send({type:'tilt',on:!angle})})}
 {icon(fit?'Restaurar vista':'Ajustar a la ventana',fit?Shrink:Scaling,()=>setFit(!fit),false,fit)}
 {!fit&&icon(bare?'Mostrar marcos':'Ocultar marcos',Frame,()=>toggleBare(!bare),false,bare)}
 {icon('Pantalla completa',Maximize,()=>{if(document.fullscreenElement)document.exitFullscreen();else stage.current?.requestFullscreen().catch(error)})}
 </div>
 <div className="space">
 <div className={'phone '+color}>
 <div className="glass"><div className="ear"/><div className="lens"/><div className="sony">SONY</div>
 <div className="screen" style={fitStyle} ref={screen} onContextMenu={e=>e.preventDefault()} onPointerDown={e=>pointer(e,'down')} onPointerMove={e=>pointer(e,'move')} onPointerUp={e=>pointer(e,'up')} onPointerCancel={e=>pointer(e,'up')} onLostPointerCapture={e=>pointer(e,'up')}>
 <canvas style={zoom} width="450" height="800" ref={canvas}/><video style={zoom} muted playsInline autoPlay ref={video}/>
 </div><div className="mic"/></div><div className={'led '+(on?'lit':'')} ref={led}/>
 {[[24,'Subir volumen'],[25,'Bajar volumen'],[26,'Activar o suspender'],[27,'Cámara']].map(([n,title])=><button key={n} className={'physical k'+n} aria-label={String(title)} title={String(title)} onClick={()=>key(+n)} disabled={!on}/>)}
 </div></div>
 <div className="dock">{icon('Atrás',ArrowLeft,()=>key(4),!on)}{icon('Inicio',House,()=>key(3),!on)}{icon('Aplicaciones recientes',PanelsTopLeft,()=>key(187),!on)}<i/>{icon('Bajar volumen',Volume1,()=>key(25),!on)}{icon('Subir volumen',Volume2,()=>key(24),!on)}{icon('Capturar pantalla',Camera,()=>{const a=document.createElement('a');a.href='/api/frame';a.download='Xperia-'+Date.now()+'.jpg';a.click()},!on)}</div>
 </section>
 <aside className={menu?'':'folded'}>
 <button type="button" className="heading fold" aria-expanded={menu} onClick={toggleMenu}><Smartphone size={20}/><h1>Dispositivo</h1><ChevronDown size={17}/></button>
 {menu&&<>
 <div className="device"><div><strong>Sony Xperia SP</strong><small>{item?.model||'Sin firmware'}</small></div>
 <div className="swatches">{colors.map(c=><button className={c+' '+(color===c?'chosen':'')} aria-label={c} title={c} key={c} onClick={()=>{localStorage.color=c;paint(c)}}/>)}</div></div>
 <div className="actions"><button className={'primary '+(on?'stop':'')} disabled={!!busy||!item?.compatible||!status.engine} onClick={()=>machine(on?'stop':'start')}><Power size={17}/>{on?'Apagar':'Encender'}</button>
 <button disabled={!on||!!busy} onClick={()=>machine('restart')}><RotateCw size={16}/>Reiniciar</button></div>
 <hr/><h2>Firmware</h2>
 <div className="picker"><div><b>{item?'Android '+(item.android||'sin identificar'):'Selecciona una imagen'}</b><small>{item?.build||item?.name||'FTF, SIN o IMG'}</small></div><ChevronDown size={17}/>
 <select aria-label="Firmware" disabled={on||!status.items.length} value={item?.id||''} onChange={e=>select(e.target.value)}>{status.items.map(m=><option key={m.id} value={m.id}>{m.model} · {m.android} · {m.build||m.name} · {m.region} · {m.id.slice(0,5)}</option>)}</select></div>
 {item&&<div className="region"><span>{item.region?.replaceAll('_',' ')||'Región desconocida'}</span><button onClick={()=>open('Detalles del firmware')}>Detalles</button></div>}
 {!status.engine&&status.state!=='Conectando'&&<small>Falta el SDK Goldfish AMD64. Consulta README.md.</small>}
 {item&&!item.compatible&&<small>Sin perfil de arranque compatible o SDK sin instalar.</small>}
 {item?.android==='4.3'&&item.compatible&&<small>{status.state==='Iniciando'?'El primer inicio de Android 4.3 puede tardar varios minutos mientras optimiza las aplicaciones.':'Perfil experimental de Android 4.3. Si activas la carpeta microSD, aparecerá como tarjeta externa.'}</small>}
 <button className="import" disabled={!!busy} onClick={()=>upload('firmware')}><Upload size={16}/>Importar firmware</button>
 <hr/><h2>Controles</h2>
 <button disabled={!on} className="row" onClick={audio}>{sound?<Volume2 size={18}/>:<VolumeX size={18}/>}Audio <span className="meter" title={'Pico recibido '+stats.peak.toFixed(5)}>{sound&&stats.peak>0?'Recibiendo':''}</span><span className={'switch '+(sound?'checked':'')}/></button>
 {item?.variant==='walkman'&&row(SlidersHorizontal,'Sound Enhancement',()=>
   run('Abriendo Sound Enhancement…',()=>request('/api/control',{type:'sound-enhancement'})),
   status.state!=='En ejecución'||!!busy)}
 {row(FolderUp,'Transferir archivos o APK',()=>upload('media'),!on||!!busy)}
 {row(Keyboard,'Teclado y texto',()=>open('Teclado y texto'),!on)}
 {row(Settings2,'Hardware y almacenamiento',()=>open('Hardware y almacenamiento'),!item)}
 <footer><Cpu size={15}/> ARMv7 · Goldfish <span>{stats.mode||'Sin sesión'}</span></footer>
 </>}
 </aside>
 {!menu&&<button type="button" className="unfold" title="Mostrar panel de Dispositivo" aria-label="Mostrar panel de Dispositivo" onClick={toggleMenu}><Smartphone size={17}/></button>}
 </main>
 {modal&&<div className="shade" onClick={()=>open('')}><section className="dialog" role="dialog" aria-label={modal} onClick={e=>e.stopPropagation()}><div className="heading"><h1>{modal}</h1>{icon('Cerrar',X,()=>open(''))}</div>
 {modal==='Diagnóstico'&&<><p>{stats.mode} · {stats.fps} FPS · {status.packets} paquetes PCM</p><p>Pico de audio recibido · {stats.peak.toFixed(5)}</p>{sound&&<p>Búfer · {stream.current?.bufferMs} ms · Cortes · {stream.current?.gaps} · Ritmo · {Math.round((stream.current?.speed??1)*100)} %</p>}<pre>{logs||'Sin registros'}</pre></>}
 {modal==='Detalles del firmware'&&<><p>{item.name}</p><p>{item.model} · {item.region} · {item.build}</p><p>SHA-256</p><code>{item.sha256}</code><p>Bloques SIN verificados</p>{Object.entries(item.blocks).map(([k,v])=><div className="row" key={k}><Check size={16}/>{k} · {v}</div>)}<p>El arranque usa una copia adaptada a Goldfish. El original se conserva intacto.</p></>}
 {modal==='Teclado y texto'&&<><p>F2 activa la pantalla. F3 vuelve atrás. Inicio abre Xperia Home. Re Pág y Av Pág ajustan el volumen.</p><form onSubmit={e=>{e.preventDefault();send({type:'text',text:String(new FormData(e.currentTarget).get('text'))});open('')}}><input name="text" required maxLength={160} placeholder="Pega o escribe texto básico" autoFocus/><button className="primary">Enviar a Android</button></form></>}
 {modal==='Hardware y almacenamiento'&&<>
 <p>Pantalla de 720 × 1280 · OpenGL ES</p>
 {status.gpuModes&&<div className="graphics">
 <label>Motor gráfico<select disabled={!!busy} value={item.gpu} onChange={e=>saveGpu(e.target.value)} aria-describedby="gpu-info">
 {(Object.keys(gpuNames) as Gpu[]).map(mode=>{
  const available=mode==='auto'||status.gpuModes?.includes(mode)
  return <option key={mode} value={mode} disabled={!available}>{gpuNames[mode]}{!available?' · No disponible':''}</option>
 })}
 </select></label>
 <small id="gpu-info">{status.activeGpu&&<>En uso · <strong>{gpuNames[status.activeGpu]}</strong></>}
 {!on&&nextGpu&&<>Al encender · <strong>{gpuNames[nextGpu]}</strong></>}
 {pendingGpu&&<> · Al reiniciar · <strong>{gpuNames[pendingGpu]}</strong></>}
 </small>
 {pendingGpu&&<button disabled={!!busy} onClick={()=>machine('restart')}><RotateCw size={15}/>Reiniciar para aplicar</button>}
 </div>}
 <label>RAM al arrancar<select disabled={on} value={ram} onChange={e=>memory(+e.target.value)}>{[512,768,1024].map(n=><option key={n} value={n}>{n} MB</option>)}</select></label>
 <label>Fijar batería al {level} %<input type="range" disabled={!on} value={level} onChange={e=>setLevel(+e.target.value)}/><button disabled={!on} onClick={()=>send({type:'battery',level})}>Aplicar</button></label>
 <div className="actions">{[true,false].map(v=><button key={String(v)} disabled={!on} onClick={()=>send({type:'charge',on:v})}>{v?'Conectar carga':'Desconectar'}</button>)}</div>
 <p>Apaga el Xperia para gestionar las copias de datos y tarjeta SD.</p>
 {row(Save,'Guardar copia',()=>machine('save'),on||!!busy)}
 {row(ArchiveRestore,'Restaurar copia',()=>machine('restore'),on||!item.saved||!!busy)}
 {row(Trash2,'Restablecer de fábrica',()=>machine('reset'),on||!!busy)}
 </>}
 </section></div>}
 {(busy||message)&&<div className="toast" role="status">{progress===null?busy||message:
  <div className="firmware-progress">
   <span>{progress===100?'Procesando firmware…':'Subiendo firmware'}</span>
   <span aria-hidden="true">{progress} %</span>
   <progress aria-label="Subida del firmware" max={100} value={progress}/>
   <small>{busy}</small>
  </div>}</div>}
 </>
}
createRoot(document.getElementById('root')!).render(<App/>)
