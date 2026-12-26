import {useLayoutEffect,useRef,useState,type CSSProperties,type PointerEvent} from 'react'
import {gsap} from 'gsap'
import {ArrowLeft,ArrowRight} from 'lucide-react'
import {investors} from '../explore/investors'
import './scenes.css'

const wrap=(i:number)=>(i%6+6)%6
export function InvestorCarousel(){
 const [index,setIndex]=useState(0)
 const stage=useRef<HTMLDivElement>(null),last=useRef(0),timeline=useRef<gsap.core.Timeline|null>(null)
 const outgoing=useRef<HTMLElement|null>(null)
 const swipe=useRef<{x:number;y:number;id:number}|null>(null),skipClick=useRef(false)
 const {name,english:en,philosophy:idea,description:summary,keywords}=investors[index]
 useLayoutEffect(()=>{
  const el=stage.current!,actors=Array.from(el.querySelectorAll<HTMLElement>('.actor')),panel=el.querySelector('.castPanel'),copy=el.querySelector('.castCopy')!
  const old=last.current;last.current=index
  const position=(i:number,selected:number)=>{
   const n=wrap(i-selected),mobile=matchMedia("(max-width:650px)").matches
   return {left:(n===0?(mobile?24:32):n===5?8:n===1?92:n===2?125:-25)+'%',scale:n===0?1.3:.9,opacity:n===0?1:n===1||n===5?.65:0}
  }
  const tl=gsap.timeline();timeline.current=tl
  if(old===index||matchMedia('(prefers-reduced-motion:reduce)').matches){
   actors.forEach((a,i)=>gsap.set(a,position(i,index)));gsap.set([panel,copy,...Array.from(copy.children)],{clearProps:'transform,opacity'})
  }else{
   if(outgoing.current)tl.to(outgoing.current,{opacity:0,x:-8,duration:.18,onComplete:()=>{outgoing.current?.remove();outgoing.current=null}},0)
   tl.fromTo(panel,{scaleX:1},{scaleX:.4,duration:.18},0)
   actors.forEach((a,i)=>tl.to(a,{...position(i,index),duration:.5,ease:'power2.inOut'},.12))
   tl.to(panel,{scaleX:1,duration:.3,ease:'power2.out'},.52)
   tl.fromTo(copy.children,{opacity:0,x:-8},{opacity:1,x:0,duration:.2,stagger:.037},.57)
  }
  const resize=new ResizeObserver(()=>{if(!tl.isActive())actors.forEach((a,i)=>gsap.set(a,position(i,index)))})
  resize.observe(el)
  return ()=>{resize.disconnect();tl.kill()}
 },[index])
 function choose(i:number){if(timeline.current?.isActive()||index===wrap(i))return
  const el=stage.current!
  if(!matchMedia('(prefers-reduced-motion:reduce)').matches){
   const clone=el.querySelector('.castCopy')!.cloneNode(true) as HTMLElement
   clone.removeAttribute('aria-live');clone.setAttribute('aria-hidden','true');clone.style.setProperty('--accent',investors[index].color);el.appendChild(clone);outgoing.current=clone
  }
  setIndex(wrap(i))}
 function begin(e:PointerEvent<HTMLDivElement>){if(e.button!==0)return;skipClick.current=false;swipe.current={x:e.clientX,y:e.clientY,id:e.pointerId}}
 function end(e:PointerEvent<HTMLDivElement>){const start=swipe.current;swipe.current=null;if(!start||start.id!==e.pointerId)return
  const dx=e.clientX-start.x;if(Math.abs(dx)>32&&Math.abs(dx)>Math.abs(e.clientY-start.y)){skipClick.current=true;choose(index+(dx<0?1:-1))}}
 return <section id="investors" className="castSection lpFrame" aria-labelledby="castTitle" onKeyDown={e=>{if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();choose(index+(e.key==='ArrowRight'?1:-1))}}}>
 <h2 id="castTitle">6명의 투자자, <em>6가지 투자 철학.</em></h2><p>서로 다른 투자 관점을 만나보세요.</p>
 <div className="castStage" style={{'--accent':investors[index].color} as CSSProperties} ref={stage} role="region" aria-label="투자자 소개 캐러셀" tabIndex={0} onPointerDown={begin} onPointerMove={e=>{if(swipe.current&&Math.abs(e.clientX-swipe.current.x)>12)e.currentTarget.setPointerCapture(e.pointerId)}} onPointerUp={end} onPointerCancel={()=>{swipe.current=null}} onClickCapture={e=>{if(skipClick.current){e.stopPropagation();skipClick.current=false}}}>
 <div className="castPanel"/><div className="castCopy" aria-live="polite" aria-atomic="true"><small lang="en">{en}</small><h3>{name}</h3><strong>{idea}</strong><p>{summary}</p><ul>{keywords.map(k=><li key={k}>{k}</li>)}</ul></div>
 {investors.map(({name:label},i)=>{const side=i===wrap(index-1)||i===wrap(index+1);return <button key={label} className="actor" type="button" aria-label={label+' 소개 보기'} aria-hidden={!side} tabIndex={side?0:-1} style={{pointerEvents:side?'auto':'none'}} onClick={()=>choose(i)}><img draggable={false} alt="" src={investors[i].figure}/></button>})}</div>
 <div className="castControls"><button aria-label="이전 투자자" onClick={()=>choose(index-1)}><ArrowLeft/></button>{investors.map(({name:label},i)=><button className="castDot" aria-label={label+' 선택'} aria-pressed={i===index} key={label} onClick={()=>choose(i)}/>)}<button aria-label="다음 투자자" onClick={()=>choose(index+1)}><ArrowRight/></button></div>
 <small>각 인물의 투자 철학을 바탕으로 구성한 AI 교육용 페르소나예요. 실제 투자자의 발언이나 참여를 뜻하지 않아요.</small></section>
}
