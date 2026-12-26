import type {CSSProperties} from 'react'
import {FileText} from 'lucide-react'
import {marketLink,staleNotice,type Edition} from './market/feed'
import {useEdition} from './market/live'
import {investors} from './explore/investors'
const portraits=import.meta.glob<string>('./assets/portraits/*.webp',{eager:true,query:'?url',import:'default'})
function MarketIssue({edition}:{edition:Edition}){
 return <section className="market"><FileText/><div><div className="marketTitle"><b>{edition.isToday?'오늘의 시장 한눈에 보기':'최근 시장 한눈에 보기'}</b><small>시장 사실 요약 · 해설·전망 아님</small></div><div className="issueSummary">{edition.summary.slice(0,3).map(line=><p key={line}>{line}</p>)}</div><small>자료 기준 {edition.date} · 출처 {edition.source}</small></div><a className="text issueLink" href={marketLink({date:edition.date})}>다른 이슈들도 보기 →</a></section>
}
/** 홈의 오늘의 시장 이슈: 시장 사실 요약 + 관리자가 승인했거나 자동 검사를 통과한 4인 해설. 해설이 없으면 자리만 안내 */
export function DailyBriefing(){
 const r=useEdition(),edition=r.data,stale=edition?staleNotice(edition):null
 if(!edition)return <section className="card dailyBriefing"><div className="sectionHead"><h2>오늘의 시장 이슈</h2></div><p>{r.loading?'불러오는 중이에요.':r.error?'시장 자료를 불러오지 못했어요.':'해당 날짜의 시장 이슈를 준비하고 있어요.'}</p><a className="text" href={marketLink({})}>다른 이슈들도 보기 →</a></section>
 return <section className="card dailyBriefing" aria-label="오늘의 시장 이슈">
  <div className="sectionHead"><h2>오늘의 시장 이슈</h2><small>기준 {edition.date.replaceAll('-','.')} 장 마감 · 평일 15:50 이후 갱신</small></div>
  <MarketIssue edition={edition}/>
  <h3>오늘의 시장을 바라보는 네 가지 관점</h3><p className="sub">같은 시장 상황을 서로 다른 투자 철학으로 살펴보세요.</p>{stale&&<p className="sub">{stale}</p>}
  <div className="briefs">{investors.filter(p=>p.approach==='기업·시장 분석형').map(p=>{
   const view=edition.analyses.find(v=>v.personaId===p.id)
   const portrait=portraits['./assets/portraits/'+p.id+'.webp']
   const copy=<><div className="portrait">{portrait&&<img src={portrait} alt=""/>}</div>
    <div className="briefCopy"><div className="briefIdentity"><strong>{p.name}</strong><h3>{view?.lens||p.lens}</h3></div><p>{view?view.text:'아직 게시된 해설이 없어요.'}</p>{view&&view.asOf!==edition.date&&<small>{view.asOf} 기준</small>}</div></>
   return view?<a key={p.id} className="brief perspective" style={{'--accent':p.color} as CSSProperties} href={marketLink({date:edition.date,persona:p.id})} aria-label={p.name+' 해설 자세히 보기'}>{copy}<span className="briefAction">자세히 보기 →</span></a>
    :<article key={p.id} className="brief perspective" style={{'--accent':p.color} as CSSProperties}>{copy}</article>
  })}</div>
  <p className="briefNotice">투자 철학을 바탕으로 생성하고 표현 검사를 거친 AI 교육용 해설이에요. 실제 투자자의 발언이나 투자 추천이 아니에요.</p>
 </section>
}
