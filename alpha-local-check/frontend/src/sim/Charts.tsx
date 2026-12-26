import {useEffect, useId, useLayoutEffect, useMemo, useRef, useState} from 'react'
import type {KeyboardEvent, MouseEvent, PointerEvent} from 'react'
import {ChartCandlestick, ChartNoAxesCombined, LockKeyhole, Minus, TrendingUp, X} from 'lucide-react'
import {bollinger, rsi, sma, type Num} from './indicators'
import './charts.css'

type Price = {date:string; open:number; high:number; low:number; close:number}
type ChartProps = {
 history:readonly Price[]
 trade?:{date:string;price:number;side:string}
 practice?:boolean
 future?:readonly Price[]
 reveal?:boolean
 onRevealEnd?:()=>void
 /** practice 모드에서 그린 선을 브라우저에 종목별로 저장할 키(보통 종목 코드) */
 drawKey?:string
}

export function IntroChart(){
 return <figure className="sim-intro-chart">
  <svg viewBox="0 0 440 140" role="img" aria-label="선택한 과거 시점에서 멈춘 교육용 주가 그래프">
   {[22,56,90,124].map(y=><line key={y} x1="0" x2="440" y1={y} y2={y} className="sim-intro-grid"/>)}
   <path className="sim-intro-line" pathLength="1" fill="none" d="M1 112 L14 107 23 116 33 95 44 98 55 91 68 101 79 85 90 87 104 66 114 72 126 54 138 68 150 60 163 78 176 81 189 65 200 70 213 49 225 54 237 42 249 45 262 30"/>
   <g className="sim-intro-marker"><line x1="262" x2="262" y1="6" y2="137" strokeDasharray="3 5"/><circle cx="262" cy="30" r="5"/></g>
   <text x="357" y="82" textAnchor="middle" className="sim-intro-question">?</text>
  </svg>
  <figcaption><span>선택한 과거 시점</span><span>아직 알 수 없는 미래</span></figcaption>
 </figure>
}

const money = new Intl.NumberFormat('ko-KR')
const shortDate = (d:string)=>d.slice(5).replace('-','.')
const longDate = (d:string)=>d.replaceAll('-','.')
function periodStart(last:string,months:number){
 const date=new Date(last+'T00:00:00Z')
 const day=date.getUTCDate()
 date.setUTCDate(1)
 date.setUTCMonth(date.getUTCMonth()-months+1,0)
 date.setUTCDate(Math.min(day,date.getUTCDate()))
 return date.toISOString().slice(0,10)
}

type Point={date:string;price:number}
type Drawing={kind:'trend';a:Point;b:Point}|{kind:'hline';price:number}
type Indicator='ma5'|'ma20'|'ma60'|'bb'|'rsi'
const INDICATORS:{id:Indicator;label:string;color:string;note:string}[]=[
 {id:'ma5',label:'이동평균 5일',color:'#d9822b',note:'최근 5거래일 종가의 평균'},
 {id:'ma20',label:'20일',color:'#2e8b57',note:'최근 20거래일 종가의 평균'},
 {id:'ma60',label:'60일',color:'#8a5cd0',note:'최근 60거래일 종가의 평균'},
 {id:'bb',label:'볼린저 밴드',color:'#3a7bd5',note:'20일 이동평균 ± 2표준편차. 가격이 움직인 폭을 나타내는 지표'},
 {id:'rsi',label:'RSI',color:'#c0567a',note:'14일 동안 상승폭과 하락폭의 상대 크기를 0~100으로 나타낸 지표'},
]
function stored<T>(key:string,fallback:T):T{try{const v=localStorage.getItem(key);return v?JSON.parse(v) as T:fallback}catch{return fallback}}
function store(key:string,value:unknown){try{localStorage.setItem(key,JSON.stringify(value))}catch{/* 저장 불가 */}}
const IND_KEY='alpha.chart.indicators',drawStoreKey=(k:string)=>'alpha.chart.drawings.'+k

export function StockChart({history,trade,practice=false,future,reveal=false,onRevealEnd,drawKey}:ChartProps){
 const [months,setMonths]=useState(trade?1:3)
 const [candles,setCandles]=useState(false)
 const [cursor,setCursor]=useState<number|null>(null)
 const [width,setWidth]=useState(680)
 const [animating,setAnimating]=useState(()=>Boolean(reveal&&future?.length&&!window.matchMedia('(prefers-reduced-motion: reduce)').matches))
 const wrapper=useRef<HTMLDivElement>(null)
 const descriptionId=useId()
 const finish=useRef(onRevealEnd)
 const [shown,setShown]=useState<Indicator[]>(()=>practice?stored<Indicator[]>(IND_KEY,[]):[])
 const [tool,setTool]=useState<'trend'|'hline'|null>(null)
 const [draft,setDraft]=useState<Point|null>(null)
 const [drawings,setDrawings]=useState<Drawing[]>(()=>practice&&drawKey?stored<Drawing[]>(drawStoreKey(drawKey),[]):[])
 const clipId=useId()
 const series=useMemo(()=>{
  const closes=history.map(p=>p.close)
  return {ma5:sma(closes,5),ma20:sma(closes,20),ma60:sma(closes,60),bb:bollinger(closes,20,2),rsi:rsi(closes,14),index:new Map(history.map((p,i)=>[p.date,i]))}
 },[history])
 useEffect(()=>{if(practice)store(IND_KEY,shown)},[practice,shown])
 useEffect(()=>{if(practice&&drawKey)store(drawStoreKey(drawKey),drawings)},[practice,drawKey,drawings])
 finish.current=onRevealEnd
 useLayoutEffect(()=>{
  const el=wrapper.current
  if(!el)return
  const resize=()=>{if(el.clientWidth)setWidth(el.clientWidth)}
  resize()
  const obs=new ResizeObserver(resize)
  obs.observe(el)
  return ()=>obs.disconnect()
 },[])
 useEffect(()=>{
  if(!reveal)return
  const preference=window.matchMedia('(prefers-reduced-motion: reduce)')
  let done=false
  const complete=()=>{
   if(done)return
   done=true
   setAnimating(false)
   finish.current?.()
  }
  const check=()=>{if(preference.matches)complete()}
  const timer=window.setTimeout(complete,preference.matches?0:1430)
  preference.addEventListener('change',check)
  return ()=>{window.clearTimeout(timer);preference.removeEventListener('change',check)}
 },[reveal])
 const cutoff=history.at(-1)
 if(!cutoff)return <p>{trade?'현재 확인할 수 있는 주가 데이터가 없어요.':'차트 데이터가 없습니다.'}</p>
 const start=periodStart(trade?.date??cutoff.date,months)
 const past=history.filter(row=>row.date>=start&&row.date<=(trade?.date??cutoff.date))
 const after=trade?history.filter(row=>row.date>trade.date):future?.filter(row=>row.date>cutoff.date)??[]
 const result=after.length>0
 const data=[...past,...after]
 if(!data.length)return <section><h2>매매 전후 주가 흐름</h2><p>선택 기간에 확인할 수 있는 주가 데이터가 없어요.</p><button onClick={()=>setMonths(months+12)}>이전 기간 보기</button></section>
 const boundary=past.length-1
 const last=data.length-1
 const limit=animating?boundary:last
 const index=cursor===null?null:Math.max(0,Math.min(limit,cursor))
 const pointed=index===null?null:data[index]
 const pi=index??0
 const tools=practice&&!trade&&!result
 const on=(id:Indicator)=>tools&&shown.includes(id)
 const offset=series.index.get(data[0].date)??0
 const at=(arr:readonly Num[],i:number)=>arr[offset+i]??null
 const showRsi=on('rsi')
 const left=57,right=width-10,top=18,bottom=206,height=showRsi?330:244,rTop=262,rBottom=318
 const extra:Num[]=on('bb')?data.flatMap((_,i)=>[at(series.bb.upper,i),at(series.bb.lower,i)]):[]
 for(const id of ['ma5','ma20','ma60'] as const)if(on(id))data.forEach((_,i)=>extra.push(at(series[id],i)))
 const bounds=extra.filter((v):v is number=>v!==null)
 const min=Math.min(trade?.price??Infinity,...data.map(p=>p.low),...bounds)
 const max=Math.max(trade?.price??-Infinity,...data.map(p=>p.high),...bounds)
 const pad=Math.max((max-min)*.08,1)
 const floor=min-pad,ceil=max+pad
 const dates=trade?Array.from(new Set([...data.map(p=>p.date),trade.date])).sort():[]
 const slots=new Map(dates.map((d,i)=>[d,left+(right-left)*i/Math.max(1,dates.length-1)]))
 const marker=trade?slots.get(trade.date)!:0
 const x=(i:number)=>trade?(slots.get(data[i]?.date)??marker):left+(right-left)*i/Math.max(last,1)
 const y=(price:number)=>bottom-(price-floor)/(ceil-floor)*(bottom-top)
 const path=(rows:Price[],offset=0)=>rows.map((p,i)=>(i?'L':'M')+x(offset+i)+' '+y(p.close)).join(' ')
 const linePath=(arr:readonly Num[],scale:(v:number)=>number)=>{let d='',pen=false;data.forEach((_,i)=>{const v=at(arr,i);if(v===null){pen=false;return}d+=(pen?'L':'M')+x(i).toFixed(1)+' '+scale(v).toFixed(1)+' ';pen=true});return d}
 const ry=(v:number)=>rBottom-v/100*(rBottom-rTop)
 const xOf=(date:string)=>x((series.index.get(date)??offset)-offset)
 const priceAt=(py:number)=>floor+(bottom-py)/(bottom-top)*(ceil-floor)
 const addPoint=(p:Point)=>{
  if(tool==='hline'){setDrawings(d=>[...d,{kind:'hline',price:p.price}]);return}
  if(!draft){setDraft(p);return}
  if(draft.date!==p.date)setDrawings(d=>[...d,draft.date<p.date?{kind:'trend',a:draft,b:p}:{kind:'trend',a:p,b:draft}])
  setDraft(null)
 }
 const place=(event:MouseEvent<SVGSVGElement>)=>{
  if(!tool)return
  const box=event.currentTarget.getBoundingClientRect()
  const lx=(event.clientX-box.left)*width/box.width,ly=(event.clientY-box.top)*height/box.height
  if(ly<top||ly>bottom||lx<left-4||lx>right+4)return
  const i=Math.min(last,Math.max(0,Math.round((lx-left)/(right-left)*last)))
  addPoint({date:data[i].date,price:Math.round(priceAt(ly))})
 }
 const trendEnds=(a:Point,b:Point)=>{
  const [p,q]=a.date<b.date?[a,b]:[b,a],x1=xOf(p.date),x2=xOf(q.date),slope=(y(q.price)-y(p.price))/(x2-x1||1)
  return {x1,y1:y(p.price),x2:right,y2:y(p.price)+slope*(right-x1)}
 }
 const hit=(event:PointerEvent<SVGSVGElement>)=>{
  const box=event.currentTarget.getBoundingClientRect()
  const local=(event.clientX-box.left)*width/box.width
  if(trade){setCursor(data.reduce((best,_,i)=>Math.abs(x(i)-local)<Math.abs(x(best)-local)?i:best,0));return}
  setCursor(Math.min(limit,Math.max(0,Math.round((local-left)/(right-left)*last))))
 }
 const keyboard=(event:KeyboardEvent<SVGSVGElement>)=>{
  const current=index??limit
  if(tool&&(event.key==='Enter'||event.key===' ')){event.preventDefault();addPoint({date:data[current].date,price:data[current].close});return}
  if(tool&&event.key==='Escape'){event.preventDefault();setDraft(null);setTool(null);return}
  const target=({'ArrowLeft':current-1,'ArrowRight':current+1,'Home':0,'End':limit} as Record<string,number>)[event.key]
  if(target===undefined)return
  event.preventDefault();setCursor(Math.max(0,Math.min(limit,target)))
 }
 const activeMode=candles?'캔들 차트':'꺾은선 차트'
 const switchName=candles?'꺾은선 차트':'캔들 차트'
 return <section className={'sim-stock-chart'+(animating?' sim-revealing':'')} aria-label={trade?'매매 전후 주가 흐름':practice?'주가 차트':result?'판단 이후 주가 흐름':'과거 주가 차트'}>
  <div className="sim-chart-title"><div>{trade?<h2>매매 전후 주가 흐름</h2>:result?<h2>판단 이후 주가 흐름</h2>:<><small>{practice?longDate(cutoff.date)+' 기준 종가':'기준 시점 주가'}</small><h2>{money.format(cutoff.close)}원</h2></>}</div>
   <button type="button" disabled={animating} onClick={()=>{setCandles(!candles);setCursor(null)}}>{candles?<ChartNoAxesCombined size={16}/>:<ChartCandlestick size={16}/>} {switchName}</button></div>
  <div className="sim-chart-periods" aria-label="차트 조회 기간">{(practice?[1,3,6,12]:[1,3,6]).map(m=><button type="button" key={m} aria-pressed={months===m} disabled={animating} onClick={()=>{setMonths(m);setCursor(null)}}>{m===12?'1년':m+'개월'}</button>)}</div>
  {tools&&<div className="sim-chart-tools">
   <div role="group" aria-label="보조 지표">{INDICATORS.map(o=><button type="button" key={o.id} aria-pressed={shown.includes(o.id)} onClick={()=>setShown(v=>v.includes(o.id)?v.filter(k=>k!==o.id):[...v,o.id])}><i style={{background:o.color}}/>{o.label}</button>)}</div>
   <div role="group" aria-label="선 그리기"><button type="button" aria-pressed={tool==='trend'} onClick={()=>{setTool(tool==='trend'?null:'trend');setDraft(null)}}><TrendingUp size={15}/> 추세선</button><button type="button" aria-pressed={tool==='hline'} onClick={()=>{setTool(tool==='hline'?null:'hline');setDraft(null)}}><Minus size={15}/> 수평선</button>{drawings.length>0&&<button type="button" onClick={()=>{setDrawings([]);setDraft(null)}}>모두 지우기</button>}</div>
  </div>}
  {tools&&<p className="sim-chart-hint" aria-live="polite">{tool==='trend'?(draft?'두 번째 점을 눌러 주세요. (Esc: 그리기 끝내기)':'추세선의 첫 번째 점을 그래프에서 눌러 주세요. 방향키로 날짜를 고르고 Enter로 찍을 수도 있어요.'):tool==='hline'?'수평선을 놓을 가격 위치를 그래프에서 눌러 주세요.':''}</p>}
  <div className="sim-chart-plot" ref={wrapper}>
   <svg key={activeMode} className={tool?'sim-drawing':undefined} style={{height}} viewBox={'0 0 '+width+' '+height} tabIndex={0} role="slider" aria-label={activeMode+' 거래일 탐색'} aria-describedby={descriptionId} aria-valuemin={1} aria-valuemax={limit+1} aria-valuenow={(index??limit)+1} aria-valuetext={longDate(data[index??limit].date)+' 종가 '+money.format(data[index??limit].close)+'원'} onKeyDown={keyboard} onFocus={()=>setCursor(c=>c??limit)} onBlur={()=>setCursor(null)} onPointerMove={hit} onPointerDown={hit} onPointerLeave={()=>setCursor(null)} onClick={place}>
    <defs><clipPath id={clipId}><rect x={left} y={top} width={right-left} height={bottom-top}/></clipPath></defs>
    {result&&<rect className="sim-future-back" x={trade?marker:x(boundary)} y={top} width={right-(trade?marker:x(boundary))} height={bottom-top}/>}
    {practice&&!trade&&!candles&&<path fill="var(--wash)" d={path(past)+' L'+x(boundary)+' '+bottom+' H'+left+' Z'}/>}
    {[0,1,2,3,4].map(i=>{
     const price=ceil-(ceil-floor)*i/4
     return <g key={i}><line className="sim-chart-grid" x1={left} x2={right} y1={y(price)} y2={y(price)}/><text className="sim-chart-tick" x={left-7} y={y(price)+4} textAnchor="end">{money.format(Math.round(price))}</text></g>
    })}
    {on('bb')&&<g className="sim-ind" stroke="#3a7bd5"><path d={linePath(series.bb.upper,y)} strokeDasharray="4 3"/><path d={linePath(series.bb.mid,y)} opacity=".6"/><path d={linePath(series.bb.lower,y)} strokeDasharray="4 3"/></g>}
    {INDICATORS.filter(o=>o.id.startsWith('ma')&&on(o.id)).map(o=><path key={o.id} className="sim-ind" stroke={o.color} d={linePath(series[o.id as 'ma5'],y)}/>)}
    {candles?data.map((p,i)=>{
     const body=Math.max(1,Math.min(12,(right-left)/data.length*.68))
     const color=p.close===p.open?'var(--secondary-text)':p.close>p.open?'#ba3845':'#3069ac'
     return <g key={p.date} opacity={result&&i<boundary?.66:1} fill={color} stroke={color}><line x1={x(i)} x2={x(i)} y1={y(p.high)} y2={y(p.low)}/><rect x={x(i)-body/2} y={y(Math.max(p.open,p.close))} width={body} height={Math.max(1,Math.abs(y(p.open)-y(p.close)))} stroke="none"/></g>
    }):<><path className={'sim-price-line'+(result||trade?' sim-past-line':'')} d={path(past)}/>{result&&<path className="sim-price-line sim-future-line" d={path(past.length?[past[past.length-1],...after]:after,Math.max(0,boundary))} pathLength="1"/>}</>}
    {tools&&<g clipPath={'url(#'+clipId+')'} className="sim-drawn">{drawings.map((d,i)=>d.kind==='hline'?<line key={i} x1={left} x2={right} y1={y(d.price)} y2={y(d.price)} strokeDasharray="6 4"/>:<line key={i} {...trendEnds(d.a,d.b)}/>)}{draft&&<circle cx={xOf(draft.date)} cy={y(draft.price)} r="4"/>}</g>}
    {showRsi&&<g>{[0,30,50,70,100].map(v=><g key={v}><line className="sim-chart-grid" x1={left} x2={right} y1={ry(v)} y2={ry(v)} strokeDasharray={v===30||v===70?'3 3':undefined}/>{v%50!==0||v===50?<text className="sim-chart-tick" x={left-7} y={ry(v)+4} textAnchor="end">{v}</text>:null}</g>)}<text className="sim-chart-tick" x={left} y={rTop-5}>RSI(14)</text><path className="sim-ind" stroke="#c0567a" d={linePath(series.rsi,ry)}/></g>}
    {trade&&<g stroke={trade.side==='매수'?'#C54E4E':'#3567B7'}><line x1={marker} x2={marker} y1={top} y2={bottom} strokeDasharray="3 4"/><circle cx={marker} cy={y(trade.price)} r="4" fill="currentColor" style={{color:trade.side==='매수'?'#C54E4E':'#3567B7'}}/><text x={marker} y={12} textAnchor={marker>(left+right)/2?'end':'start'} className="sim-chart-tick" stroke="none">{trade.date} {trade.side}</text></g>}
    {result&&!trade&&<g className="sim-chart-marker"><line x1={x(boundary)} x2={x(boundary)} y1={top} y2={bottom} strokeDasharray="3 4"/><circle cx={x(boundary)} cy={y(cutoff.close)} r="4"/></g>}
    {pointed&&index!==null&&<g className="sim-chart-marker"><line x1={x(index)} x2={x(index)} y1={top} y2={showRsi?rBottom:bottom} strokeDasharray="2 3"/><circle cx={x(index)} cy={y(pointed.close)} r="4"/></g>}
    <text className="sim-chart-tick" x={left} y={bottom+23}>{shortDate(data[0].date)}</text>
    {result&&!trade&&<text className="sim-chart-tick" x={x(boundary)-4} y={bottom+23} textAnchor="end">{shortDate(cutoff.date)} 판단</text>}
    <text className="sim-chart-tick" x={right} y={result&&right-x(boundary)<55?bottom+35:bottom+23} textAnchor="end">{longDate(data[last].date)}</text>
   </svg>
   <div className="sim-chart-readout" id={descriptionId}>{pointed?<><b>{longDate(pointed.date)}</b>{candles&&<><span>{pointed.close===pointed.open?'보합':pointed.close>pointed.open?'상승':'하락'}</span><span>시가 {money.format(pointed.open)}</span><span>고가 {money.format(pointed.high)}</span><span>저가 {money.format(pointed.low)}</span></>}<span>종가 {money.format(pointed.close)}원</span>{(['ma5','ma20','ma60'] as const).filter(on).map(id=>{const v=at(series[id],pi);return v===null?null:<span key={id}>{id.slice(2)}일 평균 {money.format(Math.round(v))}</span>})}{on('bb')&&at(series.bb.upper,pi)!==null&&<span>밴드 {money.format(Math.round(at(series.bb.lower,pi)!))}~{money.format(Math.round(at(series.bb.upper,pi)!))}</span>}{showRsi&&at(series.rsi,pi)!==null&&<span>RSI {at(series.rsi,pi)!.toFixed(1)}</span>}</>:<span>그래프에 포인터를 올리거나 방향키로 날짜별 주가를 확인하세요.</span>}</div>
  </div>
  {tools&&drawings.length>0&&<ul className="sim-drawn-list" aria-label="그린 선">{drawings.map((d,i)=><li key={i}><span>{d.kind==='hline'?'수평선 '+money.format(d.price)+'원':'추세선 '+shortDate(d.a.date)+' → '+shortDate(d.b.date)}</span><button type="button" aria-label={(d.kind==='hline'?'수평선':'추세선')+' '+(i+1)+' 지우기'} onClick={()=>setDrawings(v=>v.filter((_,k)=>k!==i))}><X size={14}/></button></li>)}</ul>}
  {tools&&(shown.length>0||drawings.length>0)&&<div className="sim-chart-legend">{INDICATORS.filter(o=>shown.includes(o.id)).map(o=><p key={o.id}><i style={{background:o.color}}/><b>{o.id.startsWith('ma')?'이동평균 '+o.id.slice(2)+'일':o.label}</b> {o.note}</p>)}<small>보조 지표와 직접 그린 선은 과거 가격을 정리해 보는 학습용 참고 자료예요. 앞으로의 가격을 알려 주지 않아요.</small></div>}
  {trade&&!after.length&&<p>아직 매매 이후의 주가 데이터가 충분하지 않아요.</p>}
  {!trade&&!practice&&!result&&<p className="sim-chart-lock"><LockKeyhole size={15}/> 기준 시점 이후의 정보는 공개되지 않습니다.</p>}
 </section>
}
