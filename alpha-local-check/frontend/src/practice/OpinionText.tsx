import type {ReactNode} from 'react'
import './opinion.css'

// 6인 의견 카드 본문: 저장된 글(요약 줄·"확인 질문: a / b"·기준일 안내)을 문장·근거·질문·안내로 나눠 보여 준다.
const NOTE=/^(기준일|교육용 해설)/
// 문장 끝(. ? !) 뒤 공백에서 나눈다. 소수점(0.86)은 뒤에 공백이 없어 나뉘지 않는다.
export const sentences=(s:string)=>s.split(/(?<=[.?!])\s+(?=\S)/).map(t=>t.trim()).filter(Boolean)

export function parseOpinion(text:string){
 const body:string[]=[],questions:string[]=[],notes:string[]=[]
 for(const raw of text.split('\n')){
  const line=raw.trim()
  if(!line)continue
  if(line.startsWith('확인 질문:'))questions.push(...line.slice(6).split(' / ').map(q=>q.trim()).filter(Boolean))
  else if(NOTE.test(line))notes.push(line)
  else body.push(...sentences(line))
 }
 return {body,questions,notes}
}

/** 근거 한 줄: "[사실 · C3] …" 꼬리표는 작은 글씨로 */
export function Point({text}:{text:string}){
 const m=text.match(/^\[(사실|추론)[^\]]*\]\s*/)
 return <li>{m&&<small className={m[1]==='사실'?'op-fact':'op-infer'}>{m[0].trim()}</small>}{m?' '+text.slice(m[0].length):text}</li>
}

export function OpinionText({text,points=[],children}:{text:string;points?:string[];children?:ReactNode}){
 const {body,questions,notes}=parseOpinion(text)
 return <div className="op-text">
  {body.map((s,i)=><p key={i}>{s}</p>)}
  {points.length>0&&<ul className="op-points">{points.map((t,i)=><Point key={i} text={t}/>)}</ul>}
  {questions.length>0&&<div className="op-questions"><small>확인 질문</small><ul>{questions.map((q,i)=><li key={i}>{q}</li>)}</ul></div>}
  {children}
  {notes.length>0&&<small className="op-note">{notes.join(' ')}</small>}
 </div>
}
