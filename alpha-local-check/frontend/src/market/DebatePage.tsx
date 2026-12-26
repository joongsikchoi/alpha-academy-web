import {useState} from 'react'
import {Lightbulb} from 'lucide-react'
import {loadDebates} from './debate'
import {useApi,useLoggedIn} from '../api/hooks'
import {PageHeading,PersonaColumn} from './Shared'

export function DebatePage({id}:{id?:string|null}){
 const [round,setRound]=useState(1)
 const loggedIn=useLoggedIn(),r=useApi(loggedIn?()=>loadDebates(20):null,[])
 const d=r.data?.find(x=>x.id===id)??r.data?.[0]
 const hasRound2=!!d?.perspectives.some(p=>p.ask)
 return <section className="mb-page"><PageHeading title="대가들의 논쟁" description="하나의 투자 주제, 서로 다른 투자자들의 판단 기준을 만나보세요."/>
 {!loggedIn?<div className="mb-state"><p>로그인하면 이번 주 논쟁을 볼 수 있어요.</p><p><a className="primary" href="/login">로그인하기</a></p></div>:!r.data?<p className="mb-state" role="status">{r.error?'논쟁을 불러오지 못했어요.':'불러오는 중이에요.'}</p>:!d?<p className="mb-state">이번 주 논쟁을 준비하고 있어요.</p>:<>
 <section className="mb-summary"><small>WEEKLY DEBATE · 이번 주 논쟁 · 게시 {d.publishedOn}{d.dataAsOf?' · 자료 기준 '+d.dataAsOf:''}</small><h2>{d.title}</h2>{d.background&&<p>{d.background}</p>}{!!d.keywords.length&&<div className="mb-keywords">{d.keywords.map(k=><b key={k}>#{k}</b>)}</div>}</section>
 {hasRound2&&<div className="mb-filters">{['ROUND 1 — 주장과 판단 근거','ROUND 2 — 질문과 반론'].map((s,i)=><button key={s} aria-pressed={round===i+1} onClick={()=>setRound(i+1)}>{s}</button>)}</div>}
 <div className="mb-two">{d.perspectives.map(p=><PersonaColumn key={p.id} id={p.id} lens={p.criterion}><div key={round} className="mb-fade">{round===1||!hasRound2?<><p className="mb-claim">{p.text}</p>{!!p.reasons.length&&<ul>{p.reasons.map(r=><li key={r}>{r}</li>)}</ul>}</>:p.ask?<><small>{d.perspectives.find(x=>x.id===p.target)?.name}에게 묻습니다</small><p className="mb-claim">{p.ask}</p>{p.reply&&<p>{d.perspectives.find(x=>x.id===p.target)?.name}: {p.reply}</p>}</>:<p className="mb-state">이번 주 맞대결에는 참여하지 않았어요.</p>}</div></PersonaColumn>)}</div>
 <small>{d.disclaimer||'투자 철학을 바탕으로 재구성한 AI 논쟁이며 실제 인물의 발언이 아닙니다.'}</small>
 {d.summary&&(d.summary.agree?.length||d.summary.disagree?.length||d.summary.settle?.length)?<section className="mb-section"><h2>논쟁 정리</h2>{d.summary.headline&&<p>{d.summary.headline}</p>}<div className="mb-two">{([['같이 본 점',d.summary.agree],['갈린 점',d.summary.disagree],['판단을 가를 자료',d.summary.settle]] as const).filter(([,v])=>v?.length).map(([k,v])=><div key={k}><h3>{k}</h3><ul>{v!.map(x=><li key={x}>{x}</li>)}</ul></div>)}</div></section>:null}
 {d.comparison.length>0&&<section className="mb-section"><h2>논쟁의 핵심 쟁점</h2><div className="mb-scroll"><table><thead><tr><th>비교 항목</th>{d.perspectives.map(p=><th key={p.id} style={{color:'color-mix(in srgb,'+p.color+' 75%,var(--text))'}}>{p.name}</th>)}</tr></thead><tbody>{d.comparison.map(([label,...values])=><tr key={label}><th>{label}</th>{values.map((v,i)=><td key={i}>{v}</td>)}</tr>)}</tbody></table></div></section>}
 {!!d.sources.length&&<section className="mb-section"><h2>관련 기사</h2><ul>{d.sources.map(x=><li key={x.title}>{x.url?<a href={x.url} target="_blank" rel="noreferrer">{x.title}</a>:x.title}</li>)}</ul></section>}
 {d.question&&<section className="mb-reflect"><h2><Lightbulb size={22}/> 내 판단에 적용해 봐요</h2><h3>{d.question}</h3><div className="mb-two">{d.perspectives.map(p=><span key={p.id}><i style={{background:p.color}}/>{p.criterion}</span>)}</div><small>하나의 정답을 찾기보다는 각 판단 기준의 근거와 한계를 생각해 보세요.</small></section>}</>}</section>
}
