import {useLayoutEffect,useRef,useState} from 'react'
import {ArrowLeft,ArrowRight} from 'lucide-react'
import {complete,type Session} from './model'

const states={current:'현재 문제',done:'답변 완료',empty:'미응답'}

export function ExamLegend(){
 return <div className="examLegend">{Object.entries(states).map(([key,label])=><span key={key}><i data-status={key}/>{label}</span>)}</div>
}

export function ExamNavigation({session,go,submit}:{session:Session;go:(index:number)=>void;submit:()=>void}){
 const {index,set,answers}=session
 const count=set.questions.length,long=count>10,last=index===count-1
 const strip=useRef<HTMLDivElement>(null)
 const [position,setPosition]=useState(0),[limit,setLimit]=useState(0)
 useLayoutEffect(()=>{
  const el=strip.current!
  function reveal(){
   const button=el.children[index] as HTMLButtonElement
   if(!button)return
   const left=button.offsetLeft,right=left+button.offsetWidth
   if(left<el.scrollLeft)el.scrollLeft=left
   else if(right>el.scrollLeft+el.clientWidth)el.scrollLeft=right-el.clientWidth
   setLimit(el.scrollWidth-el.clientWidth);setPosition(el.scrollLeft)
  }
  reveal()
  const observer=new ResizeObserver(reveal)
  observer.observe(el)
  return ()=>observer.disconnect()
 },[index,count])
 return <footer className="examNavigation" aria-label="시험 문제 이동">
  <button className="secondary examPrevious" disabled={index===0} onClick={()=>go(index-1)}><ArrowLeft size={16}/>이전 문제</button>
  <div className="examSequence">
   <div className="examStrip" ref={strip} onScroll={e=>setPosition(e.currentTarget.scrollLeft)} role="group" aria-label="문제 번호">
    {set.questions.map((q,i)=>{
     const done=complete(q,answers[q.id]),current=i===index
     const state=current?'current':done?'done':'empty'
     const label=(i+1)+'번 · '+states[state]+(current?' · '+(done?states.done:states.empty):'')
     return <button key={q.id} data-status={state} aria-current={current?'step':undefined} aria-label={label} title={label} onClick={()=>go(i)}>{i+1}</button>
    })}
   </div>
   {long&&<input className="examSlider" type="range" aria-label="문제 번호 목록 스크롤" min={0} max={limit} value={Math.round(position)} onChange={e=>{if(strip.current)strip.current.scrollLeft=e.currentTarget.valueAsNumber}}/>}
  </div>
  <button className="primary examNext" onClick={()=>last?submit():go(index+1)}>{last?'시험 제출하기':'다음 문제'}<ArrowRight size={16}/></button>
 </footer>
}
