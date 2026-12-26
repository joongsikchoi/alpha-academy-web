import {useId, useLayoutEffect, useRef, useState} from 'react'
import './portfolioCharts.css'

type PositionValue = {code:string;name:string;value:number}
type AccountOverview = {initial:number;cash:number;positions:readonly PositionValue[]}
type AssetPoint = {date:string;total:number}
const numeric=new Intl.NumberFormat('ko-KR')
const formatWon=(value:number)=>numeric.format(value)+'원'
const stockColors=['#67408B','#9870B2','#534F93','#43837C','#A46553','#627C9E','#A5874E','#656991']
const cashColor='#B3B1B8'

function AllocationDonut({positions,cash,total}:{positions:readonly PositionValue[];cash:number;total:number}){
 const parts=positions.filter(p=>p.value>0).map((p,i)=>({...p,color:stockColors[i%stockColors.length]}))
 parts.push({code:'cash',name:'현금',value:cash,color:cashColor})
 const percent=(value:number)=>total>0?100*value/total:0
 let offset=0
 return <div className="pc-allocation">
  <div className="pc-donut"><svg viewBox="0 0 140 140" aria-hidden="true">
   <circle cx="70" cy="70" r="59" fill="none" stroke={cashColor} strokeWidth="15"/>
   {parts.filter(p=>p.code!=='cash').map(p=>{
    const length=percent(p.value),start=offset
    offset+=length
    return <circle key={p.code} cx="70" cy="70" r="59" fill="none" stroke={p.color} strokeWidth="15" pathLength="100" strokeDasharray={length+' '+(100-length)} strokeDashoffset={-start} transform="rotate(-90 70 70)"/>
   })}</svg><div><span>투자 비중</span><strong>{percent(total-cash).toFixed(1)}%</strong></div></div>
  <ul aria-label="자산 구성">{parts.map(p=><li key={p.code}><i style={{backgroundColor:p.color}}/><span>{p.name}</span><b>{percent(p.value).toFixed(1)}%</b></li>)}</ul>
 </div>
}
export function AssetSummary({initial,cash,positions}:AccountOverview){
 const securities=positions.reduce((sum,p)=>sum+p.value,0),total=cash+securities,gain=total-initial
 return <section className="pc-summary"><div className="pc-overview"><h2>나의 총 평가 자산</h2>
  <strong className="pc-total">{formatWon(total)}</strong>
  <p className={'pc-gain '+(gain>0?'pc-up':gain<0?'pc-down':'')}>전체 손익 {gain>0?'▲ +':gain<0?'▼ −':''}{formatWon(Math.abs(gain))} ({gain>0?'+':''}{initial?(100*gain/initial).toFixed(2):'0.00'}%)</p>
  <dl>{[['초기 투자금',initial],['매수 가능 금액',cash],['보유 주식 평가금액',securities]].map(([label,value])=><div key={label}><dt>{label}</dt><dd>{formatWon(Number(value))}</dd></div>)}</dl>
 </div><AllocationDonut cash={cash} total={total} positions={positions}/></section>
}

function timeLabel(iso:string,full:boolean){
 const value=new Date(iso)
 if(Number.isNaN(value.getTime()))return iso
 const date=new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',month:'numeric',day:'numeric',...(full?{year:'numeric'}:{})}).format(value)
 if(iso.length<=10)return date
 const time=new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(value)
 return date+' '+time
}
export function AssetHistoryChart({initial,points}:{initial:number;points:readonly AssetPoint[]}){
 const [cursor,setCursor]=useState<number|null>(null)
 const ref=useRef<HTMLDivElement>(null),[width,setWidth]=useState(880)
 const hint=useId()
 useLayoutEffect(()=>{
  const node=ref.current
  if(!node)return
  const resize=()=>setWidth(Math.max(200,node.clientWidth))
  resize()
  const obs=new ResizeObserver(resize);obs.observe(node)
  return ()=>obs.disconnect()
 },[])
 const start=82,end=width-12,top=18,bottom=163
 let min=initial,max=initial
 for(const p of points){min=Math.min(min,p.total);max=Math.max(max,p.total)}
 const padding=Math.max((max-min)*.12,1),low=min-padding,high=max+padding
 const y=(v:number)=>top+(high-v)/(high-low)*(bottom-top)
 const last=points.length-1
 const hasLine=last>=1
 const time=points.map(p=>Date.parse(p.date))
 const duration=time[last]-time[0]
 const x=(i:number)=>start+(end-start)*(duration>0?(time[i]-time[0])/duration:i/Math.max(1,last))
 const line=hasLine?points.map((p,i)=>(i?'L':'M')+x(i)+' '+y(p.total)).join(' '):''
 const active=hasLine&&cursor!==null?Math.min(last,Math.max(0,cursor)):null
 const selected=active!==null?points[active]:null
 const keys=(key:string)=>({ArrowLeft:(active??last)-1,ArrowRight:(active??last)+1,Home:0,End:last} as Record<string,number>)[key]
 return <section className="pc-history"><h2>자산 변화 추이</h2><div ref={ref}>
  <svg viewBox={'0 0 '+width+' 200'} role={hasLine?'slider':'img'} aria-label="총 평가 자산 추이" tabIndex={hasLine?0:undefined}
   aria-valuemin={hasLine?1:undefined} aria-valuemax={hasLine?points.length:undefined} aria-valuenow={hasLine?(active??last)+1:undefined}
   aria-valuetext={hasLine?timeLabel(points[active??last].date,true)+' '+formatWon(points[active??last].total):undefined} aria-describedby={hint}
   onPointerMove={e=>{
    if(!hasLine)return
    const box=e.currentTarget.getBoundingClientRect(),pos=(e.clientX-box.left)*width/box.width
    let closest=0
    for(let i=1;i<=last;i++)if(Math.abs(x(i)-pos)<Math.abs(x(closest)-pos))closest=i
    setCursor(closest)
   }} onPointerLeave={()=>setCursor(null)} onFocus={()=>setCursor(last)} onBlur={()=>setCursor(null)}
   onKeyDown={e=>{const next=keys(e.key);if(next!==undefined&&hasLine){e.preventDefault();setCursor(Math.min(last,Math.max(0,next)))}}}>
   {hasLine&&<path d={line+' L'+end+' '+bottom+' H'+start+' Z'} fill="var(--wash)"/>}
   {(hasLine&&max!==min?[max,(max+min)/2,min]:[initial]).map((v,i)=><g key={i}><line x1={start} x2={end} y1={y(v)} y2={y(v)} stroke="var(--rule)"/><text x={start-8} y={y(v)+4} textAnchor="end">{numeric.format(Math.round(v))}</text></g>)}
   <line x1={start} x2={end} y1={y(initial)} y2={y(initial)} stroke="var(--secondary-text)" strokeDasharray="4 4"/>
   {hasLine&&<path d={line} stroke="var(--brand)" strokeWidth="2.4" fill="none" strokeLinejoin="round"/>}
   {selected&&active!==null&&<g><line x1={x(active)} x2={x(active)} y1={top} y2={bottom} stroke="var(--secondary-text)" strokeDasharray="2 3"/><circle cx={x(active)} cy={y(selected.total)} r="4" fill="var(--brand)"/></g>}
   <text x={start} y={bottom+23}>{hasLine?timeLabel(points[0].date,false):'투자 시작'}</text>
   {hasLine&&<text x={end} y={bottom+23} textAnchor="end">{timeLabel(points[last].date,false)}</text>}
  </svg></div>
  <div className="pc-history-foot" id={hint}><span><i/>초기 투자금 {formatWon(initial)}</span>
  <span>{selected?timeLabel(selected.date,true)+' · 평가 자산 '+formatWon(selected.total):hasLine?'포인터 또는 방향키로 평가 기록을 확인하세요.':'평가 기록이 쌓이면 자산 변화 추이를 확인할 수 있어요.'}</span></div>
 </section>
}
