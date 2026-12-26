// 대가들의 논쟁: 백엔드 /debates(관리자 검수 후 게시본)를 화면 모양으로 바꾼다.
// AI팀 산출물이 팀원 디자인 모양(perspectives·comparison…)이면 그대로, 예전 turns 모양이면 주장만 채운다.
import {getDebates} from '../api/content'
import {toPersonaId,toUiPersonaId} from '../api/ids'
import type {AiItem} from '../api/types'
import {investors} from '../explore/investors'

export type Perspective={id:string;name:string;color:string;criterion:string;text:string;reasons:string[];target?:string;ask?:string;reply?:string}
export type DebateSummary={headline?:string;agree?:string[];disagree?:string[];settle?:string[]}
export type Debate={summary?:DebateSummary;disclaimer?:string;week?:string;dataAsOf?:string;id:string;publishedOn:string;title:string;description:string;background:string;keywords:string[];question:string;prompt:string;comparison:string[][];perspectives:Perspective[];sources:{title:string;url?:string}[]}
type Raw={title?:string;topic?:string;description?:string;background?:string;keywords?:string[];question?:string;prompt?:string;comparison?:string[][]
 perspectives?:{id?:string;persona_id?:string;criterion?:string;text?:string;reasons?:string[];target?:string;ask?:string;reply?:string}[]
 turns?:{persona_id:string;text:string}[];sources?:{title:string;url?:string}[]
 summary?:DebateSummary;disclaimer?:string;week?:string;data_as_of?:string}

const arr=<T,>(v:unknown):T[]=>Array.isArray(v)?v as T[]:[]
export function toDebate(item:AiItem<Raw>):Debate{
 const c=item.content??{}
 type P=NonNullable<Raw['perspectives']>[number]
 const given=arr<P>(c.perspectives),raw:P[]=given.length?given:arr<{persona_id:string;text:string}>(c.turns).map(t=>({persona_id:t.persona_id,text:t.text}))
 const QUANT=['dennis','asness'],keep=raw.map(p=>!QUANT.includes(String(p.id??p.persona_id??'').toLowerCase()))
 const perspectives=raw.filter((_,i)=>keep[i]).map(p=>{
  const raw0=String(p.id??p.persona_id??''),id=toUiPersonaId(toPersonaId(raw0)??raw0),inv=investors.find(i=>i.id===id)
  return {id,name:inv?.name??id,color:inv?.color??'#67408B',criterion:p.criterion??inv?.lens??'',text:String(p.text??''),reasons:arr<string>(p.reasons),target:p.target?toUiPersonaId(toPersonaId(p.target)??p.target):undefined,ask:p.ask,reply:p.reply}
 })
 return {id:String(item.id),publishedOn:(item.published_at??item.as_of).slice(0,10).replaceAll('-','.'),title:c.title??'',description:c.description??c.topic??'',background:c.background??c.topic??'',
  keywords:arr<string>(c.keywords),question:c.question??'',prompt:c.prompt??'서로 다른 투자 철학을 비교하며 나만의 기준을 찾아보세요.',comparison:arr<string[]>(c.comparison).map(([label,...v])=>[label,...v.filter((_,i)=>keep[i]??true)]),perspectives,sources:arr(c.sources),
  summary:c.summary,disclaimer:c.disclaimer,week:c.week,dataAsOf:c.data_as_of}
}
export async function loadDebates(limit=10){return (await getDebates(limit)).map(d=>toDebate(d as AiItem<Raw>))}
