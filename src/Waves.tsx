export function Waves(){
 return <svg className="waves" viewBox="0 0 1200 860" preserveAspectRatio="none" aria-hidden="true">
 <defs>
 <linearGradient id="light"><stop stopColor="#237eff"/><stop offset=".32" stopColor="#2ee0fe"/><stop offset=".64" stopColor="#957aff"/><stop offset="1" stopColor="#df65ff"/></linearGradient>
 <filter id="soft"><feGaussianBlur stdDeviation="26"/></filter>
 </defs>
 {[0,1].map(n=><g key={n} stroke="url(#light)" fill="none" opacity={n?.4:.7}>
 {Array.from({length:65},(_,i)=>{
 const k=i/65
 const d=n?`M-20 ${585-135*k} C 355 ${100+520*k} 710 ${790-k*460} 1220 ${312+140*k}`:`M-20 ${450+k*115} C 300 ${680-150*k} 310 ${260+380*k} 620 446 S 955 ${650-570*k} 1220 ${355+k*94}`
 return <path key={i} d={d} strokeWidth={i===31?34:.75} opacity={i===31?.6:.08+.22*Math.sin(Math.PI*k)**6} filter={i===31?'url(#soft)':undefined}/>
 })}
 </g>)}
 </svg>
}
