import {useState} from 'react'
import {CalendarDays,ChartLine,ChevronLeft,ChevronRight,ClipboardList,History,Scale,Search,Shuffle} from 'lucide-react'
import {getHistory,startRun,randomScenario,searchStocks,selectableDates,type Mode,type Stock} from './data'
import {useApi} from '../api/hooks'
import {IntroChart} from './Charts'
import {percent,runLink} from './Common'

function TradingCalendar({dates,value,onChange}:{dates:string[];value:string;onChange:(date:string)=>void}){
 const months=[...new Set(dates.map(d=>d.slice(0,7)))].sort()
 const [open,setOpen]=useState(false),[page,setPage]=useState(Math.max(0,months.indexOf(value.slice(0,7))))
 const month=months[page],start=month?new Date(month+'-01T12:00:00Z'):null
 const count=start?new Date(Date.UTC(start.getUTCFullYear(),start.getUTCMonth()+1,0)).getUTCDate():0
 return <div className="sim-field"><b>과거 기준 날짜</b><button className="sim-input" disabled={!month} aria-expanded={open} onClick={()=>setOpen(!open)}><CalendarDays size={18}/>{value||'날짜 선택'}</button>
 {open&&month&&<div className="sim-pop sim-calendar" onKeyDown={e=>{if(e.key==='Escape')setOpen(false)}}><div><button aria-label="이전 달" disabled={!page} onClick={()=>setPage(page-1)}><ChevronLeft/></button><strong>{month.replace('-','년 ')}월</strong><button aria-label="다음 달" disabled={page===months.length-1} onClick={()=>setPage(page+1)}><ChevronRight/></button></div><section>{'일월화수목금토'.split('').map(v=><small key={v}>{v}</small>)}{Array.from({length:start!.getUTCDay()},(_,i)=><span key={'s'+i}/>)}{Array.from({length:count},(_,i)=>{const date=month+'-'+String(i+1).padStart(2,'0');return <button key={date} aria-label={date} aria-pressed={date===value} disabled={!dates.includes(date)} onClick={()=>{onChange(date);setOpen(false)}}>{i+1}</button>})}</section></div>}</div>
}
function Setup(){
 const [mode,setMode]=useState<Mode>('직접 선택'),[stock,setStock]=useState<Stock>(),[date,setDate]=useState(''),[query,setQuery]=useState(''),[open,setOpen]=useState(false)
 const found=useApi(open?()=>searchStocks(query):null,[query,open]),options=found.data??[]
 const dates=useApi(stock?()=>selectableDates(stock.code):null,[stock?.code])
 const [busy,setBusy]=useState(false),[error,setError]=useState('')
 async function start(){
  setError('')
  if(mode==='직접 선택'){if(stock&&date)location.hash=runLink(startRun({stockId:stock.code,name:stock.name,market:stock.market},date,mode).id);return}
  setBusy(true)
  try{const s=await randomScenario();location.hash=runLink(startRun(s,s.date,mode).id)}catch(e){setError(e instanceof Error?e.message:'시뮬레이션을 시작하지 못했어요.')}finally{setBusy(false)}
 }
 return <section className="sim-setup"><h2>새로운 시뮬레이션</h2><div className="sim-modes">{(['직접 선택','랜덤 선택'] as const).map(m=><button aria-pressed={mode===m} key={m} onClick={()=>{setMode(m);setOpen(false)}}>{m}</button>)}</div>
 <div className="sim-fields">{mode==='직접 선택'?<><div className="sim-field" onBlur={e=>{if(!e.currentTarget.contains(e.relatedTarget))setOpen(false)}}><label htmlFor="sim-search">종목 선택</label><div className="sim-input"><Search size={18}/><input id="sim-search" autoComplete="off" placeholder="종목명 또는 종목 코드 검색" value={query} onFocus={()=>setOpen(true)} onKeyDown={e=>{if(e.key==='Escape')setOpen(false);if(e.key==='ArrowDown'){e.preventDefault();e.currentTarget.closest('.sim-field')?.querySelector('button')?.focus()}}} onChange={e=>{setQuery(e.target.value);setStock(undefined);setDate('');setOpen(true)}}/></div>
 {open&&<div className="sim-pop">{!found.data?<p>{found.error?'종목을 불러오지 못했어요.':'불러오는 중이에요.'}</p>:options.length?options.map(s=><button key={s.id} onClick={()=>{setStock(s);setQuery(s.name);setDate('');setOpen(false)}}><b>{s.name}</b> <small>{s.code} · {s.market}</small></button>):<p>검색 결과가 없습니다.</p>}</div>}</div>
 <TradingCalendar key={(stock?.id||'empty')+(dates.data?.length??0)} dates={dates.data??[]} value={date} onChange={setDate}/><small className="sim-range-note">2023년 1월 1일 이후 거래일만 고를 수 있어요(그 전은 시세 자료가 부족해요).</small></>:<div className="sim-random"><Shuffle/><b>어떤 시장 상황을 만나게 될까요?</b><p>이용 가능한 과거 데이터에서 종목과 날짜를 무작위로 선택합니다.</p></div>}</div>
 <div className="sim-horizon"><span>결과 확인 기간</span><b>4주 뒤</b></div><button className="primary sim-action" disabled={busy||(mode==='직접 선택'&&(!stock||!date))} onClick={start}>시뮬레이션 시작하기</button>{error&&<p role="alert">{error}</p>}<small>실제 자금을 사용하지 않는 교육용 시뮬레이션입니다.</small></section>
}
const steps=[[CalendarDays,'과거 시점 선택','종목과 날짜를 선택해요.'],[ChartLine,'시장 정보 확인','당시 시장을 분석해요.'],[ClipboardList,'투자 판단','나의 판단을 기록해요.'],[Scale,'결과 비교','페르소나와 결과를 비교해요.']] as const
function SimulationHistory(){
 const [all,setAll]=useState(false),runs=getHistory()
 return <section><div className="sim-between"><h2>나의 시뮬레이션 기록</h2><button className="sim-link" onClick={()=>setAll(!all)} aria-expanded={all}>{all?'최근 기록 보기':'전체 기록 보기'}</button></div>
 {runs.length?<div className="sim-table"><table><thead><tr>{['종목명','기준 날짜','진행 상태','4주간 주가 변화율','기록 확인'].map(t=><th key={t}>{t}</th>)}</tr></thead><tbody>{(all?runs:runs.slice(0,5)).map(r=><tr key={r.id}><td>{r.name??r.stockId}</td><td>{r.date}</td><td>{r.status}</td><td>{r.status==='완료'&&r.change!=null?percent(r.change):'—'}</td><td><a href={runLink(r.id)}>{r.status==='완료'?'결과 보기':'이어서 진행'}</a></td></tr>)}</tbody></table></div>:<div className="sim-empty"><History/><b>아직 진행한 시뮬레이션이 없어요.</b><p>첫 번째 시뮬레이션을 시작해 보세요.</p></div>}</section>
}
export function SimulationStart(){
 return <main className="sim"><header><h1>과거 시뮬레이션</h1><p>과거의 시장으로 돌아가 나만의 투자 판단을 내려보세요.</p></header><div className="sim-start-grid"><section className="sim-intro"><small>HISTORICAL SIMULATION</small><h2>그때의 당신이라면,<br/><em>어떤 판단을 내렸을까요?</em></h2><IntroChart/><p>미래의 결과를 모르는 상태에서 당시의 뉴스, 공시, 주가 정보를 바탕으로 판단해 보세요.</p></section><Setup/></div>
 <section><h2>시뮬레이션 이용 방법</h2><ol className="sim-steps">{steps.map(([Icon,title,desc],i)=><li key={title}><i><Icon/></i><small>STEP 0{i+1}</small><b>{title}</b><p>{desc}</p></li>)}</ol></section><SimulationHistory/><small>과거 실제 종가와 공시로 구성한 교육용 시뮬레이션입니다. 기록은 이 브라우저에서 확인할 수 있습니다.</small></main>
}
