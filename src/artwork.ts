// Match the current MediaStore cover against WALKMAN's low-resolution preview.
// Work on a small copy of the framebuffer; never infer placement from a song title.
type Square={x:number,y:number,side:number}
const grid=36
function surface(w:number,h:number){
 const canvas=document.createElement('canvas')
 canvas.width=w;canvas.height=h
 return canvas.getContext('2d',{willReadFrequently:true})!
}

export class AlbumArt {
 private image=new Image()
 private source=''
 private probe=surface(180,320)
 private reference=surface(grid,grid)
 private target?:Uint8ClampedArray
 private square?:Square
 private nextSearch=0

 update(url:string){
  if(this.source===url)return
  this.source=url
  this.target=this.square=undefined
  this.nextSearch=0
  if(!url)return
  const image=this.image=new Image()
  image.onload=()=>{
   if(this.image!==image||this.source!==url||image.width!==image.height||image.width<256)return
   this.reference.drawImage(image,0,0,grid,grid)
   const pixels=this.reference.getImageData(0,0,grid,grid).data
   // A nearly uniform cover is indistinguishable from an app background.
   let contrast=0
   for(let i=4;i<pixels.length;i+=4)contrast+=Math.abs(pixels[i]-pixels[0])+Math.abs(pixels[i+1]-pixels[1])+Math.abs(pixels[i+2]-pixels[2])
   if(contrast>grid*grid*45)this.target=pixels
  }
  image.src=url
 }

 draw(ctx:CanvasRenderingContext2D,frame:ImageBitmap,rotated:boolean){
  if(!this.target)return
  const now=performance.now()
  if(!this.square&&now<this.nextSearch)return
  const w=rotated?320:180,h=rotated?180:320
  const probe=this.probe
  if(probe.canvas.width!==w){
   probe.canvas.width=w;probe.canvas.height=h
   this.square=undefined
  }
  if(rotated)probe.setTransform(0,-1,1,0,0,h)
  probe.drawImage(frame,0,0,180,320)
  const pixels=probe.getImageData(0,0,w,h).data
  const target=this.target
  // Sparse samples locate the cover. Verify every region before drawing over it.
  function score(x:number,y:number,side:number,limit:number,step=1,verify=false){
   let total=0
   const regions=verify?new Uint32Array(16):null
   for(let row=step>>1;row<grid;row+=step){
    const line=Math.floor(y+(row+.5)*side/grid)*w
    for(let col=step>>1;col<grid;col+=step){
     const i=(line+Math.floor(x+(col+.5)*side/grid))*4,j=(row*grid+col)*4
     const difference=Math.abs(pixels[i]-target[j])+Math.abs(pixels[i+1]-target[j+1])+Math.abs(pixels[i+2]-target[j+2])
     total+=difference
     if(regions)regions[(row/9|0)*4+(col/9|0)]+=difference
     if(total>limit)return Infinity
    }
   }
   if(regions?.some(error=>error>9*9*3*48))return Infinity
   return total
  }
  const threshold=grid*grid*3*24
  if(!this.square){
   this.nextSearch=now+800
   let best=threshold*1.6/9,step=3
   const search=(x:number,y:number,side:number)=>{
    if(x<0||y<0||x+side>w||y+side>h)return
    const err=score(x,y,side,best,step)
    if(err<best){best=err;this.square={x,y,side}}
   }
   for(let side=44;side<=180;side+=4)
    for(let y=0;y<=h-side;y+=4)
     for(let x=0;x<=w-side;x+=4)search(x,y,side)
   const coarse=this.square as Square|undefined
   if(!coarse)return
   step=1;best=threshold;this.square=undefined
   for(let side=coarse.side-4;side<=coarse.side+4;side++)
    for(let y=coarse.y-3;y<=coarse.y+3;y++)
     for(let x=coarse.x-3;x<=coarse.x+3;x++)search(x,y,side)
  }
  if(!this.square)return
  const {x,y,side}=this.square
  if(score(x,y,side,threshold,1,true)===Infinity){this.square=undefined;return}
  ctx.save()
  ctx.scale(frame.width/180,frame.height/320)
  if(rotated){ctx.translate(180,0);ctx.rotate(Math.PI/2)}
  ctx.drawImage(this.image,x,y,side,side)
  ctx.restore()
 }
}
