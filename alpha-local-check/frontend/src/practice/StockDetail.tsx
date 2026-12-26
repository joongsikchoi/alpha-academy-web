import {useState,useEffect} from 'react'
import {ArrowLeft,Info} from 'lucide-react'
import {StockChart} from '../sim/Charts'
import {Fold,bigWon,perShare,ratio} from '../sim/Common'
import {investors} from '../explore/investors'
import {personaBackground} from '../sim/palette'
import {loadAnalyses,loadNews,metricHelp,quoteFrom,useBars,useProfile,type Quote,type Stock} from './stocks'
import type {Financial,StockProfile} from '../api/types'
import {useApi,useLoggedIn} from '../api/hooks'
import {explore,trade,drawerLink,stockLink,money,signed,direction} from './links'
import {useAccountState} from './store'
import {TradingDrawer} from './TradingDrawer'
import {Favorite} from './PracticeLayout'
import {OpinionText} from './OpinionText'
/** 퀀트 2인 카드가 없는 종목 안내(12-14) */
const QUANT_EMPTY:Record<string,string>={
 'cliff-asness':'애스니스 규칙은 PBR(주가순자산비율)과 1년치 시세가 있어야 계산돼요. 자본잠식 등으로 PBR이 없거나 상장한 지 1년이 안 된 종목은 결과가 없어요.',
 'richard-dennis':'데니스 규칙은 매주 금요일 장 마감 자료로 계산해요. 최근 60거래일 시세가 끊김 없이 있어야 해서, 상장한 지 얼마 안 됐거나 거래정지가 있었던 종목은 결과가 없을 수 있어요.'}
function RedirectTo({to}:{to:string}){useEffect(()=>{location.hash=to},[to]);return null}
const labels=['기업 개요','재무 정보','뉴스·공시','페르소나 분석']
function Metrics({s,q,profile}:{s:Stock;q:Quote;profile?:StockProfile}){
 const [tip,setTip]=useState(''),m=profile?.metric,f=profile?.financials[0]
 const rows=[['marketCap','시가총액',bigWon(m?.marcap)],['volume','거래량',q.volume.toLocaleString('ko-KR')+'주'],['per','PER',m?.per==null?'—':m.per+'배'],['pbr','PBR',m?.pbr==null?'—':m.pbr+'배'],['bps','BPS',m?.bps==null?'—':money(m.bps)],['roe','ROE',ratio(f?.roe)],['dividendYield','배당수익률',ratio(f?.dividend_yield)]]
 const help=(id:string)=>id==='roe'&&profile?.formulas?`${metricHelp[id]} ${profile.formulas.roe}`:id==='dividendYield'&&profile?.formulas?`${metricHelp[id]} ${profile.formulas.dividend_yield}`:metricHelp[id]
 return <div><section className="pr-metrics"><h2>주요 투자 지표</h2>{rows.map(([id,label,value])=><div key={id}><span>{label} <button aria-label={label+' 설명'} aria-expanded={tip===id} onMouseEnter={()=>setTip(id)} onMouseLeave={()=>setTip('')} onFocus={()=>setTip(id)} onBlur={()=>setTip('')} onClick={()=>setTip(id)} onKeyDown={e=>{if(e.key==='Escape')setTip('')}}><Info size={15}/></button></span><b>{value}</b>{tip===id&&<p role="tooltip">{help(id)}</p>}</div>)}{m&&<small>시가총액·PER·PBR·BPS는 {m.date} 기준(월말){f?` · ROE·배당수익률은 ${f.year}년 사업보고서 기준`:''} · —는 값 없음</small>}</section><a className="primary pr-wide" href={stockLink(s.code)+'&trade=1'}>가상 매매하기</a><small className="pr-center">실제 자금은 사용되지 않아요.</small></div>
}
function Financials({profile,error}:{profile?:StockProfile;error:boolean}){
 const data=profile?.financials??[]
 const rows:[string,(d:Financial)=>string][]=[['매출액',d=>bigWon(d.revenue)],['영업이익',d=>bigWon(d.operating_income)],['당기순이익',d=>bigWon(d.net_income)],['자산총계',d=>bigWon(d.assets)],['부채총계',d=>bigWon(d.liabilities)],['자본총계',d=>bigWon(d.equity)],['유형자산',d=>bigWon(d.ppe)],['설비투자(유형자산 취득)',d=>bigWon(d.capex)],['ROE',d=>ratio(d.roe)],['주당 현금배당금(보통주)',d=>perShare(d.dps)],['배당수익률',d=>ratio(d.dividend_yield)]]
 return <><h2>기업의 재무 현황</h2>{!profile?<p role="status">{error?'재무 정보를 불러오지 못했어요.':'불러오는 중이에요.'}</p>:data.length?<><small>{profile.source.financials} · 연도 아래는 공시일</small><div className="pr-scroll"><table><thead><tr><th>항목</th>{data.map(d=><th key={d.year}>{d.year}년 ({d.standard})<br/><small>{d.disclosed}</small></th>)}</tr></thead><tbody>{rows.map(([n,v])=><tr key={n}><th>{n}</th>{data.map(d=><td key={d.year}>{v(d)}</td>)}</tr>)}</tbody></table></div>{profile.formulas&&<small>{profile.formulas.roe} · {profile.formulas.dividend_yield} · —는 값 없음</small>}</>:<p>재무 정보가 없습니다.</p>}</>
}
export function StockDetail({stock:s,params}:{stock:Stock;params:URLSearchParams}){
 const [tab,setTab]=useState(params.get('tab')||labels[0]),bars=useBars(s.code),q=quoteFrom(s.code,bars.data??[]),profileR=useProfile(s.code),profile=profileR.data?.code===s.code?profileR.data:undefined
 const newsR=useApi(()=>loadNews(s.code),[s.code]),news=newsR.data??[],loggedIn=useLoggedIn(),analysesR=useApi(()=>loadAnalyses(s.code),[s.code,loggedIn]),analyses=analysesR.data??[]
 const back=new URLSearchParams(params);back.delete('stock');back.delete('tab')
 const {account}=useAccountState(),tradeOpen=params.get('trade')==='1'
 const closeTrade=()=>{const q=new URLSearchParams(params);q.delete('trade');location.hash=explore+'?'+q}
 return <>{tradeOpen&&(account?<TradingDrawer key={s.code} account={account} stock={s} onClose={closeTrade} onDone={msg=>{sessionStorage.setItem('pr-trade-done',msg);location.hash=trade}}/>:<RedirectTo to={drawerLink(s.code)}/>)}<div className="pr-between"><a className="pr-link" href={explore+(back.size?'?'+back:'')}><ArrowLeft size={16}/>종목 탐색</a><Favorite code={s.code} full/></div>
 <header className="pr-between pr-stockhead"><div className="pr-identity"><i>{(s.english||s.name).charAt(0)}</i><div><h1>{s.name}</h1><p>{s.code} · {s.market} · {s.industry}</p></div></div>{q?<div className="pr-price"><strong>{money(q.price)}</strong><b className={direction(q.change)}>{q.change>0?'▲':q.change<0?'▼':'보합'} {money(Math.abs(q.change))} ({signed(q.changeRate)}%)</b><small>{q.asOf.slice(0,10)} 종가 · 실시간 주가 아님</small></div>:<div className="pr-price"><small>{bars.error?'시세를 불러오지 못했어요.':bars.loading?'시세를 불러오는 중이에요.':'시세 자료가 없어요.'}</small></div>}</header>
 {q&&<div className="pr-detail-grid"><StockChart practice drawKey={s.code} history={bars.data!}/><Metrics s={s} q={q} profile={profile}/></div>}
 <div className="pr-tabs pr-equal">{labels.map(t=><button key={t} aria-pressed={tab===t} onClick={()=>setTab(t)}>{t}</button>)}</div><section className="pr-tabpanel">
 {tab===labels[0]?<><h2>어떤 기업인가요?</h2><p>{profile?profile.overview:profileR.error?'기업 정보를 불러오지 못했어요.':'불러오는 중이에요.'}</p><div className="pr-info">{[['주요 사업',s.business],['소속 시장',s.market],['산업 분류',s.industry],['기업 정보',s.info]].map(([a,b])=><div key={a}><small>{a}</small><b>{b}</b></div>)}</div></>:tab===labels[1]?<Financials profile={profile} error={!!profileR.error}/>:tab===labels[2]?<><h2>뉴스·공시</h2>{newsR.loading&&!newsR.data?<p role="status">불러오는 중이에요.</p>:news.length?news.map(n=><Fold key={n.id} label={<span><small>{n.type} · {n.date.slice(0,10)} · {n.source}</small><b>{n.title}</b></span>}>{n.summary&&<p>{n.summary}</p>}{n.url&&<a href={n.url} target="_blank" rel="noreferrer">원문 보기</a>}</Fold>):<p>관련 뉴스와 공시가 없습니다.</p>}</>:<><h2>여섯 가지 관점에서 바라보기</h2><p>해당 종목에 대한 AI 페르소나별 분석을 확인하는 공간입니다.</p><div className="pr-people">{investors.map(p=>{const a=analyses.find(v=>v.personaId===p.id);return <article key={p.id} style={{background:personaBackground[p.id]}}><h3 style={{color:p.color}}>{p.name}</h3>{a?.text&&a.updatedAt&&<small className="pr-updated">갱신 {a.updatedAt}{a.asOf&&a.asOf!==a.updatedAt?` · 자료 기준 ${a.asOf}`:''}{a.writer?` · ${a.writer}`:''}</small>}{a?.meetsCriteria!=null&&<span className={'pr-badge'+(a.meetsCriteria?' pr-met':'')}>{a.meetsCriteria?'기준 충족':'기준 미충족'}</span>}{a?.text?<OpinionText text={a.text} points={a.points}>{a.sources.length>0&&<small className="pr-sources">출처: {a.sources.map((s,i)=><span key={i}>{i>0&&' · '}{s.url?<a href={s.url} target="_blank" rel="noopener noreferrer">{s.title}</a>:s.title}</span>)}</small>}</OpinionText>:<p className="pr-opinion">{a?.status==='login'?'로그인하면 볼 수 있어요.':a?.status==='insufficient'?'분석에 필요한 데이터가 부족합니다.':QUANT_EMPTY[p.id]??'분석 준비 중'}</p>}</article>})}</div><small>실제 투자자의 투자 철학을 참고한 AI 교육용 분석이며, 실제 투자자의 의견이나 투자 권유가 아닙니다.</small></>}</section></>
}
