import {type ReactNode} from 'react'
import data from './trendData.json'
import examples from './strategyExamples.json'
import {Switch} from './Charts'
import {Plot,gray,gold,purple} from './Plot'
import {sma} from './series'

const up='#C34D50',down='#426DA8'
export const days=(n:number,start=1)=>Array.from({length:n},(_,i)=>String(i+start))
const prices=data.maPrices,fast=sma(prices,20),slow=sma(prices,60)
const spread=fast.map((f,i)=>f===null||slow[i]===null?null:f-slow[i])
function Cross({golden}:{golden:boolean}){
  const indices=spread.flatMap((s,i)=>{
    const prev=spread[i-1]
    if(prev==null||s==null)return []
    return (golden?prev<=0&&s>0:prev>=0&&s<0)?[i]:[]
  })
  return <><Plot unit="종가(원) · 거래일" labels={days(prices.length)}
    lines={[['종가',prices,gray],['20일선',fast,'#DA8727'],['60일선',slow,'#368A69']]}
    overlay={({x,y,top,bottom})=>indices.map(i=><g key={i}>
      <line x1={x(i)} x2={x(i)} y1={top} y2={bottom} stroke={purple} strokeDasharray="4 4"/>
      <circle cx={x(i)} cy={y(fast[i]!)} r="6" fill={purple}/>
    </g>)}/>
    <b>교차를 처음 확인한 거래일 · {indices.map(i=>i+1+'일').join(', ')}</b>
    <p>20일선이 60일선 {golden?'위로 올라서며 단기 평균이 더 높아졌어요.':'아래로 내려가며 단기 평균이 더 낮아졌어요.'} 이동평균은 과거 가격을 반영해 늦게 움직이고, 횡보할 때는 교차가 반복될 수 있어요.</p></>
}
function Future(){
  const paths=examples['future-paths']
  const today=paths.past.length-1
  const extend=(a:number[])=>[...Array(today).fill(null),...a]
  return <div className="futurePaths">
    <Plot labels={days(today+paths.up.length)} unit="상대 가격 · 시점" ticks={[0,20,40,60,80]}
      lines={[['과거',paths.past],['상승',extend(paths.up),up],['횡보',extend(paths.flat),gold],['하락',extend(paths.down),down]]}
      overlay={({x,top,bottom,right})=><>
        <rect x={x(today)} y={top} width={right-x(today)} height={bottom-top} fill={purple} opacity=".08"/>
        <line x1={x(today)} x2={x(today)} y1={top} y2={bottom} stroke={purple} strokeDasharray="4 4"/>
        <text x={x(today)} y={top-8} textAnchor="middle">현재</text>
      </>}/>
    <small>세로 점선 오른쪽은 같은 과거에서 갈라지는 가상의 미래예요. 세 경로는 발생 확률이나 가격 예측을 뜻하지 않아요.</small>
  </div>
}

function Volatility(){
  const v=examples['volatility-calculator']
  return <>
    <div className="lcTable"><table><thead><tr><th>비교 항목</th><th>A종목</th><th>B종목</th></tr></thead>
      <tbody>
        <tr><th>일별 수익률</th>{[v.returnsA,v.returnsB].map(a=><td key={a[0]}>±{a[0]}%</td>)}</tr>
        <tr><th>평균 일별 수익률</th>{v.mean.map((m,i)=><td key={i}>{m}%</td>)}</tr>
        <tr><th>모집단 표준편차</th>{v.populationStd.map(n=><td key={n}>{n}%</td>)}</tr>
        <tr><th>하루 손익</th>{v.dailyPnLAbsWon.map(n=><td key={n}>±{n/10000}만 원</td>)}</tr>
      </tbody></table></div>
    <small>하루 손익은 두 종목 모두 원금 {v.principalWon/10000}만 원을 기준으로 비교했어요. 복리 누적 수익률은 매일 달라진 잔액에 수익률을 적용해요.</small>
  </>
}

export const trends:Record<string,ReactNode>={
  'trend-range':<Switch title="조회 기간에 따른 추세" labels={['전체 기간','최근 4개 시점']}>
    {i=>{
      const values=i?data.long.slice(-4):data.long
      return <><Plot labels={days(values.length,data.long.length-values.length+1)} unit="상대 가격 · 시점" lines={[['가격',values]]}
        overlay={({x,top,bottom})=>!i&&<rect x={x(values.length-4)} y={top} width={x(values.length-1)-x(values.length-4)} height={bottom-top} fill={gold} opacity=".2"/>}/>
        {values[0]} → {values.at(-1)} · 같은 가격도 전체 기간에는 상승하고 최근 네 시점에는 하락해요.</>
    }}
  </Switch>,
  'cross-explorer':<Switch title="이동평균선 교차" labels={['골든크로스','데드크로스']} initial={1}>{i=><Cross golden={!i}/>}</Switch>,
  'volatility-calculator':<Volatility/>,
  'future-paths':<Future/>
}
