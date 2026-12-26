import {Plot,gold,type Axes} from './Plot'
import data from './visual-data.json'

const days=(values:number[])=>values.map((_,i)=>i+1+'일')
const guides=(levels:number[])=>({left,right,y}:Axes)=>levels.map(n=>
  <line key={n} x1={left} x2={right} y1={y(n)} y2={y(n)} stroke={gold} strokeWidth={2} strokeDasharray="5 4"/>
)

export function CheckVisual({id}:{id:string}){
  const {rsi,perband,breakout}=data
  if(id==='rsi')return <>
    <div className="finGrid">{rsi.series.map(s=><div key={s.label}>
      <Plot labels={days(s.price)} unit="가격(임의 단위)" lines={[[s.label+' 주가',s.price]]} ticks={[20,40,60,80]}/>
      <Plot labels={days(s.rsi)} unit="RSI" lines={[[s.label+' 마지막 RSI '+s.rsi.at(-1),s.rsi]]}
        ticks={[rsi.rsiDomain[0],...rsi.thresholds,rsi.rsiDomain[1]]} overlay={guides(rsi.thresholds)}/>
    </div>)}</div>
    <p>{rsi.caption}</p>
  </>
  if(id==='perband'){
    const {prices,eps,multiples,caption}=perband
    const levels=multiples.map(m=>eps*m)
    return <>
      <Plot labels={days(prices)} unit="주가(원)" lines={[['마지막 주가 '+prices.at(-1)?.toLocaleString('ko-KR')+'원',prices]]}
        ticks={[15000,...levels,45000]} overlay={guides(levels)}/>
      <p>{caption} {multiples.map((m,i)=>m+'배 '+levels[i].toLocaleString('ko-KR')+'원').join(' · ')}</p>
    </>
  }
  if(id==='breakout')return <div className="finGrid">{breakout.series.map(s=>
    <Plot key={s.label} labels={days(s.prices)} unit="주가(원)" lines={[[s.label+' · 저항선 10,000원',s.prices]]}
      ticks={[breakout.domain[0],9500,breakout.resistance,10600,breakout.domain[1]]} overlay={guides([breakout.resistance])}/>
  )}</div>
  if(id==='rebalance'){
    const {assets,target,unit}=data.rebalance
    const total=assets.reduce((sum,a)=>sum+a.value,0)
    const current=assets.map(a=>100*a.value/total)
    return <>
      <p>총자산 {total.toLocaleString('ko-KR')}{unit}</p>
      <div className="finGrid">{[current,target].map((weights,i)=>
        <div className="eduDonut" key={i}>
          <svg viewBox="0 0 100 100" aria-hidden="true">
            <circle cx="50" cy="50" r="42" stroke={assets[1].color}/>
            <circle cx="50" cy="50" r="42" stroke={assets[0].color} pathLength="100" strokeDasharray={weights[0]+' 100'} transform="rotate(-90 50 50)"/>
            <text x="50" y="55" textAnchor="middle">{i?'목표':'현재'}</text>
          </svg>
          <div className="eduKey" aria-label={i?'목표 비중':'현재 비중'}>{assets.map((a,j)=>
            <span key={a.label}><i style={{background:a.color}}/>{a.label} {weights[j]}%</span>
          )}</div>
        </div>
      )}</div>
    </>
  }
  return null
}
