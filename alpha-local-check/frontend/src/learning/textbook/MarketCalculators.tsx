import {ownership,tradingCost as cost} from './static-data.json'
import {lossRecovery as model} from './interactive-data.json'
import {useState} from 'react'
import {CheckCircle2, Clock} from 'lucide-react'
import {Slider} from './Calculators'

const number=(value:number)=>value.toLocaleString('ko-KR',{maximumFractionDigits:1})
const won=(value:number)=>number(value)+'원'
export function Reset({reset}:{reset:()=>void}){
  return <button type="button" className="secondary" onClick={reset}>초기화</button>
}

export function Ownership(){
  const {totalShares,ownedShares,percent,note}=ownership
  return <div className="wash">
    <small>{note}</small>
    <div className="shareCells" aria-hidden>{Array.from({length:totalShares},(_,i)=><b key={i} data-owned={i<ownedShares}>1주</b>)}</div>
    지분율 · 보유 {ownedShares}주 ÷ 전체 {totalShares}주 = <b>{percent}%</b>
  </div>
}

const quotes=[[10100,320,9950,150],[10050,180,9900,260],[10000,240,9850,380]]
const initialBook={remaining:quotes.map(row=>row[1]),quantity:0,total:0,fill:null as number|null}
export function OrderBook(){
  const [market,setMarket]=useState(false)
  const [price,setPrice]=useState(9950)
  const [book,setBook]=useState(initialBook)
  const clearResult=()=>setBook(prev=>({...prev,fill:null}))
  function buy(){
    setBook(prev=>{
      // The ask side is displayed from highest to lowest price.
      let index=prev.remaining.length-1
      while(index>=0&&prev.remaining[index]===0)index--
      if(index<0||(!market&&quotes[index][0]>price))return {...prev,fill:0}
      const fill=quotes[index][0]
      const remaining=prev.remaining.slice()
      remaining[index]--
      return {remaining,fill,quantity:prev.quantity+1,total:prev.total+fill}
    })
  }
  const {quantity,total,fill}=book
  return <section className="exercise">
    <strong>알파전자 · 10,000원</strong><small>가상 기업 · 교육용 호가창</small>
    <table className="quotes"><thead><tr><th>매도 호가 · 잔량</th><th>매수 호가 · 잔량</th></tr></thead>
      <tbody>{quotes.map(([ask,,bid,b],i)=><tr key={ask}><td><b>{won(ask)}</b> {book.remaining[i]}주</td><td><b>{won(bid)}</b> {b}주</td></tr>)}</tbody>
    </table>
    <div className="segments" role="group" aria-label="매수 주문 방식">{['지정가','시장가'].map((name,i)=>
      <button type="button" key={name} aria-pressed={market===Boolean(i)} onClick={()=>{setMarket(Boolean(i));clearResult()}}>{name}</button>)}</div>
    {market?<p>가격을 지정하지 않고 가장 낮은 매도 호가부터 매수해요.</p>:
      <Slider label="매수 지정가" value={price} min={9800} max={10200} step={50} unit="원" format={won} change={v=>{setPrice(v);clearResult()}}/>}
    <small>수량 1주 고정 · 50원은 체험용 간격이에요. 실제 1만 원대 일반 주식의 최소 호가 단위는 10원이에요.</small>
    <button type="button" className="primary" onClick={buy}>가상 매수 주문하기</button>
    <div aria-live="polite">
      {fill!==null&&<div className="feedback">{fill?<><strong><CheckCircle2/>체결</strong>현재 가장 낮은 매도 호가인 {won(fill)}에 1주가 체결됐어요.</>:<><strong><Clock/>미체결</strong>{book.remaining.some(Boolean)?'지정한 가격 이하로 팔려는 사람이 없어요.':'매도 잔량이 모두 소진됐어요.'}</>}</div>}
      <div className="wash holdings"><strong>나의 보유 주식</strong>
       <div><span>보유 수량<b>{quantity}주</b></span><span>평균 매입 단가<b>{quantity?won(total/quantity):'—'}</b></span><span>총 매수 금액<b>{won(total)}</b></span></div>
      </div>
    </div>
    <small>체결된 주문만 호가 잔량과 보유 주식에 반영돼요. 실제 계좌와 연결되지 않는 교육용 체험이에요. 실제 시장가 주문은 체결이 보장되지 않으며 거래 시간대별로 허용 여부가 달라요.</small>
    <Reset reset={()=>{setMarket(false);setPrice(9950);setBook(initialBook)}}/>
  </section>
}

const x=(loss:number)=>50+loss*4
const y=(rate:number)=>235-rate*200/900
const points=model.curve.map(p=>x(p.loss)+','+y(p.recovery)).join(' ')

export function Recovery(){
  const [loss,setLoss]=useState(model.defaultLoss)
  const left=model.initialManwon-loss
  const needed=model.curve[loss].recovery
  return <section className="exercise recovery">
    <strong>원금을 회복하려면 얼마나 올라야 할까요?</strong>
    최초 투자금 {model.initialManwon}만 원
    <Slider label="손실률" value={loss} min={model.min} max={model.max} step={model.step} unit="%" change={setLoss}/>
    <div className="stack"><div style={{width:left+'%'}}/></div>
    <div className="key"><span>남은 투자금 {left}%</span><span>손실 {loss}%</span></div>
    <div className="results" aria-live="polite">
      <div>남은 투자금<b>{left}만 원</b></div>
      <div>회복에 필요한 상승률<b>{number(needed)}%</b></div>
    </div>
    <svg viewBox="0 0 440 298" width="100%" role="img" aria-label={'손실률 '+loss+'%에서 회복 필요 상승률 '+number(needed)+'%'} fill="currentColor" fontSize="16">
      <text x="4" y="18">회복 필요 상승률</text>
      {model.axis.y.map(n=><g key={n}>
        <line x1="50" x2="410" y1={y(n)} y2={y(n)} stroke="var(--rule)"/>
        <text x="44" y={y(n)+5} textAnchor="end">{n}%</text>
      </g>)}
      {model.axis.x.map(n=><text key={n} x={x(n)} y="258" textAnchor="middle">{n}%</text>)}
      <text x="230" y="288" textAnchor="middle">손실률</text>
      <polyline points={points} fill="none" stroke="var(--brand)" strokeWidth="3"/>
      <line x1={x(loss)} x2={x(loss)} y1="35" y2="235" stroke="var(--ask)" strokeDasharray="4 4"/>
      <circle cx={x(loss)} cy={y(needed)} r="6" fill="var(--bid)"/>
    </svg>
    <Reset reset={()=>setLoss(model.defaultLoss)}/>
  </section>
}

export function TradingCost(){
  const rows=[
    ['매수 금액',won(cost.buy)],['매도 금액',won(cost.sell)],['매매 차익',won(cost.gain)],
    ['매수·매도 수수료',won(cost.fees)],['매도 관련 세금',won(cost.tax)],
    ['비용 반영 순이익',won(cost.net)],['가격 수익률',number(cost.gain/cost.buy*100)+'%'],
    ['비용 반영 수익률','약 '+cost.netReturnPercent.toFixed(2)+'%']
  ]
  return <div className="tradeStatement">
    <table aria-label="거래 명세서"><tbody>{rows.map(([label,value])=>
      <tr key={label}><th scope="row">{label}</th><td>{value}</td></tr>
    )}</tbody></table>
    <p>비용 반영 수익률은 순이익을 매수 금액과 매수 수수료를 합한 {won(cost.returnDenominator)}으로 나눠 계산해요.</p>
    <small>매수·매도 수수료율 각각 {cost.feePercentEach}%, 매도 관련 세율 {cost.assumedSellTaxPercent.toFixed(2)}%. {cost.note}</small>
  </div>
}
