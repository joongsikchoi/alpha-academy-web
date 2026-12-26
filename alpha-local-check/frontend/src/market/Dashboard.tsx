// 오늘의 브리핑(시장 대시보드): /market/today·/market/summary/{날짜}(지수 시가·고가·저가·종가·거래량, 코스피·코스닥별 등락 종목 수, 업종 평균 등락)와
// /market/indices(지수 일별 종가)로 그린다. 투자자별 수급·주요 경제 지표는 평일 15:50 수집 때 시장 요약(macro·flows)에 함께 넣는다(12-14).
import {useState} from 'react'
import {href} from '../Navigation'
import {useApi} from '../api/hooks'
import {getIndices} from '../api/content'
import type {IndexRow} from '../api/types'
import {PageHeading} from './Shared'
import type {Edition} from './feed'
import {useEdition} from './live'

const periods=[['1일',0],['1주',7],['1개월',31],['3개월',92]] as const
type Period=typeof periods[number][0]
type Point={at:string;value:number}
const names:Record<string,string>={KOSPI:'코스피',KOSDAQ:'코스닥'}
const num=(v:number)=>v.toLocaleString('ko-KR',{maximumFractionDigits:2})
const signed=(v:number)=>v>0?'+'+num(v):v<0?'−'+num(-v):'0'
const tone=(v:number|null|undefined)=>v==null?'':v>0?'mb-up':v<0?'mb-down':''
function geometry(points:Point[],width:number,height:number){
 const low=Math.min(...points.map(p=>p.value)),high=Math.max(...points.map(p=>p.value))
 const range=high-low||1,times=points.map(p=>Date.parse(p.at+'T00:00:00+09:00'))
 const coords=points.map((p,i)=>({x:width*(times[i]-times[0])/(times.at(-1)!-times[0]||1),y:height*(.90-.80*(p.value-low)/range)}))
 return {coords,line:coords.map(({x,y})=>x+','+y).join(' '),high,low}
}
function MarketChart({name,points}:{name:string;points:Point[]}){
 const [focus,setFocus]=useState<number|null>(null)
 if(points.length<2)return <p className="mb-state">그래프를 그릴 만큼 자료가 쌓이지 않았어요.</p>
 const {coords,line,high,low}=geometry(points,600,160)
 return <figure className="mb-chart mb-fade" tabIndex={0} aria-label={name+' 일별 종가 차트. 방향키로 관측값 확인'} onFocus={()=>setFocus(points.length-1)} onBlur={()=>setFocus(null)} onKeyDown={e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();setFocus(n=>Math.max(0,Math.min(points.length-1,(n??0)+(e.key==='ArrowLeft'?-1:1))))}}}>
 <figcaption>{focus===null?'일별 종가 · pt':points[focus].at+' · '+num(points[focus].value)+' pt'}</figcaption>
 <div className="mb-plot"><div><span>{num(high)}</span><span>{num((low+high)/2)}</span><span>{num(low)}</span></div><svg viewBox="0 0 600 160" preserveAspectRatio="none" onPointerLeave={()=>setFocus(null)} onPointerMove={e=>{const b=e.currentTarget.getBoundingClientRect(),x=600*(e.clientX-b.left)/b.width;setFocus(coords.reduce((best,p,i)=>Math.abs(p.x-x)<Math.abs(coords[best].x-x)?i:best,0))}}>
 {[16,80,144].map(y=><line key={y} x2="600" y1={y} y2={y} stroke="var(--rule)"/>)}<polygon points={'0,160 '+line+' 600,160'} fill="var(--brand)" opacity=".07"/><polyline points={line} fill="none" stroke="var(--brand)" strokeWidth="2.5" vectorEffect="non-scaling-stroke"/>{focus!==null&&<line x1={coords[focus].x} x2={coords[focus].x} y2="160" stroke="var(--brand)" strokeDasharray="3 4"/>}</svg></div>
 <div className="mb-x"><small>{points[0].at.slice(5)}</small><small>{points.at(-1)!.at.slice(5)}</small></div></figure>
}
function series(rows:IndexRow[],code:string,end:string,days:number):Point[]{
 const start=new Date(Date.parse(end+'T00:00:00Z')-days*864e5).toISOString().slice(0,10)
 return rows.filter(r=>r.index===code&&r.date<=end&&r.date>=start).map(r=>({at:r.date,value:r.close}))
}
type IndexDay={close:number;change_pct:number|null;open?:number|null;high?:number|null;low?:number|null;volume?:number|null}
type Breadth={up:number;down:number;flat:number}
type Flows=Record<string,Record<'개인'|'외국인'|'기관',number>>
type MacroItem={key:string;name:string;group:string;unit:string;as_of:string;value:number;change:number|null;change_pct:number|null}
/** 투자자별 순매수(억 원). 평일 15:50 수집 때 그날 값만 받을 수 있어 그 전 날짜는 비어 있다(12-14) */
function Flows({flows}:{flows?:Flows}){
 const rows=flows?(['KOSPI','KOSDAQ'] as const).filter(k=>flows[k]).map(k=>[names[k],flows[k]] as const):[]
 return <section className="mb-box"><div className="mb-head"><h2>투자자별 수급</h2></div>
 {rows.length?<><dl>{rows.flatMap(([n,v])=>(['개인','외국인','기관'] as const).map(w=><div key={n+w}><dt>{n} · {w}</dt><dd className={tone(v[w])}>{signed(v[w])}억 원</dd></div>))}</dl><small>순매수 금액(매수 − 매도) · 장 마감 잠정치</small></>
 :<p className="mb-state">이 날짜의 투자자별 수급 자료는 없어요. 2026년 12월 14일부터 평일 장 마감 뒤에 모아요.</p>}</section>
}
/** 환율·금리·해외 증시·원자재(네이버 금융). 해외 지표는 한국 장 마감 때 볼 수 있던 직전 거래일 값(12-14) */
function Macro({items}:{items:MacroItem[]}){
 const groups=[...new Set(items.map(i=>i.group))]
 return <section className="mb-section"><h2>주요 경제 지표</h2>
 {items.length?<><div className="mb-macro">{groups.map(g=><div className="mb-box" key={g}><h3>{g}</h3><dl>{items.filter(i=>i.group===g).map(i=><div key={i.key}><dt>{i.name}<small> · {i.as_of.slice(5).replace('-','/')}</small></dt><dd><b>{num(i.value)}</b> <small>{i.unit}</small> <span className={tone(i.change)}>{i.change==null?'':signed(i.change)}{i.change_pct==null?'':' ('+signed(i.change_pct)+'%)'}</span></dd></div>)}</dl></div>)}</div>
 <small>해외 지표는 한국 장 마감 때 볼 수 있던 직전 거래일 값이에요. 금리의 등락은 %p, 괄호 안은 변화율이에요.</small></>
 :<p className="mb-state">이 날짜의 경제 지표 자료는 없어요. 평일 장 마감 뒤(15:50)에 모아요.</p>}</section>
}
function MarketData({edition,rows}:{edition:Edition;rows:IndexRow[]}){
 const m=edition.market
 const indices=Object.entries((m.indices??{}) as Record<string,IndexDay>)
 const [selected,setSelected]=useState(0),[period,setPeriod]=useState<Period>('1개월')
 const b=m.breadth as Breadth|undefined
 const byMkt=m.breadth_by_market as Record<string,Breadth>|undefined
 const bands:[string,Breadth][]=byMkt?(['KOSPI','KOSDAQ'] as const).filter(k=>byMkt[k]).map(k=>[names[k]??k,byMkt[k]]):b?[['전체 종목',b]]:[]
 const sectors=((m.sector_moves??[]) as {sector:string;avg_change_pct:number;count:number}[]).filter(s=>s.sector!=='기타')
 const max=Math.max(...sectors.map(s=>Math.abs(s.avg_change_pct)),.01)
 const [code,idx]=indices[Math.min(selected,indices.length-1)]??[]
 const days=periods.find(p=>p[0]===period)![1]
 return <><p className="mb-asof">{edition.isToday?'오늘':edition.date} 장 마감 기준 · 일별 종가</p>
 {indices.length?<><div className="mb-four">{indices.map(([c,v],i)=>{const pts=series(rows,c,edition.date,31)
  return <button className="mb-index" key={c} aria-pressed={selected===i} onClick={()=>setSelected(i)}><b>{names[c]??c}</b><strong>{num(v.close)} <small>pt</small></strong><span className={tone(v.change_pct)}>{v.change_pct==null?'—':signed(v.change_pct)+'%'}</span>{pts.length>1&&<svg viewBox="0 0 200 25" preserveAspectRatio="none" aria-hidden="true"><polyline points={geometry(pts,200,25).line} fill="none" stroke="currentColor" strokeWidth="1.5"/></svg>}</button>})}</div>
 <div className="mb-chartrow"><section className="mb-box"><div className="mb-head"><h2>{names[code!]??code} 시장 흐름</h2><div className="mb-filters">{periods.map(([p])=><button key={p} aria-pressed={period===p} onClick={()=>setPeriod(p)}>{p}</button>)}</div></div><b>{num(idx!.close)} pt</b>　<span className={tone(idx!.change_pct)}>{idx!.change_pct==null?'':signed(idx!.change_pct)+'%'}</span>{days?<MarketChart key={code+period} name={names[code!]??code!} points={series(rows,code!,edition.date,days)}/>:<p className="mb-state">장중 시세는 수집하지 않아요. 1주 이상 기간을 골라 주세요.</p>}</section>
 <section className="mb-box"><h2>시장 상세 정보</h2><dl>{([['전일 기준값',idx!.change_pct==null?null:idx!.close/(1+idx!.change_pct/100),'pt'],['시가',idx!.open,'pt'],['고가',idx!.high,'pt'],['저가',idx!.low,'pt'],['종가',idx!.close,'pt'],['거래량',idx!.volume,'천 주'],['거래대금',null,'']] as [string,number|null|undefined,string][]).map(([n,v,u])=><div key={n}><dt>{n}</dt><dd>{typeof v==='number'?num(v)+' '+u:'—'}</dd></div>)}</dl><small>거래대금은 수집하지 않아요. 값이 없는 날은 —로 표시해요.</small></section></div>
 <div className="mb-two"><section className="mb-box"><h2>시장 등락 현황</h2>{bands.length?bands.map(([n,r])=><div key={n} className="mb-band"><b>{n}</b><div className="mb-stack">{[r.up,r.flat,r.down].map((v,j)=><i key={j} style={{flex:v,background:['var(--rise)','var(--flat)','var(--fall)'][j]}}/>)}</div><small>상승 {num(r.up)}개 · 보합 {num(r.flat)}개 · 하락 {num(r.down)}개</small></div>):<p>등락 자료가 없어요.</p>}</section>
 <Flows flows={m.flows as Flows|undefined}/></div></>:<p className="mb-state">지수 자료가 없어요.</p>}
 {sectors.length>0&&<section className="mb-section"><h2>업종별 시장 흐름</h2><small>국내 주식 · 업종별 평균 등락률 · 전일 대비(종목 5개 이상 업종)</small><div className="mb-two">{[1,-1].map(sign=><div className="mb-box" key={sign}><h3>{sign===1?'상승':'하락'} 상위 업종</h3>{sectors.filter(s=>sign*s.avg_change_pct>0).sort((a,c)=>sign*(c.avg_change_pct-a.avg_change_pct)).slice(0,5).map(s=><div className="mb-sector" key={s.sector}><span>{s.sector}</span><div><i style={{width:Math.abs(s.avg_change_pct)*100/max+'%',background:sign===1?'var(--rise)':'var(--fall)'}}/></div><span className={tone(s.avg_change_pct)}>{signed(s.avg_change_pct)}%</span></div>)}</div>)}</div></section>}
 <Macro items={(m.macro??[]) as MacroItem[]}/>
 <footer className="mb-source">자료 출처 · {edition.source}　|　시장 기준 {edition.date}<br/>사실 요약이며 해설·전망이 아니에요.</footer></>
}
export function Dashboard({date}:{date:string}){
 const e=useEdition(date),ix=useApi(()=>getIndices(400),[])
 return <main className="mb-page"><PageHeading title="오늘의 브리핑" description="주요 시장 지표와 국내 증시의 흐름을 확인하세요." date={date} onDate={d=>{location.hash=href('시장 브리핑','오늘의 브리핑')+'?date='+d}}/>
 {e.loading&&!e.data?<div className="mb-skeleton" role="status" aria-label="불러오는 중"/>:e.error?<div className="mb-state" role="alert">시장 자료를 불러오지 못했어요. <button onClick={e.reload}>다시 시도</button></div>:e.data?<MarketData key={e.data.date} edition={e.data} rows={ix.data??[]}/>:<p className="mb-state">해당 날짜의 시장 데이터가 없어요. 거래일을 골라 보세요.</p>}</main>
}
