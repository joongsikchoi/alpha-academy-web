import {useId,useState,type ReactNode} from 'react'
import {ChevronDown} from 'lucide-react'
import {href} from '../Navigation'
import {useFoldAnimation} from '../explore/useFoldAnimation'
export const simHome=href('실습실','과거 시뮬레이션')
export const runLink=(id:string)=>simHome+'?'+new URLSearchParams({run:id})
export function Fold({label,children,more}:{label:ReactNode;children:ReactNode;more?:string}){
 const [open,setOpen]=useState(false),id=useId(),body=useFoldAnimation(open)
 return <div className="simFold"><button aria-expanded={open} aria-controls={id} onClick={()=>setOpen(!open)}>{label}{more&&<small>{open?'접기':more}</small>}<ChevronDown size={17}/></button>
 <div className="ixReveal" ref={body} id={id} aria-hidden={!open}><div><div className="simFoldBody">{children}</div></div></div></div>
}
export const won=(v:number)=>v.toLocaleString('ko-KR')+'원'
/** 큰 금액을 조·억 원으로 (적자 등 음수는 앞에 -) */
export const bigWon=(v:number|null|undefined):string=>v==null?'—':v<0?'-'+bigWon(-v):v>=1e12?(v/1e12).toLocaleString('ko-KR',{maximumFractionDigits:2})+'조 원':(v/1e8).toLocaleString('ko-KR',{maximumFractionDigits:v<1e10?1:0})+'억 원'
/** 비율(%) 표시. 자료 없음은 — */
export const ratio=(v:number|null|undefined)=>v==null?'—':v.toLocaleString('ko-KR',{maximumFractionDigits:2})+'%'
/** 주당 배당금 표시. 배당 없음 0원, 자료 없음 — */
export const perShare=(v:number|null|undefined)=>v==null?'—':Math.round(v).toLocaleString('ko-KR')+'원'
export const percent=(v:number)=>(v>0?'+':'')+v.toFixed(2)+'%'
