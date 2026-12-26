import {useState,type ReactNode} from 'react'
import {Metric,Options,Tool,won,num,pct} from './FinanceTools'
import {Plot,gold,gray} from './Plot'
import {daily,fiveDay,returns,disclaimer} from './chart-examples.json'
import {aggregate,change,sma} from './series'

const closes=daily.map(d=>d.close)
const dates=daily.slice(-120).map(d=>d.date.slice(5))
export function Switch({title,labels,children,initial=0}:{title:string;labels:string[];children:(i:number)=>ReactNode;initial?:number}){
  const [index,set]=useState(initial)
  return <Tool title={title} controls={[]} intro={<Options labels={labels} index={index} onChange={set}/>} onReset={()=>set(initial)}>
    {()=>children(index)}
  </Tool>
}
function Frames(){
  const [unit,set]=useState(0),[range,select]=useState(0)
  const n=range?40:120,rows=aggregate(daily,n,unit)
  return <Tool title="같은 기간, 다른 봉" controls={[]} onReset={()=>{set(0);select(0)}} intro={<>
    <Options labels={['일봉','주봉','월봉']} index={unit} onChange={set}/>
    <Options labels={['최근 120거래일','최근 40거래일']} index={range} onChange={select}/>
  </>}>
    {()=> <><div className="finGrid"><Metric label="봉 개수" value={rows.length+'개'}/><Metric label="기간 수익률" value={pct(change(closes.at(-n)!,closes.at(-1)!),2)}/></div>
      <Plot prices={rows} unit="가격(원)" labels={rows.map(r=>r.date.slice(5))} volume={rows.map(r=>r.volume)}/>
      {rows[0].date} ~ {rows.at(-1)!.end} · 첫날과 마지막 날의 종가는 봉 단위와 관계없이 같아요.
      {rows.filter(r=>r.partial).map(r=><small key={r.date}>부분 봉 · {r.date} ~ {r.end} 구간만 집계했어요.</small>)}
      <small>{disclaimer}</small></>}
  </Tool>
}
export function CandleTable({single=false}){
  return <><div className="lcTable"><table><thead><tr>{['일자','시가','고가','저가','종가'].map(s=><th key={s}>{s}</th>)}</tr></thead>
    <tbody>{fiveDay.filter(d=>!single||d.day==='D3').map(d=><tr key={d.day}><th>{d.day}</th>{[d.open,d.high,d.low,d.close].map((p,i)=><td key={i}>{num(p)}</td>)}</tr>)}</tbody></table></div>
    <small>단위 원 · 가상 시험 차트의 눈금에서 읽은 근삿값이에요.</small>
    {!single&&<p>음봉은 D2와 D5, 양봉은 D1·D3·D4로 총 3일이에요. 고가와 저가의 차이는 D3가 1,400원으로 가장 커요.</p>}</>
}
function Five(){
  return <>
    <div className="fiveComparison">
      {(['line','candle'] as const).map(mode=><div key={mode}>
        <b>{mode==='line'?'종가 선 차트':'캔들 차트'}</b>
        <Plot prices={fiveDay} labels={fiveDay.map(d=>d.day)} ticks={[9000,9500,10000,10500,11000]} unit="가격(원)" highlight={2} mode={mode}/>
      </div>)}
    </div>
    <small>금색 영역은 D3이에요. 가상 시험 그림의 눈금에서 읽어 재구성한 근삿값이에요.</small>
  </>
}

function DayComparison(){
  const {open,high,low,close}=fiveDay[2]
  const y=(v:number)=>40+(high-v)*.18
  return <>
    <svg className="dayComparison" viewBox="0 0 520 340" role="img" aria-label="D3 캔들과 바의 같은 가격 위치 비교">
      <text x="190" y="23" textAnchor="middle">캔들</text><text x="330" y="23" textAnchor="middle">바</text>
      {[high,low,open,close].map(v=><path key={v} d={'M132 '+y(v)+'H388'} stroke="currentColor" opacity=".4" strokeDasharray="4 4"/>)}
      <g fill="#C34D50" stroke="#C34D50" strokeWidth="3">
        <path d={'M190 '+y(high)+'V'+y(low)+' M330 '+y(high)+'V'+y(low)+' M294 '+y(open)+'H330 M330 '+y(close)+'H366'}/>
        <rect x="162" y={y(close)} width="56" height={y(open)-y(close)} stroke="none"/>
      </g>
      <text x="260" y={y(high)+23} textAnchor="middle">고가 {won(high)}</text>
      <text x="260" y={y(low)+28} textAnchor="middle">저가 {won(low)}</text>
      <text x="124" y={y(open)+6} textAnchor="end">시가 {won(open)}</text>
      <text x="394" y={y(close)+6}>종가 {won(close)}</text>
    </svg>
    <small>가상 시험 그림을 읽은 근삿값이에요. 바 왼쪽 가지는 시가, 오른쪽 가지는 종가예요.</small>
  </>
}

function Averages(){
  const averages=[5,20,60,120].map(n=>({n,values:sma(closes,n).slice(-120)}))
  return <>
    <Plot labels={dates} unit="가격(원)" lines={[['종가',closes.slice(-120),gray],['5일 평균',averages[0].values],['60일 평균',averages[2].values,gold]]}/>
    <small>가상 260거래일 중 마지막 120거래일이에요. 표시 구간 이전의 종가도 계산에 포함했어요.</small>
    <div className="lcTable" tabIndex={0} role="region" aria-label="이동평균 가격 비교">
      <table><thead><tr><th>기간</th><th>구간 첫날 ({dates[0]})</th><th>마지막 날 ({dates.at(-1)})</th></tr></thead>
        <tbody>{averages.map(({n,values})=><tr key={n}><th>{n}일</th><td>{won(values[0]!)}</td><td>{won(values.at(-1)!)}</td></tr>)}</tbody></table>
    </div>
  </>
}
function CandleComparison(){
  const examples=[
    {open:11000,close:9000,high:11100,low:8900,title:'긴 몸통과 짧은 꼬리',description:'시가와 종가의 차이가 크며, 장중 가격 범위의 대부분을 몸통이 차지합니다.'},
    {open:9100,close:9200,high:9400,low:8900,title:'짧은 몸통과 긴 꼬리',description:'시가와 종가의 차이는 작지만 몸통에 비해 장중 가격 변동 범위가 상대적으로 큽니다.'}
  ]
  return <div className="candleCompare">
    <small>국내 주식 색상 기준입니다. 각 캔들의 고가와 저가를 기준으로 그려서 전체 길이로 가격 변동폭을 비교할 수는 없어요.</small>
    <div className="finGrid">{examples.map(({open,close,high,low,title,description})=>{
      const up=close>open,color=up?'#C34D50':'#426DA8',kind=up?'양봉':'음봉'
      const y=(price:number)=>35+(high-price)*230/(high-low)
      const labels=Object.entries({고가:high,시가:open,종가:close,저가:low}).sort(([,a],[,b])=>b-a)
      return <div className="finNeutral" key={title}>
        <div className="finMetric">{kind}<b style={{color}}>{up?'+':''}{pct(change(open,close),2)}</b></div>
        <svg className="eduCandle" viewBox="0 0 300 300" role="img" aria-label={kind+' '+labels.map(([k,v])=>k+' '+won(v)).join(', ')}>
          <path d={'M58 '+y(high)+'V'+y(low)} stroke={color} strokeWidth="2"/>
          <rect x="30" width="56" y={y(Math.max(open,close))} height={Math.abs(y(open)-y(close))} fill={color}/>
          {labels.map(([name,price],i)=>{
            const row=40.5+i*73
            return <g key={name}><path d={'M'+(price===high||price===low?60:88)+' '+y(price)+'L130 '+row+'H144'} fill="none" stroke={gray}/>
              <text x="150" y={row-4}>{name}</text><text x="150" y={row+17}>{won(price)}</text></g>
          })}
        </svg>
        <small>고저폭 {won(high-low)} · 몸통 {won(Math.abs(close-open))}</small>
        <p><strong>{title}</strong><br/>{description}</p>
      </div>
    })}</div>
  </div>
}
const doubling=[1000,2000,4000,8000,16000]
export function Concept(){
  return <><div className="finGrid">{['PER 추이(배)','EPS × 배수와 주가(원)'].map((s,i)=><div key={s} className="finNeutral"><b>{s}</b>
    <svg viewBox="0 0 240 140" aria-hidden><path stroke={gray} fill="none" d="M8 5V123H233"/>
      {!!i&&[0,1,2].map(k=><path key={k} d={'M10 '+(110-k*25)+'l70 -10 65 5 82 '+(-15-k*10)} stroke={gold} strokeWidth="3" fill="none"/>)}
      <path d={i?'M10 84L80 55L145 80L227 28':'M10 70L80 30L145 85L227 47'} stroke="var(--brand)" strokeWidth="3" fill="none"/>
    </svg>시간 →</div>)}</div><small>실제 수치가 없는 개념도예요. 오른쪽 금색 선은 배수별 가격, 보라색 선은 주가예요.</small></>
}
export const charts:Record<string,ReactNode>={
  'chart-timeframes':<Frames/>,
  'line-vs-candle':<Five/>,
  'candle-comparison':<CandleComparison/>,
  'candle-vs-bar':<DayComparison/>,
  'linear-log':<Switch title="같은 가격, 다른 눈금" labels={['일반 차트','로그 차트']}>
    {i=><><Plot labels={doubling.map((_,j)=>j+'년')} unit="가격(원)" lines={[['가격',doubling]]} ticks={i?doubling:[0,4000,8000,12000,16000]} log={!!i}/>
      <p>{doubling.map(won).join(' → ')}</p>{i?'매년 두 배가 돼 같은 간격의 직선으로 보여요.':'같은 금액 차이를 같은 간격으로 그려 뒤로 갈수록 가팔라요.'}</>}
  </Switch>,
  'price-return':<Switch title="오메가부품과 에타소프트" labels={['수익률 차트','가격 차트']}>
    {i=>{
      const data=(a:number[])=>i?a:a.map(v=>change(a[0],v))
      return <><Plot labels={['시작','¼','½','¾','종료']} unit={i?'가격(원)':'가격 수익률(%)'} lines={[['오메가부품',data(returns.omega)],['에타소프트',data(returns.eta),gold]]}/>
        <div className="finGrid">{[returns.omega,returns.eta].map((a,j)=><Metric key={j} label={j?'에타소프트':'오메가부품'} value={'+'+(i?won(a[4]-a[0]):pct(change(a[0],a[4]),0))}/>)}</div>
        가격 수익률은 배당을 제외하고, 총수익률은 배당까지 반영해요.<small>학습 이미지와 별도인 가상 예시예요. 중간 경로는 설명용이에요.</small></>
    }}
  </Switch>,
  'moving-average':<Averages/>
}
