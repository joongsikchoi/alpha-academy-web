import {useLayoutEffect,useRef,useState} from 'react'
import {ChevronLeft,ChevronRight,Minus,Plus,RotateCcw,X,ZoomIn} from 'lucide-react'
import {TradeRecord} from './Controls'
import {materialUrls} from './materials'

import type {Item} from './model'

type ViewerProps={image:string;label?:string;images?:Item['images'];initial?:number}
export function QuestionMaterial({item}:{item:Item}){
 const image=item.images?.[0]?.src??item.image
 return image?<ImageViewer image={image} images={item.images}/>:null
}
const levels=[1,1.25,1.5,2]
export function ExpandedMaterial({close,...props}:ViewerProps & {close:()=>void}){
 const ref=useRef<HTMLDialogElement>(null)
 useLayoutEffect(()=>{
  const el=ref.current!
  el.showModal()
  return ()=>el.close()
 },[])
 return <dialog ref={ref} className="expandedMaterial" aria-label="참고 자료 확대 보기" onCancel={e=>{e.preventDefault();e.stopPropagation();close()}}>
  <ImageViewer {...props} close={close}/>
 </dialog>
}
export function ImageViewer( {image:first,label,images,initial=0,close}:ViewerProps & {close?:()=>void}){
 const [index,select]=useState(initial)
 const page=images?.[index]
 const image=page?.src??first
 const frame=images?.reduce((a,b)=>a.height/a.width>=b.height/b.width?a:b,images[0])
 const multiple=images&&images.length>1
 const ledger=image==='trade-record'
 const title=page?.title??label??(ledger?'내 매매 기록':image.split('_').slice(1).join(' ').replace(/\.png$/i,'')||'문제 자료')
 const source=materialUrls[image]??image
 const viewport=useRef<HTMLDivElement>(null),original=useRef<HTMLDivElement>(null)
 const header=useRef<HTMLElement>(null)
 const [barHeight,setBarHeight]=useState(40)
 const drag=useRef<{x:number;y:number;left:number;top:number}|null>(null)
 const [level,change]=useState(0),[popup,open]=useState(false)
 const [size,resize]=useState({width:0,height:0}),[native,setNative]=useState(page??{width:ledger?1000:1,height:1})
 useLayoutEffect(()=>{
  const box=viewport.current!,content=original.current!
  const measure=()=>{
   setBarHeight(header.current!.offsetHeight)
   resize({width:box.offsetWidth,height:box.offsetHeight})
   if(ledger)setNative({width:1000,height:content.offsetHeight})
  }
  const observer=new ResizeObserver(measure)
  observer.observe(box);observer.observe(header.current!);if(ledger)observer.observe(content)
  measure();return ()=>observer.disconnect()
 },[ledger])
 function turn(next:number){
  if(!images?.[next])return
  zoom(0)
  setNative(images[next])
  select(next)
 }
 const ratio=frame?frame.width/frame.height:native.width/native.height
 const scale=Math.min(close?Infinity:1,size.width/native.width,size.height/native.height)*levels[level]
 function zoom(next:number){
  change(next)
  if(next===0)viewport.current?.scrollTo(0,0)
 }
 return <section className={multiple?"exViewer exMaterial exGallery":"exViewer exMaterial"} aria-label="문제 자료" style={close?{width:'min(calc(92vw - 26px), max(220px, calc((90dvh - '+(barHeight+34)+'px) * '+ratio+' + '+(multiple?80:0)+'px)))'}:undefined}>
  <header ref={header}><h3 aria-live="polite">{title}{multiple&&` · ${index+1} / ${images.length}`}</h3>  <div className="exZoomTools">
   <button aria-label="자료 축소" disabled={!level} onClick={()=>zoom(level-1)}><Minus size={17}/></button>
   <output>{levels[level]*100}%</output>
   <button aria-label="자료 확대" disabled={level===levels.length-1} onClick={()=>zoom(level+1)}><Plus size={17}/></button>
   <button aria-label="기본 크기로 되돌리기" disabled={!level} onClick={()=>zoom(0)}><RotateCcw size={16}/></button>
  {close?<button aria-label="닫기" onClick={close}><X size={20}/></button>:<button className="secondary" onClick={()=>open(true)}><ZoomIn size={16}/>확대 보기</button>}</div></header>
  {multiple&&<button type="button" className="sheetPrev" aria-label="이전 이미지" disabled={index===0} onClick={()=>turn(index-1)}><ChevronLeft/></button>}
  <div ref={viewport} className="exCanvas" style={{aspectRatio:String(ratio),maxHeight:close?"calc(90dvh - "+(barHeight+34)+"px)":undefined}} data-zoomed={level>0} tabIndex={level?0:-1} aria-label={title+' 확대 영역'}
   onPointerDown={e=>{
    if(!level||e.button!==0)return
    const box=e.currentTarget
    drag.current={x:e.clientX,y:e.clientY,left:box.scrollLeft,top:box.scrollTop}
    box.setPointerCapture(e.pointerId)
   }}
   onPointerMove={e=>{
    const start=drag.current
    if(start)e.currentTarget.scrollTo(start.left+start.x-e.clientX,start.top+start.y-e.clientY)
   }}
   onLostPointerCapture={()=>{drag.current=null}}>
   <div className="exScaledBounds" style={{width:native.width*scale,height:native.height*scale}}>
    <div ref={original} style={{width:native.width,transform:'scale('+scale+')',transformOrigin:'top left'}}>
     {ledger?<TradeRecord/>:<img key={image} src={source} alt={title} draggable={false} onLoad={e=>setNative({width:e.currentTarget.naturalWidth,height:e.currentTarget.naturalHeight})}/>}
    </div>
   </div>
  </div>
  {multiple&&<button type="button" className="sheetNext" aria-label="다음 이미지" disabled={index===images.length-1} onClick={()=>turn(index+1)}><ChevronRight/></button>}
  {popup&&<ExpandedMaterial image={image} images={images} initial={index} close={()=>open(false)}/>}
 </section>
}
