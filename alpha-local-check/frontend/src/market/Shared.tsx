import type {CSSProperties,ReactNode} from 'react'
import {CalendarDays} from 'lucide-react'
import {todayKST} from './feed'
import {investors} from '../explore/investors'
import {personaBackground} from '../sim/palette'

export function PageHeading({title,description,date,onDate}:{title:string;description:string;date?:string;onDate?:(d:string)=>void}){
 return <header className="mb-head"><div><h1>{title}</h1><p>{description}</p></div>{date&&<label className="mb-date"><CalendarDays size={17}/><input type="date" aria-label="조회 날짜" value={date} max={todayKST()} onChange={e=>{if(e.target.value&&e.target.validity.valid)onDate?.(e.target.value)}}/></label>}</header>
}
export function PersonaColumn({id,lens,children}:{id:string;lens:string;children:ReactNode}){
 const p=investors.find(p=>p.id===id)
 if(!p)return null
 return <article className="mb-column" id={'opinion-'+id} tabIndex={-1} style={{'--accent':p.color,'--tint':personaBackground[id]} as CSSProperties}><div><b>{p.name}</b> <small lang="en">{p.english}</small></div><h3>{lens}</h3>{children}</article>
}
