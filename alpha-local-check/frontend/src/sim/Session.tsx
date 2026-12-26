import {useState} from 'react'
import {ArrowLeft,LockKeyhole,Minus,TrendingDown,TrendingUp} from 'lucide-react'
import {Fold,bigWon,perShare,percent,ratio,simHome,won} from './Common'
import type {Financial} from '../api/types'
import {getPast,saveDraft,submitRun,type Decision,type Run} from './data'
import {useApi} from '../api/hooks'
import {StockChart} from './Charts'
type Past=Awaited<ReturnType<typeof getPast>>
const indexName:Record<string,string>={KOSPI:'코스피',KOSDAQ:'코스닥'}
const tone=(v:number|null|undefined)=>v==null||v===0?'':v>0?'sim-up':'sim-down'
const change=(v:number|null|undefined)=>v==null?'—':percent(v)
function Trend({past}:{past:Past}){
 const t=past.trend
 if(!t)return <p>시장 동향을 불러오지 못했어요.</p>
 if(!t.items.length)return <p>그 시점의 시장 동향 자료가 없어요.</p>
 const codes=Object.keys(t.items[0].indices).sort().reverse()
 return <><div className="sim-table"><table><thead><tr><th>거래일</th>{codes.map(c=><th key={c}>{indexName[c]??c}</th>)}<th>상승 · 보합 · 하락 종목</th><th>업종 평균{t.sector?' ('+t.sector+')':''}</th></tr></thead>
 <tbody>{t.items.map(d=><tr key={d.date}><td>{d.date}</td>{codes.map(c=>{const x=d.indices[c];return <td key={c}>{x?<>{x.close.toLocaleString('ko-KR',{maximumFractionDigits:2})} <span className={tone(x.change_pct)}>{change(x.change_pct)}</span></>:'—'}</td>})}<td>{d.breadth.up.toLocaleString()} · {d.breadth.flat.toLocaleString()} · {d.breadth.down.toLocaleString()}</td><td className={tone(d.sector?.avg_change_pct)}>{change(d.sector?.avg_change_pct)}</td></tr>)}</tbody></table></div>
 <small>기준 시점까지 최근 {t.items.length}거래일 · 출처 {t.source} · {t.note}</small></>
}
const finRows:[string,(f:Financial)=>string][]=[['매출액',f=>bigWon(f.revenue)],['영업이익',f=>bigWon(f.operating_income)],['당기순이익',f=>bigWon(f.net_income)],['자산총계',f=>bigWon(f.assets)],['부채총계',f=>bigWon(f.liabilities)],['자본총계',f=>bigWon(f.equity)],['유형자산',f=>bigWon(f.ppe)],['설비투자',f=>bigWon(f.capex)],['ROE',f=>ratio(f.roe)],['주당 현금배당금(보통주)',f=>perShare(f.dps)],['배당수익률',f=>ratio(f.dividend_yield)],['공시일',f=>f.disclosed]]
function Company({past}:{past:Past}){
 const p=past.profile
 if(!p)return <p>기업 정보를 불러오지 못했어요.</p>
 const m=p.metric,f0=p.financials[0]
 return <div className="sim-company"><h3>기업 개요</h3><p>{p.overview}</p><small>{p.classification_note}</small>
 <h3>당시 투자 지표</h3>{m?<><div className="sim-table"><table><thead><tr>{['시가총액','상장 주식 수','PER','PBR','BPS','ROE','배당수익률'].map(h=><th key={h}>{h}</th>)}</tr></thead><tbody><tr><td>{bigWon(m.marcap)}</td><td>{m.shares.toLocaleString('ko-KR')}주</td><td>{m.per==null?'—':m.per+'배'}</td><td>{m.pbr==null?'—':m.pbr+'배'}</td><td>{m.bps==null?'—':won(m.bps)}</td><td>{ratio(f0?.roe)}</td><td>{ratio(f0?.dividend_yield)}</td></tr></tbody></table></div><small>{m.date} 기준(직전 월말) · {p.source.metric}{f0?` · ROE·배당수익률은 ${f0.year}년 사업보고서 기준`:''} · —는 값 없음(적자 등)</small></>:<p>그 시점의 투자 지표 자료가 없어요.</p>}
 <h3>당시 공개된 재무 정보</h3>{p.financials.length?<><div className="sim-table"><table><thead><tr><th>항목</th>{p.financials.map(f=><th key={f.year}>{f.year}년 ({f.standard})</th>)}</tr></thead><tbody>{finRows.map(([n,v])=><tr key={n}><th>{n}</th>{p.financials.map(f=><td key={f.year}>{v(f)}</td>)}</tr>)}</tbody></table></div><small>기준 시점까지 공시된 사업보고서만 · {p.source.financials} · 설비투자는 유형자산 취득액{p.formulas?` · ${p.formulas.roe} · ${p.formulas.dividend_yield}`:''}</small></>:<p>그 시점까지 공개된 재무 자료가 없어요.</p>}</div>
}
const infoTabs=['시장 동향','기업 공시','기업 정보'] as const
function MarketInformation({past}:{past:Past}){
 const [tab,setTab]=useState<typeof infoTabs[number]>('시장 동향')
 return <section><h2>당시 시장 정보</h2><div className="sim-tabs">{infoTabs.map(t=><button key={t} aria-pressed={tab===t} onClick={()=>setTab(t)}>{t}</button>)}</div>
 {tab==='시장 동향'?<Trend past={past}/>:tab==='기업 정보'?<Company past={past}/>:past.disclosures.length?past.disclosures.map(n=><Fold key={n.id} label={<span><small>{n.date.slice(0,10)} · {n.source} · {n.type}</small><b>{n.title}</b></span>}>{n.url&&<a href={n.url} target="_blank" rel="noreferrer">원문 보기</a>}</Fold>):<p>수집된 공시가 없어요.</p>}</section>
}
const choices=[['매수',TrendingUp,'향후 상승 가능성을 기대해요.'],['관망',Minus,'조금 더 지켜보고 싶어요.'],['매도',TrendingDown,'향후 하락 위험을 우려해요.']] as const
export function SimulationSession({initial,onSubmit}:{initial:Run;onSubmit:()=>void}){
 const [run,setRun]=useState(initial),[busy,setBusy]=useState(false),[error,setError]=useState('')
 const pastR=useApi(()=>getPast(initial),[initial.id]),past=pastR.data
 function draft(decision:Decision|null,reason:string){setRun(saveDraft(run.id,decision,reason))}
 async function submit(){if(!run.decision||!run.reason.trim()||busy)return
 setBusy(true);try{await submitRun(run.id,run.decision,run.reason);onSubmit()}catch{setError('판단을 제출하지 못했습니다. 다시 시도해 주세요.');setBusy(false)}}
 return <main className="sim"><a className="sim-back" href={simHome}><ArrowLeft size={17}/>과거 시뮬레이션으로 돌아가기</a><ol className="sim-progress">{['시점 선택','시장 분석','투자 판단','결과 확인'].map((s,i)=><li key={s} data-active={i===1||i===2}>{s}</li>)}</ol>
 <header className="sim-between"><div><h1>{run.name??run.stockId}</h1><p>{run.stockId} · {run.market??'코스피'}</p></div><div className="sim-date"><small>시뮬레이션 기준 시점</small><strong>{run.date.replaceAll('-','.')}</strong></div></header>
 <div className="sim-session"><div>{past?.bars.length?<><StockChart history={past.bars}/><MarketInformation past={past}/></>:<p role="status">{pastR.error?'당시 자료를 불러오지 못했어요.':'당시 자료를 불러오는 중이에요.'}</p>}</div>
 <aside><h2>나의 투자 판단</h2><p>당신이라면 이 종목을 어떻게 판단할까요?</p><div className="sim-choices">{choices.map(([d,Icon,desc])=><button key={d} aria-pressed={run.decision===d} onClick={()=>draft(d,run.reason)}><Icon/><span><b>{d}</b><small>{desc}</small></span>{run.decision===d&&<b aria-hidden="true">✓</b>}</button>)}</div>
 <small>실제 주문 없이 가상의 판단을 기록합니다.</small><label className="sim-reason">판단 근거<textarea rows={3} value={run.reason} onChange={e=>draft(run.decision,e.target.value)} placeholder="어떤 정보를 바탕으로 판단했나요?"/></label><small>{Array.from(run.reason).length}자</small>
 <div className="sim-reveal-note"><LockKeyhole size={16}/><div><b>제출 후 공개되는 정보</b><p>4주 뒤 주가 흐름 · 6명의 페르소나별 분석</p></div></div><button className="primary sim-action" disabled={busy||!run.decision||!run.reason.trim()} onClick={submit}>판단 제출하기</button>{error&&<p role="alert">{error}</p>}</aside></div></main>
}
