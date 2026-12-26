import {useEffect,useState,type CSSProperties} from 'react'
import {ArrowLeft,CheckCircle2,NotebookPen} from 'lucide-react'
import {getPast,getResult,personaBackground,type Run} from './data'
import {useApi} from '../api/hooks'
import {investors,approaches} from '../explore/investors'
import {StockChart} from './Charts'
import {Fold,simHome,won,percent} from './Common'
import {OpinionText,Point} from '../practice/OpinionText'
type Outcome=Awaited<ReturnType<typeof getResult>>
function PersonaComparison({data}:{data:Outcome}){
 return <section className="sim-compare"><h2>같은 시장, 서로 다른 판단.</h2><p>당신과 같은 시점에서 여섯 명의 페르소나는 어떤 판단을 내렸을까요?</p>
 {approaches.map(group=><section key={group}><h3>{group}</h3><div className="sim-people">{investors.filter(p=>p.approach===group).map(p=>{
 const a=data.analyses.find(v=>v.personaId===p.id)
 return <article key={p.id} style={{'--persona':p.color,backgroundColor:personaBackground[p.id]} as CSSProperties}><header><b>{p.name}</b>{a?.signal?<strong>{a.signal}</strong>:null}</header>{a?.summary?<OpinionText text={a.summary}/>:<p>분석 자료가 없습니다.</p>}{a&&(a.detail||a.sources.length>0)&&<Fold label={<span>분석 근거</span>} more="자세히 보기">{a.points?.length?<ul className="op-points">{a.points.map((t,i)=><Point key={i} text={t}/>)}</ul>:<p className="sim-detail">{a.detail}</p>}<small>{a.sources.join(' · ')}</small></Fold>}</article>
 })}</div></section>)}<small>실제 투자자의 투자 철학을 참고한 AI 교육용 분석이며, 실제 투자자의 의견이나 투자 권유가 아닙니다.</small></section>
}
export function SimulationResult({run,reveal}:{run:Run;reveal:boolean}){
 const [data,setData]=useState<Outcome>(),[error,setError]=useState(false),[note,setNote]=useState(false),[attempt,setAttempt]=useState(0)
 const [visible,setVisible]=useState(!reveal||matchMedia('(prefers-reduced-motion: reduce)').matches)
 const [message,setMessage]=useState('')
 useEffect(()=>{let active=true;setError(false);getResult(run.id).then(d=>{if(active)setData(d)}).catch(e=>{if(active){setError(true);setMessage(e instanceof Error?e.message:'')}});return ()=>{active=false}},[run.id,attempt])
 const pastR=useApi(()=>getPast(run),[run.id]),past=pastR.data
 const noteHandler=()=>setNote(true)
 return <main className="sim"><div className="sim-between"><a className="sim-back" href={simHome}><ArrowLeft size={17}/>과거 시뮬레이션으로 돌아가기</a><b className="sim-done"><CheckCircle2 size={16}/>시뮬레이션 완료</b></div><header><h1>시뮬레이션 결과</h1><p>당신의 투자 판단을 돌아보고 새로운 관점을 발견해 보세요.</p></header>
 {!data||!past?(error?<p role="alert">결과를 불러오지 못했습니다. {message} <button onClick={()=>setAttempt(a=>a+1)}>다시 시도</button></p>:<p role="status">결과를 불러오는 중입니다.</p>):<>
 <div className="sim-stock"><b>{past.stock.name}</b> · {past.stock.code} · {past.stock.market}<small>{run.date} ~ {data.endDate} · 종가 기준</small></div>
 <div className="sim-metrics">{[['나의 판단',run.decision],['기준 시점 주가',won(data.basePrice)],['4주 뒤 주가',won(data.endPrice)],['주가 변화율',percent(data.change)]].map(([label,value],i)=><div key={label}><small>{label}</small><strong className={i===3?(data.change>=0?'sim-up':'sim-down'):''}>{i<2||visible?value:'—'}</strong></div>)}</div>
 <section><StockChart history={past.bars} future={data.future} reveal={reveal} onRevealEnd={()=>setVisible(true)}/></section>
 <Fold label={<span><NotebookPen size={18}/> 내가 작성한 투자 판단 근거</span>} more="다시 보기"><p className="sim-verbatim">{run.reason}</p></Fold>
 {visible&&<div className={reveal?'sim-arrive':''}><PersonaComparison data={data}/><section className="sim-news"><h2>판단 이후 4주간의 주요 소식</h2>{data.news.length?data.news.map(n=><article key={n.id}><small>{n.date.slice(0,10)} · {n.type} · {n.source}</small><h3>{n.title}</h3><p>{n.summary}</p>{n.url&&<a href={n.url} rel="noreferrer" target="_blank">원문 보기</a>}</article>):<p>해당 기간에 등록된 주요 소식이 없습니다.</p>}</section>
 <section className="sim-reflect"><h2>나의 투자 판단 돌아보기</h2><h3>내가 주목한 관점</h3><p className="sim-verbatim">{data.reflection.focus}</p><h3>함께 생각해 볼 다른 관점</h3><ul>{data.reflection.questions.map(q=><li key={q}>{q}</li>)}</ul><small>다양한 관점을 통해 나만의 투자 기준을 만들어 보세요.</small></section>
 <div className="sim-actions"><a className="secondary" href={simHome}>다른 시뮬레이션 시작</a><button className="primary" onClick={noteHandler}>내 노트에 기록하기</button></div>{note&&<p role="status">투자 노트 연결을 준비하고 있습니다.</p>}</div>}</>}</main>
}
