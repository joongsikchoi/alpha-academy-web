import type {CSSProperties} from 'react'
import {href} from './Navigation'
import {useApi,useLoggedIn} from './api/hooks'
import {loadDebates} from './market/debate'

/** 홈의 대가들의 논쟁(주 1회). 로그인한 이용자만 보고, 게시본이 없으면 준비 중 */
export function WeeklyDebate(){
 const loggedIn=useLoggedIn(),r=useApi(loggedIn?()=>loadDebates(1):null,[]),d=loggedIn?r.data?.[0]:undefined
 if(!d)return <section className="weekly" aria-labelledby="weekly-topic"><div className="weeklyHead"><div className="weeklyMeta"><b>대가들의 논쟁</b><span>WEEKLY DEBATE · 주 1회 갱신</span></div>
  <div className="weeklyTopic"><small>이번 주 논쟁 주제</small><h2 id="weekly-topic">{!loggedIn?'로그인하면 이번 주 논쟁을 볼 수 있어요':r.loading?'불러오는 중이에요':r.error?'논쟁을 불러오지 못했어요':'이번 주 논쟁을 준비하고 있어요'}</h2></div></div>{!loggedIn&&<div className="weeklyBody"><div className="weeklyFoot"><a className="primary" href="/login">로그인하기 →</a></div></div>}</section>
 return <section className="weekly" aria-labelledby="weekly-topic">
  <div className="weeklyHead">
   <div className="weeklyMeta"><b>대가들의 논쟁</b><span>WEEKLY DEBATE · 주 1회 갱신</span></div>
   <div className="weeklyTopic"><small>이번 주 논쟁 주제</small><h2 id="weekly-topic">{d.title}</h2>{d.description&&<p>{d.description}</p>}</div>
  </div>
  <div className="weeklyBody"><div className="weeklyGrid">{d.perspectives.slice(0,4).map(p=>
   <article key={p.id} style={{'--accent':p.color} as CSSProperties}><b>{p.name}</b>{p.criterion&&<h3>{p.criterion}</h3>}<p>{p.text}</p></article>
  )}</div>{d.question&&<div className="weeklyReflection"><h3>{d.question}</h3><p>{d.prompt}</p></div>}
  <div className="weeklyFoot"><a className="primary" href={href('투자자 탐구','대가들의 논쟁')+'?'+new URLSearchParams({debate:d.id})}>자세히 보기 →</a><small>게시 {d.publishedOn}<br/>투자 철학을 바탕으로 구성한 AI 교육용 해설이며, 실제 투자자의 발언이 아니에요.</small></div></div>
 </section>
}
